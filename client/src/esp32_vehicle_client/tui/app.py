"""
TUI App (Textual) - MVP implementation per HOST_CLIENT_PLAN.md.

Layout inspired by Grok:
- Header/status line (conn, bitrate, DBC, [LOG], [DEBUG])
- Main TrafficScrollback (RichLog of frames, live append)
- Command bar (Input with / support, autocomplete stub)
- Bottom shortcuts hint bar
- Side or footer for status / logs / debug

Core flow:
- On launch or /connect: open ESPDevice
- /listen or auto: start streaming task -> append parsed frames (from device listen prints)
- Slash commands drive device facade (bg log, feed, reconfig, debug, volvo, pull+import to view)
- DBC loaded on host for client-side decode in render
- Export wired
"""
from __future__ import annotations
import asyncio
from pathlib import Path
from typing import Optional, Any

from textual.app import App, ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Header, Footer, RichLog, Input, Static, Label
from textual.reactive import reactive
from textual.binding import Binding
from rich.text import Text
from rich.console import Console

from ..comms.transport import SerialTransport
from ..comms.device import ESPDevice
from ..comms import parsers as parsers
from ..models.signal import DBC
from ..models.frame import CANFrame, KlineFrame
from ..viz import render_frame
from ..utils import load_dbc_text, frames_to_candump, frames_to_txt
from ..config import AppConfig, load_config, get_profile
from ..export.candump import to_candump, to_savvycan_csv
from ..export.txt import to_enhanced_txt
from ..skills.engine import discover_and_load, invoke, list_skills, register_action, Skill
from .panes.signals_live import SignalsLive
from .panes.logs_mgmt import LogsMgmt


class TrafficScrollback(RichLog):
    """Dominant pane: live traffic like Grok scrollback. Enhanced for replay timeline: captured vs generated (what-if mods)."""
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs, highlight=True, markup=False, wrap=False)
        self.auto_scroll = True

    def append_frame(self, frame: CANFrame | KlineFrame) -> None:
        txt = render_frame(frame)
        self.write(txt)
        if self.auto_scroll:
            self.scroll_end(animate=False)

    def append_generated(self, frame: CANFrame) -> None:
        """Timeline marker for replay-with-mods generated frames (live diff vs orig captured)."""
        from rich.text import Text as RichText
        txt = render_frame(frame)
        p = RichText("[GEN/MOD] ", style="bold magenta")
        p.append_text(txt)
        self.write(p)
        if self.auto_scroll:
            self.scroll_end(animate=False)


class StatusBar(Static):
    """Top status line (reactive). Enhanced for wireless (WiFi IP from device menu5/7)."""
    conn = reactive("disconnected")
    bitrate = reactive("250k")
    dbc = reactive("none")
    log_active = reactive(False)
    debug = reactive(False)
    vehicle = reactive("Unknown")
    wifi_ip = reactive("")

    def watch_conn(self, val: str) -> None:
        self.update(self._render())

    def watch_bitrate(self, val: str) -> None: self.update(self._render())
    def watch_dbc(self, val: str) -> None: self.update(self._render())
    def watch_log_active(self, val: bool) -> None: self.update(self._render())
    def watch_debug(self, val: bool) -> None: self.update(self._render())
    def watch_vehicle(self, val: str) -> None: self.update(self._render())
    def watch_wifi_ip(self, val: str) -> None: self.update(self._render())

    def _render(self) -> Text:
        t = Text()
        t.append("ESP32 Vehicle Workstation  ", style="bold cyan")
        t.append(f"[{self.conn}] ", style="green" if "tty" in self.conn or "conn" in self.conn else "red")
        t.append(f"@{self.bitrate}  ", style="yellow")
        t.append(f"DBC:{self.dbc}  ", style="magenta")
        t.append(f"Vehicle:{self.vehicle}  ", style="blue")
        if self.wifi_ip:
            t.append(f"WiFi:{self.wifi_ip}  ", style="green")
        if self.log_active:
            t.append("[LOG] ", style="bold green")
        if self.debug:
            t.append("[DEBUG] ", style="bold red")
        t.append(" | /help for cmds", style="dim")
        return t


class CommandBar(Input):
    """Bottom command bar with / slash support."""
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs, placeholder="Type /command or help. Tab focus here. Enter to run.")
        self.history: list[str] = []


class VehicleClientApp(App):
    """Main Textual application."""

    CSS = """
    Screen {
        layout: vertical;
    }
    #status {
        dock: top;
        height: 1;
        background: $surface;
    }
    #main-area {
        height: 1fr;
    }
    #traffic {
        height: 1fr;
        border: solid $primary;
        padding: 0 1;
    }
    #signals {
        width: 38;
        border: solid $accent;
        padding: 0 1;
    }
    #logs-mgmt {
        height: 6;
        border: solid $secondary;
        padding: 0 1;
    }
    #command {
        dock: bottom;
        height: 3;
    }
    #shortcuts {
        dock: bottom;
        height: 1;
        background: $boost;
        color: $text-muted;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("ctrl+q", "quit", "Quit"),
        Binding("/", "focus_command", "Command", show=True),
        Binding("ctrl+p", "show_command_palette", "Palette"),
        Binding("f1", "help", "Help"),
        Binding("space", "focus_command", "Cmd"),
        Binding("ctrl+l", "clear_traffic", "Clear"),
        # vim-ish future
        Binding("g", "scroll_top", "Top", show=False),
        Binding("G", "scroll_bottom", "Bottom", show=False),
    ]

    def __init__(
        self,
        initial_port: Optional[str] = None,
        baud: int = 115200,
        profile: str = "volvo",
        config_path: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.cfg = load_config(config_path)
        self.cfg.port = initial_port or self.cfg.port
        self.cfg.baud = baud
        self.cfg.profile = profile

        self.device: Optional[ESPDevice] = None
        self.host_dbc: DBC = DBC()
        self.current_session_frames: list[CANFrame | KlineFrame] = []
        self._stream_task: Optional[asyncio.Task] = None
        self._port = self.cfg.port
        self._baud = self.cfg.baud
        self.profile_name = profile

        prof = get_profile(self.cfg, profile)
        self._bitrate = prof.bitrate
        self._dbc_name = prof.dbc
        self._vehicle = prof.vehicle

        # Try load host DBC at init for decode
        dbc_text = load_dbc_text(self._dbc_name)
        if dbc_text:
            try:
                self.host_dbc.load_dbc(dbc_text)
            except Exception:
                pass

        # Skills: ensure discovered (engine auto does on import, but explicit)
        discover_and_load()
        self._register_skill_actions()  # tie to device methods once ready

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield StatusBar(id="status")
        with Horizontal(id="main-area"):
            yield TrafficScrollback(id="traffic", wrap=False)
            yield SignalsLive(id="signals")
        # LogsMgmt functional (compact overview; primarily cmd-driven via /list-logs /pull which also writes to traffic)
        yield LogsMgmt(id="logs-mgmt")
        yield CommandBar(id="command")
        yield Static("Space:/ cmd | j/k scroll | /listen /feed /volvo /reconfig /debug /pull /export /wifi /skills /volvo-roof | Ctrl+C quit", id="shortcuts")

    async def on_mount(self) -> None:
        status = self.query_one(StatusBar)
        status.bitrate = f"{self._bitrate // 1000}k"
        status.dbc = self._dbc_name.split(".")[0] if "." in self._dbc_name else self._dbc_name
        status.vehicle = self._vehicle.split()[0] if self._vehicle else "?"
        status.conn = "ready (use /connect)"
        status.wifi_ip = ""  # populated via /wifi after connect

        cmd = self.query_one(CommandBar)
        cmd.focus()

        if self._port:
            # Auto-connect if port given on CLI
            self.set_timer(0.5, lambda: asyncio.create_task(self._do_connect(self._port)))

    def action_focus_command(self) -> None:
        self.query_one(CommandBar).focus()

    def action_help(self) -> None:
        self._run_slash_command("/help")

    def action_clear_traffic(self) -> None:
        try:
            self.query_one(TrafficScrollback).clear()
        except Exception:
            pass

    def action_scroll_top(self) -> None:
        try:
            t = self.query_one(TrafficScrollback)
            t.scroll_home(animate=False)
        except Exception:
            pass

    def action_scroll_bottom(self) -> None:
        try:
            t = self.query_one(TrafficScrollback)
            t.scroll_end(animate=False)
        except Exception:
            pass

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "command":
            cmd = event.value.strip()
            event.input.value = ""
            if cmd:
                await self._handle_command(cmd)
            # re-focus for next
            event.input.focus()

    async def _handle_command(self, cmd: str) -> None:
        traffic = self.query_one(TrafficScrollback)
        status = self.query_one(StatusBar)

        if not cmd.startswith("/"):
            traffic.write(Text(f"> {cmd}  (use / for commands)", style="dim"))
            return

        self._run_slash_command(cmd, traffic, status)

    def _run_slash_command(self, cmd: str, traffic: Optional[TrafficScrollback] = None, status: Optional[StatusBar] = None) -> None:
        if traffic is None:
            traffic = self.query_one(TrafficScrollback)
        if status is None:
            status = self.query_one(StatusBar)

        parts = cmd[1:].split()
        verb = parts[0].lower() if parts else ""
        args = parts[1:]

        async def _bg(coro):
            try:
                res = await coro
                traffic.write(Text(f"[ok] {verb}: {str(res)[:120]}", style="green"))
            except Exception as e:
                traffic.write(Text(f"[err] {verb}: {e}", style="red"))

        if verb in ("connect", "c"):
            port = args[0] if args else self._port or "/dev/ttyUSB0"
            asyncio.create_task(self._do_connect(port))
        elif verb in ("listen", "l", "stream"):
            asyncio.create_task(self._start_live_stream("1"))
        elif verb in ("volvo", "v8"):
            asyncio.create_task(_bg(self._do_volvo()))
        elif verb in ("start-bg", "start-bg-log", "bg16", "bg15"):
            decode = "raw" not in verb
            asyncio.create_task(_bg(self._do_start_bg(decode)))
        elif verb == "feed":
            n = int(args[0]) if args else 300
            asyncio.create_task(_bg(self._do_feed(n)))
        elif verb in ("stop", "stop-log"):
            asyncio.create_task(_bg(self._do_stop_log()))
        elif verb == "pull":
            name = args[0] if args else None
            asyncio.create_task(self._do_pull(name))
        elif verb == "list-logs":
            asyncio.create_task(_bg(self._do_list_logs()))
        elif verb == "reconfig":
            br = int(args[0]) * 1000 if args else 500000
            asyncio.create_task(_bg(self._do_reconfig(br)))
        elif verb in ("debug-on", "debug", "d20"):
            asyncio.create_task(_bg(self._do_debug(True)))
        elif verb == "debug-off":
            asyncio.create_task(_bg(self._do_debug(False)))
        elif verb == "status":
            asyncio.create_task(_bg(self._do_status()))
        elif verb == "export":
            fmt = args[0] if args else "candump"
            asyncio.create_task(self._do_export(fmt))
        elif verb == "profile":
            p = args[0] if args else "volvo"
            self._switch_profile(p, status)
        elif verb in ("help", "h", "?"):
            self._show_help(traffic)
        elif verb == "clear":
            traffic.clear()
        elif verb == "quit":
            self.exit()
        elif verb in ("skills", "skill-list"):
            self._show_skills(traffic)
        elif verb in ("volvo-roof", "honda-pcm", "capture", "capture-replay"):
            # Invoke skill (synchronous guidance + auto actions where wired)
            try:
                sk_name = verb
                res = invoke(sk_name, device=self.device, traffic=traffic, context={"profile": self.profile_name})
                traffic.write(Text(f"[skill] {sk_name} invoked", style="magenta"))
            except Exception as e:
                traffic.write(Text(f"[skill err] {e}", style="red"))
        elif verb == "skill":
            if args:
                sk_name = args[0]
                try:
                    res = invoke(sk_name, device=self.device, traffic=traffic)
                    traffic.write(Text(f"[skill] {sk_name}", style="magenta"))
                except Exception as e:
                    traffic.write(Text(f"[skill err] {sk_name}: {e}", style="red"))
            else:
                self._show_skills(traffic)
        elif verb in ("add-note", "note"):
            note = " ".join(args) if args else "user note"
            self._do_add_note(note, traffic)
        elif verb in ("honda", "honda-diag", "honda-unlock"):
            asyncio.create_task(self._do_honda(verb, args))
        elif verb == "id-filter":
            filt = args if args else []
            asyncio.create_task(_bg(self._do_id_filter(filt)))
        elif verb in ("wifi", "wifi-status", "wireless", "ws"):
            asyncio.create_task(_bg(self._do_wifi_status()))
        elif verb in ("webrepl", "connect-ws"):
            host = args[0] if args else None
            asyncio.create_task(_bg(self._do_connect_webrepl(host)))
        elif verb in ("config", "config-save", "save-config"):
            p = args[0] if args else "~/.esp32_vehicle_client/config.toml"
            asyncio.create_task(_bg(self._do_save_config(p)))
        elif verb in ("bench", "bench-periodic", "bench-replay", "bench-sim", "bench-replay-with-mods", "bench-mods"):
            asyncio.create_task(_bg(self._do_bench(verb, args)))
        elif verb in ("bench-radio-emulate", "bench-radio", "radio-bench"):
            prof = args[0] if args else "volvo_c70_radio_bench"
            asyncio.create_task(_bg(self._do_bench_radio(prof)))
        elif verb in ("bench-inject", "inject"):
            ev = args[0] if args else "swc_vol_up"
            asyncio.create_task(_bg(self._do_bench_inject(ev)))
        elif verb in ("bench-status", "sim-status"):
            asyncio.create_task(_bg(self._do_bench_status()))
        elif verb in ("bench-stop", "stop-bench", "stop-sim"):
            asyncio.create_task(_bg(self._do_bench_stop()))
        else:
            # last chance: is it a skill name?
            if verb in list_skills():
                try:
                    invoke(verb, device=self.device, traffic=traffic)
                except Exception as e:
                    traffic.write(Text(f"[skill err] {e}", style="red"))
            else:
                traffic.write(Text(f"Unknown command: {cmd}  (try /help or /skills)", style="yellow"))

    async def _do_bench(self, verb: str, args: list[str]) -> None:
        """Bench commands extended for Interactive Capture-Replay + What-If Mods.
        /bench or /bench-periodic : device menu 22 (periodic/alive)
        /bench-replay <log> : basic device replay (log_file support)
        /bench-replay-with-mods <log> [--speed 1.0] [--dry-run] [--drop 0x123,0x456] [--fuzz 0x2A0:0:0x0F:0x00] [--sig 0x672:RoofState=4] [--delay 10]
          - Uses host replay_log_as_traffic + apply_mods (DBC signal mods + raw) + device exec drive for sends.
          - Marks GEN frames in session for timeline/diff in scrollback.
          - Always safe dry-run + BENCH confirm on device path. Per-vehicle via /profile.
        Live diff: modded frames get [MOD:...] note + src=GEN ; use /export for modified sim.
        """
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected. /connect first", style="red"))
            return
        if "replay-with-mods" in verb or "bench-mods" in verb:
            if not args:
                traffic.write(Text("Usage: /bench-replay-with-mods <logname> [--speed 0.5] [--dry-run] [--drop 0x123] [--fuzz 0xABC:0:0xFF] [--sig 0x672:RoofState=5] [--delay 5]", style="yellow"))

    async def _do_bench_radio(self, profile: str) -> None:
        """Radio bench profile start (gateway/proxy + generators for volvo/honda radio test).
        Calls device.start_bench_profile. Hints Sim Control pane usage.
        """
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected. /connect first", style="red"))
            return
        traffic.write(Text(f"Starting radio bench profile {profile} (gateway/proxy mode)...", style="magenta"))
        try:
            res = await self.device.start_bench_profile(profile)
            traffic.write(Text(f"[bench-radio] {str(res)[:150]}", style="green"))
            traffic.write(Text("Monitor with /listen + SignalsLive. Inject: /bench-inject swc_vol_up. Status: /bench-status. Stop: /bench-stop", style="cyan"))
        except Exception as e:
            traffic.write(Text(f"[bench-radio err] {e}", style="red"))

    async def _do_bench_inject(self, event: str) -> None:
        """Inject event (e.g. swc_vol_up) via device proxy. Auto note for correlation."""
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        traffic.write(Text(f"Injecting {event} (bench radio)...", style="magenta"))
        try:
            res = await self.device.inject_event(event)
            traffic.write(Text(f"[inject] {res}", style="green"))
            self._do_add_note(f"bench inject: {event}", traffic)
        except Exception as e:
            traffic.write(Text(f"[inject err] {e}", style="red"))

    async def _do_bench_status(self) -> None:
        """Get sim/gateway status (active, sent/recv, faults) for Sim Control."""
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        try:
            st = await self.device.get_sim_status()
            traffic.write(Text(f"[sim-status] {st}", style="cyan"))
        except Exception as e:
            traffic.write(Text(f"[status err] {e}", style="red"))

    async def _do_bench_stop(self) -> None:
        """Stop bench gateway/sim."""
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        try:
            res = await self.device.stop_bench_sim()
            traffic.write(Text(f"[bench-stop] {res}", style="yellow"))
        except Exception as e:
            traffic.write(Text(f"[stop err] {e}", style="red"))

    async def _do_bench_emulate(self, profile: str = "honda_basic") -> None:
        """DBC-Driven Missing Module Alive Emulator (core feature).
        /bench-emulate [profile] e.g. honda_basic, volvo_basic, amp_alive, radio_present.
        Loads DBC profile on device (via start_bench_emulator), launches host bg tick worker for live control.
        Monitors generated traffic alongside received in TrafficScrollback (using host DBC + local frames).
        Safety: BENCH ONLY warnings. Ties to can_logger notes on device.
        """
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected. /connect first", style="red"))
            return
        traffic.write(Text(f"Starting DBC-driven alive emulator profile: {profile} (BENCH ISOLATED ONLY - missing module for aftermarket radio/HU test)", style="magenta"))
        try:
            res = await self.device.start_bench_emulator(profile)
            traffic.write(Text(f"[bench-emulate] {res}", style="green"))
            # Launch bg worker for ticks + display generated frames (alongside rx)
            if not hasattr(self, '_emu_active') or not self._emu_active:
                self._emu_active = True
                self._emu_profile = profile
                self._emu_task = asyncio.create_task(self._bench_emu_worker(profile, traffic))
                traffic.write(Text("Emu worker started. Generated frames will appear in traffic pane (src=EMU). Use /bench-stop to halt. Watch SignalsLive (DBC).", style="cyan"))
            else:
                traffic.write(Text("Emu already active. /bench-stop first to restart.", style="yellow"))
        except Exception as e:
            traffic.write(Text(f"[bench-emulate err] {e}", style="red"))

    async def _bench_emu_worker(self, profile: str, traffic: TrafficScrollback) -> None:
        """Bg worker: periodic device ticks for accurate timing on ESP32, plus local generated frame display for monitoring.
        Uses simple profile data (synced with device ALIVE_PROFILES) + host DBC for decode.
        Decisive for live control without blocking UI.
        """
        import time as _time
        from ..models.frame import CANFrame
        # Minimal host profiles for display (build on device DBC IDs; real data from device sends)
        emu_profiles = {
            "honda_basic": [(0x300, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100), (0x5AA, b'\x00\x00\x00\x00\x00\x00\x00\x00', 200)],
            "volvo_basic": [(0x280, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100)],
            "amp_alive": [(0x300, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100)],
            "radio_present": [(0x201, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100)],
        }
        entries = emu_profiles.get(profile, emu_profiles["honda_basic"])
        last_ticks = {cid: 0 for cid, _, _ in entries}
        while getattr(self, '_emu_active', False):
            now = int(_time.time() * 1000)
            for cid, data, iv in entries:
                if now - last_ticks[cid] >= iv:
                    last_ticks[cid] = now
                    try:
                        # Tick device for real bus send (accurate scheduler)
                        await self.device.bench_tick(1)
                        # Local display frame for "alongside received" in pane (leverages host DBC in render)
                        frame = CANFrame(can_id=cid, dlc=len(data), data=data, ts_rel_ms=now % 100000, src="EMU")
                        traffic.append_frame(frame)  # will show in scrollback + feed signals pane
                    except Exception:
                        pass
            await asyncio.sleep(0.02)  # ~50Hz poll for due items; rates from profile

    async def _do_bench_stop(self) -> None:
        """Stop active bench emu / sim workers."""
        self._emu_active = False
        traffic = self.query_one(TrafficScrollback)
        traffic.write(Text("Bench emu / sim stopped (workers halted). Device side may need manual stop via menu 22.", style="yellow"))
        if hasattr(self, '_emu_task') and not self._emu_task.done():
            self._emu_task.cancel()

    async def _do_bench_radio(self, profile: str) -> None:
        """New: bench-radio-emulate skill support. Starts device gateway/proxy profile + generators.
        Uses ESPDevice.start_bench_profile (radio bench + proxy). Shows status in traffic.
        Ties to Sim Control pane (live diffs, injects).
        """
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected. /connect first", style="red"))
            return
        traffic.write(Text(f"Starting bench radio profile {profile} (gateway/proxy + generators; BENCH ONLY)...", style="magenta"))
        try:
            res = await self.device.start_bench_profile(profile)
            traffic.write(Text(f"[bench-radio] {res[:200]}", style="green"))
            # hint for monitoring
            traffic.write(Text("Use /listen + /bench-inject swc_vol_up ; watch SignalsLive for diffs. /bench-status /bench-stop", style="cyan"))
        except Exception as e:
            traffic.write(Text(f"[bench-radio err] {e}", style="red"))

    async def _do_bench_inject(self, event: str) -> None:
        """Inject via profile map (e.g. swc_vol_up, climate_fan_up). Auto note for log correlation."""
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        traffic.write(Text(f"Injecting bench event: {event} ...", style="magenta"))
        try:
            res = await self.device.inject_event(event)
            traffic.write(Text(f"[inject] {res}", style="green"))
            self._do_add_note(f"bench inject: {event}", traffic)
        except Exception as e:
            traffic.write(Text(f"[inject err] {e}", style="red"))

    async def _do_bench_status(self) -> None:
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        try:
            st = await self.device.get_sim_status()
            traffic.write(Text(f"[sim-status] {st}", style="cyan"))
        except Exception as e:
            traffic.write(Text(f"[status err] {e}", style="red"))

    async def _do_bench_stop(self) -> None:
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected.", style="red"))
            return
        try:
            res = await self.device.stop_bench_sim()
            traffic.write(Text(f"[bench-stop] {res}", style="yellow"))
        except Exception as e:
            traffic.write(Text(f"[stop err] {e}", style="red"))
                return
            name = args[0]
            # crude arg parse for mods (practical for RE)
            mods = {}
            i = 1
            while i < len(args):
                a = args[i]
                if a in ("--speed", "-s"):
                    mods["speed_factor"] = float(args[i+1]) if i+1 < len(args) else 1.0
                    i += 2; continue
                if a in ("--dry-run", "--dry", "-d"):
                    mods["dry_run"] = True
                    i += 1; continue
                if a in ("--drop",):
                    ids = [int(x, 0) for x in (args[i+1] if i+1<len(args) else "").split(",") if x]
                    mods["drop_ids"] = ids
                    i += 2; continue
                if a in ("--fuzz",):
                    # 0xID:byte:mask:val   or rand if val omitted?
                    spec = args[i+1] if i+1 < len(args) else ""
                    try:
                        pid, b, m, v = [int(x,0) for x in spec.split(":")]
                        mods.setdefault("fuzz", {})[pid] = [{"byte":b, "mask":m, "val":v}]
                    except Exception:
                        try:
                            pid, b, m = [int(x,0) for x in spec.split(":")[:3]]
                            mods.setdefault("fuzz", {})[pid] = [{"byte":b, "mask":m, "rand":True}]
                        except: pass
                    i += 2; continue
                if a in ("--sig", "--signal"):
                    # 0xID:SigName=val
                    spec = args[i+1] if i+1<len(args) else ""
                    try:
                        pid_str, rest = spec.split(":",1)
                        pid = int(pid_str, 0)
                        k, vstr = rest.split("=",1)
                        val = float(vstr) if "." in vstr else int(vstr,0)
                        mods.setdefault("signal_mods", {}).setdefault(pid, {})[k] = val
                    except: pass
                    i += 2; continue
                if a in ("--delay",):
                    mods["delay_add_ms"] = float(args[i+1]) if i+1<len(args) else 0
                    i += 2; continue
                i += 1
            traffic.write(Text(f"REPLAY-WITH-MODS on {name} mods={mods} (BENCH ONLY, dry={mods.get('dry_run')}) ...", style="magenta"))
            try:
                res = await self.device.replay_log_as_traffic(name, mods=mods, dry_run=mods.get("dry_run", False), speed=mods.get("speed_factor", 1.0))
                traffic.write(Text(str(res)[:800], style="dim"))
                # Append any newly stashed? But device doesn't; re-apply locally for scrollback GEN markers + diff
                try:
                    # pull again? or reuse if we had, but for viz: call apply and append marked
                    raw2, sess2 = await self.device.pull_log(name)  # refresh
                    modded_items = self.device.apply_mods(sess2, mods=mods, dbc=self.host_dbc)
                    for item, is_m, note in modded_items:
                        if isinstance(item, CANFrame) and is_m:
                            item.src = "GEN"
                            if note and not item.note: item.note = note
                            self.current_session_frames.append(item)
                            traffic.append_frame(item)
                except Exception as viz_e:
                    traffic.write(Text(f"(viz mod append note: {viz_e})", style="dim"))
                traffic.write(Text("Tip: /export txt for modified sim capture; use debug tools to monitor bench reactions. See CAN_BENCH_TESTING_PLAN.md", style="cyan"))
            except Exception as e:
                traffic.write(Text(f"replay-with-mods error: {e}", style="red"))
            return
        if "replay" in verb:
            name = args[0] if args else None
            if not name:
                traffic.write(Text("Usage: /bench-replay <logname-from-/list-logs>", style="yellow"))
                return
            traffic.write(Text(f"Triggering device bench replay of {name} (BENCH ONLY)...", style="magenta"))
            try:
                res = await self.device.bench_replay_log(name)
                traffic.write(Text(res[:500] + ("..." if len(res) > 500 else ""), style="dim"))
            except Exception as e:
                traffic.write(Text(f"Bench replay error: {e}", style="red"))
        else:
            traffic.write(Text("Opening device Bench CAN Tools (menu 22 - periodic / alive sender). BENCH ONLY.", style="magenta"))
            try:
                res = await self.device.bench_start_menu()
                traffic.write(Text(res[:600] + ("..." if len(res) > 600 else ""), style="dim"))
                traffic.write(Text("Tip: /bench-replay-with-mods <log> --dry-run --sig ... for interactive what-if capture-replay (fuzz/delay/drop/inject/signal).", style="cyan"))
            except Exception as e:
                traffic.write(Text(f"Bench menu error: {e}", style="red"))

    async def _do_connect(self, port: str) -> None:
        traffic = self.query_one(TrafficScrollback)
        status = self.query_one(StatusBar)
        traffic.write(Text(f"Connecting to {port} @ {self._baud}...", style="cyan"))
        try:
            transport = SerialTransport(port, self._baud)
            self.device = ESPDevice(transport, host_dbc=self.host_dbc)
            ok = await self.device.connect()
            if ok:
                status.conn = port
                traffic.write(Text(f"Connected. Use /listen for live CAN or /volvo or /start-bg-log", style="green"))
                # Auto load profile DBC hint
                if self._dbc_name:
                    traffic.write(Text(f"Host DBC loaded for decode: {self._dbc_name}", style="dim"))
            else:
                traffic.write(Text("Connect failed (no open)", style="red"))
        except Exception as e:
            traffic.write(Text(f"Connect error: {e}", style="red"))

    async def _start_live_stream(self, choice: str = "1") -> None:
        traffic = self.query_one(TrafficScrollback)
        if not self.device or not self.device.is_connected:
            traffic.write(Text("Not connected. /connect first", style="red"))
            return
        if self._stream_task and not self._stream_task.done():
            traffic.write(Text("Stream already running. Use /clear or stop device mode.", style="yellow"))
            return
        traffic.write(Text(f"Starting live stream (device listen {choice}). Ctrl+C or new cmd to interrupt view...", style="cyan"))
        self._stream_task = asyncio.create_task(self._stream_worker(choice, traffic))

    async def _stream_worker(self, choice: str, traffic: TrafficScrollback) -> None:
        assert self.device is not None
        try:
            async for frame in self.device.stream_live_frames(choice):
                self.current_session_frames.append(frame)
                traffic.append_frame(frame)
                # also feed signals pane (richer live decode view)
                try:
                    sigpane = self.query_one(SignalsLive)
                    sigpane.update_from_frame(frame)
                except Exception:
                    pass
                # Throttle a bit for very high traffic
                await asyncio.sleep(0.001)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            traffic.write(Text(f"Stream error: {e}", style="red"))

    async def _do_volvo(self) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        res = await self.device.volvo_diagnostic_mode()
        # After volvo, device is in listen loop; optionally auto start stream parse? But volvo already prints.
        # For now return output; user can /listen if needed or we can start parallel reader.
        return "Volvo mode started (K-line relay+keepalive+CAN listen). Watch serial or use device until Ctrl+C there."

    async def _do_start_bg(self, decode: bool = True) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        res = await self.device.start_bg_logging(decode=decode, vehicle=self._vehicle)
        status = self.query_one(StatusBar)
        status.log_active = True
        return res or "bg log started"

    async def _do_feed(self, n: int) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        res = await self.device.feed_logger(n)
        return res or f"fed ~{n}"

    async def _do_stop_log(self) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        res = await self.device.stop_logging()
        status = self.query_one(StatusBar)
        status.log_active = False
        return res or "stopped"

    async def _do_list_logs(self) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        logs = await self.device.list_logs()
        traffic = self.query_one(TrafficScrollback)
        traffic.write(Text("Device logs: " + ", ".join(logs) if logs else "no logs", style="cyan"))
        try:
            logpane = self.query_one(LogsMgmt)
            logpane.set_device_logs(logs)
        except Exception:
            pass
        return str(logs)

    async def _do_pull(self, name: Optional[str] = None) -> None:
        if not self.device:
            raise RuntimeError("connect first")
        traffic = self.query_one(TrafficScrollback)
        if not name:
            logs = await self.device.list_logs()
            if not logs:
                traffic.write(Text("No logs to pull", style="yellow"))
                return
            name = logs[-1]
            traffic.write(Text(f"Pulling latest: {name} (use /pull <name> for specific)", style="dim"))
        raw, sess = await self.device.pull_log(name)
        traffic.write(Text(f"Pulled {name}: {len(sess)} frames", style="green"))
        # Import into live view + current session + signals
        for f in sess.frames:
            self.current_session_frames.append(f)
            traffic.append_frame(f)
            try:
                sigpane = self.query_one(SignalsLive)
                sigpane.update_from_frame(f)
            except Exception:
                pass
        # also populate logs pane
        try:
            logpane = self.query_one(LogsMgmt)
            if hasattr(sess, "id"):
                logpane.add_session(sess)
        except Exception:
            pass

    async def _do_reconfig(self, bitrate: int) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        status = self.query_one(StatusBar)
        res = await self.device.reconfigure_can(bitrate)
        self._bitrate = bitrate
        status.bitrate = f"{bitrate // 1000}k"
        return res

    async def _do_debug(self, on: bool) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        status = self.query_one(StatusBar)
        res = await self.device.enable_can_debug(on)
        status.debug = on
        return res

    async def _do_status(self) -> str:
        if not self.device:
            return "no device"
        return await self.device.get_status()

    async def _do_export(self, fmt: str) -> None:
        traffic = self.query_one(TrafficScrollback)
        if not self.current_session_frames:
            traffic.write(Text("No frames in session to export. Pull or stream first.", style="yellow"))
            return
        out_dir = Path("exports")
        out_dir.mkdir(exist_ok=True)
        ts = int(asyncio.get_running_loop().time())
        if fmt == "candump" or fmt == "can":
            p = out_dir / f"capture_{ts}.log"
            to_candump([f for f in self.current_session_frames if isinstance(f, CANFrame)], str(p))
            traffic.write(Text(f"Exported candump: {p}", style="green"))
        elif fmt in ("savvy", "savvycan", "csv"):
            p = out_dir / f"capture_{ts}.csv"
            to_savvycan_csv([f for f in self.current_session_frames if isinstance(f, CANFrame)], str(p))
            traffic.write(Text(f"Exported SavvyCAN CSV: {p}", style="green"))
        else:
            p = out_dir / f"capture_{ts}.txt"
            to_enhanced_txt(self.current_session_frames, str(p))
            traffic.write(Text(f"Exported txt: {p}", style="green"))

    def _switch_profile(self, name: str, status: StatusBar) -> None:
        prof = self.cfg.profiles.get(name)
        if not prof:
            self.query_one(TrafficScrollback).write(Text(f"Unknown profile {name}", style="red"))
            return
        self.profile_name = name
        self._bitrate = prof.bitrate
        self._dbc_name = prof.dbc
        self._vehicle = prof.vehicle
        status.bitrate = f"{self._bitrate // 1000}k"
        status.dbc = self._dbc_name.split(".")[0]
        status.vehicle = self._vehicle.split()[0]
        # reload dbc
        txt = load_dbc_text(self._dbc_name)
        if txt:
            try:
                self.host_dbc = DBC()
                self.host_dbc.load_dbc(txt)
                if self.device:
                    self.device.host_dbc = self.host_dbc
            except Exception:
                pass
        self.query_one(TrafficScrollback).write(Text(f"Profile -> {name} ({self._bitrate}bps, {self._dbc_name})", style="magenta"))

    def _register_skill_actions(self) -> None:
        """Register device action hooks so skills can auto-orchestrate steps when device ready."""
        def _wrap_do_volvo(dev):
            if not dev:
                return "no device"
            # schedule async? for now fire-and-forget note; real would use loop
            asyncio.create_task(self._do_volvo())
            return "volvo triggered via skill"
        def _wrap_start_bg(dev):
            if not dev: return "no device"
            asyncio.create_task(self._do_start_bg(True))
            return "bg log via skill"
        def _wrap_feed(dev, n=300):
            if not dev: return "no device"
            asyncio.create_task(self._do_feed(n))
            return f"feed {n} via skill"
        def _wrap_stop(dev):
            if not dev: return "no device"
            asyncio.create_task(self._do_stop_log())
            return "stop via skill"
        def _wrap_export(dev):
            if not dev: return "no device"
            asyncio.create_task(self._do_export("candump"))
            return "export triggered"
        register_action("volvo", _wrap_do_volvo)
        register_action("start-bg", _wrap_start_bg)
        register_action("feed", _wrap_feed)
        register_action("stop", _wrap_stop)
        register_action("export", _wrap_export)

    def _show_help(self, traffic: TrafficScrollback) -> None:
        help_text = """
/connect [port]     Connect serial
/listen or /l       Start live CAN traffic stream (parses device listen output)
/volvo or /v8       Run Volvo Diagnostic Mode (relay + keep-alive + listen)
/start-bg-log       Start background log on device (DBC)
/start-bg-log-raw   Raw version
/feed [N]           Feed N frames into active bg log
/stop or /stop-log  Stop logging
/pull [name]        Pull & import a device log into view (latest if omitted)
/list-logs          List device /logs/
/reconfig 500       Reconfigure CAN bitrate kbps (250 Volvo / 500 Honda)
/debug-on /debug-off  Toggle DEBUG_CAN_RECEIVE + surface via menu 20
/status             ESP status (menu 7)
/export [candump|txt|savvy]  Export current (or modded) session frames; use after replay-with-mods for "modified sim"
/profile volvo|honda  Switch profile (auto bitrate/dbc/vehicle + bench mod context)
/add-note "text"    Record note (host-side + future device)
/honda-unlock       Honda diag prep (profile + future session via exec)
/id-filter 7E0,7E8  Hint for diag filters (future device tie)
/wifi or /ws        Show wireless status from device (menu 5/7 outputs)
/webrepl [ip]       Connect via WebREPL (future transport; serial primary)
/skills /skill foo  List or invoke vehicle skills (volvo-roof, honda-pcm, capture-replay)
/volvo-roof         Run the volvo-roof skill workflow (auto steps + guidance)
/bench /bench-periodic   Device menu 22 (periodic alive sender for bench emulation)
/bench-replay <log>      Basic device capture-replay (original timing)
/bench-replay-with-mods <log> [--dry-run] [--speed 0.5] [--drop 0x..] [--fuzz ..] [--sig ID:Sig=val] [--delay 5]
                     Interactive what-if: host apply_mods (DBC sig level + raw) + device replay drive or host sends.
                     Timeline/diff: modded frames shown [MOD:...] src=GEN in scrollback + signals. Audit in metadata.
                     Perfect for aftermarket radio RE (capture real -> mod on bench-isolated HU).
/clear              Clear scrollback
/help ?             This
"""
        for line in help_text.strip().splitlines():
            traffic.write(Text(line, style="dim"))
        traffic.write(Text("Phase1: skills engine + panes + wireless + export. Use /skills for RE workflows.", style="cyan"))

    def _show_skills(self, traffic: TrafficScrollback) -> None:
        sks = list_skills()
        traffic.write(Text("Available skills (invoke with /<name> or /skill <name>):", style="bold cyan"))
        for s in sks:
            try:
                sk = invoke.__globals__.get("_REGISTRY", {}).get(s)  # internal peek ok for list
                desc = getattr(sk, "description", "") if sk else ""
                traffic.write(Text(f"  {s}: {desc}", style="dim"))
            except Exception:
                traffic.write(Text(f"  {s}", style="dim"))
        traffic.write(Text("Skills tie device actions (volvo etc) + local guidance per SKILL.md. Extend by adding skills/*/SKILL.md", style="green"))

    def _do_add_note(self, note: str, traffic: Optional[TrafficScrollback] = None) -> None:
        if traffic is None:
            traffic = self.query_one(TrafficScrollback)
        traffic.write(Text(f"# NOTE [host]: {note}", style="magenta"))
        # host side record
        self.current_session_frames.append(  # lightweight note as special? use kline stub or just log
            # For simplicity append a marker frame if CAN, but just text for now
            None  # real: could have NoteEvent model but reuse log
        )
        # future: if device, await device.add_note(note) but host for now
        if self.device:
            # best effort, non blocking
            asyncio.create_task(self._try_device_note(note))
        traffic.write(Text(f"[note] recorded: {note}", style="green"))

    async def _try_device_note(self, note: str) -> None:
        try:
            await self.device.add_note(note) if hasattr(self.device, "add_note") else None
        except Exception:
            pass

    async def _do_honda(self, verb: str, args: list[str]) -> str:
        traffic = self.query_one(TrafficScrollback)
        if not self.device:
            raise RuntimeError("connect first")
        traffic.write(Text(f"Honda diag: {verb} (profile honda + exec prep). Rich Honda via REPL.", style="yellow"))
        # Auto switch profile hint
        if self.profile_name != "honda":
            self._switch_profile("honda", self.query_one(StatusBar))
        # Use exec_python for starter (future full proxy in protocols/honda.py)
        code = "print('Honda session stub; load keys + HondaDiagnosticSession from host or REPL exec here.')"
        if "unlock" in verb or "diag" in verb:
            try:
                out = await self.device.exec_python(
                    "from honda_diagnostics import HondaDiagnosticSession, DIAG_ID_FILTER; print('HondaDiagnosticSession ready, DIAG_ID_FILTER=', DIAG_ID_FILTER); s=HondaDiagnosticSession(); print('session created (keys from host file next)')"
                )
                traffic.write(Text(f"[honda exec] {out[:200]}", style="cyan"))
            except Exception as e:
                traffic.write(Text(f"[honda] exec hint: {e}", style="red"))
        return "honda prep done (see /help for full flows; keys via host config future)"

    async def _do_id_filter(self, filt: list[str]) -> str:
        # Stub: record, future pass to start_bg or REPL set on logger
        traffic = self.query_one(TrafficScrollback)
        traffic.write(Text(f"ID filter set (host): {filt} (apply on /start-bg-log or device REPL)", style="cyan"))
        return str(filt)

    async def _do_wifi_status(self) -> str:
        if not self.device:
            raise RuntimeError("connect first")
        traffic = self.query_one(TrafficScrollback)
        status = self.query_one(StatusBar)
        # Drive menu 5 (WiFi) or 7 (esp status which now includes wireless)
        try:
            await self.device.transport.send_menu_choice("5")
            lines = await self.device._collect_until_prompt(6.0, 60)
            clean = [p for p in (parsers.strip_ansi(l) for l in lines) if p.strip()]
            wifi_info = "\n".join(clean)
            traffic.write(Text("=== WiFi / Wireless Status (menu 5) ===", style="bold blue"))
            for ln in clean[-30:]:  # last relevant
                if any(k in ln for k in ("IP:", "MAC:", "RSSI:", "WebREPL", "Connected", "Not connected")):
                    traffic.write(Text(ln, style="green" if "IP" in ln or "WebREPL" in ln else "dim"))
            # parse rough ip for status
            for ln in clean:
                if "IP:" in ln:
                    ip = ln.split("IP:",1)[1].strip().split()[0]
                    status.wifi_ip = ip  # if reactive added
                    break
            return wifi_info[:300]
        except Exception as e:
            # fallback to status menu 7
            st = await self.device.get_status()
            traffic.write(Text("WiFi via status (menu7):", style="dim"))
            traffic.write(Text(st[-500:], style="dim"))
            return "wifi status (see output)"

    async def _do_connect_webrepl(self, host: Optional[str] = None) -> str:
        traffic = self.query_one(TrafficScrollback)
        if not host:
            traffic.write(Text("Usage: /webrepl <ip-or-host>  (e.g. 192.168.1.50). Requires WebREPLTransport + pw setup on device.", style="yellow"))
            traffic.write(Text("First: device menu5/9 or webrepl_setup over serial for password. See docs.", style="dim"))
            return "webrepl stub"
        # Future: switch transport
        traffic.write(Text(f"WebREPL connect to {host}:8266/  (transport enhancement in progress; using serial facade for now)", style="cyan"))
        # Placeholder: could create WebREPLTransport if avail
        try:
            from ..comms.transport import WebREPLTransport  # may exist after edit
            t = WebREPLTransport(host)
            # would set self.device etc.
        except Exception:
            pass
        return f"webrepl target noted: ws://{host}:8266/ (implement full exec/stream next)"

    async def _do_save_config(self, path: str = "~/.esp32_vehicle_client/config.toml") -> str:
        from os.path import expanduser
        p = expanduser(path)
        # ensure dir
        import os
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        # update cfg from current
        self.cfg.port = self._port
        self.cfg.baud = self._baud
        self.cfg.profile = self.profile_name
        from ..config import save_config
        save_config(self.cfg, p)
        traffic = self.query_one(TrafficScrollback)
        traffic.write(Text(f"Config saved: {p} (connection/ui/profile)", style="green"))
        return p

    async def on_unmount(self) -> None:
        if self._stream_task:
            self._stream_task.cancel()
        if self.device:
            await self.device.close()

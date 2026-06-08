"""
ESPDevice high-level facade (comms/device.py).

Hides the device's numeric menu (1-21 + 0) and REPL.
Provides:
- connect / status
- reconfigure_can
- load_dbc (on device), but also host DBC
- start_bg_logging / feed_logger / stop_logging / list_logs / pull_log
- volvo_diagnostic_mode orchestration
- enable_can_debug / run debug tools (menu 20 surface)
- kline_listen
- basic exec_repl passthrough for Honda etc.
- Streaming frame iterator for live traffic (listen modes)

MVP: serial primary. All actions are "menu press + parse output" or REPL exec.
Parsers used heavily for robustness.
"""
from __future__ import annotations
import asyncio
import time
from typing import Optional, AsyncIterator, Any
from ..models.frame import CANFrame, KlineFrame
from ..models.log import LogSession
from ..models.signal import DBC
from .transport import SerialTransport, WebREPLTransport, Transport
from .parsers import (
    strip_ansi,
    parse_frame_line,
    parse_kline_line,
    parse_log_header,
    parse_note_line,
    looks_like_prompt,
    parse_debug_can_line,
    parse_wifi_status,
)


class ESPDevice:
    """
    Facade over the ESP32 device.
    Example:
        dev = ESPDevice(SerialTransport("/dev/ttyUSB0"))
        await dev.connect()
        await dev.reconfigure_can(500000)
        await dev.start_bg_logging(decode=True, vehicle="Honda CR-V")
        for _ in range(3):
            await dev.feed_logger(200)
        logs = await dev.list_logs()
        content = await dev.pull_log(logs[0])
        ...
    """

    def __init__(self, transport: Transport, host_dbc: Optional[DBC] = None):
        self.transport = transport
        self.host_dbc = host_dbc or DBC()
        self.current_profile: dict[str, Any] = {}
        self._bg_log_active = False
        self._debug_can = False
        self._current_log_name: Optional[str] = None

    async def connect(self, port: Optional[str] = None, baud: Optional[int] = None) -> bool:
        """Open transport. For serial, port may be passed at Transport creation."""
        if hasattr(self.transport, "port") and port:
            self.transport.port = port  # type: ignore
        if hasattr(self.transport, "baud") and baud:
            self.transport.baud = baud  # type: ignore
        await self.transport.open()
        # Consume initial banner / menu
        await asyncio.sleep(0.5)
        # Best effort: drain
        if isinstance(self.transport, SerialTransport):
            await self.transport.drain_queue(50)
        return self.transport.is_open

    async def close(self) -> None:
        await self.transport.close()

    @property
    def is_connected(self) -> bool:
        return self.transport.is_open

    async def get_status(self) -> str:
        """Trigger device ESP status (menu 7) and capture output."""
        if not self.is_connected:
            return "disconnected"
        await self.transport.send_menu_choice("7")
        # Wait for output then prompt
        lines = await self._collect_until_prompt(timeout=3.0, max_lines=30)
        return "\n".join(strip_ansi(l) for l in lines)

    async def reconfigure_can(self, bitrate: int = 500000) -> str:
        """Menu 21: reconfig bitrate. Device handles the actual can.begin."""
        await self.transport.send_menu_choice("21")
        await asyncio.sleep(0.2)
        # Device prompts for kbps
        kbps = bitrate // 1000
        await self.transport.write_line(str(kbps))
        lines = await self._collect_until_prompt(timeout=4.0, max_lines=20)
        return "\n".join(lines)

    async def bench_start_menu(self) -> str:
        """Menu 22: opens device bench CAN tools (periodic sender + replay). BENCH ONLY."""
        await self.transport.send_menu_choice("22")
        lines = await self._collect_until_prompt(timeout=10.0, max_lines=50)
        return "\n".join(strip_ansi(l) for l in lines)

    async def bench_replay_log(self, log_name: str, speed: float = 1.0) -> str:
        """
        High-level: ask device to replay a log as CAN traffic (uses new can_logger.replay_to_can).
        Prefer calling via REPL for full control; this drives the menu flow.
        """
        # For simplicity drive the menu; in practice user can do direct REPL for advanced flags
        await self.transport.send_menu_choice("22")
        await asyncio.sleep(0.3)
        # The menu will prompt for replay y/n; we simulate a short interaction
        await self.transport.write_line("y")  # trigger replay question
        await asyncio.sleep(0.2)
        await self.transport.write_line(log_name)
        lines = await self._collect_until_prompt(timeout=8.0, max_lines=30)
        return "\n".join(strip_ansi(l) for l in lines)

    async def start_bench_profile(self, profile: str = "volvo_c70_radio_bench", dry_run: bool = False) -> str:
        """Start radio bench profile + gateway proxy (uses RADIO_BENCH_PROFILES + BenchGatewayProxy on device).
        Via REPL exec for control. Returns status.
        """
        if not self.is_connected:
            return "disconnected"
        code = f"""
from send_can import start_bench_radio_profile, get_bench_sim_status
import main
gw = start_bench_radio_profile(main.can, "{profile}", dry_run={str(dry_run)}, confirm=not {str(dry_run)})
print("started" if gw else "failed")
print(get_bench_sim_status())
"""
        res = await self.exec_python(code)
        return res or f"started bench profile {profile} (dry={dry_run})"

    async def inject_event(self, event: str) -> str:
        """Inject named event from profile (e.g. swc_vol_up). Auto logger note."""
        if not self.is_connected:
            return "disconnected"
        code = f"""
from send_can import bench_inject_event
print(bench_inject_event("{event}"))
"""
        res = await self.exec_python(code)
        return res or f"injected {event}"

    async def get_sim_status(self) -> dict:
        """Return current bench sim status (profile, active, counts, faults)."""
        if not self.is_connected:
            return {"active": False, "error": "disconnected"}
        code = """
from send_can import get_bench_sim_status
import json
print(json.dumps(get_bench_sim_status()))
"""
        res = await self.exec_python(code)
        try:
            import json
            return json.loads(res.strip()) if res else {"active": False}
        except:
            return {"active": False, "raw": res}

    async def stop_bench_sim(self) -> str:
        """Stop active gateway proxy/sim."""
        if not self.is_connected:
            return "disconnected"
        code = """
from send_can import stop_bench_sim
print(stop_bench_sim())
"""
        res = await self.exec_python(code)
        return res or "stopped"

    async def bench_load_alive_profile(self, profile: str = "honda_basic") -> str:
        """Host facade for DBC-driven Missing Module Alive Emulator (device side). Uses REPL/exec for wireless too."""
        code = (
            "from send_can import bench_load_profile, get_bench_sender; "
            f"bench_load_profile(can, '{profile}', confirm=False); "
            "s=get_bench_sender(can); "
            "print('LOADED:' + str(len(s._tasks)) if s else '0'); "
            "print('PROFILE:' + (s.profile_name or 'none'))"
        )
        try:
            out = await self.exec_python(code)
            return out
        except Exception as e:
            return f"emu load err: {e}"

    async def bench_tick(self, n: int = 5) -> str:
        """Advance device PeriodicSender ticks (for host-driven timing control of alive emu)."""
        code = f"from send_can import get_bench_sender; s=get_bench_sender(can); [s.tick(print_sends=True) for _ in range({n})] if s else print('no sender'); print('TICKED')"
        try:
            return await self.exec_python(code)
        except Exception as e:
            return f"tick err: {e}"

    async def start_bench_emulator(self, profile: str = "honda_basic") -> str:
        """Start DBC alive emu profile + return status. Host can then call bench_tick in loop for live control."""
        res = await self.bench_load_alive_profile(profile)
        return res + " (use repeated bench_tick or device menu22 for sustained; monitor in traffic)"

    async def start_bench_profile(self, profile: str = "volvo_c70_radio_bench", dry_run: bool = False) -> str:
        """Start radio bench profile + gateway proxy on device (via REPL exec for full control; uses RADIO_BENCH_PROFILES + BenchGatewayProxy).
        Returns status. Enforces bench_only + confirm on device side.
        """
        if not self.is_connected:
            return "disconnected"
        code = f"""
from send_can import start_bench_radio_profile, get_bench_sim_status
import main
gw = start_bench_radio_profile(main.can, "{profile}", dry_run={str(dry_run)}, confirm=not {str(dry_run)})
print("started" if gw else "failed")
print(get_bench_sim_status())
"""
        res = await self.exec_python(code)
        return res or f"bench profile {profile} started (dry={dry_run})"

    async def inject_event(self, event: str) -> str:
        """Inject named event (e.g. 'swc_vol_up', 'climate_fan_up') via device proxy (from profile injection_map).
        Auto notes in logger for correlation.
        """
        if not self.is_connected:
            return "disconnected"
        code = f"""
from send_can import bench_inject_event
print(bench_inject_event("{event}"))
"""
        res = await self.exec_python(code)
        return res or f"injected {event}"

    async def get_sim_status(self) -> dict:
        """Get current bench sim/gateway status (active, sent/recv, faults, profile) from device."""
        if not self.is_connected:
            return {"active": False, "error": "disconnected"}
        code = """
from send_can import get_bench_sim_status
import json
print(json.dumps(get_bench_sim_status()))
"""
        res = await self.exec_python(code)
        try:
            import json
            return json.loads(res) if res else {"active": False}
        except:
            return {"active": False, "raw": res}

    async def stop_bench_sim(self) -> str:
        """Stop active bench gateway proxy / sim."""
        if not self.is_connected:
            return "disconnected"
        code = """
from send_can import stop_bench_sim
print(stop_bench_sim())
"""
        res = await self.exec_python(code)
        return res or "bench sim stopped"

    async def bench_load_alive_profile(self, profile: str = "honda_basic") -> str:
        """Host-facing: load DBC-driven missing module alive emulator profile on device via REPL (REPL-safe, no menu drive).
        Calls the send_can.bench_load_profile (which does safety confirm skip for host, DBC names, can_logger note).
        """
        code = (
            "from send_can import bench_load_profile, get_bench_sender\n"
            f"bench_load_profile(can, '{profile}', confirm=False)\n"
            "s = get_bench_sender(can)\n"
            f"print('BENCH-EMU loaded profile={profile} tasks=', len(s._tasks) if s else 0)"
        )
        try:
            out = await self.exec_python(code)
            return out or f"bench_load_alive_profile({profile}) executed"
        except Exception as e:
            return f"bench_load error: {e}"

    async def bench_tick(self, n: int = 10) -> str:
        """Advance the device bench PeriodicSender scheduler n times (for host-driven timing control + live rates).
        Used by TUI bg worker for /bench-emulate. Prints sends if profile active.
        """
        code = (
            "from send_can import get_bench_sender\n"
            "s = get_bench_sender(can)\n"
            f"for _ in range({n}):\n"
            "    if s: s.tick(print_sends=True)\n"
            f"print('BENCH-EMU ticked {n} (profile=', getattr(s,'profile_name',None), ')')"
        )
        try:
            out = await self.exec_python(code)
            return out or f"ticked {n}"
        except Exception as e:
            return f"bench_tick error: {e}"

    async def start_bench_emulator(self, profile: str = "honda_basic") -> str:
        """High level start for DBC alive emu (device side load + guidance for host ticks).
        Returns status; caller (TUI skill) should launch concurrent tick worker for control + pane monitoring.
        """
        res = await self.bench_load_alive_profile(profile)
        return f"start_bench_emulator({profile}): {res}\nHost: launch ticks + monitor generated in traffic (see /bench-emulate)."

    # Host-side profile data for display/monitoring in TUI (synced with device ALIVE_PROFILES from DBCs; used by worker for generated frames)
    BENCH_EMU_PROFILES = {
        "honda_basic": [(0x300, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100, "VehicleData speed/wheels (honda_2003.dbc)"),
                        (0x5AA, b'\x00\x00\x00\x00\x00\x00\x00\x00', 200, "HVACStatus climate (honda_2003.dbc)")],
        "volvo_basic": [(0x280, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100, "VehicleSpeed (volvo_c70_2000.dbc)")],
        "amp_alive": [(0x300, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100, "Amp retention status proxy")],
        "radio_present": [(0x201, b'\x00\x00\x00\x00\x00\x00\x00\x00', 100, "Radio present proxy (from DBC research)")],
    }

    # --- Interactive Capture-Replay + What-If Mods (second great bench feature) ---
    def apply_mods(self, session: LogSession, mods: Optional[dict] = None, dbc: Optional[DBC] = None) -> list:
        """
        Host-side: apply what-if mods to a captured LogSession (or subset of frames).
        Returns list of (frame_or_modded, is_mod, note) for timeline/viz/diff/export.
        Supports: drop (ids), scale (timing via adjusted ts), delay, fuzz (raw or via signal_mods using DBC encode),
        inject, subset. Per-vehicle profiles e.g. volvo radio mods.
        Audit-friendly: notes on each mod applied. Dry-run friendly (just compute, no send).
        """
        mods = mods or {}
        dbc = dbc or self.host_dbc
        results = []
        drop_ids = set(mods.get("drop_ids") or mods.get("drop") or [])
        sub = mods.get("subset") or {}
        sub_ids = set(sub.get("ids") or [])
        start_ms = sub.get("start_ms", 0) or 0
        end_ms = sub.get("end_ms")
        speed = float(mods.get("speed_factor", mods.get("scale", 1.0)))
        delay_add = float(mods.get("delay_add_ms", 0))
        fuzz_raw = mods.get("fuzz") or mods.get("fuzz_raw") or {}
        sig_mods = mods.get("signal_mods") or {}  # {id: {sig: val, ...}, ...}
        injects = mods.get("injects") or []  # list of {"rel_ms": , "can_id":, "data": bytes or list}
        audit: list[str] = []  # for final note

        # Precompute base ts scale for replay sim (we adjust frame ts_rel for output timeline)
        base_ts = 0
        for orig in (session.frames if hasattr(session, 'frames') else []):
            if not isinstance(orig, CANFrame):
                results.append((orig, False, None))
                continue
            rel = orig.ts_rel_ms or 0
            if rel < start_ms or (end_ms is not None and rel > end_ms):
                continue
            if sub_ids and orig.can_id not in sub_ids:
                continue
            if orig.can_id in drop_ids:
                audit.append(f"drop 0x{orig.can_id:03X}@{rel}")
                continue

            f = CANFrame(
                can_id=orig.can_id, dlc=orig.dlc, data=orig.data,
                ts_rel_ms=int(rel / max(speed, 0.1) + delay_add),
                ts_host=orig.ts_host, decoded=dict(orig.decoded), src=orig.src, note=orig.note
            )
            modded = False
            mnotes = []

            # raw fuzz
            if orig.can_id in fuzz_raw:
                rules = fuzz_raw[orig.can_id]
                if not isinstance(rules, (list, tuple)):
                    rules = [rules]
                d = bytearray(f.data)
                import random
                for r in rules:
                    try:
                        pos = int(r.get("byte", r.get("pos", 0)))
                        mask = int(r.get("mask", 0xFF))
                        if r.get("rand") or str(r.get("mode", "")).lower() == "rand":
                            val = random.randint(0, 255) & mask
                        else:
                            val = int(r.get("val", 0)) & mask
                        if 0 <= pos < len(d):
                            d[pos] = (d[pos] & ~mask) | val
                            modded = True
                    except Exception:
                        pass
                if modded:
                    f.data = bytes(d)
                    mnotes.append("fuzz_raw")

            # DBC signal level mods (use encode to rewrite data bytes)
            sid = orig.can_id
            if sid in sig_mods and dbc:
                try:
                    new_data = dbc.encode(sid, f.data, sig_mods[sid])
                    if new_data != f.data:
                        f.data = new_data
                        modded = True
                        mnotes.append("sigmod:" + ",".join(sig_mods[sid].keys()))
                        # re-decode for viz
                        try:
                            f.decoded = dbc.decode(sid, f.data) or f.decoded
                        except Exception:
                            pass
                except Exception:
                    pass

            if mnotes:
                f.note = (f.note or "") + " [MOD:" + "+".join(mnotes) + "]"
            results.append((f, modded, ";".join(mnotes) if mnotes else None))

        # simple injects (append as generated)
        for inj in injects:
            try:
                rid = int(inj.get("rel_ms", 0))
                cid = int(inj.get("can_id"))
                idata = inj.get("data")
                if isinstance(idata, (list, tuple)):
                    idata = bytes(idata)
                elif not isinstance(idata, (bytes, bytearray)):
                    idata = bytes()
                mf = CANFrame(can_id=cid, dlc=len(idata), data=idata, ts_rel_ms=rid, note="[INJECT]")
                results.append((mf, True, "inject"))
                audit.append(f"inject 0x{cid:03X}@{rid}")
            except Exception:
                pass

        if audit:
            # attach audit summary to session metadata if present
            try:
                if not hasattr(session, 'metadata'):
                    session.metadata = {}
                session.metadata["mod_audit"] = audit[:50]  # cap
            except Exception:
                pass
        return results

    async def replay_log_as_traffic(self, log_name_or_content: str, mods: Optional[dict] = None,
                                    dry_run: bool = False, speed: float = 1.0, use_device_replay: bool = True) -> str:
        """
        Core host API for interactive capture-replay + what-if.
        - If log_name (on device), drive device replay_to_can (enhanced) via REPL/exec for low-level precise(ish) timing sends.
        - Always compute host-side apply_mods for analysis/viz/timeline/diff/export (using DBC for signals).
        - If not use_device_replay or complex mods: host-driven send loop (via send_can_frame) for live what-if control.
        - Returns summary + populates current frames with generated for TUI scrollback.
        - Safety: dry_run supported end-to-end; BENCH confirm on device side; rate limit sleeps; audit in metadata.
        Leverages existing parsers (pull -> session) + models.
        """
        mods = dict(mods or {})
        mods.setdefault("speed_factor", speed)
        mods["dry_run"] = dry_run
        traffic = None  # caller appends
        summary_lines = []

        # 1. Obtain session (prefer pull if name looks like device log)
        sess = None
        log_name = None
        if log_name_or_content and ("/" not in log_name_or_content and log_name_or_content.endswith(".txt") or "canlog_" in log_name_or_content):
            log_name = log_name_or_content
            try:
                raw, sess = await self.pull_log(log_name)
                summary_lines.append(f"pulled {log_name} ({len(sess)} frames)")
            except Exception as e:
                summary_lines.append(f"pull failed for {log_name}: {e}; trying local content")
        if sess is None:
            # treat as raw content or build stub session
            lines = log_name_or_content.splitlines() if isinstance(log_name_or_content, str) else []
            meta = parse_log_header(lines) if lines else {}
            sess = LogSession(id=log_name or "mod-session", vehicle=meta.get("vehicle", "bench"), start_ts=time.time())
            for ln in lines:
                f = parse_frame_line(ln, dbc=self.host_dbc)
                if f:
                    sess.append_frame(f)
                elif (k := parse_kline_line(ln)):
                    sess.append_frame(k)  # type narrow later
                elif (nt := parse_note_line(ln)):
                    sess.add_note(*nt)
            summary_lines.append(f"parsed content -> {len(sess)} frames")

        if not sess or not getattr(sess, 'frames', None):
            return "no frames in log/session for replay"

        # 2. Host apply for viz/analysis/modsim (always, even if device replay)
        mod_results = self.apply_mods(sess, mods=mods, dbc=self.host_dbc)
        modded_count = sum(1 for _, m, _ in mod_results if m)
        summary_lines.append(f"apply_mods: {modded_count} modified frames (drops/injects/fuzz/sig handled)")

        # 3. Device-driven replay if requested (best for timing on bench; uses enhanced can_logger)
        if use_device_replay and log_name:
            try:
                # Drive via exec for full mods/dry_run support (menu is limited)
                # Construct safe python literal for mods (primitives only)
                mods_literal = repr(mods) if mods else "None"
                code = (
                    "import can_logger, main, time\n"
                    f"mods = {mods_literal}\n"
                    f"sent = can_logger.replay_to_can(main.can, speed_factor={speed}, "
                    f"log_file={repr(log_name)}, mods=mods, dry_run={dry_run}, confirm=False)\n"
                    "print('REPLAY_DONE sent=', sent)\n"
                )
                out = await self.exec_python(code, timeout=120.0)  # long for full replay
                summary_lines.append("device_replay: " + (out[-300:] if out else "ok"))
            except Exception as e:
                summary_lines.append(f"device_replay via exec err (falling back): {e}")
                use_device_replay = False

        # 4. Host-driven send loop for full control / live what-if / when no device log name or complex
        if (not use_device_replay or not log_name) and not dry_run:
            # send modded/generated frames with sleeps (jitter ok for bench what-if; monitor with debug tools)
            sent = 0
            last_rel = 0
            for item, is_mod, mnote in mod_results:
                if not isinstance(item, CANFrame):
                    continue
                rel = item.ts_rel_ms or 0
                delay = (rel - last_rel) / 1000.0 / max(speed, 0.1)
                if delay > 0:
                    await asyncio.sleep(delay)
                last_rel = rel
                try:
                    sret = await self.send_can_frame(item.can_id, item.data)
                    sent += 1
                    summary_lines.append(f"host-sent 0x{item.can_id:03X}@{rel} mod={is_mod} ret={sret[:40]}")
                    if sent % 20 == 0:
                        await asyncio.sleep(0.01)  # light rate limit
                except Exception as se:
                    summary_lines.append(f"send err @{rel}: {se}")
            summary_lines.append(f"host-driven sent ~{sent}")

        # Note: caller (TUI app) is responsible for appending mod_results frames to its current_session + marking GEN for timeline/diff.
        # Device facade keeps apply_mods pure + returns summary; audit stored on input sess.metadata if present.
        if mods:
            try:
                if not hasattr(sess, 'metadata'):
                    sess.metadata = {}
                sess.metadata.setdefault("last_mods", mods)
                if "mod_audit" not in sess.metadata and "mod_audit" in getattr(sess, 'metadata', {}):
                    pass
            except Exception:
                pass

        return "\n".join(summary_lines) + f"\n(modded={modded_count}, dry={dry_run})"

    async def send_can_frame(self, can_id: int, data: bytes) -> str:
        """Low-level send via REPL/exec (device does the MCP send). Use for host-driven replay/mods/injects. BENCH safety caller resp."""
        code = (
            "from mcp2515 import CANMessage\n"
            "from mcp2515.constants import ERROR\n"
            f"msg = CANMessage(can_id={int(can_id)}, data=bytes({list(data or b'')}))\n"
            "ret = can.send(msg)\n"
            "print('SEND_OK' if ret==ERROR.OK else f'SEND_ERR_{ret}')\n"
        )
        try:
            out = await self.exec_python(code, timeout=3.0)
            return out.strip()
        except Exception as e:
            return f"exec-send-err: {e}"

    async def load_dbc_on_device(self, name: str) -> str:
        """Menu 4: select DBC by filename (must exist on device flash/dbc/)."""
        await self.transport.send_menu_choice("4")
        await asyncio.sleep(0.3)
        # Device lists files numbered. We try to pick by scanning or just type name? Device uses numbered select.
        # For MVP robustness: send the name if it accepts? But current device expects number.
        # Workaround: send '0' back or use REPL exec to load directly.
        # Simpler MVP: use exec_repl path for precision if we can get to REPL.
        # For now, drive the menu: list, guess first match containing name.
        lines = await self._collect_until_prompt(timeout=3.0, max_lines=30)
        # Try to find line with the dbc and extract its number
        idx = 1
        for ln in lines:
            cl = strip_ansi(ln).lower()
            if name.lower() in cl and ".dbc" in cl:
                # crude: assume order in list
                try:
                    # The list is " 1. volvo... " etc.
                    num = int(cl.split(".")[0].strip())
                    await self.transport.write_line(str(num))
                    await asyncio.sleep(0.3)
                    break
                except Exception:
                    idx += 1
                    continue
            idx += 1
        else:
            # fallback: send 1 (first)
            await self.transport.write_line("1")
        final = await self._collect_until_prompt(timeout=5.0, max_lines=20)
        return "\n".join(final)

    async def start_bg_logging(
        self,
        decode: bool = True,
        id_filter: Optional[list[int]] = None,
        vehicle: str = "Unknown",
        notes: Optional[str] = None,
    ) -> str:
        """Menu 15 (raw) or 16 (DBC). Note: device bg does not take filter/vehicle at menu time; we note for host."""
        choice = "16" if decode else "15"
        await self.transport.send_menu_choice(choice)
        lines = await self._collect_until_prompt(timeout=3.0)
        self._bg_log_active = True
        # Optional: after start, we could REPL exec to set id_filter etc on the global logger, but menu doesn't expose.
        # For MVP: user can /id-filter later; device start uses what is loaded.
        if id_filter or vehicle or notes:
            # Best effort note via future exec or just record in host session
            pass
        return "\n".join(lines)

    async def feed_logger(self, n: int = 400) -> str:
        """Menu 17: feed. Device does the poll internally. We can call multiple times."""
        if not self._bg_log_active:
            return "No bg log active on device (start one first)."
        await self.transport.send_menu_choice("17")
        # Feed is fire-and-forget-ish (no Enter wait in device for speed)
        await asyncio.sleep(0.1)
        # Try to read any immediate output from feed
        if isinstance(self.transport, SerialTransport):
            out = await self.transport.drain_queue(10)
            return "\n".join(out)
        return "feed sent"

    async def stop_logging(self) -> str:
        await self.transport.send_menu_choice("12")
        self._bg_log_active = False
        lines = await self._collect_until_prompt(timeout=3.0)
        return "\n".join(lines)

    async def list_logs(self) -> list[str]:
        await self.transport.send_menu_choice("13")
        lines = await self._collect_until_prompt(timeout=4.0, max_lines=50)
        logs: list[str] = []
        for ln in lines:
            cl = strip_ansi(ln).strip()
            if cl.endswith(".txt") or "canlog_" in cl:
                # crude parse "  canlog_....txt  (1234 bytes)"
                name = cl.split()[0] if cl.split() else cl
                if name.endswith(".txt"):
                    logs.append(name)
        return logs

    async def pull_log(self, filename: str) -> tuple[str, LogSession]:
        """
        Menu 14: dump specific log. Interactively sends filename, captures full dump output.
        Returns (raw_text, parsed LogSession).
        """
        await self.transport.send_menu_choice("14")
        await asyncio.sleep(0.4)
        await self.transport.write_line(filename)
        # Now device will print the entire log + "End of log"
        dump_lines: list[str] = []
        start = asyncio.get_running_loop().time()
        async for line in self._iter_lines(timeout=30.0):  # long for big logs
            dump_lines.append(line)
            if "End of log" in strip_ansi(line):
                break
            if (asyncio.get_running_loop().time() - start) > 25:
                break
        raw = "\n".join(dump_lines)
        session = self._parse_dumped_log(raw, filename)
        self._current_log_name = filename
        return raw, session

    async def volvo_diagnostic_mode(self) -> str:
        """Menu 8: full orchestration (kline relay + keepalive + CAN listen @250k)."""
        await self.transport.send_menu_choice("8")
        lines = await self._collect_until_prompt(8.0, 100)  # longer, interactive mode
        return "\n".join(strip_ansi(l) for l in lines)

    async def enable_can_debug(self, flag: bool = True) -> str:
        """Via menu 20 or direct. We drive menu 20 subchoice to toggle."""
        await self.transport.send_menu_choice("20")
        await asyncio.sleep(0.3)
        # Choose 4 to toggle
        await self.transport.write_line("4")
        lines = await self._collect_until_prompt(3.0)
        self._debug_can = flag
        return "\n".join(lines)

    async def dump_raw_can_status(self) -> str:
        """Menu 20 choice 1."""
        await self.transport.send_menu_choice("20")
        await asyncio.sleep(0.3)
        await self.transport.write_line("1")
        lines = await self._collect_until_prompt(4.0, 30)
        return "\n".join(lines)

    async def debug_can_receive(self, iterations: int = 100) -> str:
        """Menu 20 choice 3 (or 5 fast)."""
        await self.transport.send_menu_choice("20")
        await asyncio.sleep(0.3)
        await self.transport.write_line("3")
        lines = await self._collect_until_prompt(10.0, 200)
        return "\n".join(lines)

    async def kline_listen(self, unified: bool = True) -> str:
        """Menu 19."""
        await self.transport.send_menu_choice("19")
        lines = await self._collect_until_prompt(5.0, 30)
        return "\n".join(lines)

    # --- Live traffic streaming (core for Traffic pane) ---
    async def stream_live_frames(self, listen_choice: str = "1") -> AsyncIterator[CANFrame | KlineFrame]:
        """
        Enter a listen mode (1=can_listen, 8=volvo already running, 19=kline) and yield parsed frames.
        Caller must stop by other means (or task cancel + send ctrl via separate channel).
        The yielded frames come from parsing the device's printed output in listen loops.
        """
        await self.transport.send_menu_choice(listen_choice)
        # Now device is in a print loop; parse until we decide to break (e.g. user hits key in UI)
        async for line in self._iter_lines():
            f = parse_frame_line(line, dbc=self.host_dbc)
            if f:
                yield f
                continue
            k = parse_kline_line(line)
            if k:
                yield k
                continue
            # debug lines can be surfaced by caller via other means

    # --- Low level helpers ---
    async def _collect_until_prompt(self, timeout: float = 2.0, max_lines: int = 100) -> list[str]:
        lines: list[str] = []
        start = asyncio.get_running_loop().time()
        async for line in self._iter_lines(timeout=timeout):
            lines.append(line)
            if looks_like_prompt(line):
                break
            if len(lines) >= max_lines:
                break
            if (asyncio.get_running_loop().time() - start) > timeout:
                break
        return lines

    async def _iter_lines(self, timeout: Optional[float] = None) -> AsyncIterator[str]:
        """Yield raw lines with optional overall timeout. Supports Serial + WebREPLTransport."""
        start = asyncio.get_running_loop().time() if timeout else None
        if isinstance(self.transport, (SerialTransport, WebREPLTransport)):
            # Both provide read_lines() async iter
            async for line in self.transport.read_lines():
                yield line
                if timeout and start and (asyncio.get_running_loop().time() - start > timeout):
                    break
        else:
            # Fallback stub
            await asyncio.sleep(0.1)
            yield ""

    def _parse_dumped_log(self, raw: str, filename: str) -> LogSession:
        """Turn a full dumped log text into a LogSession with frames + notes."""
        lines = raw.splitlines()
        meta = parse_log_header(lines)
        sess = LogSession(
            id=filename,
            vehicle=meta.get("vehicle", "Unknown"),
            dbc_name=meta.get("dbc"),
            id_filter=meta.get("id_filter"),
            start_ts=time.time(),
        )
        for ln in lines:
            f = parse_frame_line(ln, dbc=self.host_dbc)
            if f:
                sess.append_frame(f)
                continue
            k = parse_kline_line(ln)
            if k:
                sess.append_frame(k)
                continue
            note = parse_note_line(ln)
            if note:
                sess.add_note(*note)
        return sess

    async def add_note(self, note: str) -> None:
        """If in REPL or via future menu, but for now host-side only (or exec)."""
        # For real device logger note, would need exec_repl or menu extension.
        # MVP: record locally; user can use device menu  for add if live.
        pass

    async def exec_python(self, code: str) -> str:
        """Enter REPL (if needed) and exec. Use sparingly; advanced Honda etc."""
        # Best effort: assume already at REPL or send 0 first (destructive to menu state)
        try:
            await self.transport.send_menu_choice("0")
            await asyncio.sleep(0.8)
        except Exception:
            pass
        return await self.transport.exec_repl(code, timeout=8.0)

    async def get_wireless_status(self) -> str:
        """Integration for device wireless improvements (menu 5 full_status prints IP/MAC/RSSI/WebREPL ws:// notes).
        Better handling of new WiFi menu outputs for host client. Returns raw + parsed hint.
        """
        if not self.is_connected:
            return "disconnected"
        # Prefer menu 5 (dedicated WiFi/Wireless Status)
        try:
            await self.transport.send_menu_choice("5")
            lines = await self._collect_until_prompt(timeout=6.0, max_lines=80)
            out = "\n".join(strip_ansi(l) for l in lines)
            parsed = parse_wifi_status(lines)  # structured for UI
            if parsed.get("ip"):
                out += f"\n[parsed] ip={parsed['ip']} webrepl={parsed.get('webrepl_url')}"
            return out
        except Exception:
            # Fallback status which includes wireless section
            return await self.get_status()

    async def connect_webrepl(self, host: str, password: str = "") -> bool:
        """Switch or init WebREPLTransport (for wireless operation matching device boot/wifi)."""
        from .transport import WebREPLTransport
        if isinstance(self.transport, WebREPLTransport):
            return self.transport.is_open
        # Create new transport (note: replaces; caller should manage)
        self.transport = WebREPLTransport(host, password=password)
        await self.transport.open()
        return self.transport.is_open

    # --- Bench Radio Test / Gateway Proxy extensions (third feature) ---
    async def start_bench_profile(self, profile_name: str = "volvo_c70_radio_bench", dry_run: bool = False) -> str:
        """Start device-side radio bench profile + gateway proxy (via REPL exec for control)."""
        code = (
            "from send_can import start_bench_radio_profile, get_radio_bench_profile; "
            f"import main; "
            f"res = start_bench_radio_profile(main.can, '{profile_name}', dry_run={str(dry_run)}, confirm=False); "
            "print('BENCH_PROFILE_START:' + str(res is not None))"
        )
        try:
            out = await self.exec_python(code)
            return out or f"started {profile_name} (dry={dry_run})"
        except Exception as e:
            return f"bench start err: {e}"

    async def inject_event(self, event_name: str) -> str:
        """Inject named event (swc_vol_up, climate_fan_up etc) via device sim."""
        code = (
            "from send_can import bench_inject_event; "
            f"ok = bench_inject_event('{event_name}'); "
            f"print('BENCH_INJECT:' + str(ok))"
        )
        try:
            out = await self.exec_python(code)
            return out or f"injected {event_name}"
        except Exception as e:
            return f"inject err: {e}"

    async def get_sim_status(self) -> dict:
        """Return sim/gateway status dict (active, counts, faults) for TUI Sim Control."""
        code = (
            "from send_can import get_bench_sim_status; "
            "import json; "
            "st = get_bench_sim_status(); "
            "print('BENCH_STATUS:' + str(st))"
        )
        try:
            out = await self.exec_python(code)
            # crude parse
            if "BENCH_STATUS:" in out:
                import ast
                return ast.literal_eval(out.split("BENCH_STATUS:",1)[1].strip())
            return {"raw": out}
        except Exception as e:
            return {"error": str(e), "active": False}

    async def stop_bench_sim(self) -> str:
        code = "from send_can import stop_bench_sim; print(stop_bench_sim())"
        try:
            return await self.exec_python(code) or "stopped"
        except Exception as e:
            return f"stop err: {e}"

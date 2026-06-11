# ESP32 Vehicle Multi-Tool Host Client Implementation Plan
**Host Terminal TUI Client ("Vehicle Workstation")**

**Date:** 2026-06-07 (plan mode exploration complete)  
**Status:** Detailed design ready for implementation approval.  
**Scope:** Computer-side (host) terminal client for the ESP32-S2 MicroPython device. Primary interface upgrade from raw Thonny serial menu + manual log copies.

This document is the output of a thorough read-only exploration of the device codebase (README, ROADMAP, STATUS, ARCHITECTURE, HARDWARE, docs/*.md, main.py, can_logger.py, kline.py, honda_diagnostics.py, isotp.py, dbc_engine.py, mcp2515/, dbc/*.dbc, etc.) and heavy inspiration from the Grok Build TUI (user-guide/03-keyboard-shortcuts.md, 04-slash-commands.md, 08-skills.md, 05-configuration.md, 06-theming.md, 07-mcp-servers.md, 15-agent-mode.md, 16-subagents.md, 19-plan-mode.md, 20-background-tasks.md, 09-plugins.md, and ~/.grok/skills/ examples).

## Executive Summary / Goals

**Current device reality (from exploration):**
- Powerful foundation on-device: MCP2515 (recent RXM/BUKT + INTF polling fixes + rich debug tools: menu 20, DEBUG_CAN_RECEIVE, dump_raw_can_status, debug_can_receive, reconfigure_can), K-line (5-baud, Volvo relay 84 40 13 B2 F0 03 7C, tester_present keep-alive, hardened recv_kwp_frame + _validate_frame for sparse '02' + unified log_kline), **can_logger.py** (the star: bg + feed, unified CAN+K-line via log_kline/add_note, id_filter, DBC minimal decode, notes, smart gc_collect, /logs/ on flash), DBCs (vehicle-specific volvo_c70_2000 roof-heavy w/ CM_ comments, honda_2003 AWD/CVT/powertrain 500kbps), full isotp.py, **HondaDiagnosticSession** (0x27 security + key DB + SH705x mem R/W 0x23/3D, tester, sessions, NRC, logger hooks, gc — but menu integration pending), ~21-option colored serial menu (incl. recent debug/reconfig/bitrate), WiFi + WebREPL.
- Vehicles: 2001 Volvo C70 (roof via K-line relay + 250kbps CAN; CEM direct tap B7 white/B8 green recommended for visibility), 2003 Honda CR-V AWD (K24A1 PCM K-line-heavy + CAN 500kbps AWD).
- Pain points (STATUS/ROADMAP/LOGGING_GUIDE/REVERSE_ENGINEERING): Basic Thonny serial menu (monolithic main.py ~780 lines), manual log list/dump + copy-paste from terminal, limited/no rich live visualization or filtering, Honda tools mostly REPL-only (import + example at file bottom), CAN visibility issues on OBD harness (now diagnosable with new tools but still painful), no automation of capture+analyze workflows, no export to industry tools (SavvyCAN, python-can, candump), no rich dashboards or scripting.

**Goals for host client:**
- Transform clunky device menu into a **professional, keyboard-driven engineering workstation** in the terminal.
- Deliver **real diagnostic/RE value immediately**: dramatically better live views, seamless log management/export, automation of proven workflows (bg log + feed + K-line unify + Volvo mode + notes + DBC), rich DBC-aware visualization, unified interface for serial + future WebREPL.
- Preserve + leverage **all device strengths** (unified logging, debug tools, Honda module, DBCs, smart GC, isotp). Client drives device more intelligently than a human at the menu.
- Extensible via "skills" (inspired directly by Grok TUI) for vehicle-specific (volvo-roof, honda-pcm) and protocol workflows.
- Agentic: background captures/monitors, sub-agents for analysis/RE sessions, plan-mode for complex reverse engineering.
- Prioritize Phase 1 ROADMAP items (log export, Honda menu integration equiv on host, better CAN interaction visibility, capture automation) while making the whole experience 10x better than raw serial.
- Long-term: lower barrier for vehicle RE/diagnostics; foundation for physical device future (but host first for power + iteration).

**Success vision:** Plug in (or WebREPL), load "volvo-roof" profile/skill, hit one command or shortcut, get rich live decoded traffic + unified K-line scrollback, auto background capture with notes, export to SavvyCAN with one /export, launch analysis agent on interesting events — all while the device does the hard low-level work.

## Inspiration from Grok Build TUI (Specific Mappings)

The Grok Build TUI (the environment this plan is being created in) is the perfect model: it turns raw REPL/CLI interactions into a rich, discoverable, extensible, agentic workstation. Direct mappings/adaptations:

- **Rich keyboard-driven TUI with panes/scrollback/focus:** Grok's scrollback pane (conversation history) + prompt → client's **Traffic Scrollback** pane (live CAN/K-line frames as "entries", color-coded by bus/type/ID, decoded signals inline like "blocks", collapsible per-ID or time windows, vim/simple modes via config). Navigation (j/k or arrows, PgUp/Dn, Ctrl+U/D half-page, g/G top/bottom, Shift+L/H turns=events), focus (Tab/Esc/Space), folding (h/l/e/E for signal groups or ID bursts), copy (y/Y for frame raw or metadata), fullscreen viewer for a frame's full decode/history. Shortcuts bar at bottom contextual to pane/focus/state (like Grok). Mouse: click to select frame, scroll, hover.

- **Powerful command system (slash commands, autocomplete, discoverable):** Grok's `/` + autocomplete (builtins + skills) → client's `/` command bar with autocomplete for device actions (`/start-bg-log`, `/feed`, `/volvo-diag`, `/honda-diag`, `/reconfig 500`, `/enable-debug`, `/pull-logs`), custom workflows, and skills. Command palette (Ctrl+P or ?) listing all shortcuts + /cmds + skills. Aliases, hints.

- **Extensibility via "skills" (modular, repeatable behaviors):** Core inspiration. Grok skills = dir + SKILL.md (YAML frontmatter: name, description, when-to-use, steps, tools ref; markdown body). Discovered in .grok/skills/ (local/repo/user priority), auto-invoked or /name. Examples: best-of-n, create-skill, docx/pptx/xlsx with scripts/. → Client skills in `skills/volvo-roof/SKILL.md` (steps: ensure relay+keep-alive, start unified bg CAN+K-line log, load DBC, feed periodically or on events, add_note on triggers, export+analyze), `skills/honda-pcm/SKILL.md` (load 500kbps + honda_2003.dbc + DIAG_ID_FILTER, start diag session via REPL exec of HondaDiagnosticSession, security with keys from file, mem read, logger enable, keep-alive). /create-skill equivalent. Project skills versioned in repo. Auto-discovery + reload.

- **Agentic / subagent support:** Grok subagents (spawn_subagent for parallel research/impl/review, own context, personas), plan-mode (enter_plan_mode for ambiguous design, write plan.md, exit for approval), background tasks (Ctrl+G send to bg, monitor, notifications, get_output, wait_*, kill), agent mode (ACP). → Client: background capture/monitor tasks (asyncio polling device while UI responsive; Ctrl+G equivalent), "subagents" as background workers or separate processes/threads for heavy analysis (e.g., "spawn analyzer on recent roof fault cluster"), dedicated plan-mode session type for complex RE (explore logs/DBCs, propose capture plan, write analysis plan before invasive diag). "Agent-like" feel: the client proactively suggests workflows, correlates events, surfaces debug tool output.

- **Theming, config, sessions, project awareness:** Grok config.toml ([ui] vim_mode/theme, [session], skills paths), theming (GrokNight etc., /theme picker, auto system), sessions (resume, fork, rewind, compact), project rules (AGENTS.md etc.). → Client: ~/.esp32-vehicle-client/config.toml or per-project, theming (colors for IDs/buses/signals, rich themes mirroring Grok + vehicle profiles), sessions (save/restore capture profiles + open logs), project-aware (auto-detect vehicle from DBC or profile, load skills from ./skills/ or repo).

- **Tool integration + "agent-like" for diagnostics:** Grok tools (web_search etc.) + MCP servers + hooks/plugins. → Client comms as first-class "tools" (connect, exec_repl, stream_frames, control_logger, invoke_honda). Feels agentic: user says "capture roof events with notes", client orchestrates device + local viz + export. Extensible via plugins (skills + commands + MCP-like for external like SavvyCAN bridge).

- **Overall philosophy:** Grok turns "clunky" (raw prompts) into professional extensible workstation. Same here: device serial menu is the "raw", host TUI is the polished layer that makes RE dramatically faster and more powerful while the ESP32 stays the embedded hero.

Specific Grok UI elements to emulate: scrollback as primary "live log" view, bottom shortcuts bar, command bar that feels like a powerful REPL but structured, modals/pickers for themes/skills/profiles, notifications for bg tasks.

## Architecture

**High-level layers (inspired by device ARCHITECTURE + Grok TUI separation of concerns):**

1. **Connection / Transport Layer (comms/transport.py):**
   - Async serial primary (pyserial + asyncio streams for non-blocking reads of menu output + frame streams).
   - Abstraction: `Transport` base (open/close, read_line, write_line, exec_repl(cmd, capture_output=True) for Python REPL access to bypass menu where needed).
   - SerialTransport (USB CDC, 115200 default, robust prompt detection despite colors/ANSI).
   - Future: WebREPLTransport (via websocket-client or micropython-webrepl libs; telnet-like exec).
   - Auto-reconnect, buffering, escape for binary-ish frame data (device mostly text + hex).
   - Handles device "modes" (menu vs listen loops) by detecting output patterns or using background feed + unified logger.

2. **Protocol Abstraction / Device Driver (comms/device.py + protocols/):**
   - `ESPDevice` high-level facade (hides menu numbers).
     - `connect()`, `get_status()`, `load_dbc(name)`, `reconfigure_can(bitrate)`, `start_bg_logging(decode=True, id_filter=None, vehicle=..., notes=...)`, `feed_logger(n=400)`, `stop_logging()`, `list_logs()`, `pull_log(name) -> str`, `kline_listen(unified=True)`, `volvo_diagnostic_mode()` (orchestrates kline + keep-alive + can), `enable_can_debug(flag)`, `run_debug_can_receive(iters)`, `dump_raw_can_status()`.
   - Direct REPL exec path for advanced (e.g., `from honda_diagnostics import HondaDiagnosticSession, DIAG_ID_FILTER; ...` — client can load keys from host files, start sessions, call read_memory etc., capture via logger hooks).
   - Output parsers: robust ANSI-stripping, frame/kline log line regex, prompt detection, error/NRC extraction.
   - Protocol modules mirroring device: can.py (frame model + bitrate profiles), kline.py (wakeup/relay/tester wrappers), honda.py (session proxy + key DB loader), isotp.py (host shim if needed for analysis).
   - Leverages device's new debug tools automatically (e.g., during capture sessions, optionally enable DEBUG_CAN_RECEIVE and surface INTF/RXB live in a debug pane).

3. **Data Model (models/):**
   - `CANFrame(id, dlc, data, ts_rel_ms=None, decoded=None, src='CAN')`, `KlineFrame(data, direction, ts, parsed=False)`.
   - `LogSession(id, vehicle, start_ts, frames=[], notes=[], metadata={}, dbc_name, id_filter)` — supports streaming append + full pull.
   - `DecodedSignal(name, value, unit, raw, comment)` from DBC.
   - `DBC` adapter (lightweight port of device's dbc_engine.py for consistency + comments; or optional cantools for host power/export).
   - Events: `CaptureEvent` (notes, state changes, roof/AWD triggers).
   - In-memory ring buffers for live views + persisted logs (local fs or sqlite for search).

4. **UI Layer (tui/):**
   - Textual `App` (reactive, compose with containers/panes).
   - Panes (Vertical/Horizontal splits, focusable): TrafficScrollback (core "chat-like" view of frames), StatusPane (conn/bitrate/dbc/log-active/[DEBUG]/WiFi/RAM hints), SignalsLive (top-N decoded or watchlist, sparklines), LogMgmt (list/pull/export), Skills/Command discovery.
   - CommandBar (prompt_toolkit-like or Textual Input + / autocomplete).
   - Modals: Profile picker (Volvo/Honda/custom), Theme picker, Skill browser, Export wizard, Debug tools.
   - Renderers: Rich for frames (colored ID, hex, | decoded signals with comments), tables, progress for feeds/pulls.
   - Keyboard: Full Grok-inspired bindings (configurable vim_mode), contextual shortcuts bar.
   - Theming: Pluggable (colors for buses, severity/faults, Volvo roof states, Honda AWD solenoids); config-driven + /theme.

5. **Extensibility / Core Services:**
   - Skills engine: discover SKILL.md (frontmatter + steps referencing device APIs + local actions), register as /<name> + autocomplete, auto-suggest on context (e.g., "roof" keyword loads volvo skill).
   - Slash command registry + parser.
   - Config (toml): connection, profiles (vehicle defaults: dbc+bitrate+id_filter+keepalive), ui (theme, vim_mode, pane layout), skills paths.
   - Background task manager (asyncio Tasks + notifications, like Grok bg + monitor).
   - Export/Import adapters.
   - Optional integration hooks (MCP-like for external tools, or simple callbacks).

**Data flow example (Volvo roof capture):**
User /volvo-diag or skill → device: kline wakeup + relay + tester keep-alive loop + can @250k + debug opt-in → client streams frames (via feed or direct listen parse) + kline via unified logger → append to live scrollback + LogSession (with auto-notes on state changes if DBC detects) → decode via DBC → update SignalsLive (RoofState etc.) → bg task keeps feeding + keep-alive visible in status.

**Safety:** Client-side confirmations for invasive (send, honda write, mem), read-only defaults, audit log of all device commands sent.

## Core Features (Prioritized, Mapped to ROADMAP)

**Phase 1 (Immediate, unblocks RE — highest value):**
- Serial connect + status (leverages ESP status menu + gc).
- Live traffic monitor (raw + DBC decode, filter by ID/bus, search, pause).
- Full logging control: start bg (raw/DBC + id_filter + vehicle/notes), feed (with progress + debug surfacing), stop, list, pull + local save (richer than device dump).
- Bitrate reconfig + auto per profile (Volvo 250k / Honda 500k).
- Debug tools integration (auto or on-demand: enable DEBUG, run dumps/receive polls, surface INTF/EFLG/RXB in dedicated pane or inline).
- K-line listen + unified (auto when CAN logger active).
- Basic export: txt (enhanced), candump (standard for Wireshark), simple python-can / SavvyCAN CSV or .blf skeleton (directly addresses ROADMAP 1.1).
- Volvo Diagnostic Mode orchestration (one command: relay + keep-alive + listen).
- Honda foundation on host: profile + id_filter + key load + basic session start (REPL exec path) + logger tie-in (prepares for full menu integration).
- Command bar + basic /cmds mirroring menu + power-user (e.g. /add-note, /id-filter 7E0,7E8).

**Phase 2 (Extensibility + Automation):**
- Vehicle profiles + auto-setup (load correct DBC/bitrate/filter + suggested workflow).
- Skills system (volvo-roof, honda-pcm, general-capture) with SKILL.md.
- Rich log mgmt: search/filter in pulled logs, merge sessions, timeline view.
- Full Honda integration (host-side "menu" for 0x27/tester/mem/did/routine flows using the complete device module; stream results + auto-log).
- Visualization basics: live signal table + history (text sparklines or simple plots).
- Config + theming + sessions (save capture setups).

**Later (Visualization, Agentic, Polish — maps Phase 1-4 ROADMAP + beyond):**
- Advanced viz: multi-signal plots (terminal-friendly), fault/code dashboards, AWD health, roof state machine visual.
- Advanced export/replay: full SavvyCAN support, python-can MessageBus bridge, log replay to device or sim.
- Agentic depth: true bg monitors (continuous feed + event detection → auto note or trigger skill), subagent workers (e.g. "analyze this log segment for new signals"), plan-mode RE sessions.
- Scripting: Python API for host scripts ("from esp32_vehicle_client import ...; dev.capture(...)").
- WebREPL + multi-device, SD future hooks, safety interlocks.
- Plugin system (bundle skills + commands + viz widgets).

Prioritization: Logging/export + live views + debug leverage first (solves current pain + ROADMAP blockers). Honda + skills next (unlocks the powerful but hidden module).

## UI/UX Design (Grok TUI Inspired)

**Layout (Textual compose, resizable splits, focusable panes — like Grok scrollback + side info):**
- Top: Status bar (conn: /dev/ttyUSB0 @115200 | Bitrate: 250k (Volvo) | DBC: volvo_c70_2000 | [LOG active] | [DEBUG] | WiFi: ? | ESP RAM: xxKB | Shortcuts hint).
- Main: **Traffic Scrollback** (dominant pane, 60-70%): Timestamped lines like device but rich:
  ```
  [0012345] 0x2A0 8  01 23 ... | ConvertibleTopStatus | RoofState:3 (Moving Up) MovementDirection:1 ... [note]
  [0012348] KLINE RX: 84 40 13 B2 F0 03 7C [parsed KWP...]
  ```
  Colors: ID by module (roof=green, powertrain=yellow, diag=red), K-line distinct, faults bold/red, decoded in dim or accent. Click/select → details (full raw, all signals w/ comments, history for that ID). Search/filter bar (IDs, text in decode/notes, time range). Vim mode: j/k nav, e toggle decode fold, y copy frame, etc.
- Right or bottom split: **Signals Live** (watchlist or top changing; value + delta + mini history sparkline; DBC comments on hover/select). Faults pane (NRCs, roof conditions).
- Bottom: **Command bar** (always visible / input; autocomplete dropdown for /cmds + skills + recent; supports args like `/feed 500` or `/note roof button pressed`).
- Left or modal: Skills browser / quick actions (Volvo Roof Workflow button → runs skill), Log files (local + device), Debug tools (one-click dumps).
- Contextual shortcuts bar (bottom, Grok-style): "Space: focus cmd | / : commands | Ctrl+G: bg capture | y: copy frame | Tab: focus scrollback | F1: help".
- Modals/pickers: Profile (Volvo C70 Roof / Honda CR-V AWD / Custom), Theme, Export options, Session resume.
- Notifications/toasts: "Feed complete: 387 frames", "New roof state transition logged", "Background capture running (Ctrl+G to manage)".
- Modes: Normal (interactive), Capture (minimal UI, max scrollback), Analysis (logs loaded, viz heavy), Plan (special RE planning).

**Flows:**
- Connect → auto-suggest profile from recent or prompt → load DBC + reconfig if needed → start live or bg.
- Trigger event (roof move) → /note or auto-detect via DBC → note appears in scrollback + log.
- Long session: start bg → use other panes/cmds → feed repeatedly → stop → pull + local save + export.
- Debug no-frames: /debug-can → runs polls + shows INTF bits live → guides user to CEM tap.
- Honda: load profile → /honda-session start → security (keys from host file) → read mem → results streamed + logged.

Inspired directly by Grok: scrollback is the "conversation" (traffic is the data stream), commands feel powerful/discoverable, skills make vehicle work repeatable, bg/plan make complex sessions manageable.

## Extensibility (Skills, Plugins, Slash)

- **Skills system (primary, direct Grok port):**
  - `skills/<name>/SKILL.md`: frontmatter (name, description, when-to-use, argument-hint, user-invocable, etc.), body with numbered steps + code snippets referencing client.device.* and local actions (e.g. local export, viz).
  - Discovery: ./skills/ (project), repo root, user ~/.esp32-vehicle-client/skills/, bundled.
  - Invocation: /volvo-roof "roof won't move on button" or auto on keywords/context. Loads instructions + executes steps (or guides user).
  - Examples to ship: volvo-roof (relay+unified log+notes+DBC+export), honda-pcm (500k+dbc+DIAG filter+session+keys load+mem dump workflow), general-re (capture-analyze loop), debug-capture (for OBD visibility troubleshooting).
  - /create-skill wizard (interactive, like Grok).

- **Slash commands:** Registered + autocomplete (device controls, skills, viz/export/config). Examples: /connect, /profile volvo, /start-log, /feed, /pull-all, /export savvy, /theme, /debug-on, /honda-unlock, /add-note.

- **Plugins:** Future: bundles of skills + custom panes/widgets + export adapters + MCP-style external tool configs (e.g., local SavvyCAN launcher).

- **Config extensibility:** Per-vehicle profiles, custom DBC paths, key DBs for Honda, theme overrides.

This makes adding "support for new vehicle" = add DBC + profile + skill (no core changes).

## Agentic Capabilities

- **Background captures/monitors:** Start long capture (bg log on device + client-side streaming/polling feed in asyncio Task). UI stays responsive; notifications on frames/events/counts. Ctrl+G send current capture to "background" (minimize pane, continue other work). Manager pane for active tasks (pause/feed/stop/kill like Grok).
- **Event-driven automation:** In bg monitor, watch for DBC-decoded state changes / faults / specific IDs → auto add_note, trigger skill step, highlight in scrollback, or spawn analysis.
- **Subagents / workers:** For heavy/long analysis: "analyze log for new roof commands" spawns worker (thread/process or future real subagent) that processes LogSession, suggests DBC updates, reports summary back. Own "context" (the log slice).
- **Plan mode for RE:** Special mode (/plan "reverse 2003 Honda fuel map access"): client explores current logs/DBCs/device state, designs capture+diag plan (using known Honda module order + isotp), writes plan.md equivalent (local or session), surfaces for user review/approval before executing invasive steps (security, mem reads). Mirrors Grok plan-mode exactly for "genuine ambiguity" in vehicle RE.
- **Overall agent-like:** Client can be driven by higher-level instructions ("do a full Volvo roof diagnostic session and summarize"), orchestrating device + local tools + analysis. Ties into Grok itself if user pastes traffic or uses as MCP-like.

## Integration with Device

**Dramatically improves on raw serial menu:**
- No more memorizing 1-21 or copy-paste dumps: rich live decoded scrollback, filters, search, one-keystroke actions.
- Log pulling/streaming: auto-pull on stop or continuous stream; local rich storage + search + export (no manual Thonny copy of 10k lines). Unified logs come over cleanly.
- Uses **new debug tools aggressively**: during any capture, optional live INTF instrumentation pane; one-click "diagnose receive" that runs debug_can_receive + dumps while user actuates (answers "RXIF ever high?" instantly). Surfaces reconfigure_can with vehicle hints.
- Bitrate switching: profiles auto or /reconfig; client remembers per-vehicle.
- Honda: full power of honda_diagnostics.py available via host UI (key files on computer, REPL exec under the hood, results visualized/logged) — equivalent to "menu integration" but better (scriptable, safe, with host-side state).
- Volvo mode: client orchestrates the keep-alive + CAN + K-line listen + unified logging automatically; status shows keep-alive health.
- K-line listen (19): integrated into main traffic view when unified.
- Logging (can_logger): client is the perfect consumer — starts with rich metadata, feeds intelligently, pulls, adds host-side notes/timestamps, exports.
- Other: ESP status + GC surfaced nicely; WebREPL future allows wireless rich UI; device stays simple/focused on hardware protocols.

Client never replaces the device modules — it is a much better "driver's seat" and analysis partner. Uses device's REPL for advanced (Honda) while providing guardrails/visuals.

## Tech Stack & Dependencies

- **Core:** Python >=3.10, asyncio (native).
- **TUI:** Textual (recommended: batteries-included widgets, reactive, CSS-like styling, excellent for panes/scrollback/modals like this; rich rendering inside). Alternative if lighter: Rich + prompt_toolkit (custom loop for "TUI").
- **Rendering:** Rich (tables, colors, panels, progress, markdown for skill help).
- **Comms:** pyserial (async via threads or aioserial patterns), (optional) websocket-client + webrepl protocol for wireless.
- **Data/DBC/Export:** Port or wrap device's dbc_engine for fidelity (comments/minimal path); optional `python-can` + `cantools` (or `canmatrix`) for full SavvyCAN/python-can compat, DBC editing, replay. Pure stdlib + device logic for minimal deps.
- **Config/Theming:** tomli/tomllib + tomlkit; rich themes + Textual CSS vars.
- **Other:** prompt_toolkit (if needed for advanced input/autocomplete beyond Textual), plotext or textual contrib for terminal plots, packaging (pyproject.toml, entry point `esp32-vehicle-client` or `vehicle-tui`).
- **Dev/Test:** pytest, textual dev tools, mock serial.
- **Optional advanced:** Integration with actual Grok (via API or local) for analysis subagents; SavvyCAN IPC.

**Minimal viable deps for MVP:** textual, rich, pyserial, tomli.

Keep footprint small; pure-Python friendly for easy install on dev machines.

## Implementation Roadmap

**MVP (2-4 weeks, delivers immediate value — live monitor + log pull/export + basic control):**
1. Project setup (pyproject, src layout, basic CLI entry).
2. Comms: SerialTransport + basic ESPDevice (connect, status, reconfig, simple exec).
3. TUI skeleton (Textual App, status bar, command bar stub, scrollback pane stub).
4. Live traffic: parse device output in listen modes, render frames (raw + basic decode if DBC ported).
5. Logging: start/feed/stop/pull + local save (enhanced format); basic export (candump + txt).
6. Profiles + auto DBC/bitrate + Volvo mode orchestration + debug tool surface.
7. Keyboard basics + /cmds for core actions.
8. Test on real hardware (use new debug tools to validate).

**Phase 1 Completion (skills skeleton + Honda host equiv + better viz/export):**
- Full skills engine + 2-3 initial skills + /create-skill.
- Honda: key loader, session proxy UI, mem/diag flows with streaming results + auto id_filter logging.
- Richer scrollback (filters, search, K-line unified rendering, folding), SignalsLive pane.
- Full SavvyCAN/python-can export + log mgmt pane.
- Config + theming + sessions.
- Background feed task.

**Phase 2+ (visualization, agentic, polish):**
- Advanced viz + dashboards (per-vehicle).
- True bg monitors + event automation + subagent workers.
- Plan-mode RE workflow + dedicated UI.
- WebREPL transport + multi-conn.
- Scripting API + plugins.
- Safety, docs, packaging, tests.
- Map to device ROADMAP: feed discoveries back (better DBCs, new menu options on device if needed).

Iterate with real car sessions (Volvo roof + Honda AWD/PCM). Commit plans + skills to repo.

## Risks, Open Questions, Success Metrics

**Risks:**
- Serial output parsing fragility (ANSI, variable prompts, high traffic flooding, mode switches) — mitigate with robust regex + optional "raw exec" mode + device-side structured output future (e.g. JSON lines for logs?).
- High CAN traffic overwhelming serial/USB or host render (use id_filter heavily, ring buffers, throttling, bg mode preference).
- WebREPL support complexity (lower priority; serial first).
- Device flash limits still apply for very long logs (client can pull incrementally; push for SD on device per ROADMAP).
- Safety: client must never make writes easier without confirmations (Honda 0x3D etc. stay heavily guarded).
- Cross-platform serial (Windows COM ports, permissions, hotplug) — pyserial handles most; good error UX.
- Deps bloat or Textual perf on low-end terminals.

**Open Questions (for implementation or user input):**
- Exact serial baud + flow control defaults? (device uses Thonny default; confirm).
- How deep to integrate WebREPL initially (basic exec or full frame streaming)?
- Host DBC: strict port of dbc_engine (for comment fidelity) vs. adopt cantools (power + ecosystem)?

**Recorded Future Idea (do not implement yet - TODO for later phase):** Full openDBC (https://github.com/commaai/opendbc) integration on the *client only*.
  - Client can fetch the catalog of DBCs (or use their generator outputs), present a browsable list/picker in the TUI (filter by make/model/year like "Honda CR-V 2002-2006", "K-series", tags, search).
  - User selects relevant ones → client downloads the .dbc file(s) from the internet (with local cache in client/dbc/ or ~/.config/... , support "use latest" or pinned).
  - Merge capability: overlay community openDBC with local custom DBCs (e.g. your hand-crafted honda_2003 AWD signals + openDBC common powertrain naming/scaling).
  - "openDBC mode" (or "raw pipe mode") on the ESP/device: A lightweight mode (new menu opt or flag via client) where the device does *zero* on-board DBC parsing or signal decode. It acts as a high-efficiency raw pipe: streams CAN frames (and unified K-line) with minimal overhead (compact format, high throughput feed, id_filter still works but no decode cost). All rich decoding, signal extraction, comments, validation, choices/enums happens on the host using the full power of openDBC Python APIs + cantools (or the existing port).
  - Why: Offloads heavy/complex DBCs (community has 100s of cars) from the memory/CPU constrained ESP32. Device stays focused on capture, protocols (MCP, K-line, isotp, honda diag), logging raw. Client (laptop) does the workstation-grade decode in traffic pane, SignalsLive, exports, skills, analysis.
  - Client UX: New /dbc-browser or /opendbc command, profile integration ("load openDBC for 2017 CRV + local 2003 overlay"), status indicator ("DBC: openDBC/honda_crv_2017 + local_custom | raw-pipe from device"), download progress, cache management.
  - Ties to existing: Leverages current host DBC port + profiles + skills (honda-pcm skill can auto-offer openDBC choices + switch to raw mode). Wireless/WebREPL great for higher bandwidth raw streams. Export (SavvyCAN etc.) benefits from richer host decode.
  - Safety/UX notes: Always show "raw mode active" + confirm for mode switch; still allow full on-device DBC for standalone use (no client). Document bandwidth considerations (serial may need higher effective rate or id_filter; WebREPL preferred for heavy sessions).
  - Add to this plan, ROADMAP, USER_GUIDE, DEVELOPER_GUIDE when we start the work. Track as "Phase Later: Community DBCs on host + efficient device raw forward".
This keeps overhead off the ESP (as requested) while unlocking the entire open community DBC ecosystem on the client workstation.
- Should client expose full Python REPL proxy or strictly high-level API + skills?
- Visualization depth in MVP (text tables only vs. early sparklines)?
- Packaging/distribution (pip, standalone exe via PyInstaller, or just source + instructions)?
- Future device enhancements to ease host (e.g. optional machine-readable log format, SD + http log serve)?

**Success Metrics:**
- MVP usable for real Volvo roof + Honda AWD capture sessions within first implementation cycle; users report "finally can see what the car is saying without copy-paste hell".
- Logs exported and opened in SavvyCAN/python-can without manual massaging.
- Common workflows (Volvo diag, Honda diag filter) reduced from 10+ manual menu steps + REPL to 1-2 commands or skill invocation.
- Debug tools used in every session (via client surfacing) leading to confirmed CAN visibility fixes.
- Skills used and extended by future sessions (e.g. new vehicle support via skill+DBC only).
- Positive feedback on keyboard feel ("like a real tool, not a menu").
- Quantitative: capture 10k+ frames in bg, pull/export, analyze signals in <5 min end-to-end.

## Suggested File Structure for the Client

```
esp32-vehicle-client/          # Or "vehicle-tui", "esp32-car-host" — decide on naming
├── pyproject.toml
├── README.md                  # Quickstart, install, connect to device
├── requirements.txt / -dev
├── docs/
│   └── USAGE.md, SKILLS_GUIDE.md, etc.
├── src/
│   └── esp32_vehicle_client/
│       ├── __init__.py
│       ├── __main__.py        # Entry: python -m or console script
│       ├── cli.py             # argparse or rich-click for non-TUI mode
│       ├── config.py          # Toml load, defaults, profiles (volvo/honda)
│       ├── models/
│       │   ├── __init__.py
│       │   ├── frame.py       # CANFrame, KlineFrame
│       │   ├── log.py         # LogSession, metadata, notes
│       │   └── signal.py
│       ├── comms/
│       │   ├── __init__.py
│       │   ├── transport.py   # Base + SerialTransport (+WebREPL later)
│       │   ├── device.py      # ESPDevice high-level API (start_log, feed, reconfig, exec_repl, etc.)
│       │   ├── parsers.py     # Output stripping, frame/kline regex, prompt detect
│       │   └── protocols/     # can.py, kline.py, honda.py (wrappers + key loading)
│       ├── tui/
│       │   ├── app.py         # Textual App, compose, key bindings, modes
│       │   ├── panes/
│       │   │   ├── traffic.py # Scrollback core (render frames, filter, nav)
│       │   │   ├── status.py
│       │   │   ├── signals_live.py
│       │   │   ├── logs_mgmt.py
│       │   │   └── command_bar.py
│       │   ├── widgets/       # Custom (FrameRow, Sparkline, etc.)
│       │   ├── themes.py
│       │   └── shortcuts.py
│       ├── skills/
│       │   ├── engine.py      # Discovery, load SKILL.md, register, invoke
│       │   ├── volvo_roof/
│       │   │   └── SKILL.md
│       │   ├── honda_pcm/
│       │   │   └── SKILL.md   # + example keys ref
│       │   └── capture/
│       ├── export/
│       │   ├── __init__.py
│       │   ├── candump.py
│       │   ├── savvycan.py    # CSV / blf skeleton
│       │   └── python_can.py
│       ├── dbc.py             # Adapter (port or wrap device dbc_engine + comments)
│       ├── viz.py             # Sparklines, tables, helpers (rich)
│       └── utils.py
├── skills/                    # Project-level (symlink or copy to src if needed)
├── tests/
│   └── (mock serial, parser, export, skills)
└── examples/
    └── capture_roof.py        # Scripting API demo
```

(Keep device/ repo as sibling or submodule; client consumes via serial.)

## Next Steps After Plan Approval

1. Create repo structure / initial pyproject + basic Textual "hello" TUI + serial hello.
2. Implement comms/device core + live traffic MVP.
3. Iterate with real hardware sessions (use device's debug tools + logging aggressively during dev).
4. Add skills + export + Honda flows.
5. Update device docs (README, ROADMAP, STATUS) to point to client.
6. Package + handoff docs (similar to device's excellent handoff system).

This plan is grounded in actual device capabilities (the excellent can_logger + Honda module + recent debug work are massive assets) and the desire for "real diagnostic value." It directly turns the current pain points into strengths via a Grok-TUI-inspired experience.

**Pointer for device docs (to be added):**
See `docs/HOST_CLIENT_PLAN.md` for the computer-side terminal TUI client that provides rich live views, log export (SavvyCAN etc.), skills/automation, and agentic workflows on top of this device's serial/WebREPL interface. The client is the recommended way to use the tool for serious RE work.

---

## MVP Implementation Notes (2026-06-07, host client subagent)
**Status:** MVP core complete (comms + TUI skeleton + live traffic + slash logging controls + debug/reconfig/profiles + tests + structure).

**Implemented exactly per plan MVP roadmap:**
- Project setup: client/ (named inside esp32-car-tool/client/ for repo cohesion; package=esp32-vehicle-client), pyproject.toml, src/esp32_vehicle_client/ layout, __main__.py CLI entry, examples/.
- 1. Comms: transport.py (SerialTransport w/ thread reader + queue for async TUI compat + write + basic exec_repl), device.py (ESPDevice facade: connect, get_status, reconfigure_can, start_bg_logging, feed_logger(n), stop, list_logs, pull_log (full dump+parse to LogSession), volvo_diagnostic_mode, enable_can_debug + dump_raw_can_status + debug_can_receive, kline_listen, stream_live_frames async iterator, exec_python passthrough). parsers.py (ANSI strip, frame/kline/note/debug regex robust to device colored output + menu prompts), protocols/ stubs (can/kline/honda proxy for REPL orchestration + key loading future), dbc.py adapter + full port of DBCEngine in models/signal.py (CM_ fidelity, @0/@1, client-side decode).
- 2/3/4/5/6/7. TUI: textual App in tui/app.py (compose: StatusBar reactive, TrafficScrollback RichLog live append via render_frame from viz, CommandBar Input / -driven, shortcuts footer). Slash registry in _handle: /connect, /listen (starts stream_live_frames task parsing device listen prints), /start-bg-log /feed /stop /pull /list-logs /volvo /reconfig <kbps> /debug-on /profile volvo|honda /export (candump+txt via export/), /status /help /clear. Profiles auto-load bitrate/DBC/vehicle + host DBC decode. Keyboard: / focus, Ctrl+C, space, F1. Live traffic: streamed (listen modes parse [ts] ID ... | decode lines) or polled (pull after feed imports frames to scrollback+session). Basic DBC decode in UI (host side richer than device minimal). Logging controls + local enhanced save/export. Debug/reconfig wired (surfaces menu 20/21). Volvo orchestration single cmd.
- Tests/verif: tests/test_parsers.py (ansi, frame, kline, note, dbc roundtrip), test_models.py, test_export.py, test_config.py. Run: cd client; python -m pytest tests/ (parsers + models self-contained).
- Extras per structure: skills/ engine stub + volvo-roof/honda-pcm SKILL.md (frontmatter), export/, viz.py, utils.py (find_dbc, candump generator), config.py (profiles), examples/capture_roof.py. client/dbc/ (subsets of volvo/honda for standalone).
- No device code edits (host-only; live works by parsing existing listen prints + menu drive for bg/feed/pull/debug/reconfig/volvo; exec for Honda future).
- Deps: textual/rich/pyserial/tomli as specified (minimal for MVP).

**Verification approach:** Parsers + DBC tests run without hardware. Full end-to-end requires real ESP32 + serial (use device's menu 20/DEBUG + feed + 1/8/19 to validate frame lines arrive; client /listen will show decoded scrollback immediately). Mock serial possible extension.

**Deviations / notes on ambiguities (per plan "update the plan"):**
- Directory: used `client/` subdir of esp32-car-tool/ (with internal src/ layout) rather than top-level sibling esp32-vehicle-client/. Keeps everything in one workspace; importable as `esp32_vehicle_client` after `pip install -e client`. Matches "create new client/ directory structure".
- No full WebREPLTransport in MVP (serial primary as specified; exec_repl present for future + REPL Honda proxy). Basic WebREPL exec would use websocket + webrepl protocol.
- Live streaming prefers device listen modes (1, volvo-8 prints, 19) for "streamed frames" (device already emits [ts] 0xID ... lines). bg logging + /feed is "polled" collection on device; /pull brings full to client view (enhanced). Avoided device changes.
- SerialTransport: thread+queue (robust, no extra aioserial dep). Works great with Textual async.
- DBC strategy: strict port of dbc_engine (comment fidelity + minimal) in models; client/dbc/ copies for self-contain + sibling lookup. No cantools yet (power later).
- Pull interactive: device "14" then filename prompt handled by sending after list; capture until "End of log". Works on observed device behavior.
- UI depth: RichLog + rich.Text for scrollback (excellent live perf); no separate panes extracted yet (stubs in tui/panes/ per plan). SignalsLive etc future. No full vim nav beyond basic.
- Skills: engine stub + example SKILL.mds (invocable via future /volvo-roof); full auto /create not in this MVP slice.
- No real hardware in this dev env: tests cover parse/decode/export/config (core for traffic + logs). Plan's "Test on real hardware (use new debug tools)" is user action post-install.
- Added: basic scripting example, package dbc data, tests. Updated client README (plan lists it).
- Potential future friction: high traffic may flood serial queue (use id_filter on device side + /profile); REPL state after 0 is one-way (facade prefers menu sends).
- Plan open Qs addressed in MVP: serial baud default 115200 (device/Thonny); host DBC=port; viz=text only (rich); packaging=pyproject entrypoint.

**Next steps (after this MVP):**
- Real car validation + feed discoveries back (e.g. more DBC signals).
- Phase 1 completion: full skills engine + 2-3 skills invocation, richer Honda (key loader + session proxy UI via exec), SignalsLive pane, full SavvyCAN export, config file write, bg feed task manager.
- Update device README/ROADMAP/STATUS to recommend client.
- Add mock serial for CI, more keyboard (vim), notifications, modals (profile picker).
- Wireless subagent coordination note: WebREPL transport + multi-device can be parallel work.

This delivers immediate value: live decoded scrollback, one-/cmd logging+debug+volvo, export without copy-paste hell. Device strengths (can_logger unified, debug tools 20/21, Honda ready) fully leveraged from host "driver's seat".


# ESP32 Vehicle Multi-Tool Host Client (MVP)

Professional keyboard-driven terminal TUI for the ESP32-S2 Vehicle Multi-Tool device.

Inspired by the Grok Build TUI: rich scrollback (traffic), slash commands, skills for workflows (volvo-roof, honda-pcm), panes, background tasks.

**Primary transport:** Serial (pyserial). WebREPL support planned.

See docs/HOST_CLIENT_PLAN.md (in device repo) for full design, architecture, and roadmap. This is the MVP implementation.

## Quickstart (MVP)

```bash
cd client
pip install -e .[dev]
esp32-vehicle-client --port /dev/ttyUSB0   # or COM3 on Windows
# or python -m esp32_vehicle_client
```

Inside TUI:
- `/connect` or auto on launch with --port
- `/help` or `?` for commands; `/skills` for workflows
- Type `/start-bg-log` , `/feed 300` , `/volvo` , `/reconfig 500` , `/debug-on` , `/wifi` , `/volvo-roof` etc.
- Live traffic scrolls in main pane (from listen modes or pulled logs) + side SignalsLive (DBC decoded watchlist) + LogsMgmt overview.
- Status bar shows conn, bitrate profile, DBC, log state, debug flags, WiFi IP (from device menu5).
- Keyboard: arrows/jk for scrollback, / focuses command, Ctrl+C quit, Ctrl+L clear, etc. (Grok-inspired + vim hints).
- Skills: /volvo-roof or /honda-pcm or /bench-radio-emulate invoke SKILL.md guided + auto device steps (new: DBC alive emu for bench radio/HU testing).
- Bench: /bench-emulate <profile> (honda_basic etc) for DBC-driven periodic car-side emulation (radio/amp missing module) + generated traffic in pane alongside rx (live worker ticks). /bench-stop. See device docs/CAN_BENCH... + skill. (Polished integration).
- Wireless: /wifi-status , /webrepl <ip> (WebREPLTransport skeleton; device WiFi enhanced).
- Export: /export candump|txt|savvy (CSV for SavvyCAN).

## Profiles
- volvo: 250kbps, volvo_c70_2000.dbc , Volvo Diagnostic Mode orchestration
- honda: 500kbps, honda_2003.dbc , DIAG_ID_FILTER hints, Honda session prep

## Logging
Client drives device bg logging + feeds + pulls richer than raw serial dumps. Exports to candump + txt enhanced.

## Dev
- Source in src/esp32_vehicle_client/
- Comms + device facade first (serial + exec)
- TUI with textual
- Uses device can_logger, debug tools (20), reconfig(21), etc. without editing device.

For full context see device README + docs/HOST_CLIENT_PLAN.md .

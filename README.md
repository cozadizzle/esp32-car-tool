# ESP32 Vehicle Multi-Tool

A portable, menu-driven diagnostic and reverse engineering tool for vehicles — inspired by the Flipper Zero, but focused on CAN bus, K-line, and vehicle ECUs.

**Current working name:** "ESP32 Car Tool" / "Vehicle Flipper"

**Documentation Hub**: Start here for handoff, usage, or development. See `docs/` for detailed guides (LOGGING_GUIDE.md, REVERSE_ENGINEERING.md, BENCH_TESTING_GUIDE.md, HOST_CLIENT_PLAN.md, CAN_BENCH_TESTING_PLAN.md, etc.). Full project docs emphasize wireless-first workflows, host TUI client (Grok Build TUI-inspired with skills/slash/panes), and bench testing/emulation.

## Hardware

- **MCU**: ESP32-S2 Mini
- **CAN Controller**: MCP2515 (via SPI) — see the standalone library: https://github.com/cozadizzle/micropython-mcp2515
  - Wiring (ESP32-S2): SCK=18, MOSI=11, MISO=9, CS=5 (SPI bus 1)
- **K-line**: UART1 (TX=17, RX=16) at 10400 baud with 5-baud wakeup support
- **Interface**: USB serial (Thonny, primary for setup). Wireless: robust WiFi STA + secure WebREPL (improved 2026-06: full menu 5 for scan/connect/passwords/multi-net/AUTO, detailed IP/MAC/RSSI status in menu 5/7, boot auto, host client ready via ws://). ESP32-S2: WiFi only (no native BT/BLE - see HARDWARE.md for alternatives like external modules or S3 boards).
- **Future**: Battery powered + physical buttons + small display planned.

## Goals

- Lower the barrier to vehicle reverse engineering and diagnostics.
- Be genuinely useful for real problems (e.g. diagnosing a 2001 Volvo C70 convertible top that won't move).
- Support both **live interaction** and **offline analysis** (strong logging + DBC decoding).
- Eventually support:
  - UDS over CAN
  - Module spoofing / gateway behavior
  - Firmware extraction
  - Bench testing ECUs
  - Direct CAN H/L tapping (not just OBD)
- Be open source and easy to replicate.

## Current Features (as of 2026-06+)

### Core
- Interactive colored menu over serial (options 1-21 + 0, plus new 22 for bench tools)
- MCP2515 CAN driver (send/receive + status + basic error recovery, polled SPI; recent receive fixes for reliable visibility)
- K-line / KWP2000 driver (5-baud wakeup, recv frames, Volvo CEM relay, tester_present)
- **K-line Listen/Monitor mode** (option 19) with unified logger integration
- DBC parsing + live/minimal signal decoding (CM_ comments preserved, Intel/Motorola, robust)
- **Wireless-first (2026-06)**: Full WiFi menu (option 5: scan with RSSI/auth, connect with password, multi-network save, status, WebREPL launch). Improved WebREPL security (webrepl_setup), auto-connect options, boot integration, machine-friendly status dicts for host client. See HARDWARE.md for setup and BT limitations (S2 is WiFi-only).

### Logging (Core Strength)
- Live + **Background logging** (no terminal flood; menu shows [LOG])
- "Feed logger" quick poll (option 17) for background use
- **Unified CAN + K-line logging** in same session (`log_kline`, `add_note`)
- `id_filter` support + notes on start
- Logs to internal flash `/logs/` ; list + dump over serial
- Smart `gc_collect(threshold_kb, force)` during heavy ops

### Bench Testing & Emulation (New 2026-06 direction)
- Menu 22 "Bench CAN Tools" (BENCH ONLY): Periodic "alive"/presence sender for module emulation (e.g., radio/amp present so isolated aftermarket HU behaves as in-car). Capture-replay from logs (timed sends with safety confirms).
- See `docs/CAN_BENCH_TESTING_PLAN.md` (research on aftermarket CAN decoders like iDatalink/PAC/Metra for SWC/climate/amp; spoofing/gateway techniques; phased plan).
- Host client integration for richer sim control, "what-if" mods, and profiles (e.g., bench-radio-emulate skills).

### Advanced Protocol Modules
- **ISO-TP** (isotp.py): Full SF/FF/CF/FC, extended addressing, 29-bit, accurate STmin, buffer reuse, error recovery. Optional in Honda diag.
- **Honda Diagnostics** (honda_diagnostics.py): Complete services in priority order (security first):
  - 0x27 SecurityAccess (0x01 algo + HondaSecurity key DB + load from text)
  - 0x3E TesterPresent + keep-alive
  - 0x23/0x3D Read/WriteMemoryByAddress (SH705x formats, 0x78 retry)
  - 0x10/0x11 Session + ECUReset
  - 0x1A/0x22 Read DID (legacy+UDS), 0x2E Write DID, 0x31 RoutineControl
  - State tracking, NRC handling, logger hooks, gc helpers
  - (Not yet in main menu; use via import + example at bottom of file; host client has exec hooks)

### DBC Support
- Volvo C70 2000: ConvertibleTopStatus/Conditions/Diagnostics (0x2A0-0x2A3), RoofState bits, fault codes, command 0x2A1 notes
- Honda 2003 CR-V AWD: RealTimeAWD (0x280/281), CVT solenoids/ATF, HVAC, SecurityStatus, VehicleConditions + more
- Subaru Forester 2016 starter
- Parser surfaces CM_ comments per message/signal

### Vehicle-Specific Tools
- **Volvo Diagnostic Mode** (option 8): K-line wakeup + CEM relay (84 40 13 B2 F0 03 7C) + CAN listen @250kbps **with automatic tester_present keep-alive** to hold relay open
- Honda diag foundation ready for PCM unlock / memory / fuel map work (needs real keys; host client supports)

### Host TUI Client (client/ — recommended for serious work)
- Textual-based rich terminal UI (Grok Build TUI-inspired: skills for repeatable workflows like volvo-roof/honda-pcm/bench-emulate, slash commands, panes for traffic/signals/logs, keyboard nav).
- Drives device via serial or WebREPL (wireless support).
- Logging control, debug tool integration, export (candump/SavvyCAN), profiles, live decode.
- See `docs/HOST_CLIENT_PLAN.md`, client/README.md, and `client/` for setup (pip install -e .).
- Complements device (device = embedded core; client = power/user experience).

### Connectivity + ESP32
- WiFi STA + WebREPL (option 9; enhanced for wireless-first)
- Manual "Force garbage collection" (option 18) + auto in logger/Honda after heavy work
- ESP status (flash, RAM, temp, WiFi) option 7
- Recent: Full wireless menu, auto options, host client integration.

### Logging (Core Strength)
- Live + **Background logging** (no terminal flood; menu shows [LOG])
- "Feed logger" quick poll (option 17) for background use
- **Unified CAN + K-line logging** in same session (`log_kline`, `add_note`)
- `id_filter` support + notes on start
- Logs to internal flash `/logs/` ; list + dump over serial
- Smart `gc_collect(threshold_kb, force)` during heavy ops

### Advanced Protocol Modules
- **ISO-TP** (isotp.py): Full SF/FF/CF/FC, extended addressing, 29-bit, accurate STmin, buffer reuse, error recovery. Optional in Honda diag.
- **Honda Diagnostics** (honda_diagnostics.py): Complete services in priority order (security first):
  - 0x27 SecurityAccess (0x01 algo + HondaSecurity key DB + load from text)
  - 0x3E TesterPresent + keep-alive
  - 0x23/0x3D Read/WriteMemoryByAddress (SH705x formats, 0x78 retry)
  - 0x10/0x11 Session + ECUReset
  - 0x1A/0x22 Read DID (legacy+UDS), 0x2E Write DID, 0x31 RoutineControl
  - State tracking, NRC handling, logger hooks, gc helpers
  - (Not yet in main menu; use via import + example at bottom of file)

### DBC Support
- Volvo C70 2000: ConvertibleTopStatus/Conditions/Diagnostics (0x2A0-0x2A3), RoofState bits, fault codes, command 0x2A1 notes
- Honda 2003 CR-V AWD: RealTimeAWD (0x280/281), CVT solenoids/ATF, HVAC, SecurityStatus, VehicleConditions + more
- Subaru Forester 2016 starter
- Parser surfaces CM_ comments per message/signal

### Vehicle-Specific Tools
- **Volvo Diagnostic Mode** (option 8): K-line wakeup + CEM relay (84 40 13 B2 F0 03 7C) + CAN listen @250kbps **with automatic tester_present keep-alive** to hold relay open
- Honda diag foundation ready for PCM unlock / memory / fuel map work (needs real keys)

### Connectivity + ESP32
- **WiFi + WebREPL (wireless-first)**: Menu 5 (full WiFi Menu: scan w/ wlan.scan() + RSSI bars + security types, pw connect (serial visible noted), save to wifi_config (multi NETWORKS + primary), manage saved, disconnect, full_status dicts (machine-friendly: connected/ip/mac/rssi/essid for host TUI), WebREPL launch + post-connect offers). Menu 9 (Start WebREPL with security guidance + host notes). AUTO_CONNECT in wifi_config + boot.py support. one-time `import webrepl_setup` for password (was none). Prints ws://IP:8266/ + client instructions. mDNS hints. See HARDWARE.md "Wireless" + "Bluetooth" sections. Supports future host TUI WebREPL transport (docs/HOST_CLIENT_PLAN.md). Bench friendly (no car).
- Manual "Force garbage collection" (option 18) + auto in logger/Honda after heavy work
- ESP status (flash, RAM, temp, WiFi + wireless details) option 7
- Note: S2 has no Bluetooth hardware; WiFi/WebREPL prioritized. ESP-NOW / external BLE module / S3 board are documented paths.

## Project Structure

```
esp32-car-tool/
├── main.py                 # Main menu + orchestration (1-22 options; wireless menu 5, bench 22)
├── can_logger.py           # Logging (background, decode, unified K-line via log_kline, id_filter, notes, gc; + bench replay)
├── kline.py                # K-line driver (wakeup, relay, tester_present, listen with logger hook)
├── honda_diagnostics.py    # Honda UDS/KWP session (0x27 security + memory + full services; isotp optional)
├── isotp.py                # ISO-TP transport (multi-frame UDS support, hardened for ESP32)
├── dbc_engine.py           # DBC parser/decoder (comments, minimal decode, @0/@1)
├── dbc/                    # Vehicle DBCs (volvo_c70_2000, honda_2003, honda_2006_kseries, subaru_forester_2016_2.5)
├── wifi.py / wifi_config.py # Wireless (scan/connect/save/status; multi-net, AUTO, WebREPL ready)
├── send_can.py             # Send + bench periodic/alive sender (menu 22 integration)
├── bench_can_sim.py        # (Planned/partial) Bench emulation helpers
├── boot.py                 # Boot with optional auto WiFi/WebREPL
├── test_volvo_*.py         # Minimal test scripts
├── client/                 # Host TUI client (Textual; see client/README.md)
│   ├── src/esp32_vehicle_client/  # Comms, TUI panes, skills, models, export
│   └── skills/             # Grok-style SKILL.md (volvo-roof, honda-pcm, bench-*)
├── docs/                   # Detailed guides + research + plans
│   ├── LOGGING_GUIDE.md
│   ├── REVERSE_ENGINEERING.md
│   ├── BENCH_TESTING_GUIDE.md   # (New) Bench emulation workflows
│   ├── HOST_CLIENT_PLAN.md
│   ├── CAN_BENCH_TESTING_PLAN.md
│   └── 2003_Honda_CRV_PCM_Research.md
├── README.md
├── ROADMAP.md
├── STATUS.md
├── ARCHITECTURE.md
├── HARDWARE.md
└── example_ecus_keys.txt
```

See `docs/` for the full set of guides (start with BENCH_TESTING_GUIDE.md for new emulation features, LOGGING_GUIDE.md for core workflow, HOST_CLIENT_PLAN.md for the TUI client).

## Current Status (Handoff Prep)

- **Usable for RE work today**: Excellent background + unified logging, DBC decode, Volvo relay+keep-alive mode, K-line monitor, smart GC on ESP32-S2.
- **Bench emulation (new)**: DBC-driven alive emulator (menu 22 profiles "honda_basic" etc for missing module/radio/amp present via periodic status from DBC; host /bench-emulate + worker for control + traffic pane monitoring). BENCH ONLY, logging notes, loopback friendly. See docs/CAN_BENCH_TESTING_PLAN.md. (Polish: full TUI integration + host profiles).
- **K-line**: Works (5-baud, relay activation, tester keep-alive, listen). On real OBDII connector + DIY resistor divider (~1.9V RX) + 2N2222A NPN TX hack. Sparse '02' bytes observed (real status-like, not echo).
- **CAN**: Driver solid. **0 frames seen on OBD** even with engine running + "100% gold" wiring + relay active on Volvo (and Honda tests). Suspect OBD harness CAN H/L continuity or relay not fully exposing bus. **CEM direct tap (white/green B7/B8)** recommended for reliable Volvo HS-CAN @250kbps.
- **Honda diagnostics**: Full module implemented (security algo 1st, tester, mem R/W with SH705x notes, more services). Ready to use from Python. **Not yet exposed as menu option**.
- **ISO-TP**: Implemented and optional in Honda session (for multi-frame memory reads etc.).
- Code: main.py still large; good module separation on protocols/logging/DBC. Internal flash `/logs/` only (no SD yet).
- No physical UI / battery / enclosure yet.
- **Strong docs** for continuity across AI sessions (this is the handoff point).

## Next Priorities (see ROADMAP.md)

See `ROADMAP.md` for the current development plan.

## Getting Started (Development)

1. Open the folder in Thonny (or rshell/ampy/mpremote).
2. The MCP2515 driver is now a separate reusable library: https://github.com/cozadizzle/micropython-mcp2515
   Install with `mip install github:cozadizzle/micropython-mcp2515` (or copy the mcp2515/ folder).
   Then upload the rest of the project files (+ dbc/) to the ESP32 (avoid __pycache__).
3. Connect via serial (115200 or Thonny default) for initial setup.
4. **First-time wireless setup (recommended for host client use)**:
   - Edit `wifi_config.py` with your SSID/PASS (and optionally AUTO_CONNECT=True).
   - Over serial: `import webrepl_setup` → E (enable) + set strong password. (Creates webrepl_cfg.py.)
   - Menu 5: Full WiFi Menu (scan/connect/pw/save/manage/status + WebREPL offer). Note IP from status. Supports multiple saved nets.
   - Menu 9: Start WebREPL (now warns if no pw; shows ws://IP:8266/).
   - Connect from browser: http://micropython.org/webrepl/ (ws://IP:8266/ + pw). Or use (future) host TUI client.
5. Menu overview (key ones):
   - 4: Load DBC (volvo or honda recommended)
   - 5: WiFi Menu (scan / connect / saved networks / status / WebREPL; primary wireless hub; shows IP/MAC/RSSI + machine dicts)
   - 8: Volvo Diagnostic Mode (K-line relay + keep-alive CAN listen @250k)
   - 9: Start WebREPL (secure)
   - 15/16: Background logging (raw or DBC-decoded)
   - 17: Feed logger (spam while background active)
   - 19: K-line Listen (unified with active CAN logger if running)
   - 18: Force GC (or it happens automatically in logger/Honda)
   - 10/11/12/13/14: Live logging + stop/list/dump
   - 7: ESP Status (now includes wireless details)
   - For Honda deep work: `import honda_diagnostics` (see file bottom + docs/2003_Honda_CRV_PCM_Research.md). Needs real ECU keys for 0x27 unlock.
6. Always tie OBD grounds 4+5. Prefer pin 5 clean ref. Use proper protection or your tested DIY K-line circuit. Remove MCP2515 termination jumper on car.
**Wireless-first**: With AUTO_CONNECT + webrepl_cfg, boot.py starts WiFi+WebREPL automatically. Use menu or REPL over wireless thereafter. See HARDWARE.md for full wireless + BT notes. Client (docs/HOST_CLIENT_PLAN.md) is the intended rich interface over this.

## Contributing / Replicating

This project is intended to be open and replicable. More documentation and hardware notes will be added as the design stabilizes.

---

## Starting a Fresh AI Session (Context Handoff)

This project is long-running and hits context limits. To bring a new agent up to speed quickly:

```bash
cd /home/nathan/esp32-car-tool   # or your clone / projects path
git status
git log --oneline -20
```

Then instruct the new agent:

"Read these immediately:
cat README.md docs/USER_GUIDE.md docs/DEVELOPER_GUIDE.md docs/BENCH_TESTING_GUIDE.md ARCHITECTURE.md STATUS.md HARDWARE.md ROADMAP.md docs/2003_Honda_CRV_PCM_Research.md docs/LOGGING_GUIDE.md docs/REVERSE_ENGINEERING.md docs/HOST_CLIENT_PLAN.md docs/CAN_BENCH_TESTING_PLAN.md
Then: git log --oneline -20 && git status && ls -1 && head -100 main.py"

Commit early and often. The .md files + git history are the primary continuity mechanism. New comprehensive guides (USER_GUIDE, DEVELOPER_GUIDE, BENCH_TESTING_GUIDE) + updated plans make handoff faster.

---

**Note**: This project was born out of real necessity (a stuck convertible top on a 2001 Volvo C70) and a long-standing desire to make vehicle software hacking more accessible. All major wiring, protocol, and research decisions are documented for replication and future sessions.
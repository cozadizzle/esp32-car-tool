# ESP32 Vehicle Multi-Tool

A portable, menu-driven diagnostic and reverse engineering tool for vehicles — inspired by the Flipper Zero, but focused on CAN bus, K-line, and vehicle ECUs.

**Current working name:** "ESP32 Car Tool" / "Vehicle Flipper"

## Hardware

- **MCU**: ESP32-S2 Mini
- **CAN Controller**: MCP2515 (via SPI)
  - SCK = 18, MOSI = 11, MISO = 9, CS = 5
- **K-line**: UART1 (TX=17, RX=16) at 10400 baud with 5-baud wakeup support
- **Interface**: Currently used via USB serial (Thonny). WiFi + WebREPL supported for wireless use.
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

## Current Features (as of 2026-06 handoff prep)

### Core
- Interactive colored menu over serial (options 1-19 + 0)
- MCP2515 CAN driver (send/receive + status + basic error recovery, polled SPI)
- K-line / KWP2000 driver (5-baud wakeup, recv frames, Volvo CEM relay, tester_present)
- **K-line Listen/Monitor mode** (option 19) with unified logger integration
- DBC parsing + live/minimal signal decoding (CM_ comments preserved, Intel/Motorola, robust)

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
- WiFi STA + WebREPL (option 9)
- Manual "Force garbage collection" (option 18) + auto in logger/Honda after heavy work
- ESP status (flash, RAM, temp, WiFi) option 7

## Project Structure

```
esp32-car-tool/
├── main.py                 # Main menu + orchestration (still fairly monolithic)
├── can_logger.py           # Logging (background, decode, unified K-line via log_kline, id_filter, notes, gc)
├── kline.py                # K-line driver (wakeup, relay, tester_present, listen with logger hook)
├── honda_diagnostics.py    # Honda UDS/KWP session (0x27 security + memory + full services; isotp optional)
├── isotp.py                # ISO-TP transport (multi-frame UDS support, hardened for ESP32)
├── dbc_engine.py           # DBC parser/decoder (comments, minimal decode path)
├── dbc/                    # Vehicle DBCs (volvo_c70_2000, honda_2003, honda_2006_kseries, subaru_forester_2016_2.5)
├── mcp2515/                # Consolidated MCP2515 driver (SPI polled)
├── wifi.py / wifi_config.py
├── send_can.py
├── boot.py
├── test_volvo_*.py         # Minimal test scripts
└── docs/                   # Detailed guides + research + example_ecus_keys.txt
```

## Current Status (Handoff Prep)

- **Usable for RE work today**: Excellent background + unified logging, DBC decode, Volvo relay+keep-alive mode, K-line monitor, smart GC on ESP32-S2.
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
2. Upload/sync all .py + dbc/ + docs/ to ESP32-S2 Mini (avoid __pycache__).
3. Connect via serial (115200 or Thonny default).
4. Menu overview (key ones):
   - 4: Load DBC (volvo or honda recommended)
   - 8: Volvo Diagnostic Mode (K-line relay + keep-alive CAN listen @250k)
   - 15/16: Background logging (raw or DBC-decoded)
   - 17: Feed logger (spam while background active)
   - 19: K-line Listen (unified with active CAN logger if running)
   - 18: Force GC (or it happens automatically in logger/Honda)
   - 10/11/12/13/14: Live logging + stop/list/dump
   - For Honda deep work: `import honda_diagnostics` (see file bottom + docs/2003_Honda_CRV_PCM_Research.md). Needs real ECU keys for 0x27 unlock.
5. Always tie OBD grounds 4+5. Prefer pin 5 clean ref. Use proper protection or your tested DIY K-line circuit. Remove MCP2515 termination jumper on car.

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
cat README.md ARCHITECTURE.md STATUS.md HARDWARE.md ROADMAP.md docs/2003_Honda_CRV_PCM_Research.md docs/LOGGING_GUIDE.md docs/REVERSE_ENGINEERING.md
Then: git log --oneline -20 && git status && ls -1 && head -100 main.py"

Commit early and often. The .md files + git history are the primary continuity mechanism.

---

**Note**: This project was born out of real necessity (a stuck convertible top on a 2001 Volvo C70) and a long-standing desire to make vehicle software hacking more accessible. All major wiring, protocol, and research decisions are documented for replication and future sessions.
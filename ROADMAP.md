# Development Roadmap

This document outlines the current and planned direction for the ESP32 Vehicle Multi-Tool.

## Guiding Principles

- Prioritize **real diagnostic value** over flashy features.
- Strong logging and reverse engineering tools first (this is how we learn the cars).
- Keep the device usable even in early stages.
- Design for eventual physical product / replication (clean code, safety, documentation).

---

## Phase 0 — Foundation (Largely Complete)

- Basic CAN + K-line hardware support (MCP2515 + UART1 + 5-baud)
- Menu system (19 options)
- DBC parsing + decoding improvements (comments, minimal path)
- Volvo C70 roof-focused DBC (detailed states/conditions/faults)
- Honda CR-V AWD-focused DBC + 2006 kseries + Subaru starter
- **Advanced logging** (live + background + decoded + **unified K-line** + id_filter + notes + gc)
- **K-line listen mode** (option 19) with logger integration
- **ISO-TP** full implementation (for UDS multi-frame)
- **Honda diagnostics module** (0x27 security algo + tester + mem R/W + services per 1-4 order + state + isotp opt + gc + logger hooks)
- Volvo Diagnostic Mode with automatic K-line keep-alive while CAN listening @250kbps
- Smart GC helpers + manual menu option
- WiFi + WebREPL

**Status**: Foundation solid. Handoff docs complete. Some integration (Honda in menu) pending. Real bus visibility on OBD is the current practical blocker.

---

## Phase 1 — Reverse Engineering Power Tools (Current Priority)

Goal: Make it dramatically easier to understand real vehicles.

### 1.1 Logging & Analysis (Partially Done)
- [x] Background logging + feed + unified K-line
- [x] id_filter + notes + gc during logging
- [ ] Improve log format (absolute timestamps, structured)
- [ ] Export to SavvyCAN / python-can / candump / Wireshark formats
- [ ] Log replay on device
- [ ] On-device filter/search

### 1.2 Better CAN / Bus Interaction
- [ ] Safe message injection (confirmations + limits)
- [ ] Simple fuzzer / periodic sender
- [ ] Gateway / simulator modes

### 1.3 Protocol Support (Honda foundation done; menu + full UDS pending)
- [x] ISO-TP transport (isotp.py)
- [x] HondaDiagnosticSession with 0x27/0x23/0x3E/etc. + security key DB (see honda_diagnostics.py)
- [ ] Wire Honda + isotp flows into main menu (high value next)
- [ ] Full UDS stack + more KWP2000 generalization
- [ ] OBD-II PID + manufacturer PIDs helper
- [ ] Capture real Honda diagnostic sessions for key discovery + more DIDs/routines

---

## Phase 2 — Vehicle-Specific Depth

- Deep reverse engineering work on the two target vehicles:
  - Volvo C70 Convertible Top Module (K-line + CAN)
  - Honda CR-V Real Time AWD system
- Build custom tools / scripts for each car based on what we learn from logging.

---

## Phase 3 — Physical Device

- Add microSD card support (critical for serious logging)
- Physical buttons + small OLED or TFT display
- Battery power + enclosure
- Standalone operation without a laptop

---

## Phase 4 — Advanced Features

- ECU spoofing / impersonation
- Firmware dumping / flashing support
- Scripting engine (run small Python-like scripts on the device)
- Module discovery / VIN reading / security access helpers
- Multi-bus support (if hardware allows)

---

## Phase 5 — Polish & Release

- Proper project structure / package layout
- Documentation for replication
- Safety warnings and interlocks for dangerous operations
- Open source release + community guidelines
- (Stretch) Small-scale hardware production / kits

---

## Current Focus (2026-06 Handoff)

We are in **late Phase 0 / early Phase 1** with excellent foundation + docs for long-term AI-assisted development.

**Post-handoff immediate priorities** (for the next session/agent):

1. **Solve CAN visibility** on the actual OBD connector (test continuity on pins 6/14; try direct CEM tap on Volvo white/green twisted pair B7/B8). *Driver receive logic (RXM/BUKT + CANINTF polling) + full debug instrumentation (menu 20, DEBUG_CAN_RECEIVE, dump_raw_can_status, debug_can_receive, enable_debug_recv) now in place from the 2026-06 "no signal" investigation.* Use them aggressively with Volvo mode (8) + K-line listen (19) + bg logging. This unblocks real powertrain logging on both target cars.
2. **Integrate Honda diagnostics** into the menu (new option or submenu) so the full 0x27+memory flows are one keystroke away. Use isotp when multi-frame needed.
3. **Capture real data aggressively** using bg logging (15/16) + feed (17) + K-line listen (19) + Volvo mode (8) + id_filter for diag traffic. Use on both cars (engine running, roof commands, AWD events). Feed discoveries back into DBCs and Honda key research.
4. Add SD card support (biggest practical upgrade).
5. Obtain/capture real Honda 0x27 keys for the 2003 CR-V (or close cal) so memory reads can begin.

**Handoff note**: All context for a new agent lives in the top-level .md files + docs/ + git log. See README "Starting a Fresh AI Session".

See `ARCHITECTURE.md` for organization and `STATUS.md` for exact working/broken state.
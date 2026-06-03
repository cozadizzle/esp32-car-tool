# Current Project Status

**Last Updated:** 2026-06-03 (pre-handoff / context reset prep)

This is a living document of what is currently working, broken, or in progress.

**See README.md "Starting a Fresh AI Session" section for how to hand off to a new agent.**

---

## What's Working Well

### Core Features
- **CAN Communication** — MCP2515 driver solid (250kbps default for Volvo HS, configurable). Send/recv + status reliable.
- **K-line** — Full: 5-baud wakeup, `activate_diagnostic_relay`, `tester_present`, framed recv, passive listen mode (option 19). Integrates with unified logger.
- **DBC System** — Robust parser (comments via CM_, Motorola/Intel, minimal decode path for speed). Volvo roof + Honda AWD/CVT detailed.
- **Logging System** (highest value subsystem):
  - Live + **background** (15/16) with [LOG] indicator
  - Feed (17) for low-output collection
  - **Unified**: CAN frames + `log_kline()` + `add_note()` in one session
  - `id_filter`, vehicle/notes on start, human text format with rel ms
  - Smart `gc_collect(threshold_kb, force)` 
  - List/dump over serial to /logs/ on flash
- **GC on ESP32** — Manual option 18 + auto after fragmentation-heavy ops (large logs, mem dumps, isotp). Threshold-aware to avoid thrash.

### Protocol Modules (Standalone + Ready)
- **ISO-TP** (isotp.py) — Complete (SF/FF/CF/FC, extended addr, 29-bit, precise STmin us/ms, WAIT swallow, buffer reuse, error recovery, logger hook). Hardened for ESP32.
- **HondaDiagnosticSession** (honda_diagnostics.py) — Services implemented in user 1-4 order + expansions:
  1. 0x27 SecurityAccess (real multiplicative-modular + XOR algo from research + HondaSecurity key DB + load_keys_from_text matching ECUS_KEYS format)
  2. 0x3E TesterPresent + keep_alive / keep_session_alive
  3. 0x23 ReadMemoryByAddress (3+1 / 4+2 SH705x formats + 0x78 retry) + Write stub (dangerous, guarded)
  4. + 0x10/11 (session/reset), 0x1A/0x22 DID read (legacy+UDS), 0x2E write DID, 0x31 Routine, full state/NRC/gc/logger integration
  - Optional isotp for multi-frame. DIAG_ID_FILTER ready for can_logger.
  - Example usage at end of file. Not wired to menu yet.

### Vehicle-Specific Work
- **Volvo C70** — DBC excellent for roof (0x2A0 RoofState 4-bit + faults, 0x2A2/2A3 conditions/diag). Diagnostic Mode (opt 8) does K-line relay + **auto tester_present keep-alive while CAN listening @250kbps**.
- **Honda CR-V 2003 AWD** — DBC strong on RealTimeAWD, CVT, powertrain. Honda diag module targets exactly the PCM unlock / memory / fuel map path (K24A1 SH705x).
- Subaru starter DBC exists.

### Usability
- Menu 1-19 complete and colored. Background + feed workflow is practical.
- WebREPL + WiFi supported.
- ESP status (RAM/flash/temp) + force GC in menu.

---

## What's Broken or Weak

### Code Quality & Structure
- `main.py` still fairly large (~520 lines). Honda diag / isotp not yet exposed in interactive menu (use `from honda_diagnostics import ...` directly for now).
- Limited tests. Some bare excepts remain.
- Refactor into core/ modes/ etc. is future work.

### Hardware / Bus Visibility (Highest Pain Point Right Now)
- **0 CAN frames on OBD** in real car tests (Volvo C70 engine running + relay activated + "100% gold" custom OBDII female connector wiring; same on Honda). 
  - Driver reports clean status, no TX errors when not sending.
  - Root likely: custom OBDII harness may have incomplete CAN H/L continuity, or Volvo CEM diagnostic relay + gateway not exposing full HS-CAN on OBD pins 6/14 without extra conditions.
  - **Workaround known**: Direct tap at CEM connector B (White B7 = CAN H, Green B8 = CAN L for HS 250kbps). Twisted pair required.
- **K-line**: Functional with DIY (series resistors ~1.9V on RX to GPIO16, 2N2222A NPN on TX from GPIO17). Sparse '02' bytes seen on both cars (appears to be real low-volume status traffic post-relay, not internal noise/echo — confirmed by tests).
- **No SD card** — Internal flash is the #1 practical limiter for long sessions. /logs/ fills.
- No buttons/display/battery/enclosure.
- **DIY K-line risks**: No TVS/spike protection. Car electrical is harsh. Upgrade to real transceiver (L9637 etc.) recommended before long or critical work.

### Safety & Risk
- Minimal guardrails on send paths or diagnostic writes (Honda write_memory stub refuses + warns; still dangerous if implemented).
- No interlocks for roof/brake/engine/security modules.

### Protocol & Advanced Features
- Honda module is feature-rich but **not in main menu** yet.
- No full UDS stack, no replay, limited injection (basic send_can only).
- K-line generalized but still Volvo-heavy in practice.
- No automated ECU discovery / VIN / broad security helpers beyond HondaSecurity.

### Documentation & Onboarding
- Docs are now **excellent** (this handoff prep round completed them). Use them.
- Still no formal contributor guide (open source intent remains).

---

## In Progress / Recent Focus

- **Documentation for context handoff** (this session's primary task — README/STATUS/HARDWARE/ROADMAP + guides all refreshed).
- Strong RE tooling: unified CAN+K-line logging, K-line listen mode, smart GC, ISO-TP, Honda diag module (security+mem first).
- Real car testing (Volvo roof + Honda 2003 CR-V) with user's actual OBDII connector + DIY K-line circuit.
- DBC refinement from captures (Volvo roof states very detailed now).

---

## Open Questions / Decisions Needed

1. **CAN on OBD** — Why 0 frames? Confirm user's OBD harness pins for 6/14 continuity vs. need for CEM white/green tap (highest current blocker for Volvo/Honda powertrain RE).
2. **Storage** — microSD support is still the biggest QoL gap for serious logging.
3. **Honda keys** — Real 0x27 seed/key pairs (or full ECUS_KEYS for 37820-PPA-xxx) needed before memory dump / fuel map work. Capture from working tool or obtain dump.
4. **Menu integration** — Wire honda_diagnostics + isotp flows into main menu (or a "Honda PCM" submenu).
5. **Safety** — Interlocks + confirmations before any write/inject/spoof (especially roof module, PCM).
6. **Physical device** — Display/buttons/battery/SD path.
7. **Multi-session AI dev** — Docs + git + explicit handoff instructions (README) are the current solution. This update is part of that.

---

## Immediate Next Steps (Recommended)

See `ROADMAP.md`. For post-handoff:

- Get CAN visibility (test CEM tap on Volvo; verify OBD connector pinout on 6/14).
- Integrate Honda diag (with isotp) into menu. Add "Honda PCM Diagnostics" option.
- Capture real K-line + CAN traffic (use bg log + kline listen + id_filter=DIAG_ID_FILTER) on both cars with engine running / roof commands / etc. Refine DBCs + discover more Honda DIDs/routines.
- Add SD support.
- Obtain or capture real Honda ECU keys for 0x27.
- Improve log export (candump / SavvyCAN friendly) + replay.
- Add basic safety prompts before any invasive ops.

**For the next AI session**: Start by reading the key docs listed in README "Starting a Fresh AI Session". Then `git log` and explore the modules. The docs are deliberately written to let a new agent be productive in <5 minutes.

---

**Note**: This document should be updated whenever major features land or significant problems are discovered.
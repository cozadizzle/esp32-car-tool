# Current Project Status

**Last Updated:** 2026-06-07 (post sub-agents + docs push)  [Updated with full wireless menu 5 (scan/connect/passwords/multi-net), bench menu 22 + initial Phase 1 impl (periodic + replay in device, client /bench hooks), DBC-Driven "Missing Module" Alive Emulator fully implemented + polished (device profiles+load+bg+menu from DBCs, host facade+TUI /bench-emulate + worker + generated monitoring, skill, host profiles, docs). See docs/CAN_BENCH_TESTING_PLAN.md + updated ROADMAP. Feature complete per vision for aftermarket radio bench testing. ]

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
  1. 0x27 SecurityAccess (real multiplicative-modular + XOR algo from research + HondaSecurity key DB + load from text matching ECUS_KEYS format)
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
- Menu 1-21 complete and colored. Background + feed workflow is practical.
- **Wireless (WiFi + WebREPL) enhanced for wireless-first + host client**: Menu 5= full "WiFi Menu (scan/connect/saved/status/WebREPL)" (wlan.scan() results w/ colored RSSI/signal bars + auth security types, pw prompt w/ visibility note, connect, save/remove to wifi_config.py for multi NETWORKS+primary, disconnect, full_status() returning machine-friendly dicts e.g. for host TUI parsers, post-connect save+WebREPL offers, toggle AUTO, error handling/colors). Menu 9 improved (cfg detection, pw warnings, ws://IP instructions, host TUI note). Header shows live IP. esp_status has wireless section. wifi.py robust (auto in init, full methods incl. scan/save/get_full_status_dict, mDNS stub). wifi_config + boot.py support AUTO_CONNECT + auto WebREPL + NETWORKS. Security: webrepl_setup guidance (no more default none). Prints host-ready info. (See HARDWARE.md new Wireless + Bluetooth sections.) Bench use: full WiFi flow no vehicle needed.
- ESP status (RAM/flash/temp + wireless) + force GC in menu.

---

## What's Broken or Weak

### Code Quality & Structure
- `main.py` still fairly large (~520 lines). Honda diag / isotp not yet exposed in interactive menu (use `from honda_diagnostics import ...` directly for now).
- Limited tests. Some bare excepts remain.
- Refactor into core/ modes/ etc. is future work.

### Hardware / Bus Visibility (Highest Pain Point Right Now)
- **0 CAN frames on OBD** in real car tests (Volvo C70 engine running + relay activated + "100% gold" custom OBDII female connector wiring; same on Honda). 
  - **Code-side root causes fixed (2026-06 session)**: MCP2515 driver never configured RXB0/RXB1 for receive-any (RXM=11 + BUKT rollover) in begin(); recv() polled the wrong register (RXB.CTRL FILHIT instead of CANINTF RX0IF/RX1IF) and cleared incorrectly. Recovery also failed to restore CNF + RX config. These were the primary reasons `can.recv()` always returned NOMESSAGE even if traffic was present at the transceiver. See mcp2515/__init__.py (begin/recv/check_and_recover) + constants (RX/INTF classes).
  - **New diagnostics added**: Menu 20 + DEBUG_CAN_RECEIVE flag + dump_raw_can_status() / debug_can_receive() + live instrumentation in all hot paths (can_listen, Volvo mode, feed, logging). REPL: `main.DEBUG_CAN_RECEIVE=True; main.dump_raw_can_status(main.can); main.debug_can_receive(main.can, 200)`. Driver also has `can.enable_debug_recv(True)`.
  - Remaining root is almost certainly hardware: custom OBDII harness CAN H/L (pins 6/14) continuity, or Volvo CEM diagnostic relay + gateway not exposing full HS-CAN on OBD without extra conditions.
  - **Workaround known**: Direct tap at CEM connector B (White B7 = CAN H, Green B8 = CAN L for HS 250kbps). Twisted pair required. Use the new debug tools + Volvo mode (8) + K-line listen (19) together to confirm when RXIF/RXB bits go high.
- **K-line**: Functional with DIY (series resistors ~1.9V on RX to GPIO16, 2N2222A NPN on TX from GPIO17). Sparse '02' bytes seen on both cars (appears to be real low-volume status traffic post-relay, not internal noise/echo — confirmed by tests). recv_kwp_frame + listen hardened (dual classic/nonstd framing, recv checksum _validate_frame, greedy/early-raw for sparse bytes, better notes in listen distinguishing "[raw bytes / sparse / partial (e.g. '02' status)]" vs parsed frames). See kline.py.
- **No SD card** — Internal flash is the #1 practical limiter for long sessions. /logs/ fills.
- No buttons/display/battery/enclosure.
- **DIY K-line risks**: No TVS/spike protection. Car electrical is harsh. Upgrade to real transceiver (L9637 etc.) recommended before long or critical work.
- **Wireless setup still requires initial serial**: Password (webrepl_setup) + first wifi_config edit best done over USB. (Thereafter wireless REPL ok; host client primary user path.)
- **No native Bluetooth on S2**: Confirmed hardware limitation (no radio). WiFi/WebREPL is the implemented wireless solution. External BLE UART / ESP-NOW / S3 board paths documented in HARDWARE.md (no code stubs added to avoid non-functional on current hardware).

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

- **"Why no signal" investigation complete (MCP2515 + K-line + diagnostics)**: Full split-agent work (MCP2515 RX config + INTF-based recv + recovery fix + debug hooks; main.py debug menu 20 + live INTF instrumentation in all receive paths + REPL helpers; kline recv_kwp_frame + _validate_frame + listen robustness). Code now has the tools to distinguish wiring/relay problems from driver bugs on the next car session.
- **Documentation for context handoff** (prior session) + this round of targeted fixes + debug visibility.
- Strong RE tooling: unified CAN+K-line logging, K-line listen mode, smart GC, ISO-TP, Honda diag module (security+mem first).
- Real car testing (Volvo roof + Honda 2003 CR-V) with user's actual OBDII connector + DIY K-line circuit.
- DBC refinement from captures (Volvo roof states very detailed now).

- **Host client planning (2026-06)**: Detailed plan created in `docs/HOST_CLIENT_PLAN.md`. ... (serial/WebREPL + ...).
- **Device wireless enhancements (2026-06)**: Made ESP32 side wireless-practical for the parallel host TUI client: WiFi/WebREPL prioritized (robust status, auto-connect, menu integration, boot support, security via webrepl_setup guidance + cfg detection). Full documentation of S2 BT limitation + alternatives (no native BLE REPL possible; WiFi-first + future paths). Changes support WebREPLTransport in client without breaking serial. Focused on practicality (IP visible, one-command wireless REPL, host notes printed).

---

## Open Questions / Decisions Needed

1. **CAN on OBD** — Why 0 frames? Confirm user's OBD harness pins for 6/14 continuity vs. need for CEM white/green tap (highest current blocker for Volvo/Honda powertrain RE).
2. **Storage** — microSD support is still the biggest QoL gap for serious logging.
3. **Honda keys** — Real 0x27 seed/key pairs (or full ECUS_KEYS for 37820-PPA-xxx) needed before memory dump / fuel map work. Capture from working tool or obtain dump.
4. **Menu integration** — Wire honda_diagnostics + isotp flows into main menu (or a "Honda PCM" submenu).
5. **Safety** — Interlocks + confirmations before any write/inject/spoof (especially roof module, PCM).
6. **Physical device** — Display/buttons/battery/SD path.
7. **Multi-session AI dev** — Docs + git + explicit handoff instructions (README) are the current solution. This update is part of that.
8. **Host client implementation** — See `docs/HOST_CLIENT_PLAN.md` for open questions (serial parsing robustness, host DBC strategy vs cantools, WebREPL depth, viz depth in MVP, packaging). Client will complement (not replace) device.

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

**Host client (new high-leverage path)**: Per `docs/HOST_CLIENT_PLAN.md`, the TUI client will provide the rich interface, export, skills/automation, and debug leverage that makes the above dramatically more productive than raw Thonny + manual copies. Start client MVP (connect + live traffic + logging control + basic export + debug surfacing) in parallel or as primary UX for RE work. Device remains the embedded protocol engine.

**For the next AI session**: Start by reading the key docs listed in README "Starting a Fresh AI Session". Then `git log` and explore the modules. The docs are deliberately written to let a new agent be productive in <5 minutes.

**Note on recent fixes (use these tools on-car)**: The MCP2515 driver now actually receives (RX buffers configured for any traffic + correct INTF-based polling). K-line parser now surfaces sparse/partial + validates frames. New debug surface in main (menu 20 or REPL DEBUG_CAN_RECEIVE + helpers) + driver debug_recv let you watch CANINTF/RXB bits live during relay/traffic. Update this section after your next hardware session with what the bits showed.

**Host client note**: Use the client (once implemented) + device's debug tools together during captures. The plan details exact integration points. Device wireless improvements (WebREPL robustness, status, auto, security guidance, IP printing) directly enable the "WebREPL future" transport + wireless-rich UX in the TUI client (serial remains for bootstrap). Client is still recommended UX even with wireless device.

---

**Note**: This document should be updated whenever major features land or significant problems are discovered.

See `docs/HOST_CLIENT_PLAN.md` for the detailed design of the recommended computer-side terminal client (TUI with Grok-TUI-inspired UX for live views, skills, agentic workflows, and export). It directly addresses many current weaknesses in usability, visualization, log management, and automation while leveraging every strength of the on-device code.
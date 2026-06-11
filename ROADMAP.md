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

---

## Host Client (New — 2026-06+)

A full computer-side terminal TUI client is planned to dramatically improve the UX for serious reverse engineering and diagnostics work. It turns the device's excellent low-level capabilities (unified logging, Honda module, debug tools, DBCs) into a professional workstation experience.

See `docs/HOST_CLIENT_PLAN.md` (detailed implementation plan, architecture, features mapped to this roadmap, UI inspired by rich keyboard TUIs with scrollback/command/skills/agentic capabilities, suggested file structure, tech stack using Textual + Rich + pyserial, phased MVP-first roadmap).

Key benefits (directly addressing current pains and Phase 1 items):
- Rich live traffic views + decoded signal dashboards (vs. raw serial spam or none).
- Seamless log streaming/pull + one-command export to SavvyCAN / python-can / candump (solves 1.1 export gap).
- Skills system for repeatable vehicle workflows (e.g. volvo-roof: auto relay+keep-alive+unified bg log + notes + DBC + export; honda-pcm: 500kbps profile + DIAG_ID_FILTER + full HondaDiagnosticSession orchestration with host key files).
- Full integration of recent debug tools (menu 20 / reconfigure_can / DEBUG_CAN_RECEIVE) surfaced automatically or via /debug commands.
- Background capture tasks + analysis "subagents" + plan-mode for complex RE sessions.
- Unified interface (serial primary; WebREPL future) with slash commands, keyboard nav (vim-friendly), theming, profiles.
- Honda diagnostics fully usable from host UI (no longer REPL-only).

The client complements the device (does not replace on-device code) and is the recommended path for capture + analysis. Device remains the portable embedded core. Implementation will feed improvements back (e.g. structured log formats, more menu options if needed).

**Status**: Plan complete (exploration + design done in plan mode). Ready for implementation.

**Future client enhancement (recorded as idea, not started):** Dynamic OpenDBC (commaai/opendbc) integration on host. Client fetches/browses/downloads community DBCs on-demand (picker by vehicle), user selects per-session. Device gains a lightweight "raw pipe / openDBC mode" (no on-device decode, just efficient raw CAN/K-line streaming). All heavy DBC parsing, rich signals, merging with local customs stays on the powerful host client. Keeps ESP RAM/CPU lean. See details + TODO in `docs/HOST_CLIENT_PLAN.md` (search for "OpenDBC integration"). Complements current host-side DBC port and profiles.

---

**Note**: This document should be updated whenever major features land or significant problems are discovered. Host client plan lives alongside it for the full picture. Comprehensive guides now in `docs/` (USER_GUIDE.md, BENCH_TESTING_GUIDE.md, etc.) for usage and handoff.

## Bench Testing & Emulation (New — 2026-06+)

A major expansion direction: Use the device (and host client) for **bench testing modules over CAN** — emulating computers, ECUs, peripherals (e.g. head units/radios), spoofing, gateway behavior, capture-replay, and periodic "alive" message generation. This enables isolating a module (e.g. aftermarket radio) on the bench and making it think it's in the car, or testing integration without a full vehicle.

See `docs/CAN_BENCH_TESTING_PLAN.md` (detailed research on commercial CAN-decoders like iDatalink Maestro, PAC AmpPRO, Metra/Axxess for steering wheel controls/climate/amp retention; technical spoofing/gateway techniques; current codebase gaps like basic send + strong logging/isotp/honda; phased feature ideas; safety) and the new `docs/BENCH_TESTING_GUIDE.md` (user workflows, examples, safety).

**Implemented (2026-06+ Phase 1)**: Device menu 22 "Bench CAN Tools (BENCH ONLY)" with interactive periodic sender (send_can.py + PeriodicSender) and log replay (can_logger.replay_to_can with safety confirm). Client: ESPDevice bench methods + /bench* commands + basic integration with wireless status. See USER_GUIDE.md and code for usage.

**DBC-Driven Alive Emulator (this task + polish)**: Full device (ALIVE_PROFILES from DBCs honda/volvo, bench_load_profile + can_logger notes + rate safety + menu/REPL + bg tick in feeds) + host (ESPDevice start_bench_emulator + tick + host profiles, TUI /bench-emulate + _bench_emu_worker for live ticks + generated frames in traffic pane alongside rx) + bench-radio-emulate skill. DBC-driven (IDs/signals + comments), safety-first, logging-first. See docs/CAN_BENCH_TESTING_PLAN.md for details + examples. Builds on partials.

**Interactive Capture-Replay + "What-If" Mods (this task)**: Full host+device: enhanced device replay_to_can (log_file, mods raw: drop/fuzz/delay/scale/subset/dry, via REPL); host apply_mods (DBC signal encode for what-if + raw) + replay_log_as_traffic + send_can_frame; TUI /bench-replay-with-mods (args for fuzz/sig/drop etc) + GEN timeline/diff in traffic/viz (magenta captured-vs-gen); skills (capture-replay builtin); mod-aware export. Strong safety (dry, BENCH, audit, rate limits). See CAN_BENCH_TESTING_PLAN.md for details/examples.

Ties directly to existing vision (README goals for spoofing/gateway/bench testing; ROADMAP Phase 1.2 injection/fuzzer/gateway/sim; Phase 4 ECU spoofing). Will leverage unified logging for capture, debug tools for validation, host skills for workflows (e.g. "bench-radio-emulate"), and WebREPL for host-driven sims.

**Priorities (per plan)**: Safe periodic sender + log export (candump) + host replay skill first (done for Phase 1); then responder/gateway stubs, fuzzer, richer client UI/skills; full scripted emulation. Always start read-only, verify with real captures + loopback, strong interlocks + "BENCH ONLY" everywhere.

**Next (host parallel + device)**: DBC-driven alive sets, gateway proxy, end-to-end "bench radio test" profile/skill, structured sim defs. Update DBCs with emulation metadata/examples (Volvo/Honda radio "present" IDs). Feed bench findings back to DBCs.

## Host Client (New — 2026-06+)

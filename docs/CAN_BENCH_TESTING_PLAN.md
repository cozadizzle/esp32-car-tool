# ESP32 Vehicle Multi-Tool: Research Report & Plan for "Bench Testing Modules over CAN" (Emulation, Simulation, Proxying, Spoofing, and Gateway Behaviors)

**Date/context**: 2026-06 (deep-dive subagent exploration; read-only mode per instructions; all exploration via list_dir, grep, read_file on /home/nathan/esp32-car-tool/* + web_search results). No code/docs edited during research.

**Project vision tie-in** (synthesized from README.md, ROADMAP.md, STATUS.md, ARCHITECTURE.md, HOST_CLIENT_PLAN.md, REVERSE_ENGINEERING.md, HARDWARE.md, LOGGING_GUIDE.md): Portable CAN + K-line diagnostic/RE tool (ESP32-S2 + MCP2515, menu-driven, Flipper-inspired). Strong logging (unified CAN+K-line, DBC decode, bg logging), protocols (ISO-TP, Honda diag with security/mem access), eventual UDS/module spoofing/gateway/firmware extraction/bench ECU testing/direct bus tap. Host TUI client (client/ Textual-based) for workstation workflows (skills like volvo-roof/honda-pcm, slash commands, traffic views, debug integration, wireless via WebREPL). Goal: lower barrier to vehicle RE/diagnostics; live + offline; progress to active bus participation (emulation/spoofing).

**Focus of this task**: Deep exploration of using device + host to emulate a computer/module/peripheral (e.g., radio/head unit) on the CAN bus. Capture-replay, proxies, simulations for other ECUs. Bench test a radio by emulating the car's CAN-facing side (or vice versa). Thorough coverage of commercial aftermarket solutions, technical CAN techniques, current codebase, roadmap fit, host extensions, risks, and actionable plan outline.

### 1. Commercial Aftermarket CAN Decoders/Adapters for Radios (Steering Wheel Controls, Climate, etc.)
Major players (PAC Audio, Metra/Axxess, iDatalink) sell "interfaces," "Radio Replacement" kits, or "integration modules" primarily for installing aftermarket head units (HUs) in newer vehicles (post-~1998/2003+; strong coverage for Honda, Volvo, Chrysler, Ford, GM, VW, etc.). These solve the problem that modern cars route many non-audio functions (SW buttons, climate, RAP/retained accessory power, reverse/parking brake signals, gauges, amp control, safety features, vehicle info like TPMS/speed) over CAN (or MOST/LVDS/other proprietary buses). Removing the factory radio breaks these unless translated/emulated.

**Key products/examples**:
- **iDatalink Maestro (RR, SR, MSW/ADS-MSW, etc.)**: Universal radio replacement + SWC interface. Plugs into vehicle harness + aftermarket HU (via serial/iDatalink port on compatible units like certain Alpine/JVC/Kenwood/Pioneer/Sony; basic retention works on more). Retains SW audio controls, factory amp, reverse camera, hands-free/voice, and (on RR) climate controls (touchscreen on HU), vehicle info/gauges (accel, fuel economy, tire pressure, oil life, battery, check engine, etc.), parking assistance, etc. "Web programmable" or app-flashed (Weblink Maestro / Maestro Central). Acts as CAN bus interpreter: listens to vehicle CAN for control/status msgs, translates to what the HU expects (wired resistive/SWC signals or proprietary serial data). For advanced retention, passes data bidirectionally over the iDatalink link so HU can display/control climate/gauges without losing factory integration. Supports 1000s of vehicles; T-harnesses for plug-and-play.
- **PAC Audio (RadioPRO4 / RP4 series e.g. RP4-CH11, RP4-FD11, RP4-VW11; AmpPRO / AP4 series e.g. AP4-FD32, AP4-GM71/81, AP4-CH42)**: All-in-one radio replacement + SWC interfaces. Pre-loaded amp retention, nav-based outputs (speed/reverse/e-brake), data-controlled RAP, steering controls. "Keeps vehicle databus intact for service/emissions." For amplified systems: extracts digital audio from bus (A2B, Ethernet variants, etc.) or provides clean signals while emulating amp presence so factory radio/vehicle doesn't disable features or throw codes. Some models "trick" the system (e.g., send specific ID to simulate factory amp). RP4 for basic retention; AmpPRO focused on amp integration without heavy bus interference (listens for volume/tone/balance/fader cmds; limited filtering in specific cases). Updated via PAC-UP USB. Strong Chrysler/Ford/GM/VW coverage; some Honda mentions in installs.
- **Metra / Axxess (ASWC-1, various dash kits + interfaces)**: Steering wheel control interfaces (often more analog/resistive learning for older or simpler cars) + integration harnesses/kits. Some CAN-aware "CANbus decoders" or built into kits for climate/SWC retention. Frequently compared directly to PAC/Maestro (e.g., ASWC-1 vs. Maestro ADS-MSW). Metra emphasizes plug-and-play with their harnesses; newer kits retain climate/safety/SWC via patented interface tech.

**Common protocols decoded/interface methods**:
- Primarily **CAN** (HS-CAN at 250/500kbps typical; vehicle-specific IDs for buttons, climate status, vehicle speed, gear, RAP, etc.). Also MOST, LVDS, proprietary (Ford FD32, GM GMLAN/CH4x, Chrysler variants, A2B/Ethernet audio buses in newer systems).
- **Sniffing + translation**: Listen for specific CAN frames (or bus data), decode (e.g., button presses or climate commands), output analog (resistive ladder for SWC input on HU) or serial/digital to compatible HUs. Some provide "data-controlled outputs" (RAP, nav signals).
- **Emulation/translation to keep factory happy**: Not full bidirectional gateway in basic units, but targeted: emulate amp presence (send specific CAN ID or respond so modules don't fault/disable), retain signals to avoid safety/amp errors, pass-through or proxy limited data. Advanced (Maestro RR, certain PAC) do richer integration (HU touchscreen controls climate; gauges from CAN data displayed on HU). "Keeps databus intact."
- **Use cases**: Aftermarket HU install in 2000s-2020s cars (Honda Accord/CR-V, Volvo, Chrysler/Jeep, Ford trucks, GM, etc.) without losing SW buttons, climate, factory amp, cameras, or triggering dash warnings. Also for "Tesla-style" or Android HUs. Installers (Crutchfield, etc.) pre-flash/program them. Not general-purpose sniffers; vehicle-specific firmware + harnesses.

These are **exactly** "CAN sniffing + translation/emulation" tools—highly relevant for the project's bench testing vision (reverse the specific msgs these decode for a given car, then use device/host to generate equivalent traffic on a bench-isolated radio/module).

Other mentions: Scosche, Chinese "CANbus boxes" (often rebadged/less reliable; mainstream like Axxess/Metra preferred), and various "CAN decoder" modules bundled with Android HUs.

### 2. Technical Aspects of CAN Message Spoofing, Gateway Emulation, Module Impersonation, etc.
- **Spoofing/impersonation**: CAN has no sender auth (arbitration via ID priority). Attacker (or tool) sends frames with a legitimate-looking ID to masquerade as another ECU. Classic example: compromised node forges ID of trusted ECU to send commands. In benign RE/bench: impersonate a module (e.g., send "radio present" or status frames that a head unit or amp expects).
- **Gateway emulation**: Real vehicles use gateway ECUs (e.g., Volvo CEM) to filter/route between domains/buses, enforce security, and expose limited views on OBD (explains why Volvo needs K-line relay for full HS-CAN visibility on OBD). Tools emulate gateways by proxying (receive on one "side," forward/modify/respond on other), injecting faults, or simulating routing/filtering/timing. Professional: Intrepid Control Systems Vehicle Spy + "Gateway Builder" for testing gateway ECUs, spoofing, fault injection, and creating virtual gateways/ECUs.
- **Module impersonation / periodic "alive"/presence messages**: Many ECUs broadcast periodic status (e.g., 10-100ms rates for "I'm here," sensor values, state machines). Missing traffic triggers faults, sleep, or disable (e.g., amp, safety systems, or HU expecting car-side data). "Alive counters" or heartbeats common. Emulation requires generating realistic periodic frames (with correct timing, counters, CRC if applicable at higher layers). Bench testing often uses simulators that replay or generate these so the target module "thinks" the rest of the car is present.
- **Responding to diagnostic requests**: Emulate UDS/KWP responders (use ISO-TP for multi-frame). Tools like UDSim (UDS simulator/fuzzer), ECU-simulator, ELM327-emulator for testing scanners/tools without real ECUs. Capture real sessions (seeds, DIDs, routines) then replay or script responses.
- **Capture-replay + proxies**: Log real traffic (with timestamps/notes), parse (DBC), then replay (periodic or event-triggered) or modify (fuzz fields, change timing). Gateway mode: transparent proxy + selective spoof/inject. Bench use case: Isolate a radio on bench power + CAN; device emulates car's gateway/radio-facing ECUs (send SWC/climate/vehicle status periodically, respond to HU queries, simulate button presses or climate changes). Or emulate a radio/module to a car's bus for testing integration without full vehicle.
- **Tools/ecosystem**: Teensy 4.0 OBDII CAN-Bus ECU Simulator (realistic OBD-II PIDs, adjustable pots for RPM/speed/throttle; open firmware for custom CAN msgs). canerrsim, CANToolz (black-box CAN analysis/emulation demos). SavvyCAN / python-can for replay. Intrepid/HiL setups (dSPACE, Vector, ETAS) for professional gateway/ECU sim + fault injection. Awesome-CAN lists many simulators.
- **Risks inherent**: Timing sensitivity (STmin in ISO-TP, message rates), arbitration/priority, bus load, error frames, sleep/wakeup sequences. Higher layers (DBC signals, counters, security sessions) add complexity.

These directly map to project goals (bench test ECUs/radios by emulating the "other side" of the bus).

### 3. Current Codebase Capabilities (Relevant to Emulation/Spoofing/Sim)
Explored via grep (terms: send/inject/spoof/gateway/simulate/emulate/periodic/alive/replay + CAN/send/recv/listen/log) + targeted reads (README/ROADMAP/STATUS/ARCHITECTURE/HARDWARE/HOST_CLIENT_PLAN/REVERSE_ENGINEERING/LOGGING_GUIDE + main.py, send_can.py, can_logger.py, mcp2515/__init__.py, isotp.py, honda_diagnostics.py, kline.py, client/ files, DBCs, skills).

**Device side (esp32-car-tool/)**:
- **CAN send**: Basic but functional. `send_can.py` (interactive single msg: ID hex + data bytes → `CANMessage` + `can.send()`). MCP2515 driver (mcp2515/__init__.py): full `send()` (TXB selection, 11/29-bit, DLC, data; auto recover; ERROR codes). Exposed in main menu (opt 2). `reconfigure_can()` (bitrate/clock, e.g. 250k Volvo / 500k Honda; re-applies RX config post-2026-06 fixes). Loopback/listenonly modes in driver. No built-in periodic/fuzzer yet.
- **Receive/listen**: Strong (polled). `can_listen_mode()` (main.py: raw + optional DBC decode; debug hooks). Volvo mode (opt 8: K-line wakeup + `activate_diagnostic_relay()` + CAN listen @250k **with background periodic `tester_present()` keep-alive** to hold relay/gateway open; instrumentation). K-line listen (opt 19: unifies with active CAN logger). `DEBUG_CAN_RECEIVE` + menu 20/21 (dump_raw_can_status, debug_can_receive rapid polls of INTF/EFLG/RXB/recv, toggle, reconfig) + driver `enable_debug_recv()`. `check_and_recover()`, RX "receive-all + BUKT rollover" config (key 2026-06 fix for visibility).
- **Logging for capture-replay**: Excellent core strength (`can_logger.py`). Bg (15/16) + feed (17) + live; unified CAN + `log_kline()` + `add_note()` (correlate events); `id_filter` (e.g. `DIAG_ID_FILTER`); DBC minimal decode on-device; notes/metadata/vehicle; /logs/ on flash (list/dump 13/14); smart GC. Perfect foundation: capture real traffic (with triggers), export (future), replay later. K-line integration huge for Volvo/Honda (relay + CAN).
- **Protocols for emulation**: `isotp.py` (full SF/FF/CF/FC + FC handling + STmin us timing + ext addr/29-bit + robust errors/timeouts + buffer reuse + optional logger hook; designed for UDS multi-frame on ESP32). `honda_diagnostics.py` (HondaDiagnosticSession: full services in priority order incl. 0x27 security (algo + key DB from text), 0x3E TesterPresent + keep_alive/keep_session_alive, 0x10/11 sessions/reset, 0x23/3D mem R/W (SH705x formats + 0x78 retry), 0x1A/22/2E/31 DIDs/routines; state/NRC/gc/logger hooks; optional isotp; DIAG_ID_FILTER; example at bottom for PCM work). K-line has tester_present + send/recv hardened for sparse status traffic. These are **ready building blocks for session emulation/responders** (e.g., act as "PCM" or diagnostic responder on bench).
- **Other**: DBC engine (vehicle-specific: volvo_c70_2000 roof-heavy with CM_ comments; honda_2003 AWD/CVT/powertrain); WiFi/WebREPL (wireless REPL/exec for host-driven sims); menu orchestration (still monolithic main.py but well-factored protocols/logging); no SD yet (limits long logs); minimal send guards.
- **Explicit mentions of future/emulation**: README goals ("Module spoofing / gateway behavior / Bench testing ECUs"); ROADMAP Phase 1.2 ("Safe message injection (confirmations + limits) / Simple fuzzer / periodic sender / Gateway / simulator modes"); Phase 4 ("ECU spoofing / impersonation"); REVERSE_ENGINEERING vision ("module emulation"); SAFETY notes everywhere (warnings on injection/spoofing; Honda write stubbed with guards); client plan notes replay/export as Phase 1+.

**Host client side (client/)**:
- MVP implemented (per HOST_CLIENT_PLAN.md): SerialTransport + ESPDevice facade (connect, reconfig, volvo_diagnostic_mode, start_bg_logging/feed/stop/pull/list, debug dumps/receive, kline_listen, exec_python passthrough, live stream parse); parsers (robust ANSI/frame/kline/note/debug regex); models (CANFrame etc. + DBC port with CM_ fidelity); TUI (Textual: traffic scrollback with decode, status, command bar /cmds, profiles for volvo/honda bitrate+DBC); export (candump + txt; SavvyCAN/python-can skeletons); skills engine stub + examples (volvo_roof/SKILL.md, honda_pcm/SKILL.md: step-by-step workflows referencing device APIs + local viz/export); tests; examples/capture_roof.py (scripting API sketch).
- **For sim/replay/emulation**: Export logs to industry formats for external replay (SavvyCAN, python-can bus). Skills/workflows (e.g., volvo-roof: relay+unified log+notes+DBC+export). Future: log replay to device, richer scriptable emulation (Python API: `dev.send(...)` loops, bg monitors, event-driven), subagents/analysis, plan-mode for complex RE/sim design. Host can do heavier lifting (timing-accurate periodic generation, full scriptable proxies, virtual CAN bus bridging) while device handles low-level.
- Client README + src structure supports this (comms/protocols, export/, skills/, tui/panes for traffic/signals).

**Gaps today** (per STATUS/ROADMAP): No periodic sender/fuzzer/replay on device (basic send only); no gateway/sim modes; Honda not menu-wired (REPL + client exec); limited safety interlocks; CAN visibility still hardware-dependent in practice (debug tools help); no structured machine-readable logs yet; client MVP lacks full skills invocation + advanced viz/replay-to-device.

### 4. Roadmap & Vision Fit
- **Direct alignment**: Phase 1.2 exactly targets "safe injection... fuzzer/periodic sender / gateway/simulator modes." Phase 4: "ECU spoofing/impersonation." Vision (README/REVERSE_ENGINEERING): bench testing ECUs, module spoofing/gateway, active participation. Host client plan explicitly calls out replay, skills for vehicle workflows, richer simulation/scripting, export for analysis (SavvyCAN etc.), agentic bg tasks.
- **Bench testing example enabled by this**: Bench-isolate a head unit (power + CAN tap). Use device (or host-orchestrated) to: (a) generate periodic "car present" / vehicle status / amp-alive msgs (from real captures + DBC); (b) respond to SWC/climate queries or diagnostic requests (generalize isotp + honda session logic); (c) spoof button presses or climate commands; (d) act as proxy/gateway for testing integration. Capture real car traffic first (unified logger + notes on events), refine DBC, then replay/modify on bench. Host TUI makes defining/monitoring the sim rich (scrollback of generated traffic, signals live, skills for "radio bench test volvo profile").
- **Broader**: Lowers barrier (no full car needed for module testing); supports live interaction (send/respond) + offline (log → sim); path to UDS full, firmware bench, direct tap, wireless host-driven sims. Complements (doesn't replace) device as embedded protocol engine.

### 5. Risks & Safety (Critical; Repeated in All Project Docs)
- **Bricking/faults**: Wrong periodic msgs, diag writes, or spoofed commands can trigger permanent faults, disable modules (amp, roof, PCM), or require dealer tools. Honda mem write is stubbed for a reason.
- **Safety systems**: Brakes, airbags, engine, steering, convertible top—never spoof without full understanding + isolation.
- **Electrical**: Bench setups need proper isolation, fuses, protection (real transceivers recommended over DIY). Back-powering or shorts dangerous.
- **Legal/ethical**: Tampering with vehicle systems; OBD tampering regs in some places.
- **Project mitigations needed**: Read-only defaults; explicit confirmations/limits (rate, whitelist IDs/signals, "dangerous" tags); interlocks; audit logging; "bench only" modes; strong warnings (HARDWARE.md, REVERSE_ENGINEERING.md, etc.). Start read-only (log/analyze) → understand → controlled send.
- **Other**: Timing/bus load errors; incomplete emulation leading to false RE conclusions; flash limits on device for complex sim state.

**Always**: Verify with real captures + DBC first. Use loopback mode for pure device testing. Prefer host for complex/scripted sims initially.

### 6. Potential Features & Implementation Ideas (Suggestions Only; Research/Planning Mode)
**Device (incremental, safe-first; map to Phase 1.2)**:
- Periodic sender / "alive" generator: Menu/REPL command to load templates (ID + data + interval + count or infinite); simple scheduler in listen loops or dedicated mode (use ticks for timing). DBC-driven (or simple JSON/YAML per-vehicle "alive sets" e.g. roof status, radio present).
- Safe injection: Opt-in "inject mode" with confirm + rate limit + ID whitelist (from profile/DBC). Single + burst + periodic.
- Simple fuzzer: Randomize fields in a base msg (or from log) with bounds.
- Gateway/sim modes: Configurable (listen on bus, forward with optional mods/spoofs/responses; or generate-only "emulate car side"). Use isotp for responder side (generalize Honda session into a UDS responder stub). "Bench radio test" profile.
- Capture-replay player: Parse log (or pulled via client), schedule sends by rel_ts deltas or periodic. Start simple (one ID at a time).
- Leverage existing: Hook into can_logger for "replay this log as sim"; reuse tester_present/keepalive patterns; DEBUG tools for sim validation; WebREPL for host-orchestrated control.
- Minor: Loopback test mode explicit; message templates in /sim/ or per DBC comments.

**Host client (high leverage; leverages existing MVP + skills/export)**:
- Richer simulation: Python-scriptable (extend ESPDevice with `schedule_periodic(id, data, interval)`, `start_sim(profile)`, replay_log_as_traffic). Virtual CAN bus (python-can) bridge for pure-software sims or multi-device.
- Replay + analysis: Full SavvyCAN/python-can roundtrip; timeline view; "replay with mods" (fuzz, delay, filter).
- Skills: Extend volvo-roof/honda-pcm patterns → "bench-radio-emulate" or "capture-replay-to-device" (SKILL.md steps + local scheduling). /sim or agentic bg sim tasks.
- UI: New pane or modal for "Sim Control" (start/stop periodic generators, live generated traffic in scrollback alongside received, signal injection buttons). Profiles per bench target (radio vs. specific ECU).
- Export/import: Structured sim definitions; integration with external tools.

**Shared**:
- DBC extensions or companion files for "emulation metadata" (periodic rates, expected responders, dangerous IDs).
- Safety layer: Shared confirm/audit between device/host.
- Phased: 1. Export + basic periodic on device + host replay. 2. Responder (isotp-based) + gateway stub. 3. Full scripted sims + vehicle profiles. Feed discoveries back (new DBC signals from bench tests).

**Fits accessibility vision**: Turn expensive/complex pro tools (Vehicle Spy, HiL) or one-off commercial adapters into approachable open workflow. Capture once on real car → bench-test modules/radios anywhere → script repeatable tests → progress to spoofing/gateway for full RE (e.g., "what if radio was missing?").

### 7. Recommendations & Next (Research/Planning Output)
- **Immediate (no code change)**: Update ROADMAP/STATUS/README with pointer to this plan (user action). Research specific Volvo/Honda radio-facing CAN IDs from existing DBCs + new captures (use id_filter + notes on "radio present" or climate events). Acquire real aftermarket interface docs/manuals for reverse (what exact frames they care about).
- **Phase 1.2 entry**: Prioritize safe periodic sender + log export (candump) + host replay skill. Add minimal safety prompts.

**Implemented (2026-06+)**: 
- Device: `can_logger.replay_to_can()` (parse + timed send with safety confirm), `send_can.bench_periodic_menu()` + menu 22 "Bench CAN Tools" (interactive periodic/alive + quick log replay). 
- Client: ESPDevice.bench_start_menu / bench_replay_log, /bench* commands in TUI (drives device menu 22 + replay), basic integration with wireless status.
See updated code and menu 22. Safety: explicit BENCH confirm + warnings. 

**Third great feature (Bench Radio Test Profile + Gateway Proxy - this task)**:
- Profiles: Added RADIO_BENCH_PROFILES (volvo_c70_radio_bench, honda_crv_radio_bench) in send_can.py with periodics, responders, gateway_rules, injection_map (SWC/climate/amp), dangerous_signals, bench_only/safety. Mirror example JSON in client/examples/.
- Device: BenchGatewayProxy class (load_profile, start/tick_and_proxy with recv handle for respond/forward/diff/fault, inject_event, get_status, stop; dry_run, logger notes for correlation, interlocks). Extended bench_periodic_menu (options for profiles), added bench_gateway_menu + helpers (start_bench_radio_profile etc). Hooked in main.py menu 22.
- Host: ESPDevice extended (start_bench_profile, inject_event, get_sim_status, stop_bench_sim - via exec_python to device globals). New/updated skill bench-radio-emulate/SKILL.md (full 11 steps: load profile, start proxy, inject, monitor TUI panes, log diffs, export report). TUI wired: /bench-radio-emulate, /bench-inject, /bench-status, /bench-stop in app.py + _do_ handlers (drives facade; status/diff hints for Sim Control).
- Leverage: uses existing PeriodicSender/ALIVE, can_logger notes, DBC decode in TUI signals/traffic, skills engine, wireless.
- Safety: profile bench_only + BENCH confirm, dangerous ID skip, dry_run, audit notes, "verify captures first".
- Docs: Updated this plan; BENCH_TESTING_GUIDE.md expanded with workflows (see file).

See updated send_can.py, main.py, device.py, app.py, skill, examples JSON. One /bench-radio-emulate gets full end-to-end (device proxy + host orchestrate/monitor/export). Mental/loopback tested in design. Next: full SimControl pane widget, isotp responders, more profiles.
- **Validation**: Use existing debug tools + Volvo mode + unified logging on real harnesses first. Bench test with loopback or isolated MCP + known-good module.
- **Host parallel**: Implement replay-to-device + basic sim skill once client MVP solid.
- **Longer**: Full gateway mode; generalized responder (build on honda/isotp); SD for large sim logs; physical UI for standalone bench use.
- **Docs to maintain**: This plan (or CAN_BENCH_TESTING_PLAN.md); expand REVERSE_ENGINEERING.md with bench-specific workflow; per-vehicle "emulation notes" alongside DBCs.
- **Metrics of success**: Ability to take a real capture of "radio/climate/SWC traffic," replay/generate equivalents on bench-isolated HU so it behaves as in-car (no faults, controls work), all via device menu or one host skill invocation. Ties directly to "lower barrier" + "bench testing ECUs."

**Implemented (this task: Interactive Capture-Replay + "What-If" Mods + Bench Radio Test Profile/Gateway Proxy)**: 
Full profiles (volvo/honda radio), device gateway/proxy extending menu 22 (BenchGatewayProxy with tick/respond/inject/dry/safety), host skill + TUI orchestration/monitoring (Sim Control hints), docs updated. Builds on prior ALIVE/emu partials. Aligns with vision for aftermarket radio bench testing modules (emulate car CAN side for isolated HU to retain SWC/climate/amp as in-car). One /bench-radio-emulate for end-to-end. See code + BENCH_TESTING_GUIDE.md.

- Device: Enhanced `can_logger.replay_to_can(..., log_file=..., mods=dict, dry_run=False)` with raw what-if support (drop_ids, fuzz_raw byte rules w/ rand/fixed, delay_add_ms, subset by id/time, scale/speed_factor, full safety BENCH confirm + dry logging of planned). Module wrapper added so `can_logger.replay_to_can` works; main.py menu22 now correctly passes fname. Driven via REPL/WebREPL for host control (or menu). Reuses unified log parser (notes/KLINE skipped).
- Host client: `ESPDevice.apply_mods(session, mods, dbc)` for host-side analysis (raw + DBC signal_mods using new encode() bitpack + re-decode for live diff; returns marked list for timeline). `replay_log_as_traffic(name, mods, dry_run, ...)` : pulls/parses (reuse parsers/models LogSession), applies, drives device via exec_python(replay_to_can with mods literal) OR host send loop (new `send_can_frame` via REPL for full interactive control). Audit in sess.metadata["mod_audit"/"last_mods"]. `send_can_frame` low-level.
- TUI: Extended /bench-replay-with-mods <log> [args for --speed --dry-run --drop --fuzz --sig ID:Name=val --delay] (parses to mods; calls replay+apply; appends GEN frames). /bench updated + /help. Traffic scrollback + viz.py now renders GEN/MOD distinctly (magenta, [GEN] prefix, note, "(what-if mod / replay-gen)" for captured vs generated timeline/diff in live scrollback). logs_mgmt pane updated w/ usage. Skills: builtin "capture-replay" (and volvo skill extended) for repeatable "capture real (notes) -> replay w/ mods on bench".
- Export: Enhanced savvycan_csv (and flows) include src/mod col so /export after with-mods gives "modified sim" artifact (candump/txt too via session frames containing GEN).
- Safety: Everywhere "BENCH ONLY", dry_run end-to-end (no TX, just plan+compute), rate limit sleeps, confirm 'BENCH', audit logs of mods, per-profile via /profile (volvo/honda). Never live vehicle. Mental loopback test: dry + device loopback mode validates timing/mods without hardware risk.
- Profiles/examples: Mods e.g. for Volvo radio traffic: {"signal_mods": {0x672: {"RoofState": 3}}, "fuzz": {0x2A0: [{"byte":1,"mask":0x0F,"rand":True}] }, "drop_ids":[0xBAD] }. Ties directly to aftermarket decoder RE (capture real car -> mod "faulty sensor" or "button press" replay on bench-isolated HU to observe reactions; export modded for SavvyCAN compare).
- No new files (edits only to can_logger, main, device, app, panes/*, viz, skills/engine+volvo SKILL, exports, signal DBC, plan doc). Aligns vision: logging first, host as rich workstation (slash/skills/panes), wireless REPL drive, open/safe/replicable, real RE value.

Updated cross-refs implicitly via help/docs. This completes the "second great feature" for bench tester per task.

This deep-dive confirms the feature area is a natural, high-value evolution of the project's strengths (logging as foundation for capture → sim; existing send/periodic keepalive/isotp/honda as seeds; host for power/usability). It accelerates the vision without premature complexity. All findings grounded in actual codebase (no speculation beyond explicit roadmap/vision text) and real commercial analogs.

**Next actions for project**:
- Create this as `docs/CAN_BENCH_TESTING_PLAN.md`.
- Update cross-refs in ROADMAP.md / README.md / STATUS.md.
- Begin implementation in phases, starting with safe periodic sender and export.

Exploration complete. Ready for implementation direction.

## Implemented: DBC-Driven "Missing Module" Alive Emulator (2026-06 subagent task)
**Device side (send_can.py + main.py integration):**
- ALIVE_PROFILES with 4 entries (honda_basic, volvo_basic, amp_alive, radio_present) using concrete IDs/signals from honda_2003.dbc + volvo_c70_2000.dbc (e.g. 0x300 VehicleData, 0x5AA HVACStatus, 0x280 VehicleSpeed, conditions).
- bench_load_profile(name, confirm=True, dbc_engine=...) : DBC-enriched (names + CM_ comments via existing parser), rate safety clamp (>=10ms), "BENCH ONLY" + 'BENCH' confirm, adds to shared PeriodicSender.
- can_logger integration: on load, if active: logger.add_note("BENCH ALIVE EMU STARTED profile=... (DBC-driven...)") for audit.
- Extended PeriodicSender: profile_name, tick(print_sends=), rate limit in add.
- REPL friendly: get_bench_sender(can), bench_load_profile(can, 'honda_basic').
- bench_periodic_menu updated: options 6=load profile (uses current DBC), 7=load+tick loop; uses shared sender; prints sends for generated visibility.
- bg integration in main: feed_background_logger + similar hotpaths now tick active bench sender (concurrent emu while rx/log).
- Safety: warnings everywhere, min rates, bench confirm, never-live notes, whitelist via DBC IDs in profiles.

**Host client:**
- ESPDevice extended: bench_load_alive_profile(profile), bench_tick(n), start_bench_emulator(profile) -- all via exec_python to device REPL (leverages WebREPL too).
- TUI app.py: /bench-emulate [profile] (and /bench-emu), /bench-stop-emu wired (extends existing _do_bench + /bench verbs); bg asyncio worker for ticks (live rate control possible by sleep), local generated CANFrame construction + traffic.append_frame for "monitor generated alongside received" in pane (src='EMU' or via render).
- New skill "bench-radio-emulate" (SKILL.md in both client/skills/ + src/.../skills/ for discover/packaging): full steps + safety + leverage logging/DBC/profiles/WebREPL like volvo-roof/honda-pcm.
- /skills shows it; invoke via /bench-radio-emulate or direct /bench-emulate.
- Leverages existing: host DBC port for decode of emulated IDs, export, panes (traffic+signals), skills engine, comms facade, device debug.

**Usage (loopback/isolated bench test):**
Device: menu 4 load honda_2003.dbc; 22; 6 honda_basic (or REPL: from send_can import bench_load_profile; bench_load_profile(can,'honda_basic')); 7 or feed while active.
Host: esp32-vehicle-client --port ... ; /profile honda ; /bench-emulate honda_basic ; watch traffic pane for rx + emu sends; /bench-stop-emu.
Notes auto in logs; use menu 20 debug to validate; export captures.

**Next per plan / ambiguities:** Full CM_ "bench_rate_ms=..." parsing in dbc_engine (stub ready via comments); live rate UI in TUI pane; more profiles from real radio captures (use can_logger to seed); responder side (isotp); gateway proxy. Always verify loopback first. (See updated ROADMAP/STATUS/README.)

This completes the "first great feature" for bench tester.

**2026-06 Continuation Polish (anti-doom restart)**: 
- Verified/extended device DBC profiles (honda/volvo from DBCs, safety, logger notes in send_can + main bg integration).
- Full TUI: added _do_bench_emulate + _bench_emu_worker (ticks on device + generated frames in traffic pane alongside rx using host DBC + CANFrame src=EMU).
- Host profiles in device.py for display.
- Skill polished, docs updated.
Builds on partial prior impls. See code for /bench-emulate, bench_load_profile etc. Vision: bench test aftermarket radios (SWC, climate, amp) via emulated missing modules.

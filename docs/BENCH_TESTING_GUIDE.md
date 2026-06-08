# ESP32 Vehicle Multi-Tool: Bench Testing Guide (Radio/Module Emulation + Gateway Proxy)

**End-to-End Workflows for "Bench Radio Test" Profile + Gateway Proxy Mode + Host Orchestration**

See also: `CAN_BENCH_TESTING_PLAN.md` (research, commercial analogs like iDatalink/PAC/Metra, safety, phased plan), `HOST_CLIENT_PLAN.md`, `ROADMAP.md` (Phase 1.2 gateway/sim), `LOGGING_GUIDE.md`, `REVERSE_ENGINEERING.md`, main README.

This is the **third great bench feature** (after initial periodic sender + log replay in menu 22 / /bench). It delivers: vehicle-specific profiles for full car-side emulation of isolated target (e.g. aftermarket head unit/radio), device gateway/sim proxy (generate periodics + respond/mod/forward rules + detect), host client full orchestration via new skill + TUI Sim Control pane + extended ESPDevice + export reports. One command/skill from setup to observable test of real aftermarket integration (SWC, climate, amp, gauges working "as in car").

**Implemented (build on partial)**: RADIO_BENCH_PROFILES (volvo/honda), BenchGatewayProxy in device + menu 22 hook, ESPDevice methods, bench-radio-emulate skill with full steps, TUI cmds + _do + Sim Control hints, safety (bench_only, dry_run, interlocks, notes), docs updated. Core: profiles + gateway/proxy + host orchestration for aftermarket radio bench (emulate car side for isolated HU).


## Implemented in This Task
- Profiles: RADIO_BENCH_PROFILES in device (volvo_c70_radio_bench, honda_crv_radio_bench) + client JSON example. Per-vehicle: periodics (rates/data from DBC research), responders, gateway_rules, injection_map (named SWC/climate/amp), dangerous, bench_only/safety.
- Device: BenchGatewayProxy (load/start/tick+proxy with recv/respond/forward/diff/fault, inject, status, dry_run, logger notes). bench_gateway_menu + start_ helpers. Menu 22 extended.
- Host: ESPDevice.start_bench_profile/inject/get_sim_status/stop. bench-radio-emulate skill (full steps). TUI /bench-radio* cmds + handlers (status/diff/inject hints for Sim Control pane).
- Safety/docs: interlocks, confirms, updates to plan/guide.

## Philosophy & Value
- **Capture once on real car → bench test modules/radios anywhere → repeatable scripts/reports**.
- Emulate what commercial CAN decoders do (but open, scriptable, with logging/DBC/host power): the "car side" so isolated HU thinks it's in-vehicle.
- Leverage strengths: unified logging (notes on injects correlate sim events <-> module responses), DBC decode in live/signals, periodic foundation, isotp/honda for responders, wireless/WebREPL for host workstation control, export (candump/SavvyCAN), skills engine.
- Real diagnostic/RE value: validate aftermarket HU retains factory features without full car or paid interfaces; reverse the exact frames the HU (or integration module) cares about; test "what if" (inject faults, missing signals); feed back to DBCs/profiles.
- Open/replicable: no proprietary harnesses; use with loopback for dev, isolated MCP+known-good HU for validation.

**Always**: Verify with real captures first. Use "dry run". Explicit confirms + interlocks. bench_only profiles. Never on live vehicle/safety systems.

## Hardware Setup for Bench Radio Test (Isolated)
- ESP32-S2 + MCP2515 (standard wiring; remove termination jumper if shared bus).
- Target: aftermarket head unit (or factory radio module, or even commercial decoder box) powered on bench (use bench PSU, fuse, proper grounds).
- CAN: tap H/L to MCP (use proper transceiver if long runs; for dev, direct or loopback mode on driver).
- Optional: scope/logic for timing validation; another CAN tool (python-can on host) for cross-check.
- For "gateway" feel: device + isolated module on shared bench CAN bus (device emulates all other ECUs/gateway). True multi-bus proxy may need dual controllers or host bridging later.
- Safety: isolated (no car battery direct), current limit, no backfeed. For Volvo/Honda examples, match known bitrates (250k/500k).
- Test first in loopback (device driver supports): `can.begin(..., loopback=True)` or REPL to validate no crashes.

**Mental test / loopback**: Run profile in dry_run or with loopback; inject events; observe generated frames in listen (self-recv in loopback); check no faults in logic.

## Device Side (Menu 22 + REPL)
Menu 22 "Bench CAN Tools":
- Existing: periodic sender (add ID/data/interval; tick loop), quick log replay (from /logs/ with BENCH confirm).
- Extended (this feature): 
  - "Load / start bench radio profile" (volvo_c70_radio_bench, honda_crv_radio_bench, or custom via JSON if on flash).
  - "Gateway / sim proxy mode": starts combined generator + recv handler. Config from profile: periodics (car emulation at correct rates/counters), responders (match incoming ID/prefix -> send reply; stub using isotp for multi-frame), rules (forward selected, spoof/mod fields, listen for diffs/faults e.g. unexpected module frames or absent acks).
  - Inject event (SWC press, climate change, amp cmd) from profile's injection_map.
  - Status, dry-run toggle, stop.
- All BENCH ONLY: prints RED warnings, requires typing 'BENCH' (or 'BENCH GATEWAY'), checks profile['bench_only'], skips dangerous IDs, audit prints/notes.
- "Bench only" mode: can set flags to disable on live (future interlock with ignition detect?).
- REPL power: `from send_can import get_radio_bench_profile, BenchGatewaySim, start_bench_profile, bench_inject_event; ...` (globals for host exec). Can run tick loops or use for scripting.
- Leverages: PeriodicSender (extended), can_logger.add_note for sim events (e.g. "bench: injected swc_vol_up; sent 0x1A0..."), existing send/recv.

See updated send_can.py + main.py for impl.

## Host Client Side (TUI + Skills + Orchestration)
- **Profiles**: Extended in config (volvo, honda + new bench-*). Also load from JSON examples (client/.../examples/bench_radio_profile_example.json). Per-vehicle: bitrate, dbc, periodics list, responders, gateway_rules, injection_map (named events like "swc_vol_up"), safety/dangerous, notes/use_case.
- **ESPDevice extensions** (comms/device.py):
  - `start_bench_profile(profile_name, dry_run=False)`: execs on device (via REPL/WebREPL) to load profile + init/start generators/proxy. Returns status.
  - `inject_event(event_name, **params)`: e.g. "swc_vol_up"; maps via profile, execs send or sim.inject; auto note.
  - `get_sim_status()`: returns dict (active, sent_count, recv_count, faults[], last_events) from device global sim.
  - `stop_bench_sim()`, support for get_bench_profile etc.
  - Uses wireless if WebREPLTransport active.
- **New skill "bench-radio-emulate"** (skills/bench_radio_emulate/SKILL.md + mirrored): Full steps as above. Invoke `/bench-radio-emulate volvo_c70_radio_bench` or `/skill bench-radio-emulate`. Auto wires some steps (profile switch, start, listen hints); prints guidance + executes device calls. Ties to aftermarket: "emulate so isolated HU retains factory features".
- **TUI support** (app.py + new panes/sim_control.py):
  - /bench-radio-emulate [profile], /bench-inject <event>, /bench-status, /bench-stop, /sim-start etc in command bar + help + autocomplete via skills.
  - Sim Control pane (or modal via shortcut): shows live sim status (active/dry, sent/recv, faults list/alerts), generated vs received diff view (e.g. "expected car periodic 0x280 seen; module sent unexpected 0xABC -> logged as potential fault"), quick inject buttons/labels (textual or cmd shortcuts), start/stop, export-report button.
  - During /listen or stream: traffic pane gets sim notes + module frames; signals pane decodes both (car sim + HU responses); status bar shows [SIM] or [BENCH].
  - Diff/fault alerts: highlighted in scrollback + pane (e.g. red on missing expected or error frame).
  - Background: skill/bg task can monitor for events, auto note, update pane.
  - Export: /export now + bench report (e.g. /export bench-report : timeline of injects + diffs + faults + summary from current session + sim status).
- **Workflow in one skill/cmd**: setup -> profile -> start proxy/generators (device) -> injects (host buttons/exec) -> monitor (panes + live DBC) -> log diffs/faults (unified + notes) -> export report.
- Comms: serial primary; WebREPL for wireless bench (no car needed; host as rich workstation).
- Debug tools: use /debug-on during bench to validate bus health/timing (INTF etc while generating load).
- Existing /bench still works for basic periodic/replay.

See updated app.py, device.py, config.py, new skill + pane.

## Example End-to-End (Volvo C70 Radio Bench)
1. Real car capture first (verify): /profile volvo; /volvo; /start-bg-log; press SWC/climate buttons; /add-note "swc vol+ at t=xx"; /feed; /stop; /pull; /export candump. Analyze for exact IDs/data/rates for radio-facing (cluster, HVAC, body, any amp). Update profile JSON/ hardcoded.
2. Bench setup: isolated HU + CAN to device. (loopback test first).
3. Host TUI: /connect; /profile volvo; /bench-radio-emulate volvo_c70_radio_bench (dry_run first?).
4. Device: confirm BENCH; profile loads periodics (speed, conditions, HVAC, amp-alive); proxy starts (tick + handler for responses); notes "bench sim started".
5. TUI: /listen; Sim Control shows active, sent rising; traffic shows generated frames decoded; signals live shows e.g. IgnitionOn:1, BlowerSpeed:5.
6. Inject: click /bench-inject swc_vol_up in pane or cmd; device sends mapped frame; note auto "bench inject: swc_vol_up"; watch if HU "responds" (sends status? or just acts - observe physically + any CAN back-traffic); diff pane updates "module rx on 0xYYY after inject".
7. More: inject climate_fan_up; monitor amp; toggle ignition for sleep test. Watch for faults (e.g. if HU sends DTC frame or missing expected).
8. /add-note "after swc inject, HU volume changed on display, no DTC"; /bench-status (shows 1243 frames sent, 17 module rx, 0 faults).
9. Stop sim; /stop-log; /pull latest (has sim notes + traffic); /export bench-report (custom: includes sim events timeline + diffs).
10. Iterate: edit profile from observations; re-run. Result: repeatable test that "HU behaves exactly as in-car for these features".

Similar for Honda CR-V (500k + AWD/HVAC signals).

## Profiles Storage & Extensibility
- Client: in config.py (DEFAULT + load), + JSON examples under examples/ or bench_profiles/. Per-skill or /profile bench-volvo loads.
- Device: python dicts in send_can.get_radio_bench_profile(name); can load JSON if file present (micropython json ok).
- Future: DBC extensions (CM_ BENCH_PERIODIC or companion .bench.json); host can push profile via exec or file.
- Add new: copy example, tweak IDs/rates from your captures, add injection_map entries, test dry.

## Safety, Interlocks, Best Practices (Critical)
- **Profile level**: "bench_only": true; code refuses otherwise.
- **Confirms**: "Type 'BENCH' to proceed" (or stronger for gateway); shown in RED.
- **Interlocks**: Hardcoded skip list for dangerous (extend with airbag 0xXXX, brake cmds etc from DBC/RE). No writes to safety modules.
- **Dry run**: --dry or flag: prints "would send 0xID DATA every N" + would-respond, no actual tx. Use for mental/loopback.
- **Audit**: Every start/inject/recv-action logged to can_logger (notes) + host session + TUI. Export includes.
- **Verify first**: "Capture real... first" repeated in code/docs/profiles. Use unified + notes + DBC.
- **Bench only**: Physically isolated; warnings everywhere (menu, skill, status).
- **Risks mitigated**: Timing (use existing tick_ms), bus load (rate limits in profile), incomplete (diff detection + report), false conclusions (cross with real capture).
- **Legal**: For RE/diag on your vehicle; respect local regs.

If fault triggered on real module: use debug tools + logs to root cause, not blame tool.

## Integration with Other Features
- Logging first: bg + feed + notes during bench sim for perfect correlation (sim events + module replies in one log).
- DBC: decode both sim-generated and received in traffic/signals.
- Wireless: full control/monitor from host laptop over WiFi/WebREPL (bench no car = perfect).
- Export: candump for external replay/analysis; new bench report for summary.
- Debug: enable during sim for bus health under emulation load.
- Skills: this + volvo-roof/honda-pcm for capture phase before bench.
- Future: fuzzer on bench (random in safe ranges); SD for long sim logs; physical buttons for standalone bench mode.

## Next Steps / Ambiguities in This Feature
- Specific radio IDs: placeholders based on DBC HVAC/conditions/speed + plan research; real values require your captures (profiles designed for easy update).
- Responder depth: simple prefix match + stub now; full isotp responder generalized from honda in future iteration.
- Dual bus gateway: conceptual in rules; HW limit (one MCP) means shared-bus sim for v1. Host python-can virtual bus for pure sim.
- TUI pane depth: basic status/diff/inject guidance; full buttons + auto diff logic in later polish.
- Auto loop on device for host: tick-based; full bg proxy loop via menu or user REPL while. Host repeated tick exec possible but high latency - prefer interactive bench on device + host monitor/inject.
- SD/flash: long bench may fill /logs/.
- Update profiles/DBC as you RE more (e.g. exact SWC IDs for Volvo radio).

## Success Metrics
- Run skill -> device generates realistic traffic -> inject event -> see expected HU physical + CAN response (or logged fault if not) -> export report with timeline -> repeat without car.
- Matches vision: portable + host workstation for bench RE of aftermarket integrations.

Update this guide + plan as impl evolves. Always start read-only/capture -> understand -> controlled bench emulation.

(Implemented 2026-06+ as third bench feature per task.)

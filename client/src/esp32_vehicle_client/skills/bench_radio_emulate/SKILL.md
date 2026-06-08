---
name: bench-radio-emulate
description: End-to-end "Bench Radio Test" Profile + Gateway Proxy Mode. Load vehicle-specific bench profile (volvo_c70_radio_bench, honda_crv_radio_bench), start device gateway/sim proxy + generators (periodic car-side emulation for isolated aftermarket HU/radio), inject SWC/climate/amp events, monitor via listen + signals pane (generated vs received diffs/faults), unified log correlation (notes), export report. One skill from setup to observable bench test of real aftermarket integration (SWC, climate, amp working as in-car).
when-to-use: Bench-test aftermarket radio/HU without full car; RE integration modules or HU CAN behavior; validate DBC for radio-facing ECUs; repeatable tests for factory feature retention.
user-invocable: true
---

1. /connect (or /webrepl for wireless bench control)
2. /profile volvo (or honda; sets bitrate + host DBC for decode/monitor)
3. Refine profile from capture if needed (use /start-bg-log + /add-note + /export; see client/examples/bench_radio_profile_example.json)
4. /bench-radio-emulate volvo_c70_radio_bench (skill invokes ESPDevice.start_bench_profile; device loads RADIO_BENCH_PROFILES + BenchGatewayProxy with bench_only + BENCH confirm + dry_run)
5. Device: starts periodics (speed/HVAC/conditions/amp-alive), proxy (tick + recv for responders/forward/diff/fault using PeriodicSender + logger notes)
6. /listen + watch SignalsLive (DBC decode of sim-generated car-side + module/HU responses). Use Sim Control (TUI) for start/stop, live diff view, injection buttons, fault alerts
7. Inject: /bench-inject swc_vol_up or climate_fan_up (ESPDevice.inject_event -> profile-mapped send; auto note "bench inject: ..." for log correlation)
8. Observe: HU no faults? SWC/climate/amp work as in-car? Proxy responds to queries (generalized isotp/honda stub). TUI logs diffs/faults
9. /add-note "After swc inject, HU volume changed, no DTCs" (unified log ties sim events to module)
10. /bench-stop ; /stop ; /pull ; /export candump (or report with timeline + diffs + faults + status)
11. Analyze: compare to real capture; refine profile/DBC; repeat. Directly supports aftermarket decoder use cases: emulate car side so isolated HU retains factory features without commercial interface.

Safety/best practices (enforced): profile "bench_only"; explicit BENCH confirm; interlocks skip dangerous IDs; dry_run (audit only); verify with real captures + DBC first (see CAN_BENCH_TESTING_PLAN.md); full audit via logging/notes/TUI. Never on live vehicle. This is the third great bench feature (after periodic + replay).

See docs/BENCH_TESTING_GUIDE.md for full workflows, hardware setup (isolated power + CAN tap to MCP; loopback mental test), TUI Sim Control, aftermarket ties.

---
# (original partial content preserved below for reference)
# DBC-driven "Missing Module" Alive Emulator (device + host skill). Generate periodic car-side alive/presence/status (radio/amp present, vehicle speed/gear, climate/HVAC, conditions/RAP) from DBC profiles (honda_2003.dbc, volvo_c70_2000.dbc) so bench-isolated aftermarket head unit thinks OEM modules/gateway are there. Enables SWC/climate/amp retention testing.
# when-to-use: Bench test aftermarket radios/HUs or modules without full vehicle; capture real traffic first (can_logger) to seed/validate, then emulate.
# user-invocable: true
# ---
#
# 1. /connect ; /profile honda (or volvo); /reconfig 500 (or 250)
# 2. /bench-emulate honda_basic (or volvo_basic / amp_alive / radio_present)  -- loads DBC-driven profile on device (via start_bench_emulator / exec_python), starts host tick worker + shows generated in traffic pane alongside rx (using host DBC for decode)
# 3. /listen (or stream) to monitor real rx + EMU frames in scrollback + SignalsLive (use host DBC)
# 4. /add-note "HU responded to speed=30 / HVAC change" (unified with device logger notes from profile load)
# 5. Use device menu 22 / debug 20 or /feed while emulating for concurrent capture. WebREPL for wireless bench control.
# 6. /bench-stop to halt host ticks (device side stop via menu 22 or REPL)
# 7. /start-bg-log during emu ; /stop ; /pull ; /export candump for analysis/replay seed
# 8. Safety: BENCH ISOLATED ONLY. Verify with real captures + loopback first. Rates from profile (future live override in pane). Aligns with CAN_BENCH_TESTING_PLAN vision for aftermarket radio bench testing.
description: DBC-driven "Missing Module" Alive Emulator (device + host skill). Generate periodic car-side alive/presence/status (radio/amp present, vehicle speed/gear, climate/HVAC, conditions/RAP) from DBC profiles (honda_2003.dbc, volvo_c70_2000.dbc) so bench-isolated aftermarket head unit thinks OEM modules/gateway are there. Enables SWC/climate/amp retention testing.
when-to-use: Bench test aftermarket radios/HUs or modules without full vehicle; capture real traffic first (can_logger) to seed/validate, then emulate.
user-invocable: true
---

1. /connect ; /profile honda (or volvo); /reconfig 500 (or 250)
2. /bench-emulate honda_basic (or volvo_basic / amp_alive / radio_present)  -- loads DBC-driven profile on device (via start_bench_emulator / exec_python), starts host tick worker + shows generated in traffic pane alongside rx (using host DBC for decode)
3. /listen (or stream) to monitor real rx + EMU frames in scrollback + SignalsLive (use host DBC)
4. /add-note "HU responded to speed=30 / HVAC change" (unified with device logger notes from profile load)
5. Use device menu 22 / debug 20 or /feed while emulating for concurrent capture. WebREPL for wireless bench control.
6. /bench-stop to halt host ticks (device side stop via menu 22 or REPL)
7. /start-bg-log during emu ; /stop ; /pull ; /export candump for analysis/replay seed
8. Safety: BENCH ISOLATED ONLY. Verify with real captures + loopback first. Rates from profile (future live override in pane). Aligns with CAN_BENCH_TESTING_PLAN vision for aftermarket radio bench testing.
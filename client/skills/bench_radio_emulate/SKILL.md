---
name: bench-radio-emulate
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
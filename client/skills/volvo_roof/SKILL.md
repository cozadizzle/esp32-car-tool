---
name: volvo-roof
description: One-command Volvo C70 roof diagnostic capture (K-line relay + unified bg log + keep-alive + DBC + notes + export)
when-to-use: Roof won't move, need to capture commands/states/faults from CEM and top module.
user-invocable: true
---

1. /connect (or auto)
2. /profile volvo (250k + dbc)
3. /volvo   (or device 8: kline wakeup + relay + tester keepalive + CAN listen)
4. /start-bg-log
5. Actuate roof button; /feed 500 periodically
6. /add-note "roof moving up" (or auto via future event)
7. /stop ; /pull ; /export candump
8. Analyze signals in scrollback or SavvyCAN
9. For bench: after capture, /bench-replay-with-mods <log> --dry-run --fuzz ... or --sig (what-if mods for aftermarket radio decoder reverse: simulate faulty button/sensor on isolated HU). See docs/CAN_BENCH_TESTING_PLAN.md + /help for /bench-replay-with-mods syntax + safety.

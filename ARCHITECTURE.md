# Architecture & Technical Decisions

This document describes how the ESP32 Vehicle Multi-Tool is currently structured and the reasoning behind key decisions.

## High-Level Architecture

The device is currently a **menu-driven, single-threaded MicroPython application** running on an ESP32-S2 Mini.

It follows a simple "REPL with menus" model because:
- The primary development interface is Thonny over USB serial.
- This makes rapid iteration and debugging much easier than a fully standalone UI.
- Background logging was added specifically to reduce the pain of this model.

## Current Code Layout

```
esp32-car-tool/
├── main.py                 # Menu + orchestration (now ~780 lines; includes wireless menu 5 with scan/connect, bench 22).
├── can_logger.py           # Logging (background, unified K-line via log_kline(), id_filter, add_note, smart gc; + bench replay_to_can).
├── kline.py                # K-line (5-baud, Volvo relay, tester_present, listen() with logger hook).
├── honda_diagnostics.py    # Full Honda diag session (0x27 security algo first, memory R/W, isotp optional, state, gc, logger hooks).
├── isotp.py                # ISO-TP (multi-frame; SF/FF/CF/FC, ext addr, 29-bit, STmin, reuse buffers, WAIT handling).
├── dbc_engine.py           # DBC parser/decoder (CM_ comments, minimal decode, @0/@1).
├── dbc/                    # Per-vehicle (volvo roof heavy, honda AWD/CVT/powertrain heavy).
├── mcp2515/                # Driver.
├── wifi.py / wifi_config.py # Wireless (full scan/connect/save/status; multi-net NETWORKS, AUTO, WebREPL ready for host client).
├── send_can.py             # Send + bench periodic/alive sender + bench_periodic_menu (menu 22) + DBC-driven ALIVE_PROFILES + bench_load_profile (Missing Module Alive Emulator).

├── boot.py                 # Boot with optional auto WiFi/WebREPL.
├── test_volvo_*.py         # Minimal test scripts.
├── client/                 # Host TUI client (Textual-based; see client/README.md and docs/HOST_CLIENT_PLAN.md).
│   ├── src/esp32_vehicle_client/  # Comms (device facade, transport serial/WebREPL, parsers), TUI (app, panes: traffic/signals_live/logs_mgmt), skills (engine + SKILL.md), models, export, config.
│   └── skills/             # Grok-style (volvo-roof, honda-pcm, bench-*).
└── docs/                   # Comprehensive guides (USER_GUIDE.md, BENCH_TESTING_GUIDE.md, LOGGING_GUIDE.md, REVERSE_ENGINEERING.md, plans).
```

### Key Observations

- `main.py` still contains most UI/modes but logging, K-line listen, Volvo mode, GC, and feed are well factored. Honda diag + ISO-TP live in their own modules (ready but not menu-wired yet).
- `can_logger.py` + `kline.py` integration is a highlight: one session can hold CAN frames + K-line traffic + user notes. Critical for RE.
- `honda_diagnostics.py` was built strictly in user-specified order (1.security/0x27+keys, 2.tester_present, 3.memory R/W, 4.other services) + later expansions.
- The DBC system + comments was prioritized early for highest-leverage RE.

## Hardware Abstraction

- **CAN**: MCP2515 over SPI (polled, not interrupt-driven currently).
- **K-line**: UART1 with manual 5-baud wakeup implementation.
- No abstraction layer yet (direct use of `can` and `kline` objects in `main.py`).

## Logging Architecture

One of the most important subsystems.

Capabilities:
- Raw frame logging
- Optional real-time DBC decoding during logging
- Two modes:
  - **Live mode**: Prints + logs (good for interactive work)
  - **Background mode**: Silent logging + manual "feed" polling from the menu
- Logs written to internal flash (`/logs/`)
- Human-readable text format (easy to inspect over serial)

Design goal: Make long capture sessions practical even when connected via Thonny.

## DBC Strategy

We maintain **vehicle-specific** DBC files rather than generic ones:

- `volvo_c70_2000.dbc` — Focused heavily on the Convertible Roof Module (the original pain point).
- `honda_2003.dbc` — Focused on Real Time AWD, transmission, and powertrain for the CR-V.

This is intentional. Generic DBCs are often low quality for the specific modules we care about.

The parser in `dbc_engine.py` was improved to support comments and better Motorola decoding because real DBCs need these features.

## Current Limitations & Known Issues

- **Monolithic main.py** — Still the main integration point. Honda diag and deeper UDS flows not wired into interactive menu yet (use the module directly for now).
- **No SD card** — Internal flash `/logs/` fills fast. Highest priority QoL item.
- **CAN visibility on OBD** — 0 frames observed in real tests on both cars (even engine running, relay active, good wiring per user). Likely harness pin continuity on custom OBDII or Volvo relay/gateway behavior. Direct CEM tap is the known workaround.
- **DIY K-line in use** — Resistors + 2N2222A works for basic but no protection/spike immunity. Upgrade path documented in HARDWARE.md.
- **No physical UI** — Serial/WebREPL only.
- **Polling only** — No interrupts.
- **Safety** — Minimal guardrails on send / diag write paths (Honda write_memory is stubbed with warnings).
- **Context / Session management** — This project explicitly plans for AI context resets via excellent docs + git. See README handoff section.

## Future Architecture Goals

When we move toward a more mature device, we expect:

1. Better separation of concerns:
   - `core/` — Hardware drivers and low-level systems
   - `ui/` — Menu system + future physical UI
   - `modes/` or `apps/` — Diagnostic modes, logging, injection, etc.
   - `protocols/` — CAN, UDS, KWP2000, etc.

2. Event-driven or cooperative multitasking model (instead of giant `while True` loops).

3. A small scripting/runtime layer so advanced users can write their own tools on the device.

4. Clear safety boundaries between "read-only / diagnostic" and "write / invasive" operations.

## Decision Log (Notable Choices)

- **Logging before fancy UDS** — Because we don't yet know what the cars are actually saying. Logging + DBC is the fastest way to learn.
- **Background logging + unified K-line** — Essential for practical long RE sessions without terminal death.
- **Honda diagnostics in strict order 1-4** (security algo, tester, memory R/W, then more services) — User directive; implemented that way + later service expansions + isotp hooks.
- **Smart GC helpers** (threshold + force in logger/Honda/main) — Added after analysis of fragmentation from logging/dumps; only where high value.
- **Vehicle-specific DBCs** — Higher value than trying to make one perfect generic DBC.
- **Menu-driven for now + standalone modules** — Fastest way to make the device useful; advanced flows (Honda) developed in modules first then integrated.
- **Explicit docs for handoff** — Because long AI-assisted projects hit context limits. Git + these .md files are the handoff contract.

---

This document should be updated as major architectural decisions are made.
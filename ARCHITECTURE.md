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
├── main.py                 # God file. Contains menu, all modes, and orchestration.
├── can_logger.py           # Logging subsystem (the most advanced part currently).
├── dbc_engine.py           # DBC parser + live decoder.
├── dbc/                    # Vehicle-specific databases.
├── mcp2515/                # CAN controller driver.
├── kline.py                # K-line / KWP2000 driver (Volvo focused).
├── wifi.py                 # WiFi manager.
├── send_can.py             # Simple interactive message sender.
└── boot.py                 # Boot script (mostly empty).
```

### Key Observations

- `main.py` is currently ~300+ lines and contains almost all user-facing behavior. This is acceptable for now but will eventually need to be split.
- `can_logger.py` is the cleanest and most feature-rich module so far (supports background operation, decoded logging, file management).
- The DBC system was deliberately improved early because good logging + decoding is the highest-leverage activity for reverse engineering.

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

- **Monolithic main.py** — Hard to maintain as features grow.
- **No SD card** — Internal flash is limited. Serious logging will eventually need external storage.
- **No physical UI** — Everything goes through serial or WebREPL.
- **Polling only** — No interrupts on CAN or K-line yet.
- **Safety** — Very few guardrails around sending messages (this will need serious attention before injection/spoofing features).
- **Context / Session management** — Long development sessions in the AI tooling tend to bloat. Good documentation (this file + ROADMAP + commits) helps mitigate this.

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
- **Background logging** — Added because live printing becomes unusable during long captures.
- **Vehicle-specific DBCs** — Higher value than trying to make one perfect generic DBC.
- **Menu-driven for now** — Fastest way to make the device useful while developing.

---

This document should be updated as major architectural decisions are made.
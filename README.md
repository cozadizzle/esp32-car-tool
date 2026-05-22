# ESP32 Vehicle Multi-Tool

A portable, menu-driven diagnostic and reverse engineering tool for vehicles — inspired by the Flipper Zero, but focused on CAN bus, K-line, and vehicle ECUs.

**Current working name:** "ESP32 Car Tool" / "Vehicle Flipper"

## Hardware

- **MCU**: ESP32-S2 Mini
- **CAN Controller**: MCP2515 (via SPI)
  - SCK = 18, MOSI = 11, MISO = 9, CS = 5
- **K-line**: UART1 (TX=17, RX=16) at 10400 baud with 5-baud wakeup support
- **Interface**: Currently used via USB serial (Thonny). WiFi + WebREPL supported for wireless use.
- **Future**: Battery powered + physical buttons + small display planned.

## Goals

- Lower the barrier to vehicle reverse engineering and diagnostics.
- Be genuinely useful for real problems (e.g. diagnosing a 2001 Volvo C70 convertible top that won't move).
- Support both **live interaction** and **offline analysis** (strong logging + DBC decoding).
- Eventually support:
  - UDS over CAN
  - Module spoofing / gateway behavior
  - Firmware extraction
  - Bench testing ECUs
  - Direct CAN H/L tapping (not just OBD)
- Be open source and easy to replicate.

## Current Features (as of May 2025)

### Core
- Interactive colored menu over serial
- MCP2515 CAN driver (send/receive + status + basic error recovery)
- K-line / KWP2000 driver with Volvo-specific commands
- DBC parsing + live signal decoding (improved parser with comment support and better Motorola handling)

### Logging (Strong Focus)
- Live CAN logging with optional DBC decoding
- **Background logging mode** (log without flooding the terminal)
- Quick "feed logger" polling from the menu
- Logs saved to internal flash (`/logs/`)
- Ability to list and dump logs over serial

### DBC Support
- Solid Volvo C70 Convertible Roof Module focused DBC (with conditions, diagnostics, and fault codes)
- Comprehensive Honda 2003 CR-V AWD (Real Time AWD + transmission + engine + body + HVAC)

### Vehicle-Specific Tools
- Volvo "Diagnostic Mode" (K-line wakeup + CEM relay activation + CAN listen)
- Real Time AWD monitoring support on Honda CR-V

### Connectivity
- WiFi client
- WebREPL support

## Project Structure

```
esp32-car-tool/
├── main.py              # Main menu and orchestration (currently monolithic)
├── can_logger.py        # Advanced CAN logging (raw + decoded, background capable)
├── dbc_engine.py        # DBC parser + decoder
├── dbc/                 # Vehicle-specific DBC files
│   ├── volvo_c70_2000.dbc
│   └── honda_2003.dbc
├── mcp2515/             # MCP2515 driver
├── kline.py             # K-line driver (Volvo-focused)
├── wifi.py / wifi_config.py
├── send_can.py
└── boot.py
```

## Current Status

- The tool is **usable today** for capturing real CAN traffic on both target vehicles.
- Strong emphasis has been placed on **logging + DBC decoding** because that is currently the highest value activity.
- Code is still relatively early-stage (main.py is large, structure is flat).
- No SD card support yet.
- No physical UI yet.
- No UDS or advanced injection/spoofing yet.

## Next Priorities (see ROADMAP.md)

See `ROADMAP.md` for the current development plan.

## Getting Started (Development)

1. Open the folder in Thonny.
2. Upload the latest files to your ESP32-S2 Mini.
3. Connect via serial.
4. Load a DBC (option 4), then use logging options 10–17.

## Contributing / Replicating

This project is intended to be open and replicable. More documentation and hardware notes will be added as the design stabilizes.

---

**Note**: This project was born out of real necessity (a stuck convertible top on a 2001 Volvo C70) and a long-standing desire to make vehicle software hacking more accessible.
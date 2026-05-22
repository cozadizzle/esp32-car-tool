# Hardware Reference

This document describes the current hardware setup, pinouts, and known details for the ESP32 Vehicle Multi-Tool.

---

## Current Hardware

### Main Controller
- **MCU**: ESP32-S2 Mini
- **Flash**: Internal (limited — this is why SD card support is high priority)

### CAN Interface
- **Controller**: MCP2515 (8 MHz crystal assumed in current code)
- **Connection**: SPI
- **Pins** (current wiring):
  - `SCK`  → GPIO 18
  - `MOSI` → GPIO 11
  - `MISO` → GPIO 9
  - `CS`   → GPIO 5
- **SPI Bus**: `SPI(1)`
- **Baudrate**: Currently set to 10 MHz SPI clock
- **CAN Bitrate**: Typically 500 kbps (configurable in code)

### K-Line Interface
- **Protocol**: KWP2000 / ISO 9141 style
- **Physical Layer**: UART
- **Pins**:
  - `TX` → GPIO 17
  - `RX` → GPIO 16
- **UART**: `UART(1)`
- **Baud Rate**: 10400 (standard K-line)
- **Wakeup**: Manual 5-baud wakeup implemented in software

### Power
- Currently powered via USB (from computer or power bank).
- No battery management or deep sleep optimizations implemented yet.

### Connectivity
- USB Serial (primary development interface via Thonny)
- WiFi (STA mode supported)
- WebREPL (can be started from menu)

---

## Wiring Notes

### Current Pinout Summary

| Function       | GPIO | Notes                              |
|----------------|------|------------------------------------|
| CAN SCK        | 18   | SPI Clock                          |
| CAN MOSI       | 11   | SPI MOSI                           |
| CAN MISO       | 9    | SPI MISO                           |
| CAN CS         | 5    | Chip Select (active low)           |
| K-line TX      | 17   | Transmit to vehicle                |
| K-line RX      | 16   | Receive from vehicle               |

### Important Considerations

- The MCP2515 is currently **polled** (no interrupt pin connected yet). This limits performance during heavy traffic.
- K-line uses a direct UART connection. Level shifting may be required depending on the vehicle (many vehicles use 12V signaling on K-line).
- Always use proper protection (diodes, resistors, or transceivers) when connecting to real vehicles to avoid damaging the ESP32.

---

## Known Vehicle Connections

### Volvo C70 (2001 Convertible)
- Uses both **K-line** (for module wakeup and certain diagnostics) and **CAN**.
- The Convertible Roof Module (CRM) often requires a specific K-line sequence to activate the diagnostic relay in the CEM before CAN communication becomes available on the OBD port.

### Honda CR-V (2003 AWD Automatic)
- Primarily CAN-based.
- Real Time AWD system has its own module and specific messages (documented in `dbc/honda_2003.dbc`).

---

## Future Hardware Plans

### Planned Additions
- **MicroSD Card** — Highest priority for real-world use. Internal flash is too limited for long logging sessions.
- **Physical UI**:
  - Buttons (at least 4–5)
  - Small OLED (I2C) or TFT (SPI) display
- **Battery Power** — LiPo + charging circuit + power management.
- **Enclosure** — 3D printable or off-the-shelf case.
- **Better Protection** — CAN and K-line transceiver chips with proper isolation.

### Possible Future Hardware Variants
- ESP32-S3 or ESP32-C3 for more performance / features.
- Dual CAN bus support (some vehicles have multiple networks).
- OBD-II connector direct integration.

---

## Safety & Protection Notes

**Warning**: Connecting directly to a vehicle's CAN or K-line bus can be dangerous if done incorrectly.

Recommended practices:
- Use proper level shifters / transceivers (e.g., SN65HVD230 for CAN, or appropriate K-line chips).
- Add protection diodes and resistors.
- Never connect while the vehicle is running until you understand the electrical environment.
- Be extremely careful with injection and spoofing — you can brick modules or cause safety issues.

---

## Debugging Hardware

Current debugging is done almost entirely over USB serial.

Future improvements could include:
- Status LEDs (power, CAN activity, logging active, etc.)
- Physical reset / boot button access
- JTAG / debugging headers

---

## References

- Pin assignments are currently hardcoded in `main.py` and `kline.py`.
- MCP2515 driver lives in `mcp2515/`.
- K-line driver lives in `kline.py`.

When adding new hardware (SD card, display, etc.), document the pin choices and update this file.
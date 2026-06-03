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
- **CAN Bitrate**: Configurable. Volvo 2001 C70 HS-CAN on OBD (when relay active): **250 kbps**. Most later cars / Honda powertrain: 500 kbps. Always match the vehicle (see Volvo section below).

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

### ESP32 Side (from code in main.py and kline.py)

**CAN (MCP2515 via SPI bus 1):**
- SCK  → GPIO 18
- MOSI → GPIO 11
- MISO → GPIO 9
- CS   → GPIO 5

**K-Line (UART1):**
- TX → GPIO 17 (default in KLine class)
- RX → GPIO 16 (default in KLine class)

In the 5-baud wakeup (`kline.py`), the TX pin is temporarily reconfigured as a GPIO output to generate the break.

The `MCP2515` class takes SPI + CS as parameters (no hardcoded pins there). No interrupt pin is wired (`int_pin=None` — polled mode).

### OBD-II Connector Side (Female OBDII connector you're using)

When wiring your actual OBDII female connector to the ESP32 board:

| OBDII Female Pin | Signal          | Wire to (your board)                          | Notes |
|------------------|-----------------|-----------------------------------------------|-------|
| 4                | Chassis Ground (CGND) | Board GND (tie with pin 5)                   | Noisy body ground. Good for power return. |
| 5                | Signal Ground (SGND)  | Board GND (tie with pin 4) — **preferred reference** | Cleaner ground for K-line + CAN transceiver logic. |
| 6                | CAN High (HS-CAN)     | MCP2515 CANH                                 | Standard for powertrain CAN on your cars. |
| 7                | K-Line                | K-line transceiver data pin (to ESP GPIO 17/16) | Primary diagnostic line. Needs proper transceiver + protection (K-line is ~12V). |
| 14               | CAN Low (HS-CAN)      | MCP2515 CANL                                 | Standard for powertrain CAN on your cars. |
| 16               | Battery +12V          | Board power input (fuse + reverse diode recommended) | Main power source. |

**Ground recommendation (critical for your K-line + CAN setup):**
- Tie **both pin 4 and pin 5** together to your common GND on the adapter/board side.
- Pin 5 is the preferred clean reference for the K-line transceiver (single-ended, sensitive to ground noise) and the MCP2515 CAN transceiver.
- This is standard practice in commercial OBD adapters and gives best compatibility/noise immunity.

**Power:** Take +12V from pin 16. Add a fuse (e.g. 1-2A) and reverse-polarity protection diode before your 5V regulator for the ESP32-S2 Mini and transceivers.

### Current Real-World Test Observations (as of handoff prep)
- User is using a **real OBD-II female connector** (not pincher clips) wired to the ESP32 + MCP2515 + DIY K-line.
- **K-line**: Functional with DIY circuit (resistors in series for RX down to ~1.9V on GPIO 16; 2N2222A NPN transistor on TX side from GPIO 17). 5-baud wakeup and relay command work. Volvo CEM relay activation confirmed in prior tests. Sparse '02' bytes observed on K-line (on both Volvo and Honda) — these are real low-volume traffic (likely status/keepalive style), not noise or UART echo (ruled out by testing).
- **CAN on OBD**: 0 frames received in multiple sessions (engine running on Volvo, "everything 100% gold" wiring, relay activated via K-line, correct 250kbps, termination jumper removed). MCP2515 status clean. 
  - Strong suspicion: the custom OBD harness may not have full continuity on pins 6/14, or the Volvo C70's OBD port only exposes full HS-CAN after relay + additional gateway conditions.
  - **Recommended next test**: Direct tap at CEM (engine bay). Connector B: B7 White = CAN High, B8 Green = CAN Low (HS 250 kbps). Use twisted pair. K-line remains on OBD pin 7 / CEM D6.
- Always run Volvo mode (or manual relay + tester_present keep-alive) before expecting CAN on this platform.
- Grounds 4 + 5 are tied on the user's adapter (correct).

### Important Considerations

- **K-line transceiver required (ideal):** Do not connect ESP GPIO 17/16 directly to OBD pin 7. Use a proper K-line transceiver (e.g. L9637, MC33290, MC33660, etc.) with level shifting and protection. The code does 5-baud wakeup by driving the TX pin as GPIO.

**Your current DIY K-line level shifter (resistors + 2N2222A) — in active use:**
- RX: series resistors (divider) from OBD pin 7 → ~1.9 V on ESP GPIO 16 (safe for 3.3V).
- TX: 2N2222A NPN — ESP GPIO 17 (via ~1-4.7k base resistor) → emitter GND, collector pulls K-line low (with pull-up ~1k-10k to fused +12V).
- UART idle (TX high) → transistor off → K-line recessive high. TX low → dominant low.
- 5-baud in code reconfigures GPIO17 temporarily.
- **Risks**: No spike/TVS/overvoltage protection. Car power is noisy. Possible echo. Not for production/long harsh use. Upgrade to real transceiver for PCM work or extended sessions. Power pull-up from protected OBD16. Grounds 4+5 solid (pin 5 preferred).
- **CAN termination:** Jumper on MCP2515 **must be removed** on-car (vehicle provides the 120Ω pair). Confirmed removed in tests.
- **MCP2515 module:** Has its own transceiver (usually SN65HVD230 or equiv). Wire CANH/CANL to OBD 6/14. Needs 5V + 3.3V logic.
- **Protection**: Add TVS, fuses, etc. wherever possible.
- **Your vehicles (critical access notes):**
  - **2001 Volvo C70 (P80/early P2):** K-line (pin 7) is the primary OBD entry. HS-CAN (exactly **250 kbps**) on 6/14 **only after** K-line relay activation command to CEM (code: `activate_diagnostic_relay()` sends 84 40 13 B2 F0 03 7C). The relay usually stays closed only while a K-line session is kept alive — use `tester_present` (0x3E) to CEM (0x13) periodically. Volvo mode (main.py option 8) does wakeup + relay + CAN listen + auto keep-alive.
  - **2003 Honda CR-V (K24A1):** K-line on 7 for deep PCM access. CAN on 6/14 for body/AWD/etc. (powertrain often K-line heavy on this gen for flashing). Use 500 kbps for most traffic; diag at 0x7E0/0x7E8.
  - If OBD CAN gives nothing: go direct to modules (CEM B7/B8 white/green for Volvo HS; Honda PCM usually more direct on OBD but verify harness).

### Current Pinout Summary (ESP32 side)

| Function       | GPIO | Notes                              |
|----------------|------|------------------------------------|
| CAN SCK        | 18   | SPI Clock                          |
| CAN MOSI       | 11   | SPI MOSI                           |
| CAN MISO       | 9    | SPI MISO                           |
| CAN CS         | 5    | Chip Select (active low)           |
| K-line TX      | 17   | Transmit to vehicle (via transceiver) |
| K-line RX      | 16   | Receive from vehicle (via transceiver) |

See also the comments in `main.py` (Volvo diagnostic mode section) for vehicle-specific OBD/CAN access notes, and the detailed Volvo research section in `docs/2003_Honda_CRV_PCM_Research.md` (it contains the best current P80/P2 + CEM + 250kbps + relay keep-alive guidance).

### Future Hardware Plans

When adding SD card, display, buttons, etc., document the additional pins here and in code comments.

**Always verify your exact wiring against a multimeter/continuity tester and your vehicle's service manual before plugging in.** Incorrect grounds or shorts can cause weird behavior or damage.

---

## Known Vehicle Connections

### Volvo C70 (2001 Convertible)
- Uses both **K-line** (primary for OBD diagnostics + relay activation) and **CAN** (HS 250kbps gated behind CEM relay).
- The Convertible Roof Module (CRM) + other modules require K-line wakeup/relay (84 40 13 B2 F0 03 7C to CEM) before full CAN on OBD. Code in Volvo mode + kline.py handles keep-alive.
- **Current observation**: K-line works great with DIY circuit on real OBD connector. CAN on OBD: 0 frames in tests (see "Current Real-World Test Observations" above). Direct CEM tap (B7 white / B8 green) is the path forward for reliable powertrain/roof CAN.

### Honda CR-V (2003 AWD Automatic)
- Mix of K-line (deep PCM / reflashing on this gen) + CAN (AWD, body, etc.).
- Real Time AWD system has its own module and specific messages (documented in `dbc/honda_2003.dbc`).
- HondaDiagnosticSession targets the PCM at 0x7E0/0x7E8 (K-line or CAN via isotp). Security + memory access implemented; real keys still needed. K-line functional in tests; CAN visibility same OBD issue as Volvo.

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
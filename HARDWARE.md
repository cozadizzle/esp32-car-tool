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
- WiFi (STA mode supported, robust manager in wifi.py)
- WebREPL (improved; menu option 9 + option 5 integration; see below)

### Wireless (WiFi + WebREPL) - Primary Path for Wireless-First + Host Client
**Current implementation (2026-06 wireless enhancements):**
- `wifi.py`: WiFiManager with auto-connect support (via wifi_config.AUTO_CONNECT), detailed full_status() (IP, MAC, RSSI, essid), get_ip/get_mac, graceful mDNS stub (dhcp_hostname or note; std MP builds have limited/no full mDNS responder).
- `wifi_config.py`: SSID/PASS + AUTO_CONNECT + extensive comments on one-time `import webrepl_setup` (over serial USB) for password. Creates webrepl_cfg.py. Host client notes.
- `boot.py`: Auto WiFi + WebREPL start block (if AUTO_CONNECT and webrepl_cfg present). Non-fatal.
- `main.py`: Menu 5 is now rich "WiFi Menu (scan / connect / saved / status / WebREPL)": full wlan.scan() with RSSI-colored list + security (Open/WPA2 etc), password prompt (noted visible on serial), save to wifi_config.py (multi NETWORKS list + primary for compat), disconnect, full_status (dicts machine-friendly for host TUI e.g. connected/ip/mac/rssi/essid), manage saved, toggle AUTO, direct WebREPL. Post-connect save+WebREPL offer. Menu 9 improved "Start WebREPL..." with security warnings, cfg detection, exact ws://IP:8266/ instructions, host TUI note. Header shows IP when connected (via print_wireless_summary). esp_status includes wireless block + BT limitation note.
- WebREPL: Starts on 8266. Use http://micropython.org/webrepl/ (enter ws://IP:8266/ + password). For security: **always run webrepl_setup first over serial** (never "no password").
- Auto on boot: Set AUTO_CONNECT=True after configuring + webrepl_setup. Device boots ready for wireless REPL.
- Host client support: Prints ready-to-use ws://IP info. Serial primary for password/setup (one-time). Future WebREPLTransport in host TUI (per docs/HOST_CLIENT_PLAN.md) for wireless rich UI (live views, skills, no USB tether).
- Discovery: IP/MAC from menu 5/7 or wifi.full_status(). mDNS: best-effort (dhcp_hostname); for reliable use router lease table, mDNS app, or assign static IP in config. No complex mdns lib added (keep deps zero).

**Setup steps for wireless (practical):**
1. USB serial once: edit wifi_config.py (your SSID/PASS), run `import webrepl_setup`, set strong pw + E for boot (note: may touch boot.py; our auto logic survives).
2. Reboot or menu 5 (new full WiFi menu) → 1.scan → select + enter pw → save option → WebREPL offer. Or manual connect.
3. Use menu 5 options for scan/list/saved/manage/status/disconnect or menu 9 (or auto) to start WebREPL.
4. From host: use the webrepl client page or (future) the TUI client over ws. Menu 5 status prints the ws:// ready for copy.

**Tradeoffs / notes**: WebREPL is full Python REPL (bypass menu via exec if needed for host), but text/REPL based (host client adds the TUI polish). No auth on initial webrepl without setup. WiFi uses STA (joins existing network; needs router/AP for most use; ESP-NOW alt for no-router peer).

### Bluetooth / BLE Limitations & Alternatives (S2 Specific)
**ESP32-S2 Mini has NO Bluetooth hardware at all** (confirmed: no BT/BLE radio in silicon; only WiFi). See searches + Espressif docs. Native `bluetooth` module or BLE GATT REPL impossible on this board.
- **Current solution (prioritized)**: WiFi + robust WebREPL (above). This is the practical wireless REPL path for the host TUI client. Pure WiFi improvements (auto, status, mDNS hints, security) were focus.
- **Alternatives for "REPL over Bluetooth"**:
  - **External BLE UART module** (e.g. HM-10 / AT-09 / CC2541 clones): Wire to spare UART (e.g. UART2 on available GPIOs like 3/4 or 13/14; check free pins beyond CAN/K-line/SPI). Use AT commands for BLE serial emulation (pair as "BLE UART"), then on host treat as virtual serial or custom. On-device: simple UART read/write loop for REPL proxy (not full webrepl; implement custom REPL-over-BLE or forward). Adds wiring complexity, power, another module. Not "native".
  - **Migrate board**: ESP32-S3 (or S3 Mini) has BLE (but **no Classic BT**). Use `bluetooth` module in MP for GATT service (e.g. Nordic UART Service / NUS for REPL-like). Would allow BLE REPL stub/service. S3 also faster/more RAM. Update pins in code/HARDWARE if switching. C3 similar (BLE).
  - **ESP-NOW** (WiFi-based, no AP/router needed): `import espnow` available in MP for ESP32. Peer-to-peer broadcast/unicast (MAC addressed). Can implement custom lightweight "REPL" or command channel (e.g. send exec snippets, recv results) between device + host (host needs ESP-NOW capable too, e.g. another ESP or Linux driver). Good for direct wireless without infrastructure; lower latency than full TCP/WebREPL in some cases. Not a drop-in REPL (would need protocol layer on top of espnow.send/recv + irq). Viable future add for no-router field use.
  - **Add-on / hybrid**: USB BLE dongle on host side + WiFi on device (current); or full custom.
- **Recommendation**: Stick with WiFi/WebREPL for now (robust, no extra hardware, directly supports host client plan). Documented path exists for BT boards or external. No BLE code added to device (wouldn't run on S2); placeholder comments + this section instead.
- Update: If moving to S3, add ble_repl.py or integrate bluetooth module + GATT REPL service (NUS or custom characteristic for exec/eval).

See also: wifi_config.py comments, main.py wireless funcs, ROADMAP host client WebREPL future.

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
- **ESP32-S3 (or S3 Mini)**: Recommended for Bluetooth path. Adds BLE radio (use `bluetooth` MP module for GATT REPL / NUS service as "REPL over Bluetooth" alternative or complement to WebREPL). Also more RAM/CPU. See "Bluetooth / BLE Limitations" section above. Pins mostly compatible but verify SPI/UART.
- ESP32-C3: Similar BLE, RISC-V core.
- Dual CAN bus support (some vehicles have multiple networks).
- OBD-II connector direct integration.
- External BLE module on S2 (UART add-on) as stopgap if staying on current board.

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
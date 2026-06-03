# 2003 Honda CR-V PCM Research Document

**Target Vehicle**: 2003 Honda CR-V AWD Automatic (K24A1 engine)
**Target ECU**: Keihin PCM (likely 37820-PPA-xxx series)
**MCU**: Hitachi/Renesas SH705x family (commonly SH7058 1MB with internal flash)
**Goal**: Reverse engineer enough to perform security access, read memory, and eventually edit fuel/ignition maps.

---

## Current Understanding

### ECU Details
- 2003 CR-V AWD uses Keihin ECU with SH7055/SH7058 microcontroller.
- Flash is internal to the MCU in most cases.
- Small serial EEPROM (e.g. 95040) typically handles immobilizer data separately.

### Communication
- Primary diagnostic interface on OBD port is **K-line** (ISO 9141-2 / KWP2000 style) for deeper access on this generation.
- CAN is present on the vehicle (used for AWD, ABS, body, etc.) but full PCM reflashing on 2002-2006 models is often K-line based.
- Common diagnostic addresses: `0x7E0` (physical request) / `0x7E8` (response).

### Security Access
- Uses UDS/KWP-style `SecurityAccess` service (0x27).
- Most relevant algorithm for this era appears to be the **0x27 0x01** variant (2-byte seed → 2-byte key).
- Algorithm discovered via public research (HondaReflashTool):
  ```python
  s = int.from_bytes(seed, 'big')
  temp = (s * k1) % k2 if k2 != 0 else s * k1
  key = (temp ^ (s + k0)) & 0xFFFF
  ```
- Keys are per-ECU/calibration. Stored in lookup tables in commercial tools.

**Status**: Algorithm fully implemented in `honda_diagnostics.py` (HondaSecurity._algo_0x01 + calculate_key + key DB + load from text in ECUS_KEYS format). Specific real keys for 2003 CR-V AWD PPA-series ECUs **still needed** (the blocker for actual memory reads). See `docs/example_ecus_keys.txt` for the exact load format and how to use with `security.load_keys_from_text()`.

### Memory / Calibration Access
- Service `ReadMemoryByAddress` (0x23) and `WriteMemoryByAddress` (0x3D) are expected.
- Exact address/length encoding and requirements (programming session + security access) need validation on this specific ECU.
- Fuel maps are located in the calibration area of the flash.

---

## Known / Suspected Services (2002-2006 K-series)

| Service | Name                              | Notes |
|---------|-----------------------------------|-------|
| 0x10    | DiagnosticSessionControl          | 0x01 Default, 0x02 Programming (gateway to security + mem) |
| 0x11    | ECUReset                          | Hard / key-cycle / soft |
| 0x1A    | ReadDataByIdentifier (legacy)     | 1-byte DIDs common on early K-series |
| 0x22    | ReadDataByIdentifier (UDS)        | 2-byte DIDs |
| 0x23    | ReadMemoryByAddress               | Main dump method. SH705x uses 3+1 or 4+2 byte formats (not full UDS format nibble). 0x78 NRC retry handled. |
| 0x27    | SecurityAccess                    | 0x01 level primary (algo implemented). Keys per ECU/cal. |
| 0x2E    | WriteDataByIdentifier             | VIN, config, adaptations (dangerous) |
| 0x31    | RoutineControl                    | Self-tests, erase, checksums, immobilizer sequences |
| 0x3D    | WriteMemoryByAddress              | Map editing (EXTREMELY dangerous — stubbed with warnings in current code) |
| 0x3E    | TesterPresent                     | Keep-alive (mandatory during long mem ops) |

**Implementation status in honda_diagnostics.py (as of handoff)**: All of the above except full 0x3D write (stub that refuses) are present with state tracking, NRC pretty-print, SH705x-specific comments for 0x23, gc helpers, and optional ISO-TP for multi-frame. Built in exact user-specified order: 1. security, 2. tester, 3. memory R/W, 4. remaining services. See module docstring + example usage block at bottom of the .py file.

---

## Research Sources

- [HondaReflashTool](https://github.com/bouletmarc/HondaReflashTool) – Best public source for security algorithms and key formats.
- RomRaider SH705x threads (techniques transferable from Nissan work on same MCU family).
- PCMflash commercial tool documentation (supports these exact ECUs via K-line).
- Historical PGMFI.org and Honda-Tech discussions (somewhat fragmented due to old commercial conflicts).

---

## Next Research Priorities

1. **Obtain real keys** for at least one 2003 CR-V AWD calibration (or close). Load via `HondaSecurity.load_keys_from_text(open("docs/example_ecus_keys.txt").read())` or register_key. This is the single biggest blocker to `unlock_pcm()` + memory dumps.
2. Capture real diagnostic session traffic on the car (K-line or CAN) using the device's logger + `id_filter=DIAG_ID_FILTER` or K-line listen while a tool is talking to the PCM. This will give more DIDs, routines, and possibly key material.
3. Confirm exact mix + get CAN visibility on OBD (see HARDWARE.md current observations — may need CEM tap for full picture).
4. Get physical dump of 37820-PPA ECU for GHIDRA (or at least more public keys/ROMs).
5. Integrate the HondaDiagnosticSession + ISO-TP into the main menu for one-button use (post-handoff task).
6. Once unlocked: locate fuel/ignition maps via 0x23 reads, validate with known values, plan safe write path (with erase routine 0x31 + checksums).

---

## Current Blockers

- Lack of specific seed/key values for the 2003 CR-V AWD PCM (the 0x27 unlock gate).
- 0 frames on OBD CAN during tests (harness / relay / gateway issue — see HARDWARE + STATUS).
- Limited public full ROM dumps + keys for exact PPA-series.
- Honda diag module is complete and tested in simulation; needs real keys + real traffic to validate 0x23 etc. on the car.

---

## Related Documents

- `honda_diagnostics.py` – **The** implementation (full services in order, security algo + key DB, memory with SH705x notes, isotp optional, state, gc, logger integration). Read the module docstring first, then the big EXAMPLE USAGE comment block at the bottom.
- `docs/example_ecus_keys.txt` – Exact format + loading instructions for real keys.
- `honda_2003.dbc` – Current CAN database (AWD + powertrain focus).
- `docs/REVERSE_ENGINEERING.md` + `docs/LOGGING_GUIDE.md` – How to capture traffic to feed this research.
- `HARDWARE.md` – DIY K-line circuit in use + OBD pin table + CEM tap instructions.
- `STATUS.md` / `ROADMAP.md` – Current state of integration (module ready, menu wiring pending).

---

**Status (handoff prep)**: Security algorithm + full diagnostic services (0x10/11/1A/22/23/27/2E/31/3D-stub/3E) + tester keep-alive + ISO-TP option + SH705x memory notes + key DB/loader + gc + logger hooks **all implemented** in `honda_diagnostics.py` following the 1-4 priority order. Module is production-ready for use from Python/REPL. 

**Still missing for actual PCM work on car**:
- Real ECU keys (biggest blocker)
- Menu integration (easy follow-up)
- Verified 0x23 traffic / memory layout from this exact 37820-PPA calibration (capture first)
- CAN visibility on the OBD harness (current test blocker, see HARDWARE.md)

The Volvo research section at the bottom of this file remains the best single source for 250kbps + relay + keep-alive + CEM tap details. Use it together with main.py option 8 and kline.py.

---

## 2001 Volvo C70 2.4L Additional Research (for CAN/K-line access on OBD)

**Platform note**: 2001 C70 (1st gen, 1997-2005) is primarily P80 platform (related to 850/S70), not full P2 (P2 is S60 2001+, V70 etc.). Electronics and CAN are similar but C70 has more limited CAN presence and relies heavily on K-line for OBD diagnostics.

**Bus speeds (P2-era, applicable to early 2000s Volvos including C70)**:
- High Speed (HS) CAN (powertrain/ECM/TCM/ABS): **250 kbps** on pre-2005 models (facelift ~2005+ went to 500kbps). This is the one on OBD pins 6/14 when accessible.
- Low Speed (LS/body) CAN: ~125 kbps, sometimes on pins 3/11.

**OBD Port**:
- Primary protocol: **K-line (ISO 9141-2 / KWP2000) on pin 7 at 10.4 kbps**.
- CAN on OBD (pins 6=High, 14=Low for HS) is **gated behind diagnostic relay in the CEM**.
- To enable: Send K-line command to CEM to close the relay. The command in the code `activate_diagnostic_relay()` sends exactly the common one: `84 40 13 B2 F0 03 7C` (Control Routine, connect diagnostic relay).
- Once relay is active, HS-CAN should appear on 6/14 at 250kbps. Low-speed on 3/11.
- Important: The relay often stays open only while a K-line diagnostic session is active. Keep sending TesterPresent (0x3E) periodically on K-line to the CEM (0x13) to keep it open. The improved Volvo Diagnostic Mode in main.py now does this automatically while listening on CAN.

**Direct tap for reliable CAN (recommended if OBD doesn't give traffic)**:
- Tap at the CEM (located in engine bay under driver side cowl / passenger footwell area depending on RHD/LHD).
- Connector B on CEM:
  - HS-CAN: B7 White = CAN High, B8 Green = CAN Low.
- Maintain twisted pair. LS-CAN on B19/B20 (also white/green).
- K-line on CEM D6 to OBD pin 7.
- Many P2 hackers tap here or at other modules (e.g. seat, audio) for clean access without the relay/gateway.

**Practical for your MCP2515 setup**:
- Use 250000 bitrate for HS-CAN (code updated to this for Volvo context).
- Always do K-line relay activation first.
- Keep K-line session alive (tester_present) while doing CAN work.
- If still no frames on OBD: the "pinned" OBD connection may not have CAN H/L fully wired/pinned, or this specific C70's OBD doesn't fully expose the bus without additional steps. Try direct tap at CEM using the white/green wires.
- Projects like martonn98/VolvoP2_CAN and drpioneer/Volvo-P2-informer have MCP2515 code, IDs, and relay keep-alive for similar P2 cars (S60 2000-2001 2.4T etc.). Use 250kbps, 11-bit IDs.

**Testing on your device**:
- With engine running + relay activated + keep-alive, you should see powertrain traffic (RPM, speed, etc.) if CAN is connected.
- Current tests on your setup still show 0 CAN frames (clean status, no errors), pointing to wiring/pinout on the CAN side of your OBD harness rather than software or bitrate (crystal 8MHz is correct).
- K-line side works well for monitoring and commands.

See also the main Volvo DBC (now notes 250kbps) and updated Volvo mode code which keeps the K-line session alive while CAN listening.

**Resources**:
- Swedespeed threads on OBD-II CAN/ISO9141, CAN bus through OBDII, CEM.
- GitHub: martonn98/VolvoP2_CAN (relay, IDs, MCP2515), drpioneer/Volvo-P2-informer (MCP2515 for 2000-2001 2.4T), damienmaguire/Volvo-V70-P2-CAN-Reverse-Engineering (DBC + IDs for similar).
- Wiring diagrams via VIDA/VADIS or service manuals for exact CEM pins.

If you can get a clean tap at the CEM white/green pair, that will likely give you the CAN traffic you're looking for. K-line is already working for your roof module needs.
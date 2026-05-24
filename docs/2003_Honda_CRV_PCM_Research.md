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

**Status**: Algorithm known in general form. Specific keys for 2003 CR-V AWD PPA-series ECUs still needed.

### Memory / Calibration Access
- Service `ReadMemoryByAddress` (0x23) and `WriteMemoryByAddress` (0x3D) are expected.
- Exact address/length encoding and requirements (programming session + security access) need validation on this specific ECU.
- Fuel maps are located in the calibration area of the flash.

---

## Known / Suspected Services (2002-2006 K-series)

| Service | Name                              | Notes |
|---------|-----------------------------------|-------|
| 0x10    | DiagnosticSessionControl          | 0x01 Default, 0x02 Programming common |
| 0x27    | SecurityAccess                    | Primary unlock mechanism |
| 0x22    | ReadDataByIdentifier              | ECU ID, calibration strings, etc. |
| 0x23    | ReadMemoryByAddress               | Main method for dumping calibration |
| 0x3D    | WriteMemoryByAddress              | For editing maps (dangerous) |
| 0x3E    | TesterPresent                     | Keep session alive |
| 0x31    | RoutineControl                    | Various ECU routines |

---

## Research Sources

- [HondaReflashTool](https://github.com/bouletmarc/HondaReflashTool) – Best public source for security algorithms and key formats.
- RomRaider SH705x threads (techniques transferable from Nissan work on same MCU family).
- PCMflash commercial tool documentation (supports these exact ECUs via K-line).
- Historical PGMFI.org and Honda-Tech discussions (somewhat fragmented due to old commercial conflicts).

---

## Next Research Priorities

1. **Obtain real keys** for at least one 2003 CR-V AWD calibration (or a very close one).
2. Confirm exact diagnostic protocol mix (K-line vs CAN) on the target vehicle.
3. Capture a full working diagnostic session (ideally with a tool that can do memory reads).
4. Get a physical dump of a 37820-PPA series ECU (via KTAG/PCMflash or chip-off) for GHIDRA analysis.
5. Locate the 0x27 handler in firmware to confirm or discover the exact algorithm + any anti-brute-force logic.

---

## Current Blockers

- Lack of specific seed/key values for the 2003 CR-V AWD PCM.
- Limited public full ROM dumps for this exact ECU family.
- Need physical access to an ECU or vehicle for traffic capture / testing.

---

## Related Documents

- `honda_diagnostics.py` – Current implementation of diagnostic session handling.
- `honda_2003.dbc` – Current CAN database for the vehicle.
- `docs/REVERSE_ENGINEERING.md` – General methodology.

---

**Status**: Early research phase. Foundation code exists. Major blocker is obtaining real keys + deeper protocol understanding for this specific ECU.
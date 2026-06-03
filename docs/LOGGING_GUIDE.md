# Logging Guide

The logging system is currently one of the most powerful and practical features of this tool. This guide explains how to use it effectively for reverse engineering.

---

## Why Logging Matters

Before you can build fancy features (UDS, injection, spoofing, etc.), you need to understand what the car is actually saying. Good logging + DBC decoding is the fastest way to learn a vehicle's network.

---

## Logging Modes

### 1. Live Logging (Options 10 & 11)

- Prints every frame to the terminal **while** writing to disk.
- Good for short sessions where you want to watch what's happening in real time.
- Can be overwhelming if the bus is busy.

**Best used when**:
- You're actively triggering events and want immediate visual feedback.
- You're testing whether a DBC is decoding correctly.

### 2. Background Logging (Options 15 & 16)

- Starts the logger but **returns to the menu immediately**.
- No constant scrolling text.
- The menu shows `[LOG]` in green when active.
- Supports `id_filter` and initial `notes` / `vehicle` (see can_logger.start).

**Best used when**:
- You want to log for long periods (driving, actuating modules, etc.).
- You want to keep using other menu functions while logging.

### 3. Feeding the Logger (Option 17)

- Performs a quick burst of CAN reads (~400 frames) and feeds them to the active log.
- Very little output — just a summary of how many frames were captured.
- Automatically triggers smart `gc_collect(threshold_kb=64)` when logger active.

**Best used when**:
- You're in background mode and want to collect data without filling your terminal.
- You can repeatedly press 17 while working on the car.

---

## Recommended Workflows

### For the Volvo C70 Roof Problem

1. Load the Volvo DBC (option 4).
2. Use **16** (Background Logging with DBC).
3. Use the Volvo Diagnostic Mode (option 8) — it activates relay + keeps K-line tester_present alive while you CAN listen.
4. Repeatedly use **17** to feed frames (or drive/actuate roof).
5. Optionally start **19** (K-line Listen) — if a CAN logger is active it will offer to unify K-line traffic into the same log via `log_kline()`.
6. When something interesting happens (roof tries to move, fault appears), stop with **12**.
7. Dump the log with **14** and analyze it. Use `can_logger.add_note("roof moved 3cm then stopped")` from REPL if needed mid-session.

### For the Honda CR-V AWD / PCM Work

1. Load the Honda DBC.
2. Start background logging (**16**).
3. Drive the car or actuate 4WD-related systems. For diag traffic use `id_filter` (from Python: `can_logger.start(..., id_filter=(0x7E0,0x7E8))` or the DIAG_ID_FILTER from honda_diagnostics).
4. Use **17** periodically.
5. Use **19** K-line listen for PCM traffic (unifies if logger running).
6. Stop and review logs.
7. Later: `from honda_diagnostics import HondaDiagnosticSession, DIAG_ID_FILTER` and enable_logging on the session for automatic capture of all diag frames.

---

## Log File Format

Logs are written as plain text to `/logs/` on the device.

Example CAN line:
```
[00001234] 2A0 8  01 23 45 67 89 AB CD EF  | ConvertibleTopStatus | RoofState:3 MovementDirection:1 ...
```

K-line lines (when using option 19 or log_kline):
```
[00004567] KLINE RX: 84 40 13 B2 F0 03 7C
[00004580] KLINE TX: 03 7C ...
```

Fields:
- `[rel_ms]` — Milliseconds since logging started
- ID (hex) or KLINE direction
- DLC + Data bytes (hex)
- Optional decoded signal output (when DBC decoding is enabled)
- User notes via `can_logger.add_note("note text here")` appear as special lines.

---

## Retrieving Logs

Since there is no SD card yet, you must pull logs over serial:

1. Use option **13** to list logs.
2. Use option **14** to dump a specific log to the terminal.
3. Copy the output from Thonny and save it on your computer.

**Tip**: When dumping long logs, you may want to increase the serial buffer or copy in chunks.

---

## Best Practices

- Always load a relevant DBC before starting decoded logging.
- Use background mode (15/16) + periodic "Feed" (17) for long sessions.
- For diagnostic traffic only: start with `id_filter` (e.g. Honda `DIAG_ID_FILTER` from honda_diagnostics) or use it in Honda session + enable_logging.
- Use **19 K-line Listen** while a CAN logger is active — it will unify everything into one file (huge for correlating roof commands vs CAN vs K-line).
- Add notes with `can_logger.add_note("roof command sent, expected state 4")` or mid-session.
- Stop logging cleanly (**12**) before pulling the USB cable. GC happens automatically on stop/feed when threshold met.
- Give logs meaningful names after dumping (e.g. `volvo_roof_2001_20250603_bg.txt`).
- Keep good git commits of DBCs + key files as you refine from captures.
- After heavy log dumps or long Honda memory reads: the smart gc_collect helpers fire; you can also hit option 18.

---

## Future Improvements (Planned)

- Better timestamping (absolute time)
- Structured export formats (CSV, candump, python-can, SavvyCAN)
- Log replay on the device
- SD card support (will make retrieval much easier + larger sessions)
- Automatic log rotation / size limiting
- Direct integration of Honda diag traffic into logger from menu

---

Use the logging tools aggressively. Unified CAN + K-line sessions are the fastest way to reverse modules like the Volvo roof and Honda PCM. The more real data (with notes!), the faster everything improves. See also REVERSE_ENGINEERING.md.
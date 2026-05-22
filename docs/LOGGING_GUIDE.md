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

**Best used when**:
- You want to log for long periods (driving, actuating modules, etc.).
- You want to keep using other menu functions while logging.

### 3. Feeding the Logger (Option 17)

- Performs a quick burst of CAN reads (~400 frames) and feeds them to the active log.
- Very little output — just a summary of how many frames were captured.

**Best used when**:
- You're in background mode and want to collect data without filling your terminal.
- You can repeatedly press 17 while working on the car.

---

## Recommended Workflows

### For the Volvo C70 Roof Problem

1. Load the Volvo DBC (option 4).
2. Use **16** (Background Logging with DBC).
3. Use the Volvo Diagnostic Mode (option 8) or manually trigger roof commands.
4. Repeatedly use **17** to feed frames.
5. When something interesting happens (roof tries to move, fault appears), stop with **12**.
6. Dump the log with **14** and analyze it.

### For the Honda CR-V AWD

1. Load the Honda DBC.
2. Start background logging (**16**).
3. Drive the car or actuate 4WD-related systems.
4. Use **17** periodically.
5. Stop and review logs.

---

## Log File Format

Logs are written as plain text to `/logs/` on the device.

Example line:
```
[00001234] 2A0 8  01 23 45 67 89 AB CD EF  | ConvertibleTopStatus | RoofState:3 MovementDirection:1 ...
```

Fields:
- `[rel_ms]` — Milliseconds since logging started
- ID (hex)
- DLC
- Data bytes (hex)
- Optional decoded signal output (when DBC decoding is enabled)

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
- Use background mode + periodic "Feed" for long sessions.
- Stop logging cleanly (**12**) before pulling the USB cable.
- Give logs meaningful names after dumping them on your computer (e.g., `volvo_roof_attempt_03.txt`).
- Keep good git commits of your DBCs as you refine them from real captures.

---

## Future Improvements (Planned)

- Better timestamping (absolute time)
- Structured export formats (CSV, candump, etc.)
- Log replay on the device
- SD card support (will make retrieval much easier)
- Automatic log rotation / size limiting

---

Use the logging tools aggressively. The more real data you capture from the cars, the faster the DBCs and custom tools will improve.
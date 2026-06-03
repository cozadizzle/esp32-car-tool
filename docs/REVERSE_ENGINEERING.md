# Reverse Engineering Guide

This document describes the recommended workflow for using this tool to understand and work on real vehicles.

---

## Philosophy

The fastest way to make progress on unknown vehicles is:

**Log → Decode → Understand → Build targeted tools**

We deliberately focused on excellent logging + DBC support early because everything else depends on it.

---

## Recommended Workflow

### 1. Preparation

- Make sure you have a solid DBC for the vehicle (option 4).
- Connect safely (real OBDII connector or verified harness; tie grounds 4+5 prefer 5; DIY K-line or proper transceiver; remove MCP2515 termination jumper).
- For Volvo: know you must do K-line relay activation + keep-alive to see CAN on OBD.
- For modules that are asleep, know the wakeup method (K-line 5-baud + specific commands, ignition, etc.).

### 2. Capture

Use the logging system (see `LOGGING_GUIDE.md`):

- **Background logging (15/16) + periodic "Feed" (17)** is usually best for real work on the car.
- **K-line Listen (19)** — especially powerful when a CAN logger is already running (unifies traffic).
- **Volvo Diagnostic Mode (8)** for roof work: does relay + auto tester_present keep-alive while listening on CAN @250kbps.
- Capture "normal" + specific trigger events (roof button, 4WD slip, faults).
- Use `id_filter` (Python) or Honda `DIAG_ID_FILTER` when you only care about diagnostic traffic.
- Add notes with `can_logger.add_note(...)` or during K-line listen.

### 3. Analyze

- Stop (12), list (13), dump (14).
- Look for patterns:
  - IDs that appear/change on action X.
  - K-line commands before/after state changes (correlate via unified log).
  - Decoded values from DBC.
- Refine DBC (CM_ comments are your friend).

### 4. Iterate + Build Targeted Tools

- Update DBC.
- Re-test logging.
- When you understand a module: move to `honda_diagnostics.py` (or future equivalents) for active sessions.
- Add custom helpers.

---

## Vehicle-Specific Tips

### Volvo C70 Convertible Top

- Start with **option 8 (Volvo Diagnostic Mode)**: K-line wakeup + CEM relay activation (the magic 84 40 13 B2 F0 03 7C) + CAN listen @250kbps **with automatic tester_present keep-alive** (this is key — relay drops without it).
- Also run **19 K-line Listen** in parallel (unifies with CAN log).
- Pay close attention to:
  - `ConvertibleTopStatus` (0x2A0) — RoofState 4-bit + movement/fault bits
  - `ConvertibleTopConditions` (0x2A2), `ConvertibleTopDiagnostics` (0x2A3)
  - 0x2A1 command messages you can reverse
- Log successful + failed + inhibited attempts. Use notes liberally.
- If no CAN on OBD: tap CEM B7 (white)/B8 (green) directly.

### Honda CR-V AWD + PCM

- Background log + K-line listen for AWD/CVT traffic (0x280/281 etc.).
- For PCM deep work: use the `honda_diagnostics` module directly (see its example at bottom + 2003_Honda... research doc).
  - Order was followed: security (0x27 + keys) first, then tester_present, then memory R/W (0x23/3D with SH705x notes), then other services.
  - ISO-TP available for multi-frame responses (memory dumps etc.).
  - Use `DIAG_ID_FILTER` + logger integration.
- Once you have real keys (from capture or purchase), `unlock_pcm()` + `read_memory_by_address()` become the path to fuel maps.
- AWD: log while slipping one wheel or on dirt; watch ATF temp + solenoid states.

---

## Common Techniques

### Finding Interesting Messages

- Log with no DBC first (raw).
- Trigger one specific action repeatedly.
- Look for IDs that only appear (or change) during that action.

### Understanding State Machines

Many body and comfort modules use state machines. Look for:
- Status messages that report current state
- Command messages you can send
- Inhibit / condition messages (why something is blocked)

### Dealing with Sleepy Modules

Many ECUs go to sleep. Common wakeup methods:
- K-line 5-baud wakeup
- Specific CAN messages
- Ignition on / door open / etc.
- Sometimes the module needs a diagnostic session start first.

---

## Safety Rules

- Start with **read-only** work (logging, decoding).
- Only move to sending messages once you have a good understanding.
- Never assume you know what an ID does — verify with logging.
- Be extremely careful with anything involving brakes, airbags, engine control, or security systems.

---

## When to Build / Use Custom Tools (Current State)

Once you have reliable logging + DBC:
- Use **can_logger** + **kline** for passive + unified capture (options 15-19 + 8).
- For Honda PCM: import `HondaDiagnosticSession` + `HondaSecurity` (from honda_diagnostics). It already has the security algorithm, key loading, memory read (SH705x), tester keep-alive, isotp option, state tracking, and gc. See the big example comment block at the bottom of the file.
- Wire things into main menu later (post-handoff task).
- Only then consider send/inject (with extreme caution and future safety prompts).

**Current modules for advanced RE (use from REPL or scripts on device)**:
- `can_logger` (start with filters/notes, log_kline, add_note, gc)
- `kline` (listen with logger=can_logger.logger)
- `honda_diagnostics` (the big one for 2003 CR-V PCM work)
- `isotp` (create_isotp or pass to Honda session)
- `dbc_engine` (for offline decode of dumped logs too)

---

## Long-Term Vision

The end goal is to have a device where, for a car you care about, you can:
1. Plug in (or WebREPL wireless)
2. Load the car's profile / DBC
3. Have rich tailored tools (roof diagnostics + control, AWD health, PCM memory/fuel map editor, module emulation, etc.)

This only becomes possible through patient reverse engineering using the logging + diag tools we have today. The docs + git are set up so you (or a new agent) can pick up after context resets without losing weeks of context.

---

**Remember**: Every good capture + note makes the next session more powerful. Log aggressively (background + K-line unified), use the Honda module when ready for active work, and commit the refined DBCs/keys/docs. Safety first on anything that moves the car or reprograms ECUs.
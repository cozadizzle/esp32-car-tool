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

- Make sure you have a solid DBC for the vehicle (or start with a basic one).
- Connect safely (use proper protection on CAN and K-line).
- For modules that are asleep, know the wakeup method (K-line 5-baud, specific CAN messages, ignition state, etc.).

### 2. Capture

Use the logging system (see `LOGGING_GUIDE.md`):

- **Background logging + periodic "Feed"** is usually best for real work.
- Capture both "normal" driving/operation and specific events you're interested in (roof movement, 4WD engagement, fault conditions, etc.).

### 3. Analyze

- Dump logs from the device.
- Open them on your computer.
- Look for patterns:
  - Which IDs appear when you do X?
  - Which IDs change when a module wakes up?
  - What do the decoded values look like?
- Refine your DBC based on observations.

### 4. Iterate

- Update the DBC with new signals you discover.
- Re-test by logging with decoding enabled.
- Add custom Python helpers in future sessions when you have enough understanding.

---

## Vehicle-Specific Tips

### Volvo C70 Convertible Top

- The roof module often requires a K-line sequence to wake up the diagnostic path.
- Use option 8 (Volvo Diagnostic Mode) as a starting point.
- Pay close attention to:
  - `ConvertibleTopStatus` (0x2A0)
  - `ConvertibleTopConditions` (0x2A2)
  - Fault codes and inhibit flags
- The roof has a state machine — log both successful and failed movement attempts.

### Honda CR-V AWD

- Focus on the Real Time AWD messages (0x280 / 0x281 range in our DBC).
- ATF temperature and solenoid states are very useful for transmission diagnostics.
- The AWD system reacts to wheel slip — try logging while on slippery surfaces or with one wheel lifted.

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

## When to Build Custom Tools

Once you have:
- Reliable logging
- A decent DBC for the module you're interested in
- Understanding of the state machine or protocol

Then it makes sense to add:
- Custom decoders in Python
- Specific diagnostic menus
- Automated test sequences
- Injection or simulation tools (with heavy safety)

---

## Long-Term Vision

The end goal is to have a device where, for a car you care about, you can:
1. Plug in
2. Load the car's profile
3. Have a rich set of tailored tools (roof control, AWD diagnostics, module status, etc.)

This only becomes possible through patient reverse engineering using the logging tools we have today.

---

**Remember**: Every good capture makes the next session more powerful. Log aggressively and document what you learn.
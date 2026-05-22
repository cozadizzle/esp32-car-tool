# Current Project Status

**Last Updated:** May 22, 2025

This is a living document of what is currently working, broken, or in progress.

---

## What's Working Well

### Core Features
- **CAN Communication** — MCP2515 driver is stable. Send/receive works reliably.
- **K-line** — Basic KWP2000 + Volvo-specific commands (5-baud wakeup, relay activation, etc.) function.
- **DBC System** — Parser has been improved (byte order, comments, robustness). Decoding works during live sessions.
- **Logging System** (one of the strongest parts currently):
  - Live logging with optional DBC decoding
  - Background logging mode (no terminal spam)
  - "Feed logger" quick poll from menu
  - Logs saved to internal flash
  - List + dump functionality over serial

### Vehicle-Specific Work
- **Volvo C70 DBC** — Well tailored for Convertible Roof Module diagnosis (states, conditions, diagnostics, fault codes).
- **Honda CR-V DBC** — Strong focus on Real Time AWD system, automatic transmission (ATF temp + solenoids), engine, body, and HVAC.
- Volvo "Diagnostic Mode" flow works (K-line relay activation followed by CAN listening).

### Usability
- Colored interactive menu is pleasant to use.
- Background logging + [LOG] status indicator in menu is very practical.
- WebREPL support exists for wireless use (future battery-powered operation).

---

## What's Broken or Weak

### Code Quality & Structure
- `main.py` is a large monolithic file (~300+ lines). This is becoming painful to maintain.
- Very little separation of concerns (UI, modes, hardware, protocols are mixed).
- Almost no unit tests or automated checks.
- Error handling is inconsistent (many bare `except:` blocks).

### Hardware Limitations
- **No SD card support** — This is currently the biggest practical limitation for serious logging.
- Internal flash fills up quickly with long sessions.
- No physical user interface (buttons + display) yet.
- No battery/power management.

### Safety & Risk
- Very few guardrails when sending messages or commands.
- No confirmation prompts for potentially dangerous operations.
- Easy to accidentally send bad data on the bus.

### Protocol & Advanced Features
- No UDS (Unified Diagnostic Services) support yet.
- No message replay.
- No proper injection/fuzzing tools (only basic `send_can.py`).
- No ECU discovery or security access helpers.
- K-line support is still very Volvo-specific and not very generalized.

### Documentation & Onboarding
- Still early (we just added good docs in this session).
- No clear contributor guide.
- Pinout and wiring details are scattered in code/comments.

---

## In Progress / Recent Focus

- Building strong **reverse engineering tooling** first (logging + DBCs) before adding flashy features.
- Making long capture sessions practical on the current hardware (background logging was added for this reason).
- Improving DBC quality for the two target vehicles.

---

## Open Questions / Decisions Needed

1. **Storage Strategy** — When do we add microSD card support? (High priority for real use.)
2. **Code Structure** — When should we refactor `main.py` into proper modules? (Probably soon.)
3. **Safety Model** — How do we handle dangerous operations as we add injection/spoofing?
4. **Physical UI** — What display + button hardware should we target?
5. **Multi-session Development** — How do we keep AI-assisted development sessions from losing context over time? (Good docs + git help here.)

---

## Immediate Next Steps (Recommended)

See `ROADMAP.md` for the broader plan. Short-term priorities:

- Improve log export / replay capabilities.
- Add SD card support (biggest quality-of-life upgrade).
- Start cleaning up `main.py` (split out modes and UI).
- Capture real traffic from the CR-V and Volvo to validate/improve the DBCs.

---

**Note**: This document should be updated whenever major features land or significant problems are discovered.
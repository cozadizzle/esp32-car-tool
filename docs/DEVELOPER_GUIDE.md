# Developer Guide

This guide is for contributors and AI agents continuing the project. See README.md for overview and handoff instructions.

## Getting Started (Development)

1. Clone the repo.
2. For device: Use Thonny or mpremote to upload/sync .py files + dbc/ to ESP32-S2 (avoid __pycache__, client/).
3. For host client: `cd client; pip install -e .[dev]`
4. Test wireless on bench (no vehicle needed for WiFi menu 5, WebREPL, status).
5. For bench testing: Use loopback or isolated CAN setup. See BENCH_TESTING_GUIDE.md.

## Code Structure & Key Decisions

See ARCHITECTURE.md for full details. Highlights:

- Device is menu-driven MicroPython (simple REPL model for fast iteration).
- Logging is the foundation (unified, background, DBC-aware).
- Protocols are standalone and reusable (isotp, honda_diagnostics, kline).
- Wireless (WiFi + WebREPL) is now first-class for host client integration.
- Bench/emulation is emerging (menu 22, periodic + replay; see CAN_BENCH_TESTING_PLAN.md).
- Host client is separate (Textual TUI, skills for workflows, drives device via serial/WebREPL).

## Adding Features

- **Device menus**: Edit main.py (show_menu, main_menu dispatch, new mode functions). Keep colored, self-contained where possible.
- **Logging enhancements**: Extend can_logger.py (e.g., replay, structured export).
- **Bench tools**: Follow CAN_BENCH_TESTING_PLAN.md. Prioritize safety (BENCH ONLY, confirms, rate limits). Leverage DBC for templates.
- **Host client**: See HOST_CLIENT_PLAN.md. Extend skills (SKILL.md), panes, comms (device.py), export. Use /commands and skills for extensibility (Grok TUI style).
- **Wireless**: Enhance wifi.py / main.py menu 5. Keep machine-friendly dicts for client parsers.
- **Docs**: Update README, ROADMAP, STATUS, and relevant guides (USER_GUIDE, BENCH_TESTING_GUIDE). Add examples.

## Safety & Best Practices

- All send/inject/bench features must be explicitly BENCH ONLY with warnings.
- Use existing debug tools (menu 20) and logging for validation.
- For emulation: Start with real captures + loopback. Never on live vehicle without full understanding.
- Wireless: Use webrepl_setup for passwords; document setup clearly.

## Handoff for AI Agents

See README "Starting a Fresh AI Session" and STATUS.md.

Read these first:
- README.md
- docs/USER_GUIDE.md
- docs/BENCH_TESTING_GUIDE.md
- docs/HOST_CLIENT_PLAN.md
- docs/CAN_BENCH_TESTING_PLAN.md
- ROADMAP.md, STATUS.md, ARCHITECTURE.md, HARDWARE.md
- Then: git log --oneline -20, git status, explore key .py files.

Commit early, update docs with changes.

## Testing

- Device: Serial bench tests for menus, WiFi (no vehicle needed), logging, bench 22 (loopback).
- Client: pytest in client/tests/; manual with device (serial or WebREPL).
- Integration: Use device debug + host /debug, /bench, wireless flows.
- Real car: Only after bench validation. Use id_filter, notes, existing modes.

## Future / Open Items

See ROADMAP (Phase 1: logging/analysis, injection, client features; later: full emulation, SD, physical UI).

Contributions welcome: more DBCs, skills, bench profiles, safety improvements.

This project makes vehicle RE accessible — document everything for continuity.
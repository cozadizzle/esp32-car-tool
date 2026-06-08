# ESP32 Vehicle Multi-Tool User Guide

**Version:** 2026-06+ (post-wireless and bench enhancements)

This guide covers day-to-day use of the device and host client. For handoff or architecture, see README.md, ROADMAP.md, STATUS.md, ARCHITECTURE.md, and HARDWARE.md.

## Quick Start (Device)

1. Power on / connect via serial (Thonny or mpremote). Menu appears.
2. **Wireless setup (recommended for ongoing work):**
   - Menu 5: "WiFi / Wireless Menu"
     - 1. Scan for networks (RSSI bars, auth types, sorted strongest first).
     - Select network → enter password (note: visible on serial bench console; use `webrepl_setup` over serial first for secure wireless).
     - Option to save to `wifi_config.py` (supports multiple NETWORKS + legacy primary; toggle AUTO_CONNECT).
     - Post-connect: option to start WebREPL (ws://IP:8266/).
   - Menu 7: ESP status (now includes wireless section: IP/MAC/RSSI + WebREPL ready string).
   - Boot can auto-connect + start WebREPL if `AUTO_CONNECT=True` in wifi_config.py (after one-time `webrepl_setup`).
   - ESP32-S2: WiFi only (no native BT/BLE). See HARDWARE.md for alternatives (external BLE UART module, ESP-NOW, or S3 board).
3. Load DBC (menu 4) for decode (volvo_c70_2000.dbc or honda_2003.dbc recommended).
4. Core flows:
   - 8: Volvo Diagnostic Mode (K-line relay + auto keep-alive + CAN listen @250kbps).
   - 15/16 + 17: Background logging + feed (unified CAN + K-line via option 19).
   - 19: K-line listen (unifies with active CAN logger).
   - 20: Debug CAN (live INTF/EFLG/RXB from recent receive fixes).
   - 21: Reconfigure bitrate (250k Volvo ↔ 500k Honda).
   - **22: Bench CAN Tools (BENCH ONLY)** — new for emulation (see BENCH_TESTING_GUIDE.md).
5. Exit to REPL (0) for direct Python (import honda_diagnostics, etc.). WebREPL for wireless REPL.

**Safety note:** All send/inject/bench features are explicitly "BENCH ONLY". Use confirmations, rate limits, and isolated setups. Never on live vehicle without full understanding.

## Host TUI Client (Recommended for Serious RE)

See `client/README.md` and `docs/HOST_CLIENT_PLAN.md`.

- Install: `cd client; pip install -e .[dev]`
- Run: `esp32-vehicle-client --port /dev/ttyACM0 --profile volvo` (or honda).
- Features (Grok Build TUI-inspired):
  - Skills (SKILL.md): `/volvo-roof`, `/honda-pcm`, `/bench-*` (repeatable workflows with steps that drive device + local analysis).
  - Slash commands: `/connect`, `/listen`, `/start-bg-log`, `/feed`, `/pull`, `/export` (candump/savvy), `/bench-replay`, `/reconfig`, `/debug-on`, `/profile`, `/skill`, `/wifi`, `/webrepl`, etc.
  - Panes: Live traffic scrollback (decoded), SignalsLive (watchlist with deltas), LogsMgmt, Status (wireless IP, etc.).
  - Wireless: Serial bootstrap → WebREPL (ws:// from device menu 5/7 status).
  - Export, profiles, live DBC decode (richer than device), integration of device debug/bench tools.
- Comms: Serial primary; WebREPLTransport for wireless (matches device improvements).

## Logging (Core Strength)

See `docs/LOGGING_GUIDE.md` for full details.

- Background (15/16) + feed (17) is the practical long-session workflow.
- Unified: CAN + K-line (option 19 listen or `log_kline`/`add_note` from REPL).
- id_filter + notes + DBC decode + smart GC.
- Pull via serial or host client; export to candump/SavvyCAN.

## Bench Testing & Emulation (New)

See `docs/CAN_BENCH_TESTING_PLAN.md` (research + full plan) and `docs/BENCH_TESTING_GUIDE.md` (user workflows).

- Motivation: Emulate "car side" (periodic "alive" messages, gateway proxy) so you can bench-test isolated modules (e.g., aftermarket radio + steering wheel controls, climate, amp retention) without a full vehicle. Inspired by commercial CAN decoders (iDatalink Maestro, PAC AmpPRO, Metra/Axxess).
- Device entry: Menu 22 "Bench CAN Tools (BENCH ONLY)".
  - Periodic sender (alive generator from templates or DBC-driven).
  - Log replay (timed sends from captured unified logs, with safety confirm).
- Host client: `/bench*` commands, skills for repeatable "bench-radio-emulate", richer simulation (mods, virtual bus, timeline).
- Safety: Explicit bench-only, confirms, rate limits, whitelist, audit in logs. Start with real captures + loopback validation. Use debug tools (20) to monitor bus health.
- Example workflow: Capture real radio/climate/SWC traffic (bg log + notes) → pull to host → device menu 22 or client /bench-replay (with mods) on isolated HU → verify no faults + controls work.

**Current implemented (2026-06+):** Device periodic + replay (menu 22), client bench commands + facade hooks, wireless control. See plan for Phase 2+ (fuzzer, full gateway, richer skills/UI).

## Reverse Engineering Workflow

See `docs/REVERSE_ENGINEERING.md` and `docs/LOGGING_GUIDE.md`.

Philosophy: **Log → Decode → Understand → Build targeted tools**

Recommended:
1. Prep (DBC load, wireless or serial connect, grounds correct).
2. Capture (bg log + K-line listen + Volvo mode for relay cases; id_filter for diag; add_note on events).
3. Analyze (pull logs, host client timeline/signals, refine DBC).
4. Iterate (bench emulation for "what if", Honda diag via REPL/client, host scripting).

Vehicle tips:
- Volvo C70: Option 8 (relay + keep-alive) + 19 (K-line) + direct CEM tap if OBD CAN invisible.
- Honda CR-V: 500kbps, K-line for deep PCM, DBC for AWD/CVT, host client for full HondaDiagnosticSession.

## Host Client Specifics

See `docs/HOST_CLIENT_PLAN.md` (architecture) and `client/README.md`.

- Drives device without memorizing menus.
- Skills for workflows (auto relay + log + export for roof; bench emulation for radio).
- Wireless: Parse device status for IP/ws://, use WebREPLTransport.
- Extensible: Add skills, panes, export formats.

## Safety & Best Practices

- Bench-only for any send/inject/emulation (confirm + warnings).
- Verify with real captures + DBC first.
- Use debug tools (20) + loopback for validation.
- Wireless: One-time serial webrepl_setup for password; never commit creds.
- Never assume — log everything.

## Handoff / Fresh Session

See README "Starting a Fresh AI Session" and STATUS.md. Key files: README, docs/*, git log, recent changes (wireless menu 5, bench 22, client skills/TUI).

Run `git status && git log --oneline -10` then read the docs listed above.

## Contributing / Next

See ROADMAP.md (Phase 1: logging/analysis, injection, Honda menu equiv in client; Phase 2+: emulation depth, SD, physical UI).

Report issues, add vehicle-specific DBCs/skills, expand bench profiles.

This project makes vehicle RE accessible — log aggressively, stay safe, have fun.
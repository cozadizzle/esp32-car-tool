# Development Roadmap

This document outlines the current and planned direction for the ESP32 Vehicle Multi-Tool.

## Guiding Principles

- Prioritize **real diagnostic value** over flashy features.
- Strong logging and reverse engineering tools first (this is how we learn the cars).
- Keep the device usable even in early stages.
- Design for eventual physical product / replication (clean code, safety, documentation).

---

## Phase 0 — Foundation (Mostly Complete)

- Basic CAN + K-line hardware support
- Menu system
- DBC parsing + decoding improvements
- Volvo C70 roof-focused DBC
- Honda CR-V AWD-focused DBC (Real Time AWD)
- Advanced logging system (live + background + decoded)
- WiFi + WebREPL

**Status**: Done.

---

## Phase 1 — Reverse Engineering Power Tools (Current Priority)

Goal: Make it dramatically easier to understand real vehicles.

### 1.1 Logging & Analysis
- [ ] Improve log format (add absolute timestamps, better structure)
- [ ] Add ability to export logs in formats usable by SavvyCAN / python-can / Wireshark
- [ ] Log replay capability (play back captured sessions)
- [ ] Filter / search in logs from the device

### 1.2 Better CAN Interaction
- [ ] Message injection with safety confirmations
- [ ] Simple message fuzzer (with limits)
- [ ] Periodic sender / simulator
- [ ] Gateway mode (bridge between buses or simulate missing modules)

### 1.3 Protocol Support
- [ ] Basic UDS (Unified Diagnostic Services) stack over CAN
- [ ] Improved KWP2000 / K-line support
- [ ] OBD-II PID support + enhanced manufacturer PIDs

---

## Phase 2 — Vehicle-Specific Depth

- Deep reverse engineering work on the two target vehicles:
  - Volvo C70 Convertible Top Module (K-line + CAN)
  - Honda CR-V Real Time AWD system
- Build custom tools / scripts for each car based on what we learn from logging.

---

## Phase 3 — Physical Device

- Add microSD card support (critical for serious logging)
- Physical buttons + small OLED or TFT display
- Battery power + enclosure
- Standalone operation without a laptop

---

## Phase 4 — Advanced Features

- ECU spoofing / impersonation
- Firmware dumping / flashing support
- Scripting engine (run small Python-like scripts on the device)
- Module discovery / VIN reading / security access helpers
- Multi-bus support (if hardware allows)

---

## Phase 5 — Polish & Release

- Proper project structure / package layout
- Documentation for replication
- Safety warnings and interlocks for dangerous operations
- Open source release + community guidelines
- (Stretch) Small-scale hardware production / kits

---

## Current Focus (May 2025)

We are currently in **late Phase 0 / early Phase 1**.

Immediate next work should focus on:

1. Making the logging system even more effective for reverse engineering.
2. Adding replay and better export capabilities.
3. Continuing to improve DBCs based on real captures from the cars.
4. Cleaning up `main.py` and improving overall code structure (it is getting large).

See `ARCHITECTURE.md` for current code organization and technical decisions.
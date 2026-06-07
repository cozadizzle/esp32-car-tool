import time
import machine
import os
from machine import Pin, SPI
from mcp2515 import MCP2515
from mcp2515.constants import ERROR, REG  # DIAGNOSTIC: REG imported for raw register dumps in debug helpers (Task 2, 2026-06)
from dbc_engine import DBCEngine
from send_can import send_single_message
from wifi import WiFiManager
from kline import KLine
import can_logger

# ====================== COLORS ======================
GREEN  = "\033[92m"
RED    = "\033[91m"
CYAN   = "\033[96m"
YELLOW = "\033[93m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

# ====================== GLOBAL STATE ======================
current_dbc = "none"

wifi = WiFiManager()
kline = KLine()

# ====================== DEBUG FLAGS (DIAGNOSTIC) ======================
# DIAGNOSTIC: added for MCP2515 receive debugging (see 2026-06 review)
# Set True from REPL to instrument hot paths: main.DEBUG_CAN_RECEIVE = True
# Then run modes (1,8,10/11,17) -- will emit periodic "INTF=0x.." without flooding (counters).
# REPL usage examples (after Ctrl+C from a mode, or in parallel REPL if supported):
#   import main
#   main.dump_raw_can_status(main.can)
#   main.debug_can_receive(main.can, iterations=100, delay_ms=5)
#   main.DEBUG_CAN_RECEIVE = False
DEBUG_CAN_RECEIVE = False

# ====================== SETUP ======================
print("\n" + BOLD + CYAN + "=== ESP32 Multi-Tool (Flipper Zero Style) ===" + RESET)
print(YELLOW + "Version 0.1 - CAN + DBC + K-line + WiFi" + RESET)
print(BOLD + "="*55 + RESET + "\n")

print("Initializing hardware...")
spi = SPI(1, baudrate=10000000, polarity=0, phase=0, sck=Pin(18), mosi=Pin(11), miso=Pin(9))
cs = Pin(5, Pin.OUT)

can = MCP2515(spi, cs)
# IMPORTANT BITRATE NOTES (critical for getting data):
# - Volvo 2001 C70: 250 kbps (HS-CAN gated behind CEM relay; use option 8).
# - **2003 Honda CR-V (K24A1)**: Most traffic (powertrain, AWD, body) is **500 kbps**.
#   Powertrain diag often K-line heavy on this gen, but CAN is present for AWD etc.
#   Always match the vehicle! Wrong bitrate = zero frames even with good wiring.
# - Crystal on your MCP2515 is 8MHz - correct for current code (supported in mcp2515/constants.py).
# - After the 2026-06 MCP2515 receive fixes, re-begin() is safe (RX config + recovery now correct).
can.begin(bitrate=250000, clock=8000000)
print(GREEN + "✅ MCP2515 ready" + RESET)
can.print_status()  # baseline INTF/EFLG etc. at boot (great for comparing Honda 500kbps vs Volvo 250kbps sessions)

dbc = DBCEngine()
print(GREEN + "✅ DBC Engine ready" + RESET + "\n")

# ====================== MENU ======================
def get_wifi_status():
    return GREEN + "w:$" + RESET if wifi.connected else YELLOW + "w:?" + RESET

def get_dbc_status():
    name = current_dbc
    if len(name) > 22:
        name = name[:19] + "..."
    return YELLOW + "DBC:" + RESET + " " + name

def show_menu():
    wifi_stat = get_wifi_status()
    dbc_stat = get_dbc_status()
    log_stat = ""
    if can_logger.logger.logging:
        log_stat = " " + GREEN + "[LOG]" + RESET

    print("\n" + BOLD + CYAN + "╔══════════════════════════════════════════════════════╗" + RESET)
    print(BOLD + CYAN + "║          ESP32 Multi-Tool          " + wifi_stat + log_stat + "          ║" + RESET)
    print(BOLD + CYAN + "╠══════════════════════════════════════════════════════╣" + RESET)
    print(" 1. " + YELLOW + "Start CAN Listen (with DBC decode)" + RESET)
    print(" 2. " + YELLOW + "Send single CAN message" + RESET)
    print(" 3. " + YELLOW + "Print MCP2515 status" + RESET)
    print(" 4. " + YELLOW + "Load DBC" + RESET)
    print(" 5. " + YELLOW + "WiFi Connect / Status" + RESET)
    print(" 6. " + YELLOW + "Reboot device" + RESET)
    print(" 7. " + YELLOW + "ESP Status / Settings" + RESET)
    print(" 8. " + YELLOW + "Volvo Diagnostic Mode (K-line + CAN)" + RESET)
    print(" 9. " + YELLOW + "Start WebREPL (no password)" + RESET)
    print("10. " + YELLOW + "Start CAN Logging (raw)" + RESET)
    print("11. " + YELLOW + "Start CAN Logging (with DBC decode)" + RESET)
    print("12. " + YELLOW + "Stop Logging & Save" + RESET)
    print("13. " + YELLOW + "List saved CAN logs" + RESET)
    print("14. " + YELLOW + "Dump log to terminal" + RESET)
    print("15. " + YELLOW + "Start Background Logging (raw)" + RESET)
    print("16. " + YELLOW + "Start Background Logging (with DBC)" + RESET)
    print("17. " + YELLOW + "Feed background logger (quick poll)" + RESET)
    print("18. " + YELLOW + "Force garbage collection" + RESET)
    print("19. " + YELLOW + "K-line Listen / Monitor traffic (integrates with logger)" + RESET)
    print("20. " + YELLOW + "Debug CAN registers (dump + toggle live debug)" + RESET)  # DIAGNOSTIC: added Task 2 2026-06 review; reuses/extends status idea without breaking 0-19
    print("21. " + YELLOW + "Reconfigure CAN bitrate (e.g. 250k Volvo <-> 500k Honda)" + RESET)
    print(" 0. " + YELLOW + "Exit to REPL" + RESET)
    print(BOLD + CYAN + "╚══════════════════════════════════════════════════════╝" + RESET)
    print("   " + dbc_stat)
    print(BOLD + CYAN + "="*55 + RESET)

def main_menu():
    global current_dbc
    while True:
        show_menu()
        choice = input("\n" + BOLD + "→ " + RESET).strip()

        if choice == "1":
            can_listen_mode()
        elif choice == "2":
            send_single_message(can)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "3":
            can.print_status()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "4":
            select_dbc()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "5":
            wifi_connect_mode()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "6":
            print(YELLOW + "Rebooting..." + RESET)
            time.sleep_ms(500)
            machine.reset()
        elif choice == "7":
            esp_status()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "8":
            volvo_diagnostic_mode()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "9":
            start_webrepl()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "10":
            start_can_logging(decode=False)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "11":
            start_can_logging(decode=True)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "12":
            can_logger.stop()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "13":
            can_logger.list_logs()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "14":
            dump_specific_log()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "15":
            start_background_logging(decode=False)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "16":
            start_background_logging(decode=True)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "17":
            feed_background_logger()
            # No pause - let user spam it quickly
        elif choice == "18":
            force_garbage_collection()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "19":
            kline_listen_mode()
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "20":
            debug_can_menu()  # DIAGNOSTIC: new for Task 2; does not require leaving other modes permanently (call from REPL too)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "21":
            # Quick bitrate switch - very useful for switching between Volvo (250k) and Honda (500k)
            try:
                br = int(input("Enter new bitrate in kbps (e.g. 250 or 500): ").strip())
                reconfigure_can(br * 1000)
            except Exception as e:
                print(RED + f"Error: {e}" + RESET)
            input("\n" + BOLD + "Press Enter to return..." + RESET)
        elif choice == "0":
            print(YELLOW + "Exiting to REPL..." + RESET)
            break
        else:
            print(RED + "Invalid option." + RESET)
            input("\n" + BOLD + "Press Enter to return..." + RESET)

def select_dbc():
    global current_dbc
    try:
        files = [f for f in os.listdir("dbc") if f.lower().endswith(".dbc")]
        if not files:
            print(RED + "No .dbc files found in dbc/ folder" + RESET)
            return

        print("\n" + BOLD + CYAN + "=== Available DBC Files ===" + RESET)
        for i, f in enumerate(files, 1):
            print(" " + str(i) + ". " + f)
        print(" 0. Back")

        choice = input("\n" + BOLD + "Select number: " + RESET).strip()
        if choice == "0":
            return

        idx = int(choice) - 1
        if 0 <= idx < len(files):
            selected = files[idx]
            print(YELLOW + "Loading " + selected + "..." + RESET)
            with open("dbc/" + selected, "r") as f:
                dbc.load_dbc(f.read())
            current_dbc = selected
            dbc.print_dbc_summary()
            print(GREEN + "✓ Loaded: " + selected + RESET)
            if "honda" in selected.lower():
                print(YELLOW + "Honda DBC loaded. For 2003 CR-V:" + RESET)
                print("  - Use 500 kbps (run reconfigure_can(500000) or from REPL)")
                print("  - For PCM diag traffic: use id_filter=DIAG_ID_FILTER from honda_diagnostics")
                print("  - Load keys if you have them for 0x27 unlock (see docs/example_ecus_keys.txt)")
                print("  - K-line listen (19) + bg CAN log works great for unified capture")
        else:
            print(RED + "Invalid choice" + RESET)
    except Exception as e:
        print(RED + "Error: " + str(e) + RESET)

def wifi_connect_mode():
    if wifi.connected:
        wifi.status()
        if input("\n" + YELLOW + "Disconnect? (y/n): " + RESET).lower() == "y":
            wifi.disconnect()
    else:
        wifi.connect()

def can_listen_mode():
    print(f"\n{GREEN}=== CAN Listen Mode ==={RESET}")
    
    dbc_loaded = len(dbc.messages) > 0
    if dbc_loaded:
        print(f"{GREEN}DBC active: {current_dbc} ({len(dbc.messages)} messages){RESET}")
        print(f"{CYAN}Showing decoded signals where available...{RESET}")
    else:
        print(f"{YELLOW}No DBC loaded — raw hex only{RESET}")
    
    print(f"{CYAN}Key ON → watch traffic. Ctrl+C to stop.{RESET}\n")
    print(YELLOW + "For 2003 Honda CR-V: ensure 500 kbps (use menu 21 or reconfigure_can(500000))." + RESET)
    print("Load honda_2003.dbc (menu 4) for decode. Use DEBUG_CAN_RECEIVE or menu 20 for INTF visibility." + RESET)

    count = 0
    poll_count = 0
    try:
        while True:
            error, msg = can.recv()
            poll_count += 1
            if error == ERROR.OK and msg:
                count += 1
                ts = time.ticks_ms()
                print(f"{CYAN}[{ts:>8}]{RESET} 0x{msg.can_id:03X}  DLC:{len(msg.data)}  Data: {msg.data.hex()}")

                if dbc_loaded:
                    decoded = dbc.decode(msg.can_id, msg.data)
                    if decoded:
                        print(f"    └── {decoded['message']}")
                        for name, sig in decoded["signals"].items():
                            print(f"        {name}: {sig['value']} {sig['unit']}")

            # DIAGNOSTIC: optional periodic status in hot path (Task 2 2026-06)
            # When DEBUG_CAN_RECEIVE=True, logs brief INTF info every N polls (even with 0 frames)
            # to answer "are RXIF bits ever going high?" without flooding (use counter).
            if DEBUG_CAN_RECEIVE and (poll_count % 100 == 0 or (error == ERROR.OK and msg)):
                try:
                    intf = can._read_register(REG.CANINTF)
                    eflg = can._read_register(REG.EFLG)
                    rxb = (can._read_register(REG.RXB0CTRL) & 1, can._read_register(REG.RXB1CTRL) & 1)
                    print(f"[DEBUG CAN] polls={poll_count} frames={count} INTF=0x{intf:02X} EFLG=0x{eflg:02X} RXBlsb={rxb}")
                except Exception:
                    pass  # never break listen on debug

            time.sleep_ms(2)
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Stopped. Total frames: {count}{RESET}")

def volvo_diagnostic_mode():
    print(f"\n{BOLD}{CYAN}=== Volvo Diagnostic Mode (K-line + CAN) ==={RESET}")
    print("This will wake K-line → activate CEM relay → then start CAN listen\n")

    try:
        print("Waking up K-line...")
        kline.wakeup()
        time.sleep_ms(200)

        print("Activating diagnostic relay in CEM...")
        kline.activate_diagnostic_relay()
        time.sleep_ms(300)

        print(f"{GREEN}K-line ready. Starting CAN listen...{RESET}\n")
        print("Keeping K-line session alive (tester present) while listening on CAN.")
        print("This helps keep the diagnostic relay open on P2 Volvos (2001 C70 uses 250kbps HS-CAN once relay is active).\n")
        print("If no CAN traffic: try direct tap at CEM (white/green twisted pair on connector B) or verify OBD pins 6/14 wiring.\n")
        
        # Start a background task to keep K-line alive periodically
        last_keep = time.ticks_ms()
        KEEP_INTERVAL = 1500  # ms
        poll_count = 0  # DIAGNOSTIC: added for instrumentation (Task 2 2026-06); minimal addition
        
        try:
            while True:
                # Keep K-line alive
                now = time.ticks_ms()
                if time.ticks_diff(now, last_keep) > KEEP_INTERVAL:
                    try:
                        kline.tester_present(dst=0x13)  # CEM
                    except:
                        pass
                    last_keep = now
                
                # Check CAN
                error, msg = can.recv()
                poll_count += 1
                if error == ERROR.OK and msg:
                    ts = time.ticks_ms()
                    print(f"{CYAN}[{ts:>8}]{RESET} 0x{msg.can_id:03X}  DLC:{len(msg.data)}  Data: {msg.data.hex()}")
                    
                    # Try DBC decode if loaded
                    if len(dbc.messages) > 0:
                        decoded = dbc.decode(msg.can_id, msg.data)
                        if decoded:
                            print(f"    └── {decoded['message']}")
                            for name, sig in decoded["signals"].items():
                                print(f"        {name}: {sig['value']} {sig['unit']}")

                # DIAGNOSTIC: instrumented hot path (Task 2 2026-06 review) -- see can_listen_mode for comments
                if DEBUG_CAN_RECEIVE and (poll_count % 100 == 0 or (error == ERROR.OK and msg)):
                    try:
                        intf = can._read_register(REG.CANINTF)
                        eflg = can._read_register(REG.EFLG)
                        rxb = (can._read_register(REG.RXB0CTRL) & 1, can._read_register(REG.RXB1CTRL) & 1)
                        print(f"[DEBUG CAN] polls={poll_count} INTF=0x{intf:02X} EFLG=0x{eflg:02X} RXBlsb={rxb} (volvo mode)")
                    except Exception:
                        pass
                
                time.sleep_ms(2)
        except KeyboardInterrupt:
            print(f"\n{YELLOW}Stopped Volvo CAN listen.{RESET}")

    except Exception as e:
        print(f"{RED}Error: {e}{RESET}")

def start_webrepl():
    try:
        import webrepl
        webrepl.start()
        print(f"{GREEN}WebREPL started!{RESET}")
        print("Connect using: http://micropython.org/webrepl/")
    except Exception as e:
        print(f"{RED}Failed to start WebREPL: {e}{RESET}")

def esp_status():
    print("\n" + BOLD + CYAN + "=== ESP Status / Settings ===" + RESET)
    
    try:
        import esp
        print(f"Flash size: {esp.flash_size() // 1024 // 1024} MB")
    except:
        print("Flash size: Unknown")

    try:
        import os
        stats = os.statvfs('/')
        block_size = stats[0]
        total_kb = (stats[2] * block_size) // 1024
        free_kb  = (stats[3] * block_size) // 1024
        used_kb  = total_kb - free_kb
        print(f"Flash used: {used_kb} KB / {total_kb} KB")
    except:
        print("Flash used: Unknown")

    try:
        import gc
        free_kb = gc.mem_free() // 1024
        print(f"Free RAM: {free_kb} KB")
        if free_kb < 80:
            print(YELLOW + "  (RAM getting low — consider calling gc_collect())" + RESET)
    except:
        print("Free RAM: Unknown")

    try:
        import esp32
        temp = esp32.mcu_temperature()
        print(f"MCU Temperature: {temp} °C")
    except:
        print("MCU Temperature: Not available")

    print(f"CPU freq: {machine.freq() // 1000000} MHz")

    try:
        if wifi.wlan.isconnected():
            rssi = wifi.wlan.status('rssi')
            print(f"WiFi RSSI: {rssi} dBm")
    except:
        pass

    try:
        mac = wifi.wlan.config('mac')
        print("WiFi MAC: " + ':'.join([f'{x:02X}' for x in mac]))
    except:
        pass

    print(BOLD + "="*40 + RESET)


# ====================== CAN DEBUG / DIAGNOSTIC HELPERS (Task 2) ======================
# DIAGNOSTIC: added for MCP2515 receive debugging (see 2026-06 review)
# Goal: make it easy to answer "is traffic arriving at the MCP2515 (INTF flags / RXB ctrl set?) or lost in driver/filters/wiring?"
# All additions are behind DEBUG_CAN_RECEIVE=False by default, or opt-in via REPL/menu 20.
# Non-breaking: 0-19 and all modes behave exactly as before when flag is False.
# Use from REPL (Ctrl+C from listen/volvo/feed to get prompt, then):
#   import main
#   main.DEBUG_CAN_RECEIVE = True
#   # then run a mode from menu or call functions directly
#   main.dump_raw_can_status(main.can)
#   main.debug_can_receive(main.can, iterations=200, delay_ms=0)
# To combine with other agents' driver fixes: run with DEBUG on + any new recv() logging.
#
# HONDA CR-V 2003 QUICK CAPTURE (what you're here for):
# 1. Menu 4 → load honda_2003.dbc (now correctly notes 500kbps)
# 2. Menu 21 or REPL: reconfigure_can(500000)
# 3. (Optional but recommended) Menu 15/16 (bg log) or just use listen
# 4. Menu 20 → toggle DEBUG_CAN_RECEIVE=True, then start option 1 or 10/11
#    or from REPL:
#      main.DEBUG_CAN_RECEIVE = True
#      main.debug_can_receive(main.can, 300, 1)   # watch for RXIF bits while key on / engine running
# 5. For diag traffic only: 
#      from honda_diagnostics import HondaDiagnosticSession, DIAG_ID_FILTER
#      can_logger.start(can, dbc_engine=dbc, decode=True, id_filter=DIAG_ID_FILTER)
#      diag = HondaDiagnosticSession(can, use_isotp=True)
#      diag.enable_logging(can_logger.logger)   # auto-logs diag frames
#      diag.start_diagnostic_session(0x01)
# 6. K-line side (PCM often K-line heavy): Menu 19 (listen) + the new honda_kline helpers in kline.py
#    kline.wakeup(); ... use listen or send_kwp with HONDA_PCM_ADDR etc.
# Use the raw INTF/RXB dumps from debug tools + kline "[raw/sparse]" notes to confirm you're getting data
# even before full frames/decodes appear. Same OBD harness issues reported on Honda as Volvo.

def dump_raw_can_status(can):
    """Dump extended raw MCP2515 registers beyond basic print_status().
    Includes RXB0CTRL/RXB1CTRL (the bits recv() actually polls), CNF*, plus TEC/REC error counters.
    Call anytime from REPL or menu 20. Safe to call while other code runs (polled SPI).
    """
    print("\n" + BOLD + CYAN + "=== MCP2515 RAW REGISTER DUMP (DIAGNOSTIC) ===" + RESET)
    try:
        canstat = can._read_register(REG.CANSTAT)
        eflg = can._read_register(REG.EFLG)
        canintf = can._read_register(REG.CANINTF)
        rxb0ctrl = can._read_register(REG.RXB0CTRL)
        rxb1ctrl = can._read_register(REG.RXB1CTRL)
        cnf1 = can._read_register(REG.CNF1)
        cnf2 = can._read_register(REG.CNF2)
        cnf3 = can._read_register(REG.CNF3)
        # TEC (transmit error counter) and REC (receive error counter) are at fixed MCP2515 addresses 0x1C/0x1D
        # (not exposed in constants.py REG yet; safe for debug read)
        tec = can._read_register(0x1C)
        rec = can._read_register(0x1D)
        rx0if = bool(canintf & 0x01)
        rx1if = bool(canintf & 0x02)
        rxb0_full = bool(rxb0ctrl & 0x01)
        rxb1_full = bool(rxb1ctrl & 0x01)

        print(f"CANSTAT: 0x{canstat:02X}  (mode=0x{canstat & 0xE0:02X})")
        print(f"EFLG   : 0x{eflg:02X}   (bus_off={bool(eflg&0x20)}, rx_ovf={bool(eflg&0xC0)})")
        print(f"CANINTF: 0x{canintf:02X} (RX0IF={rx0if}, RX1IF={rx1if}, ERRIF={bool(canintf&0x20)})")
        print(f"RXB0CTRL:0x{rxb0ctrl:02X} (RX full bit={rxb0_full})   RXB1CTRL:0x{rxb1ctrl:02X} (RX full bit={rxb1_full})")
        print(f"CNF1/2/3: 0x{cnf1:02X}/0x{cnf2:02X}/0x{cnf3:02X}   (250k@8MHz expected ~0x01/0xB1/0x85)")
        print(f"TEC    : 0x{tec:02X}    REC: 0x{rec:02X}")
        print(f"KEY: If RXIF bits stay 0 and RXB ctrl bits stay 0 during traffic -> no frames reaching chip (wiring/relay/filter).")
        print(f"     If RXIF/RXB bits set but can.recv() returns NOMESSAGE -> driver/filter logic issue.")
        print(BOLD + CYAN + "================================================" + RESET)
    except Exception as e:
        print(RED + f"RAW dump failed: {e}" + RESET)
    # Also call the driver's standard one for completeness
    try:
        can.print_status()
    except Exception as e:
        print(RED + f"print_status also failed: {e}" + RESET)


def debug_can_receive(can, iterations=50, delay_ms=1):
    """Rapid debug poll of can.recv() + raw INTF/EFLG/RXB state on each iteration.
    Prints on every received msg, or periodically, or when INTF changes.
    Perfect to run from REPL after starting relay or during suspected quiet period.
    Example: debug_can_receive(can, 500, 0)  # fast 500 polls, no delay
    Returns count of messages seen.
    """
    print(f"\n{BOLD}{CYAN}=== DEBUG CAN RECEIVE (rapid {iterations} polls) ==={RESET}")
    print("Polling can.recv() + reading CANINTF/EFLG/RXB*CTRL each time...")
    print("Watch for RX0IF/RX1IF (bits 0/1 of INTF) or RXB ctrl LSB ever going 1.")
    from mcp2515.constants import ERROR as _ERROR  # local to not shadow
    seen = 0
    last_intf = -1
    for i in range(iterations):
        canintf = can._read_register(REG.CANINTF)
        eflg = can._read_register(REG.EFLG)
        rxb0 = can._read_register(REG.RXB0CTRL) & 0x01
        rxb1 = can._read_register(REG.RXB1CTRL) & 0x01
        error, msg = can.recv()
        got_msg = (error == _ERROR.OK and msg is not None)
        if got_msg:
            seen += 1
        # Print if got msg, or INTF changed, or every ~20 iters to show liveness
        if got_msg or (canintf != last_intf) or (i % 20 == 0):
            print(f"[{i:4d}] INTF=0x{canintf:02X}(RXIFs={canintf&0x03}) EFLG=0x{eflg:02X} RXB0/1={rxb0}{rxb1} -> got={got_msg} (total seen={seen})")
            if got_msg:
                print(f"       MSG: id=0x{msg.can_id:03X} data={msg.data.hex()}")
        last_intf = canintf
        if delay_ms > 0:
            time.sleep_ms(delay_ms)
    print(f"{GREEN}DEBUG: completed. Total msgs received during poll: {seen}{RESET}")
    print("If seen==0 and RXIFs always 0: frames not arriving at MCP2515 (wiring/bitrate/relay).")
    print("For Honda CR-V: make sure you are at 500 kbps and have loaded the Honda DBC.")
    print(BOLD + CYAN + "================================================" + RESET)
    return seen


def reconfigure_can(bitrate: int = 500000, clock: int = 8000000):
    """
    Safely re-initialize the MCP2515 at a different bitrate.
    Essential for switching vehicles: 250000 for Volvo C70, 500000 for 2003 Honda CR-V (and most others).
    Uses the improved begin() (post-2026-06 fixes) which correctly re-applies RX buffer config (receive-any + BUKT)
    and recovery logic.
    """
    global can
    print(YELLOW + f"Reconfiguring CAN to {bitrate} bps (clock {clock})..." + RESET)
    try:
        err = can.begin(bitrate=bitrate, clock=clock)
        if err == ERROR.OK:
            print(GREEN + f"✓ CAN now at {bitrate} bps. Running status..." + RESET)
            can.print_status()
            # Quick sanity: send a status request or just note for user
            print(CYAN + "Tip: For Honda CR-V use 500000. For Volvo use 250000 (after K-line relay in mode 8)." + RESET)
        else:
            print(RED + f"begin() returned error {err}" + RESET)
    except Exception as e:
        print(RED + f"Reconfig failed: {e}" + RESET)


def debug_can_menu():
    """Interactive helper for option 20. Lets user dump, run rapid debug, toggle flag, without editing code."""
    global DEBUG_CAN_RECEIVE
    print("\n" + BOLD + CYAN + "=== CAN Debug Menu (DIAGNOSTIC) ===" + RESET)
    print(f"Current DEBUG_CAN_RECEIVE = {DEBUG_CAN_RECEIVE}")
    print(" (when True, listen/volvo/feed loops will emit brief periodic INTF status)")
    print("1. dump_raw_can_status(can)  -- full raw regs + RXB + TEC/REC + key question")
    print("2. print_status()            -- driver's basic CANSTAT/EFLG/CANINTF")
    print("3. debug_can_receive(can, 100, 2) -- rapid poll 100x (good for 'are RXIFs ever high?')")
    print("4. Toggle DEBUG_CAN_RECEIVE (affects active hot paths)")
    print("5. Run debug_can_receive fast (500 polls, 0 delay)")
    print("6. Reconfigure CAN bitrate (500 for Honda, 250 for Volvo)")
    print("0. Back")
    try:
        ch = input("\nChoice: ").strip()
        if ch == "1":
            dump_raw_can_status(can)
        elif ch == "2":
            can.print_status()
        elif ch == "3":
            debug_can_receive(can, 100, 2)
        elif ch == "4":
            DEBUG_CAN_RECEIVE = not DEBUG_CAN_RECEIVE
            print(f"DEBUG_CAN_RECEIVE now = {DEBUG_CAN_RECEIVE}")
        elif ch == "5":
            debug_can_receive(can, 500, 0)
        elif ch == "6":
            try:
                br = int(input("Bitrate kbps (250 or 500): ").strip())
                reconfigure_can(br * 1000)
            except Exception as e:
                print(RED + str(e) + RESET)
        elif ch == "0":
            pass
        else:
            print(RED + "Invalid" + RESET)
    except Exception as e:
        print(RED + f"Debug menu error: {e}" + RESET)
    print(BOLD + CYAN + "=====================================" + RESET)


# ====================== CAN LOGGING HELPERS ======================

def start_can_logging(decode=True):
    """Start logging and immediately enter a listen loop that feeds the logger."""
    if decode and len(dbc.messages) == 0:
        print(RED + "No DBC loaded! Please load a DBC first (option 4)." + RESET)
        return

    print(YELLOW + "Starting CAN logging session..." + RESET)

    if decode:
        can_logger.start(can, dbc_engine=dbc, decode=True)
    else:
        can_logger.start(can, dbc_engine=None, decode=False)

    print(CYAN + "Listening and logging... Press Ctrl+C to stop and save." + RESET)
    can_listen_and_log(decode=decode)


def can_listen_and_log(decode=False):
    """CAN listen loop that also writes frames to the active logger."""
    print(f"\n{GREEN}=== CAN Listen + Logging ==={RESET}")
    if decode and len(dbc.messages) > 0:
        print(f"{GREEN}DBC decode enabled: {current_dbc}{RESET}")
    else:
        print(f"{YELLOW}Raw logging only{RESET}")
    print(f"{CYAN}Ctrl+C to stop logging and return to menu.{RESET}\n")

    count = 0
    poll_count = 0
    try:
        while True:
            error, msg = can.recv()
            poll_count += 1
            if error == ERROR.OK and msg:
                count += 1
                ts = time.ticks_ms()
                print(f"{CYAN}[{ts:>8}]{RESET} 0x{msg.can_id:03X}  DLC:{len(msg.data)}  Data: {msg.data.hex()}")

                if decode and len(dbc.messages) > 0:
                    decoded = dbc.decode(msg.can_id, msg.data)
                    if decoded:
                        print(f"    └── {decoded['message']}")
                        for name, sig in decoded["signals"].items():
                            print(f"        {name}: {sig['value']} {sig['unit']}")

                # Feed the logger (raw + decoded if enabled)
                can_logger.log_frame(error, msg)

            # DIAGNOSTIC: instrumented hot path (Task 2 2026-06 review) -- see can_listen_mode
            if DEBUG_CAN_RECEIVE and (poll_count % 100 == 0 or (error == ERROR.OK and msg)):
                try:
                    intf = can._read_register(REG.CANINTF)
                    eflg = can._read_register(REG.EFLG)
                    rxb = (can._read_register(REG.RXB0CTRL) & 1, can._read_register(REG.RXB1CTRL) & 1)
                    print(f"[DEBUG CAN] polls={poll_count} frames={count} INTF=0x{intf:02X} EFLG=0x{eflg:02X} RXBlsb={rxb} (logging)")
                except Exception:
                    pass

            time.sleep_ms(2)
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Stopping log...{RESET}")
        can_logger.stop()
        print(f"Total frames this session: {count}")


def dump_specific_log():
    can_logger.list_logs()
    fname = input("\nEnter log filename to dump (e.g. canlog_20250522_143022.txt): ").strip()
    if fname:
        print("\n--- Log contents ---\n")
        can_logger.dump_log(fname)
        print("\n--- End of log ---\n")


def start_background_logging(decode=True):
    """Start the logger but return to the menu immediately (no live printing)."""
    if decode and len(dbc.messages) == 0:
        print(RED + "No DBC loaded! Load a DBC first (option 4)." + RESET)
        return

    print(YELLOW + "Starting background CAN logging..." + RESET)

    if decode:
        can_logger.start(can, dbc_engine=dbc, decode=True)
    else:
        can_logger.start(can, dbc_engine=None, decode=False)

    print(GREEN + "Background logging active. Use option 17 to feed frames." + RESET)
    print("You can now use other menu options while logging runs.")


def feed_background_logger(count=400):
    """Quickly poll the CAN bus and feed the active logger without printing much."""
    if not can_logger.logger.logging:
        print(RED + "No logging session is active. Start one with 15 or 16 first." + RESET)
        return

    print(YELLOW + f"Feeding logger with up to {count} frames..." + RESET)
    received = 0
    poll_count = 0
    for _ in range(count):
        error, msg = can.recv()
        poll_count += 1
        if error == ERROR.OK and msg:
            can_logger.log_frame(error, msg)
            received += 1
        # Small delay to not hammer the bus too hard
        if received % 50 == 0:
            time.sleep_ms(1)

        # DIAGNOSTIC: brief "no frames yet, INTF=.." in feed (Task 2 2026-06). Not flood: every 50 polls + on receive
        # (feed is finite loop so safe; user can set DEBUG_CAN_RECEIVE=True then call feed from menu 17)
        if DEBUG_CAN_RECEIVE and (poll_count % 50 == 0 or (error == ERROR.OK and msg)):
            try:
                intf = can._read_register(REG.CANINTF)
                eflg = can._read_register(REG.EFLG)
                rxb = (can._read_register(REG.RXB0CTRL) & 1, can._read_register(REG.RXB1CTRL) & 1)
                print(f"[DEBUG CAN feed] poll={poll_count} recv={received} INTF=0x{intf:02X} EFLG=0x{eflg:02X} RXB={rxb}")
            except Exception:
                pass

    print(GREEN + f"  Fed {received} frames to logger." + RESET)

    # Use the smart gc helper if the logger is active
    if can_logger.logger.logging:
        can_logger.logger.gc_collect(threshold_kb=64)
    else:
        import gc
        gc.collect()


def kline_listen_mode():
    """Listen and monitor raw K-line traffic (passive sniffing).
    Integrates with the main can_logger system when active for unified logging.
    """
    print(f"\n{GREEN}=== K-line Listen / Monitor Mode ==={RESET}")
    print(f"{CYAN}This will passively monitor traffic on the K-line bus.{RESET}")
    print(f"{YELLOW}Note: K-line is usually quiet unless modules are woken up.{RESET}")
    print(f"{CYAN}Use Volvo Diagnostic Mode (option 8) first if you need to wake modules.{RESET}\n")

    use_unified = False
    log_file = None

    if can_logger.logger.logging:
        print(f"{GREEN}Active CAN logger detected. K-line traffic will be logged to the same session via log_kline().{RESET}")
        choice = input("Also log to separate K-line file? (y/n): ").strip().lower()
        if choice == "y":
            import time as _time
            ts = _time.localtime()
            log_file = f"/logs/kline_{ts[0]}{ts[1]:02d}{ts[2]:02d}_{ts[3]:02d}{ts[4]:02d}{ts[5]:02d}.log"
            print(f"{GREEN}Additional logging to {log_file}{RESET}")
        use_unified = True
    else:
        choice = input("Log traffic to file? (y/n): ").strip().lower()
        if choice == "y":
            import time as _time
            ts = _time.localtime()
            log_file = f"/logs/kline_{ts[0]}{ts[1]:02d}{ts[2]:02d}_{ts[3]:02d}{ts[4]:02d}{ts[5]:02d}.log"
            print(f"{GREEN}Logging to {log_file}{RESET}")

    print(f"{CYAN}Ctrl+C to stop.{RESET}\n")

    try:
        if use_unified:
            kline.listen(duration_ms=None, print_raw=True, log_to_file=log_file, logger=can_logger.logger)
        else:
            kline.listen(duration_ms=None, print_raw=True, log_to_file=log_file)
    except Exception as e:
        print(f"{RED}Error during K-line listen: {e}{RESET}")


def force_garbage_collection():
    """High-impact, low-effort memory cleanup for ESP32."""
    import gc

    before = gc.mem_free() // 1024
    print(YELLOW + f"Free RAM before: {before} KB" + RESET)

    # Prefer using the smart helper if logger is active
    if can_logger.logger.logging:
        can_logger.logger.gc_collect(force=True)
    else:
        gc.collect()

    after = gc.mem_free() // 1024
    freed = before - after
    print(GREEN + f"Free RAM after:  {after} KB" + RESET)

    if freed > 0:
        print(GREEN + f"Reclaimed ~{freed} KB" + RESET)
    else:
        print(CYAN + "No significant change (heap was already clean)." + RESET)


# ====================== START ======================
if __name__ == "__main__":
    main_menu()
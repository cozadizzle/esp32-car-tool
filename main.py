import time
import machine
import os
from machine import Pin, SPI
from mcp2515 import MCP2515
from mcp2515.constants import ERROR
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

# ====================== SETUP ======================
print("\n" + BOLD + CYAN + "=== ESP32 Multi-Tool (Flipper Zero Style) ===" + RESET)
print(YELLOW + "Version 0.1 - CAN + DBC + K-line + WiFi" + RESET)
print(BOLD + "="*55 + RESET + "\n")

print("Initializing hardware...")
spi = SPI(1, baudrate=10000000, polarity=0, phase=0, sck=Pin(18), mosi=Pin(11), miso=Pin(9))
cs = Pin(5, Pin.OUT)

can = MCP2515(spi, cs)
# IMPORTANT for 2001 C70 (P80 platform, early P2 electronics):
# - High Speed CAN (powertrain/ECM/TCM/ABS): 250 kbps on OBD pins 6 (H) / 14 (L) when diagnostic relay is active.
# - Low Speed CAN (body): ~125 kbps, sometimes on pins 3/11.
# - The OBD CAN is often gated behind the CEM diagnostic relay, activated via K-line command (see Volvo mode).
# - Many users get reliable access by tapping directly at CEM connector B (white = CAN High, green = CAN Low for HS).
# Crystal on your MCP2515 is 8MHz - correct for current code.
can.begin(bitrate=250000, clock=8000000)
print(GREEN + "✅ MCP2515 ready" + RESET)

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

    count = 0
    try:
        while True:
            error, msg = can.recv()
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
    try:
        while True:
            error, msg = can.recv()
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
    for _ in range(count):
        error, msg = can.recv()
        if error == ERROR.OK and msg:
            can_logger.log_frame(error, msg)
            received += 1
        # Small delay to not hammer the bus too hard
        if received % 50 == 0:
            time.sleep_ms(1)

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
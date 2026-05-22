"""
wifi.py
Robust WiFi connection module
"""

import network
import time

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RESET  = "\033[0m"

class WiFiManager:
    def __init__(self):
        self.wlan = network.WLAN(network.STA_IF)
        self.connected = False

    def connect(self):
        import wifi_config
        
        if not wifi_config.SSID or wifi_config.SSID == "YOUR_WIFI_SSID":
            print(f"{RED}✗ No SSID configured in wifi_config.py{RESET}")
            return False

        print(f"{YELLOW}Connecting to {wifi_config.SSID}...{RESET}")

        # Clean up previous state
        self.wlan.active(False)
        time.sleep_ms(200)
        self.wlan.active(True)
        time.sleep_ms(200)

        self.wlan.connect(wifi_config.SSID, wifi_config.PASSWORD)

        # Wait up to 12 seconds
        for i in range(24):
            if self.wlan.isconnected():
                self.connected = True
                ip = self.wlan.ifconfig()[0]
                print(f"{GREEN}✓ Connected! IP: {ip}{RESET}")
                return True
            time.sleep(0.5)
            print(".", end="")

        print(f"{RED}\n✗ Connection failed{RESET}")
        self.wlan.active(False)  # clean up
        return False

    def disconnect(self):
        self.wlan.disconnect()
        self.wlan.active(False)
        self.connected = False
        print(f"{YELLOW}Disconnected from WiFi{RESET}")

    def status(self):
        if self.wlan.isconnected():
            print(f"{GREEN}Connected to {self.wlan.config('essid')}{RESET}")
            print(f"IP Address: {self.wlan.ifconfig()[0]}")
        else:
            print(f"{RED}Not connected{RESET}")
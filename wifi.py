"""
wifi.py
Robust WiFi connection module
Enhanced for wireless-first use + host client (WebREPL transport, status for discovery).
Supports auto-connect, detailed IP/MAC/RSSI, graceful mDNS stub, integration notes.

New in this iteration (menu 5): 
- scan_networks(): uses wlan.scan(), returns parsed list with ssid/rssi/auth (for menu display)
- Generalized connect(ssid=None, password=None) for scan-selected or manual
- save_network() / remove_network() / list_saved() using persistent update to wifi_config.py (NETWORKS list + legacy SSID/PASS)
- Supports multiple saved networks, secure-ish pw prompt (visible on serial bench), status/feedback with colors.
- full_status() dict remains machine-friendly for host TUI (connected/ip/mac/rssi/essid)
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
        self.ip = None
        self._maybe_auto_connect()

    def _maybe_auto_connect(self):
        """Auto-connect on instantiation if wifi_config.AUTO_CONNECT=True.
        Non-blocking-ish; used for wireless-first (boot + global wifi= in main).
        """
        try:
            import wifi_config
            if getattr(wifi_config, 'AUTO_CONNECT', False):
                print(f"{CYAN}[WiFi] AUTO_CONNECT=True from wifi_config -> attempting...{RESET}")
                self.connect()
        except Exception as e:
            # Never break boot/main on auto
            pass

    def connect(self, ssid=None, password=None):
        """Connect to WiFi.
        If ssid/password provided (from scan menu), use them directly (for multi-net support).
        Otherwise fall back to wifi_config.SSID/PASSWORD (legacy single + AUTO).
        Returns True on success. Enhanced for menu-driven scan/connect flow.
        """
        if ssid is None:
            try:
                import wifi_config
                ssid = getattr(wifi_config, 'SSID', None)
                password = getattr(wifi_config, 'PASSWORD', None)
                # Also support NETWORKS list for multi (first match or legacy)
                if (not ssid or ssid == "YOUR_WIFI_SSID") and getattr(wifi_config, 'NETWORKS', None):
                    nets = wifi_config.NETWORKS
                    if nets:
                        ssid = nets[0].get('ssid')
                        password = nets[0].get('password')
            except Exception:
                ssid = None
                password = None

        if not ssid or ssid == "YOUR_WIFI_SSID":
            print(f"{RED}✗ No SSID configured (edit wifi_config.py or use scan menu to save){RESET}")
            return False

        print(f"{YELLOW}Connecting to {ssid}...{RESET}")

        # Clean up previous state
        self.wlan.active(False)
        time.sleep_ms(200)
        self.wlan.active(True)
        time.sleep_ms(200)

        try:
            self.wlan.connect(ssid, password or "")
        except Exception as e:
            print(f"{RED}Connect call error: {e}{RESET}")
            return False

        # Wait up to 12 seconds
        for i in range(24):
            if self.wlan.isconnected():
                self.connected = True
                self.ip = self.wlan.ifconfig()[0]
                print(f"{GREEN}✓ Connected! IP: {self.ip}{RESET}")
                self._try_mdns()
                return True
            time.sleep(0.5)
            print(".", end="")

        print(f"{RED}\n✗ Connection failed{RESET}")
        self.wlan.active(False)  # clean up
        self.ip = None
        self.connected = False
        return False

    def disconnect(self):
        self.wlan.disconnect()
        self.wlan.active(False)
        self.connected = False
        self.ip = None
        print(f"{YELLOW}Disconnected from WiFi{RESET}")

    def status(self):
        if self.wlan.isconnected():
            print(f"{GREEN}Connected to {self.wlan.config('essid')}{RESET}")
            print(f"IP Address: {self.wlan.ifconfig()[0]}")
        else:
            print(f"{RED}Not connected{RESET}")

    def full_status(self):
        """Detailed status for menu / esp_status / host client integration.
        Prints IP, MAC, RSSI, and host-client ready notes.
        Returns dict for programmatic use (e.g. REPL or host TUI via get_full_status_dict).
        Now delegates to get_full_status_dict for consistency (machine-friendly keys: connected/ip/mac/rssi/essid).
        """
        info = self.get_full_status_dict()
        if not info.get("connected"):
            print(f"{RED}WiFi: Not connected{RESET}")
            return info

        try:
            essid = info["essid"]
            ip = info["ip"]
            mac_str = info["mac"]
            rssi = info["rssi"]

            print(f"{GREEN}WiFi: Connected to {essid}{RESET}")
            print(f"  IP:   {ip}")
            print(f"  MAC:  {mac_str}")
            print(f"  RSSI: {rssi} dBm")
            print(f"{CYAN}  WebREPL ready: ws://{ip}:8266/  (password required if webrepl_cfg set){RESET}")
            print(f"{CYAN}  For host TUI client (future WebREPLTransport): use IP + pw from webrepl_setup{RESET}")
            # mDNS note (practicality: no full native easy in std firmware)
            print(f"{YELLOW}  Discovery: Use IP above (mDNS limited in this MP build; check router or use static){RESET}")
        except Exception as e:
            print(f"{RED}WiFi full_status error: {e}{RESET}")
        return info

    def get_ip(self):
        if self.wlan.isconnected():
            return self.wlan.ifconfig()[0]
        return None

    def get_mac(self):
        try:
            if self.wlan.isconnected() or self.wlan.active():
                mac = self.wlan.config('mac')
                return ':'.join([f'{x:02X}' for x in mac])
        except:
            pass
        return None

    def _try_mdns(self):
        """Best-effort mDNS for nicer discovery (e.g. esp32-car-tool.local).
        Most std MicroPython ESP32 builds lack full mdns module or responder.
        This is graceful no-op + note. For real mDNS, consider custom build or
        external lib / router config. Host client can fall back to IP from full_status.
        """
        try:
            import wifi_config
            name = getattr(wifi_config, 'MDNS_NAME', 'esp32-car-tool')
            # Try common patterns (some forks / future MP have 'mdns' or wlan.config)
            try:
                import mdns
                # If present (rare), attempt basic
                mdns.start()
                # mdns.add_service(...) would be ideal but API varies; keep minimal
                print(f"{CYAN}[mDNS] Attempted start (name ~{name}){RESET}")
            except ImportError:
                # Fallback: some MP allow hostname via config (post-connect)
                try:
                    self.wlan.config(dhcp_hostname=name)
                    print(f"{YELLOW}[mDNS] Set dhcp_hostname={name} (limited effect; no full responder){RESET}")
                except:
                    print(f"{YELLOW}[mDNS] Not available in this firmware build (use IP/MAC for host client){RESET}")
        except Exception:
            pass  # never break connect on discovery

    def print_wireless_summary(self):
        """Compact one-liner for header/menu use. IP if avail."""
        if self.connected and self.ip:
            return f"{GREEN}w:{self.ip}{RESET}"
        elif self.wlan.isconnected():
            return f"{GREEN}w:${RESET}"
        else:
            return f"{YELLOW}w:?{RESET}"

    # ====================== SCAN / MULTI-NET MENU SUPPORT ======================

    def scan_networks(self):
        """Scan for available WiFi networks using wlan.scan().
        Returns list of dicts sorted by signal strength (best first):
          [{'ssid': str, 'rssi': int, 'auth': str, 'raw': tuple}, ...]
        Auth strings: Open / WEP / WPA / WPA2 / WPA/WPA2 etc.
        Safe to call from menu; activates STA if needed.
        """
        try:
            if not self.wlan.active():
                self.wlan.active(True)
                time.sleep_ms(100)
            print(f"{CYAN}Scanning for WiFi networks...{RESET}")
            raw_nets = self.wlan.scan() or []
            parsed = []
            auth_map = {
                0: "Open",
                1: "WEP",
                2: "WPA",
                3: "WPA2",
                4: "WPA/WPA2",
                5: "WPA3",
            }
            for net in raw_nets:
                # net: (ssid:bytes, bssid:bytes, channel:int, rssi:int, authmode:int, hidden:int)
                ssid_b = net[0] if net else b""
                ssid = ssid_b.decode("utf-8", "ignore") if ssid_b else "<hidden>"
                rssi = net[3] if len(net) > 3 else -99
                auth = net[4] if len(net) > 4 else 0
                auth_str = auth_map.get(auth, f"auth{auth}")
                parsed.append({
                    "ssid": ssid,
                    "rssi": rssi,
                    "auth": auth_str,
                    "raw": net,
                })
            # Sort strongest first
            parsed.sort(key=lambda x: x["rssi"], reverse=True)
            return parsed
        except Exception as e:
            print(f"{RED}Scan error: {e}{RESET}")
            return []

    def _get_rssi_color(self, rssi):
        if rssi >= -50:
            return GREEN
        elif rssi >= -70:
            return YELLOW
        else:
            return RED

    def list_saved_networks(self):
        """Return list of saved networks from wifi_config (NETWORKS + legacy SSID)."""
        try:
            import wifi_config
            nets = []
            # Legacy single
            ssid = getattr(wifi_config, "SSID", "")
            pw = getattr(wifi_config, "PASSWORD", "")
            if ssid and ssid != "YOUR_WIFI_SSID":
                nets.append({"ssid": ssid, "password": pw, "source": "legacy"})
            # Multi
            for n in getattr(wifi_config, "NETWORKS", []) or []:
                if n.get("ssid"):
                    nets.append({"ssid": n["ssid"], "password": n.get("password", ""), "source": "networks"})
            # Dedup by ssid (prefer networks entry)
            seen = {}
            for n in nets:
                if n["ssid"] not in seen or n["source"] == "networks":
                    seen[n["ssid"]] = n
            return list(seen.values())
        except Exception as e:
            print(f"{RED}Error loading saved: {e}{RESET}")
            return []

    def save_network(self, ssid, password):
        """Persist ssid/password to wifi_config.py as current (SSID/PASS) + append/update in NETWORKS list.
        This enables multi-network management from the menu and AUTO_CONNECT future use.
        Rewrites the file (preserves spirit of comments). Forces module reload for live use.
        """
        try:
            # Get current AUTO and existing networks to merge
            try:
                import wifi_config as wc
                auto = getattr(wc, "AUTO_CONNECT", False)
                existing = list(getattr(wc, "NETWORKS", []) or [])
            except Exception:
                auto = False
                existing = []

            # Update or append in existing
            updated = False
            for n in existing:
                if isinstance(n, dict) and n.get("ssid") == ssid:
                    n["password"] = password
                    updated = True
                    break
            if not updated:
                existing.append({"ssid": ssid, "password": password})

            # Generate fresh config content (header comments + vars)
            content = self._generate_config_content(ssid, password, auto, existing)
            with open("wifi_config.py", "w") as f:
                f.write(content)

            # Update live module if possible (for this session)
            try:
                import sys
                if "wifi_config" in sys.modules:
                    del sys.modules["wifi_config"]
            except Exception:
                pass

            print(f"{GREEN}✓ Saved network '{ssid}' (updated wifi_config.py + NETWORKS list){RESET}")
            return True
        except Exception as e:
            print(f"{RED}Failed to save network: {e}{RESET}")
            return False

    def remove_network(self, ssid):
        """Remove a saved network from wifi_config NETWORKS (legacy SSID cleared if matches)."""
        try:
            try:
                import wifi_config as wc
                auto = getattr(wc, "AUTO_CONNECT", False)
                existing = [n for n in (getattr(wc, "NETWORKS", []) or []) if n.get("ssid") != ssid]
            except Exception:
                auto = False
                existing = []

            # If legacy matched, clear it by setting placeholder
            legacy_ssid = "YOUR_WIFI_SSID"
            legacy_pw = ""
            try:
                import wifi_config as wc2
                if getattr(wc2, "SSID", "") != ssid:
                    legacy_ssid = getattr(wc2, "SSID", "YOUR_WIFI_SSID")
                    legacy_pw = getattr(wc2, "PASSWORD", "")
            except:
                pass

            content = self._generate_config_content(legacy_ssid, legacy_pw, auto, existing)
            with open("wifi_config.py", "w") as f:
                f.write(content)

            try:
                import sys
                if "wifi_config" in sys.modules:
                    del sys.modules["wifi_config"]
            except:
                pass

            print(f"{YELLOW}Removed '{ssid}' from saved networks{RESET}")
            return True
        except Exception as e:
            print(f"{RED}Remove failed: {e}{RESET}")
            return False

    def _generate_config_content(self, ssid, password, auto_connect, networks_list):
        """Internal: produce the full wifi_config.py text with current values + docs."""
        nets_repr = repr(networks_list)
        return f'''# wifi_config.py - Edit this file with your network details
# Used by wifi.py for STA mode. Supports wireless-first operation + WebREPL for host client.
#
# MANAGED BY DEVICE WIFI MENU (option 5): scan / connect / save / remove.
# - SSID/PASSWORD: current/primary (for legacy AUTO_CONNECT + boot)
# - NETWORKS: list of saved dicts (supports multiple; menu populates this)
# - AUTO_CONNECT: if True, WiFiManager __init__ (and boot) will try primary or first NETWORK

SSID = {repr(ssid)}
PASSWORD = {repr(password)}

# Optional: set to True to auto-connect on boot (see boot.py and wifi.py __init__)
AUTO_CONNECT = {auto_connect}

# Multi-network store (menu-driven). Example: [{{"ssid": "foo", "password": "bar"}}]
NETWORKS = {nets_repr}

# === WIRELESS / WEBREPL SECURITY (IMPORTANT FOR HOST CLIENT) ===
# 1. FIRST TIME (over USB serial REPL, before relying on wireless):
#    >>> import webrepl_setup
#    Follow prompts: Enable on boot (E), set a STRONG unique password (do NOT use default/none).
#    This creates webrepl_cfg.py (do not edit manually; re-run setup to change pw).
#    webrepl.start() will then require the password for connections.
#
# 2. WebREPL port: 8266 (default). Client page: http://micropython.org/webrepl/
#    Or direct ws://<DEVICE_IP>:8266/  (host TUI client will use WebREPLTransport here in future).
#
# 3. For auto WebREPL: After wifi connect, use menu 9 (or call from host).
#    With AUTO_CONNECT=True + webrepl_cfg present, boot.py can auto-start for wireless-first.
#
# 4. Discovery: After connect, use menu 5 or esp_status for IP/MAC. mDNS limited in std MP
#    builds (no native full responder easy); rely on router DHCP list or static IP for host client.
#
# 5. Bluetooth note: ESP32-S2 has NO BT/BLE hardware (confirmed). See HARDWARE.md for
#    alternatives (external BLE UART module on spare UART, ESP-NOW, or S3 board for native BLE).
#
# Host client integration: Serial primary for initial setup/password. Then wireless WebREPL
# for rich TUI (live traffic, skills, export) per docs/HOST_CLIENT_PLAN.md. Keep password
# strong; never commit real creds.
# Menu 5 now supports scan, list (RSSI + security), select+pw (visible on serial), save to this file, disconnect, status.
'''

    def get_full_status_dict(self):
        """Return machine-friendly status dict (no side-effect prints).
        Used by full_status and for host client coordination (TUI expects consistent keys).
        """
        info = {"connected": False, "ip": None, "mac": None, "rssi": None, "essid": None}
        try:
            if self.wlan.isconnected():
                essid = self.wlan.config('essid')
                ip = self.wlan.ifconfig()[0]
                mac = self.wlan.config('mac')
                mac_str = ':'.join([f'{x:02X}' for x in mac])
                rssi = self.wlan.status('rssi')
                info.update({"connected": True, "ip": ip, "mac": mac_str, "rssi": rssi, "essid": essid})
        except Exception:
            pass
        return info

    def set_auto_connect(self, enabled: bool):
        """Toggle AUTO_CONNECT in wifi_config.py (for boot + WiFiManager __init__ auto behavior).
        Uses the same generator as save/remove so NETWORKS/SSID stay intact.
        """
        try:
            try:
                import wifi_config as wc
                ssid = getattr(wc, "SSID", "YOUR_WIFI_SSID")
                pw = getattr(wc, "PASSWORD", "")
                nets = list(getattr(wc, "NETWORKS", []) or [])
            except Exception:
                ssid = "YOUR_WIFI_SSID"
                pw = ""
                nets = []
            content = self._generate_config_content(ssid, pw, enabled, nets)
            with open("wifi_config.py", "w") as f:
                f.write(content)
            try:
                import sys
                if "wifi_config" in sys.modules:
                    del sys.modules["wifi_config"]
            except:
                pass
            print(f"{GREEN}AUTO_CONNECT set to {enabled} in wifi_config.py{RESET}")
            return True
        except Exception as e:
            print(f"{RED}Set AUTO_CONNECT failed: {e}{RESET}")
            return False

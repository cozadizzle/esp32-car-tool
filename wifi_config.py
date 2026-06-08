# wifi_config.py - Edit this file with your network details
# Used by wifi.py for STA mode. Supports wireless-first operation + WebREPL for host client.
#
# MANAGED PRIMARILY BY DEVICE MENU (option 5 "WiFi Menu"):
#   - Scan networks (wlan.scan + RSSI/auth display)
#   - Connect (pw prompt w/ note), save (updates this file's SSID/PASS + NETWORKS list)
#   - Manage multiple saved networks, disconnect, status, WebREPL launch, toggle AUTO.
# - SSID/PASSWORD kept as primary/legacy for AUTO_CONNECT + boot compat.
# - NETWORKS = list of {"ssid":.., "password":..} for multi-net support.

SSID = "gslater04"
PASSWORD = "joycejack"

# Optional: set to True to auto-connect on boot (see boot.py and wifi.py __init__)
AUTO_CONNECT = False

# Multi saved networks (populated by WiFi menu save/remove; supports >1 network).
# Menu connect will use these + legacy. On save, primary SSID/PASS also updated.
NETWORKS = []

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
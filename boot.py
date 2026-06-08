# This file is executed on every boot (including wake-boot from deepsleep)
# Wireless-first enhancements: auto WiFi + WebREPL if configured in wifi_config.
# IMPORTANT:
# - Run 'import webrepl_setup' (over USB serial) ONCE to set password + enable.
#   It may prompt to modify boot.py; preserve our auto logic or re-apply after.
# - With AUTO_CONNECT=True + webrepl_cfg.py present, device becomes wireless REPL ready
#   on power-up (host client friendly). Serial still works for initial config/debug.
# - Menu 5 (WiFi Menu) now full-featured: scan (wlan.scan + RSSI/security), connect w/ pw,
#   save to wifi_config (multi NETWORKS + primary), manage, status, WebREPL. Use for bench setup.
# - ESP32-S2: WiFi only (no BT). See wifi_config.py and HARDWARE.md.

#import esp
#esp.osdebug(None)

# Auto wireless (added for wireless-first / host client support)
try:
    import wifi_config
    if getattr(wifi_config, 'AUTO_CONNECT', False):
        from wifi import WiFiManager
        _w = WiFiManager()  # __init__ will attempt connect due to AUTO_CONNECT
        if _w.connected or _w.wlan.isconnected():
            try:
                import webrepl
                webrepl.start()
                print("[boot] Auto WiFi + WebREPL started (password from webrepl_cfg if set)")
            except Exception as _e:
                print("[boot] Auto WiFi ok, but WebREPL start skipped:", _e)
except Exception as _e:
    # Silent fail: boot must never brick the device. Use menu 5 (full WiFi scan/save) / 9 or REPL for manual.
    pass

# (Original commented webrepl left for reference; our block above handles auto)

"""
Minimal test for 2001 Volvo C70: just K-line wakeup + diagnostic relay activation.
Run this when the device is connected to the car.
Listen carefully for the CEM relay click right after the "activate" command is sent.
The click is usually audible if you're near the CEM (often in the passenger footwell or under the dash area on C70).
"""
from kline import KLine
import time

print("=== 2001 Volvo C70 Relay Click Test ===")
print("IMPORTANT: Be quiet and listen near the CEM location for the relay click!")
print("The click happens when the diagnostic relay closes in the CEM.")

kline = KLine()

print("\n[1/2] Performing 5-baud K-line wakeup (this takes ~2 seconds)...")
kline.wakeup()
print("Wakeup complete.")

print("\n[2/2] Sending activate_diagnostic_relay command...")
print(">>> LISTEN FOR THE RELAY CLICK IN THE CAR RIGHT NOW <<<")
kline.activate_diagnostic_relay()
print("Relay activation command sent.")

print("\nIf you heard the click, the diagnostic path should now be open on the OBD/DLC.")
print("Next: Use menu option 8 (Volvo mode) or option 19 (K-line listen) or run full tests.")
print("Test script finished.")

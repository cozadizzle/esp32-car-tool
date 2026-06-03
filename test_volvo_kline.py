"""
Simple test script for 2001 Volvo C70 K-line diagnostic relay activation.
Run this in Thonny REPL or via mpremote run when the device is connected to the car.
Listen for the relay click in the CEM right after the "activate" print.
"""
from kline import KLine
import time

print("=== 2001 Volvo C70 K-line Test ===")
print("Make sure you are listening near the CEM for the relay click!")

kline = KLine()

print("\nStep 1: Performing 5-baud wakeup...")
kline.wakeup()
print("Wakeup complete.")

print("\nStep 2: Activating diagnostic relay in CEM...")
print(">>> LISTEN FOR THE CLICK IN THE CAR NOW <<<")
kline.activate_diagnostic_relay()
print("Relay activation command sent.")

print("\nStep 3: Starting 15-second K-line listen to see traffic...")
print("(You can Ctrl+C to stop early)")
kline.listen(duration_ms=15000, print_raw=True, log_to_file="/logs/volvo_kline_click_test.log")

print("\nTest done. Check /logs/volvo_kline_click_test.log for captured data.")
print("If you heard the click, the relay is working and diagnostic path should be open.")

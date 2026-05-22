"""
send_can.py
Standalone module for sending a single CAN message
"""

from mcp2515 import CANMessage
from mcp2515.constants import ERROR

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
RESET  = "\033[0m"

def send_single_message(can):
    """Interactive function to send one CAN message"""
    print(f"\n{YELLOW}=== Send Single CAN Message ==={RESET}")
    
    try:
        id_str = input(f"{YELLOW}CAN ID (hex): 0x{RESET}").strip()
        can_id = int(id_str, 16)

        data_str = input(f"{YELLOW}Data bytes (space separated hex): {RESET}").strip()
        if data_str:
            data = bytes(int(x, 16) for x in data_str.split())
        else:
            data = b''

        msg = CANMessage(can_id=can_id, data=data)

        ret = can.send(msg)
        
        if ret == ERROR.OK:
            print(f"{GREEN}✓ Successfully sent:{RESET} 0x{can_id:03X}  Data: {data.hex() if data else 'None'}")
        else:
            print(f"{RED}✗ Send failed (code {ret}){RESET}")
            
    except ValueError:
        print(f"{RED}✗ Invalid input - use hex numbers only{RESET}")
    except Exception as e:
        print(f"{RED}✗ Error: {e}{RESET}")
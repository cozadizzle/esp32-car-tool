"""
DBC Engine for MicroPython
Lightweight DBC parser + decoder for ESP32 multi-tool
"""

class Signal:
    def __init__(self, name: str, start_bit: int, length: int,
                 scale: float = 1.0, offset: float = 0.0,
                 unit: str = "", byte_order: str = "little"):
        self.name = name
        self.start_bit = start_bit
        self.length = length
        self.scale = scale
        self.offset = offset
        self.unit = unit
        self.byte_order = byte_order  # "little" or "big"


class Message:
    def __init__(self, msg_id: int, name: str, length: int):
        self.msg_id = msg_id
        self.name = name
        self.length = length
        self.signals = {}  # signal_name -> Signal


class DBCEngine:
    def __init__(self):
        self.messages = {}  # msg_id -> Message

    def load_dbc(self, dbc_text: str):
        """Robust DBC parser that ignores bad lines"""
        current_msg = None

        for line in dbc_text.splitlines():
            line = line.strip()
            if not line or line.startswith(('#', 'VERSION', 'NS_', 'BS_', 'BU_', 'CM_')):
                continue

            parts = line.split()

            # Message definition: BO_ 513 EngineData: 8 Engine
            if len(parts) > 3 and parts[0] == "BO_":
                try:
                    msg_id = int(parts[1])
                    name = parts[2].rstrip(":")
                    length = int(parts[3])
                    current_msg = Message(msg_id, name, length)
                    self.messages[msg_id] = current_msg
                except:
                    continue

            # Signal definition
            elif len(parts) > 3 and parts[0] == "SG_" and current_msg:
                try:
                    name = parts[1]

                    bit_info = parts[3].split("|")
                    start_bit = int(bit_info[0])
                    length = int(bit_info[1].split("@")[0])

                    scale_offset = parts[4].strip("()").split(",")
                    scale = float(scale_offset[0])
                    offset = float(scale_offset[1])

                    unit = parts[6].strip('"') if len(parts) > 6 else ""

                    sig = Signal(name, start_bit, length, scale, offset, unit)
                    current_msg.signals[name] = sig
                except:
                    continue

    def decode(self, msg_id: int, data: bytes):
        """Decode a CAN message using loaded DBC definitions"""
        if msg_id not in self.messages:
            return None

        msg = self.messages[msg_id]
        result = {
            "message": msg.name,
            "id": hex(msg_id),
            "signals": {}
        }

        for name, sig in msg.signals.items():
            raw = 0

            if sig.byte_order == "little":   # Intel format (@1)
                for i in range(sig.length):
                    bit_pos = sig.start_bit + i
                    byte_idx = bit_pos // 8
                    bit_idx = bit_pos % 8
                    if byte_idx < len(data):
                        raw |= ((data[byte_idx] >> bit_idx) & 1) << i
            else:                            # Motorola format (@0)
                for i in range(sig.length):
                    bit_pos = sig.start_bit - i
                    byte_idx = bit_pos // 8
                    bit_idx = bit_pos % 8
                    if 0 <= byte_idx < len(data):
                        raw |= ((data[byte_idx] >> bit_idx) & 1) << (sig.length - 1 - i)

            value = raw * sig.scale + sig.offset

            result["signals"][name] = {
                "value": round(value, 2),
                "unit": sig.unit,
                "raw": raw
            }

        return result

    def get_message_names(self):
        """Return list of all known message names"""
        return [msg.name for msg in self.messages.values()]

    def print_dbc_summary(self):
        """Print summary of loaded DBC"""
        print(f"Loaded {len(self.messages)} messages from DBC")
        for msg_id, msg in self.messages.items():
            print(f"  0x{msg_id:03X} → {msg.name} ({len(msg.signals)} signals)")
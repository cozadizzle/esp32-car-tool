"""
DBC Engine for MicroPython
Lightweight but improved DBC parser + decoder for ESP32 vehicle tool.

Improvements:
- Properly parses byte order (@0 Motorola / @1 Intel)
- Stores comments from CM_ lines (per message and per signal)
- More robust signal line parsing
- Improved Motorola (big-endian) bit extraction
- Better error tolerance and diagnostics
"""

class Signal:
    def __init__(self, name: str, start_bit: int, length: int,
                 scale: float = 1.0, offset: float = 0.0,
                 unit: str = "", byte_order: str = "little",
                 comment: str = ""):
        self.name = name
        self.start_bit = start_bit
        self.length = length
        self.scale = scale
        self.offset = offset
        self.unit = unit
        self.byte_order = byte_order      # "little" (Intel @1) or "big" (Motorola @0)
        self.comment = comment


class Message:
    def __init__(self, msg_id: int, name: str, length: int, comment: str = ""):
        self.msg_id = msg_id
        self.name = name
        self.length = length
        self.signals = {}          # signal_name -> Signal
        self.comment = comment     # message-level comment from CM_ BO_


class DBCEngine:
    def __init__(self):
        self.messages = {}         # msg_id -> Message
        self._message_comments = {}  # temporary during parsing
        self._signal_comments = {}   # (msg_id, signal_name) -> comment

    # ------------------------------------------------------------------
    # PARSING
    # ------------------------------------------------------------------

    def load_dbc(self, dbc_text: str):
        """Parse a DBC file. More robust than the original version."""
        self.messages.clear()
        self._message_comments.clear()
        self._signal_comments.clear()

        current_msg = None

        for raw_line in dbc_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # --- Comments ---
            if line.startswith("CM_"):
                self._parse_comment(line)
                continue

            # Skip other metadata we don't use yet
            if line.startswith(("VERSION", "NS_", "BS_", "BU_")):
                continue

            parts = line.split()

            # Message definition: BO_ 513 EngineData: 8 Engine
            if len(parts) >= 4 and parts[0] == "BO_":
                try:
                    msg_id = int(parts[1])
                    name = parts[2].rstrip(":")
                    dlc = int(parts[3])
                    current_msg = Message(msg_id, name, dlc)
                    self.messages[msg_id] = current_msg

                    # Attach comment if we saw one earlier
                    if msg_id in self._message_comments:
                        current_msg.comment = self._message_comments[msg_id]
                except Exception:
                    current_msg = None
                continue

            # Signal definition
            if len(parts) >= 5 and parts[0] == "SG_" and current_msg is not None:
                try:
                    self._parse_signal_line(parts, current_msg)
                except Exception:
                    # Skip malformed signal but keep going
                    continue

    def _parse_comment(self, line: str):
        """Parse CM_ BO_ and CM_ SG_ lines."""
        # CM_ BO_ 672 "some message comment";
        if "BO_" in line:
            try:
                # Find the ID after BO_
                after_bo = line.split("BO_")[1].strip()
                msg_id = int(after_bo.split()[0])
                comment = self._extract_quoted_string(line)
                self._message_comments[msg_id] = comment
            except Exception:
                pass

        # CM_ SG_ 672 RoofState "some signal comment";
        elif "SG_" in line:
            try:
                parts = line.split()
                msg_id = int(parts[2])
                sig_name = parts[3]
                comment = self._extract_quoted_string(line)
                self._signal_comments[(msg_id, sig_name)] = comment
            except Exception:
                pass

    def _extract_quoted_string(self, line: str) -> str:
        """Extract the first quoted string from a line."""
        start = line.find('"')
        end = line.rfind('"')
        if start != -1 and end != -1 and end > start:
            return line[start + 1:end]
        return ""

    def _parse_signal_line(self, parts, current_msg: Message):
        """Parse an SG_ signal line more robustly."""
        name = parts[1]

        # Find the ':' that separates name/multiplex from the bit info
        try:
            colon_idx = parts.index(":")
        except ValueError:
            return

        # Bit definition is usually right after ':'
        bit_def = parts[colon_idx + 1]          # e.g. "0|16@1+"
        scale_offset = parts[colon_idx + 2]     # e.g. "(0.25,0)"
        min_max = parts[colon_idx + 3]          # e.g. "[0|16383]"

        # Byte order and sign
        if "@1" in bit_def:
            byte_order = "little"
        elif "@0" in bit_def:
            byte_order = "big"
        else:
            byte_order = "little"

        bit_info = bit_def.split("|")
        start_bit = int(bit_info[0])
        length = int(bit_info[1].split("@")[0])

        # Scale and offset
        scale_offset = scale_offset.strip("()").split(",")
        scale = float(scale_offset[0])
        offset = float(scale_offset[1])

        # Unit (look for quoted string)
        unit = ""
        for p in parts:
            if p.startswith('"') and p.endswith('"'):
                unit = p.strip('"')
                break

        # Get comment if we captured one
        comment = self._signal_comments.get((current_msg.msg_id, name), "")

        sig = Signal(name, start_bit, length, scale, offset, unit, byte_order, comment)
        current_msg.signals[name] = sig

    # ------------------------------------------------------------------
    # DECODING
    # ------------------------------------------------------------------

    def decode(self, msg_id: int, data: bytes, minimal=False):
        """
        Decode a CAN message.

        If minimal=True, returns a simpler dict with less allocation
        (useful in hot logging paths on memory-constrained devices).
        """
        if msg_id not in self.messages:
            return None

        msg = self.messages[msg_id]

        if minimal:
            result = {}
            for name, sig in msg.signals.items():
                raw = self._extract_raw_value(data, sig)
                value = raw * sig.scale + sig.offset
                result[name] = round(value, 3)
            return result

        # Full featured (default)
        result = {
            "message": msg.name,
            "id": hex(msg_id),
            "comment": msg.comment,
            "signals": {}
        }

        for name, sig in msg.signals.items():
            raw = self._extract_raw_value(data, sig)
            value = raw * sig.scale + sig.offset

            result["signals"][name] = {
                "value": round(value, 3),
                "unit": sig.unit,
                "raw": raw,
                "comment": sig.comment
            }

        return result

    def _extract_raw_value(self, data: bytes, sig: Signal) -> int:
        """Extract raw integer value with correct byte order."""
        raw = 0
        length = sig.length
        start_bit = sig.start_bit

        if sig.byte_order == "little":   # Intel (@1)
            for i in range(length):
                bit_pos = start_bit + i
                byte_idx = bit_pos // 8
                bit_idx = bit_pos % 8
                if byte_idx < len(data):
                    raw |= ((data[byte_idx] >> bit_idx) & 1) << i

        else:                            # Motorola / Big Endian (@0)
            # More correct MSB-first extraction
            for i in range(length):
                bit_pos = start_bit - i
                byte_idx = bit_pos // 8
                bit_idx = bit_pos % 8
                if 0 <= byte_idx < len(data):
                    raw |= ((data[byte_idx] >> bit_idx) & 1) << (length - 1 - i)

        return raw

    # ------------------------------------------------------------------
    # UTILITIES
    # ------------------------------------------------------------------

    def get_message_names(self):
        return [msg.name for msg in self.messages.values()]

    def print_dbc_summary(self):
        print(f"Loaded {len(self.messages)} messages from DBC")
        for msg_id, msg in self.messages.items():
            comment_str = f"  // {msg.comment}" if msg.comment else ""
            print(f"  0x{msg_id:03X} → {msg.name} ({len(msg.signals)} signals){comment_str}")

    def get_message_comment(self, msg_id: int) -> str:
        msg = self.messages.get(msg_id)
        return msg.comment if msg else ""

    def get_signal_comment(self, msg_id: int, signal_name: str) -> str:
        msg = self.messages.get(msg_id)
        if msg and signal_name in msg.signals:
            return msg.signals[signal_name].comment
        return ""
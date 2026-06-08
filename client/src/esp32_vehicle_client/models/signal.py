"""Signal + DBC models for host-side decode (light port of device dbc_engine.py for fidelity)."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any


@dataclass
class DecodedSignal:
    """Shared decoded signal view (populated by DBC or device inline parse)."""
    name: str
    value: Any
    unit: str = ""
    raw: Optional[int] = None
    comment: str = ""


@dataclass
class Signal:
    name: str
    start_bit: int
    length: int
    scale: float = 1.0
    offset: float = 0.0
    unit: str = ""
    byte_order: str = "little"  # "little" (Intel @1) or "big" (Motorola @0)
    comment: str = ""


@dataclass
class Message:
    msg_id: int
    name: str
    length: int
    comment: str = ""
    signals: dict[str, Signal] = field(default_factory=dict)


class DBC:
    """
    Lightweight DBC engine ported/adapted from device/dbc_engine.py .
    Supports CM_ comments, @0/@1 byte order, minimal decode.
    Used client-side for richer UI decode independent of device.
    """

    def __init__(self):
        self.messages: dict[int, Message] = {}
        self._message_comments: dict[int, str] = {}
        self._signal_comments: dict[tuple[int, str], str] = {}

    def load_dbc(self, dbc_text: str) -> None:
        """Parse DBC text (same robust logic as device)."""
        self.messages.clear()
        self._message_comments.clear()
        self._signal_comments.clear()
        current_msg: Optional[Message] = None

        for raw_line in dbc_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("CM_"):
                self._parse_comment(line)
                continue
            if line.startswith(("VERSION", "NS_", "BS_", "BU_")):
                continue
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "BO_":
                try:
                    msg_id = int(parts[1])
                    name = parts[2].rstrip(":")
                    dlc = int(parts[3])
                    current_msg = Message(msg_id, name, dlc)
                    self.messages[msg_id] = current_msg
                    if msg_id in self._message_comments:
                        current_msg.comment = self._message_comments[msg_id]
                except Exception:
                    current_msg = None
                continue
            if len(parts) >= 5 and parts[0] == "SG_" and current_msg is not None:
                try:
                    self._parse_signal_line(parts, current_msg)
                except Exception:
                    continue

    def _parse_comment(self, line: str) -> None:
        if "BO_" in line:
            try:
                after_bo = line.split("BO_")[1].strip()
                msg_id = int(after_bo.split()[0])
                comment = self._extract_quoted_string(line)
                self._message_comments[msg_id] = comment
            except Exception:
                pass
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
        start = line.find('"')
        end = line.rfind('"')
        if start != -1 and end != -1 and end > start:
            return line[start + 1 : end]
        return ""

    def _parse_signal_line(self, parts: list[str], current_msg: Message) -> None:
        name = parts[1]
        try:
            colon_idx = parts.index(":")
        except ValueError:
            return
        bit_def = parts[colon_idx + 1]
        scale_offset = parts[colon_idx + 2]
        # min_max = parts[colon_idx + 3]  # not used in minimal

        if "@1" in bit_def:
            byte_order = "little"
        elif "@0" in bit_def:
            byte_order = "big"
        else:
            byte_order = "little"

        bit_info = bit_def.split("|")
        start_bit = int(bit_info[0])
        length = int(bit_info[1].split("@")[0])

        # scale/offset
        so = scale_offset.strip("()").split(",")
        scale = float(so[0])
        offset = float(so[1]) if len(so) > 1 else 0.0

        unit = ""
        # unit often after min_max in full line; simplistic extraction
        if len(parts) > colon_idx + 4:
            unit_part = parts[colon_idx + 4]
            if unit_part.startswith('"'):
                unit = self._extract_quoted_string(" ".join(parts[colon_idx + 4 :]))

        sig = Signal(
            name=name,
            start_bit=start_bit,
            length=length,
            scale=scale,
            offset=offset,
            unit=unit,
            byte_order=byte_order,
            comment=self._signal_comments.get((current_msg.msg_id, name), ""),
        )
        current_msg.signals[name] = sig

    def decode(self, can_id: int, data: bytes, minimal: bool = False) -> dict[str, DecodedSignal]:
        """Decode to {sig_name: DecodedSignal}. minimal=True for speed like device."""
        msg = self.messages.get(can_id)
        if not msg:
            return {}
        result: dict[str, DecodedSignal] = {}
        for sname, sig in msg.signals.items():
            try:
                raw_val = self._extract_raw_value(data, sig)
                phys = (raw_val * sig.scale) + sig.offset
                result[sname] = DecodedSignal(
                    name=sname,
                    value=round(phys, 4) if isinstance(phys, float) else phys,
                    unit=sig.unit,
                    raw=raw_val,
                    comment=sig.comment,
                )
            except Exception:
                continue
        return result

    def _extract_raw_value(self, data: bytes, sig: Signal) -> int:
        """Bit extract supporting Motorola/Intel (ported/adapted from device)."""
        if sig.byte_order == "little":
            # Intel / little endian byte order, but bits within
            val = 0
            for i in range(sig.length):
                bit_pos = sig.start_bit + i
                byte_idx = bit_pos // 8
                bit_in_byte = bit_pos % 8
                if byte_idx < len(data):
                    if (data[byte_idx] >> bit_in_byte) & 1:
                        val |= (1 << i)
            return val
        else:
            # Motorola / big endian bit order
            val = 0
            for i in range(sig.length):
                bit_pos = sig.start_bit + i
                byte_idx = bit_pos // 8
                bit_in_byte = 7 - (bit_pos % 8)
                if byte_idx < len(data):
                    if (data[byte_idx] >> bit_in_byte) & 1:
                        val |= (1 << (sig.length - 1 - i))
            return val

    def encode(self, can_id: int, data: bytes, signal_values: dict[str, Any]) -> bytes:
        """
        Encode modified signal values back into CAN data bytes (for what-if signal mods on host).
        signal_values: {sig_name: new_phys_value, ...} ; only listed are changed; others preserved.
        Returns new data bytes (same len as input or msg dlc).
        """
        msg = self.messages.get(can_id)
        if not msg or not signal_values:
            return data
        d = bytearray(data) if data else bytearray(msg.length)
        for sname, new_phys in signal_values.items():
            sig = msg.signals.get(sname)
            if not sig:
                continue
            try:
                raw_val = int(round( (new_phys - sig.offset) / sig.scale )) if sig.scale else int(new_phys)
                self._pack_raw_value(d, sig, raw_val)
            except Exception:
                continue
        # trim/pad to original or msg
        target_len = len(data) or msg.length
        if len(d) < target_len:
            d.extend(b'\x00' * (target_len - len(d)))
        return bytes(d[:target_len])

    def _pack_raw_value(self, data: bytearray, sig: Signal, raw_val: int) -> None:
        """Pack bits for given raw into data (complements _extract)."""
        val = int(raw_val) & ((1 << sig.length) - 1)
        if sig.byte_order == "little":
            for i in range(sig.length):
                bit_pos = sig.start_bit + i
                byte_idx = bit_pos // 8
                bit_in_byte = bit_pos % 8
                if byte_idx < len(data):
                    if (val >> i) & 1:
                        data[byte_idx] |= (1 << bit_in_byte)
                    else:
                        data[byte_idx] &= ~(1 << bit_in_byte)
        else:
            for i in range(sig.length):
                bit_pos = sig.start_bit + i
                byte_idx = bit_pos // 8
                bit_in_byte = 7 - (bit_pos % 8)
                if byte_idx < len(data):
                    if (val >> (sig.length - 1 - i)) & 1:
                        data[byte_idx] |= (1 << bit_in_byte)
                    else:
                        data[byte_idx] &= ~(1 << bit_in_byte)

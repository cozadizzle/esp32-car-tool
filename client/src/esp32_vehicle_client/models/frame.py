"""Data models for frames (CAN + K-line). Inspired by device output + can_logger format."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any

from .signal import DecodedSignal  # single source (defined in signal.py; re-exported)


@dataclass
class CANFrame:
    """Parsed CAN frame from device serial output or pulled log."""
    can_id: int
    dlc: int
    data: bytes
    ts_rel_ms: Optional[int] = None   # relative from device log start or listen ts
    ts_host: Optional[float] = None   # host monotonic or time.time
    decoded: dict[str, DecodedSignal] = field(default_factory=dict)  # name -> signal
    src: str = "CAN"
    note: Optional[str] = None        # e.g. from # NOTE lines or inline

    def __str__(self) -> str:
        hex_data = self.data.hex() if self.data else ""
        ts = f"[{self.ts_rel_ms:08d}]" if self.ts_rel_ms is not None else "[--------]"
        base = f"{ts} 0x{self.can_id:03X} {self.dlc}  {hex_data}"
        if self.decoded:
            parts = [f"{k}:{v.value}{v.unit}" for k, v in self.decoded.items()]
            base += "  | " + " ".join(parts)
        if self.note:
            base += f"  [{self.note}]"
        return base

    @property
    def id_hex(self) -> str:
        return f"0x{self.can_id:03X}"


@dataclass
class KlineFrame:
    """Unified K-line entry (from device log_kline or listen)."""
    data: bytes
    direction: str = "RX"   # RX / TX
    ts_rel_ms: Optional[int] = None
    ts_host: Optional[float] = None
    parsed: bool = False
    note: Optional[str] = None
    src: str = "KLINE"

    def __str__(self) -> str:
        hex_data = self.data.hex() if self.data else ""
        ts = f"[{self.ts_rel_ms:08d}]" if self.ts_rel_ms is not None else "[--------]"
        return f"{ts} KLINE {self.direction}: {hex_data} (len={len(self.data)})"

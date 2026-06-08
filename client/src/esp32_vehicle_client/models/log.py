"""LogSession model for in-memory + pulled sessions."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from .frame import CANFrame, KlineFrame


@dataclass
class LogSession:
    id: str
    vehicle: str = "Unknown"
    start_ts: float = 0.0
    frames: list[CANFrame | KlineFrame] = field(default_factory=list)
    notes: list[tuple[int, str]] = field(default_factory=list)  # (rel_ms, note)
    metadata: dict = field(default_factory=dict)
    dbc_name: Optional[str] = None
    id_filter: Optional[list[int]] = None

    def append_frame(self, frame: CANFrame | KlineFrame) -> None:
        self.frames.append(frame)

    def add_note(self, rel_ms: int, note: str) -> None:
        self.notes.append((rel_ms, note))

    def __len__(self) -> int:
        return len(self.frames)

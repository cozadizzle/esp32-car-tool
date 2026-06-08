"""CAN protocol helpers / profiles for host (MVP)."""
from dataclasses import dataclass


@dataclass
class CANProfile:
    name: str
    bitrate: int
    typical_ids: list[int] | None = None


VOLVO_250K = CANProfile("volvo", 250000, [0x2A0, 0x2A1, 0x2A2, 0x2A3])
HONDA_500K = CANProfile("honda", 500000, [0x280, 0x281, 0x7E0, 0x7E8])

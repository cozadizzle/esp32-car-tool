"""K-line helpers (MVP stub)."""
from dataclasses import dataclass


@dataclass
class KlineProfile:
    name: str
    baud: int = 10400
    relay_cmd: bytes | None = None


VOLVO_CEM_RELAY = KlineProfile("volvo_cem", relay_cmd=bytes([0x84, 0x40, 0x13, 0xB2, 0xF0, 0x03, 0x7C]))

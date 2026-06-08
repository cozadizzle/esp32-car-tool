"""Basic candump export (MVP)."""
from ..models.frame import CANFrame
from ..utils import frames_to_candump


def to_candump(frames: list[CANFrame], path: str, interface: str = "vcan0") -> None:
    with open(path, "w") as f:
        f.write(frames_to_candump(frames, interface))


def to_savvycan_csv(frames: list[CANFrame], path: str) -> None:
    """Basic SavvyCAN / generic CSV export (timestamp, id, dlc, data, decoded if avail).
    Addresses plan Phase1 full export; usable in SavvyCAN via import or Wireshark etc.
    For capture-replay-with-mods: includes GEN/modded frames (src or [MOD] note) as "modified sim" export.
    """
    import csv
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_ms", "id_hex", "dlc", "data_hex", "decoded", "src_or_mod"])
        for f in frames:
            if not isinstance(f, CANFrame):
                continue
            ts = f.ts_rel_ms or 0
            dec = " ".join(f"{k}:{v.value}" for k, v in (f.decoded or {}).items())
            mod = getattr(f, 'src', '') or (f.note or '')
            w.writerow([ts, f.id_hex, f.dlc, f.data.hex().upper() if f.data else "", dec, mod])

"""Utilities: export, search paths for DBCs, etc. MVP basic."""
from __future__ import annotations
import os
from typing import Optional
from .models.frame import CANFrame


def find_dbc(name: str, search_paths: Optional[list[str]] = None) -> Optional[str]:
    """Locate a .dbc file. MVP: checks common locations relative to device repo."""
    candidates = search_paths or []
    here = os.path.dirname(__file__)
    candidates.extend([
        os.path.join(here, "..", "..", "..", "..", "dbc", name),  # sibling to client/
        os.path.join(here, "dbc", name),
        f"dbc/{name}",
        name,
    ])
    for p in candidates:
        if p and os.path.exists(p):
            return os.path.abspath(p)
    return None


def load_dbc_text(name_or_path: str) -> Optional[str]:
    path = name_or_path
    if not os.path.exists(path):
        path = find_dbc(name_or_path) or name_or_path
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    return None


def frames_to_candump(frames: list[CANFrame], interface: str = "can0") -> str:
    """Basic candump(1) compatible output for export (MVP)."""
    out = []
    for f in frames:
        if isinstance(f, CANFrame):  # type narrow
            ts = f.ts_rel_ms / 1000.0 if f.ts_rel_ms else 0.0
            # (000.000000) can0 0x2A0#010203...
            hexdata = f.data.hex().upper()
            out.append(f"({ts:012.6f}) {interface} {f.id_hex}#{hexdata}")
    return "\n".join(out)


def frames_to_txt(frames: list, title: str = "ESP32 Capture") -> str:
    return f"# {title}\n" + "\n".join(str(f) for f in frames)

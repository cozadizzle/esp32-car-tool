"""
Robust output parsers for device serial (menu + listen + log dumps + debug).
- ANSI stripping (device uses colors heavily)
- Prompt detection (menu arrow, >>> REPL)
- Frame line parsing matching can_listen / volvo / logger formats
- K-line lines
- Log header / NOTE extraction
- Error/NRC hints
"""
from __future__ import annotations
import re
from typing import Optional, Any
from ..models.frame import CANFrame, KlineFrame
from ..models.signal import DecodedSignal


ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def strip_ansi(text: str) -> str:
    """Remove ANSI color codes etc. from device output."""
    return ANSI_ESCAPE.sub("", text)


PROMPT_PATTERNS = [
    re.compile(r"^\s*→\s*$"),                    # menu "→ "
    re.compile(r"^\s*Press Enter to return"),     # after many actions
    re.compile(r"^\s*>>>"),                       # python REPL
    re.compile(r"^\s*=== .* ===\s*$"),            # header blocks (menu, status)
]


def looks_like_prompt(line: str) -> bool:
    """Heuristic: is this the point we can send next menu choice or REPL cmd?"""
    clean = strip_ansi(line).strip()
    for pat in PROMPT_PATTERNS:
        if pat.search(clean):
            return True
    # Common end of action
    if clean.endswith("...") and len(clean) < 60:
        return False
    return False


MENU_CHOICE_RE = re.compile(r"^\s*(\d+|0)\s*$")


def extract_menu_choice(line: str) -> Optional[str]:
    m = MENU_CHOICE_RE.match(strip_ansi(line).strip())
    return m.group(1) if m else None


# Frame from listen / log: [0012345] 0x2A0 8  01 23 45 67 89 ab cd ef  | RoofState:3 ...
# Or without decode: [0012345] 0x2A0 8  0123456789abcdef
FRAME_RE = re.compile(
    r"^\s*\[(?P<ts>\d{1,8})\]\s+0x(?P<id>[0-9A-Fa-f]{3})\s+(?P<dlc>\d)\s+(?P<data>[0-9A-Fa-f ]*?)(?:\s*\|\s*(?P<decode>.*))?$"
)

# K-line from logger or listen
KLINE_RE = re.compile(
    r"^\s*\[(?P<ts>\d{1,8})\]\s+KLINE\s+(?P<dir>RX|TX):\s+(?P<data>[0-9A-Fa-f ]*?)(?:\s*\(len=(?P<len>\d+)\))?$"
)

# NOTE from logs
NOTE_RE = re.compile(r"^\s*#\s*NOTE\s*\[(?P<ts>\d+)ms\]:\s*(?P<note>.*)$", re.IGNORECASE)

# Debug INTF lines
DEBUG_CAN_RE = re.compile(r"\[DEBUG CAN.*?\]\s*(?P<info>.*)")


def parse_frame_line(line: str, dbc: Optional[Any] = None) -> Optional[CANFrame]:
    """
    Parse a device-printed CAN frame line (listen, volvo mode, live logging).
    Optionally decode client-side with provided DBC (for richer UI than device minimal).
    """
    clean = strip_ansi(line).strip()
    m = FRAME_RE.match(clean)
    if not m:
        return None
    try:
        ts = int(m.group("ts"))
        can_id = int(m.group("id"), 16)
        dlc = int(m.group("dlc"))
        data_str = m.group("data").replace(" ", "")
        data = bytes.fromhex(data_str) if data_str else b""
        decode_str = m.group("decode") or ""
    except Exception:
        return None

    frame = CANFrame(
        can_id=can_id,
        dlc=dlc,
        data=data,
        ts_rel_ms=ts,
    )

    # Device may have already put minimal decode in the line
    if decode_str:
        for part in decode_str.split():
            if ":" in part:
                k, v = part.split(":", 1)
                frame.decoded[k] = DecodedSignal(name=k, value=v, unit="")

    # Client-side richer decode if DBC supplied and not already rich
    if dbc and not frame.decoded:
        try:
            dec = dbc.decode(can_id, data)
            if dec:
                frame.decoded = dec
        except Exception:
            pass

    return frame


def parse_kline_line(line: str) -> Optional[KlineFrame]:
    clean = strip_ansi(line).strip()
    m = KLINE_RE.match(clean)
    if not m:
        return None
    try:
        ts = int(m.group("ts"))
        direction = m.group("dir")
        data_str = (m.group("data") or "").replace(" ", "")
        data = bytes.fromhex(data_str) if data_str else b""
    except Exception:
        return None
    return KlineFrame(data=data, direction=direction, ts_rel_ms=ts)


def parse_log_header(lines: list[str]) -> dict[str, Any]:
    """Extract metadata from top of dumped log."""
    meta: dict[str, Any] = {}
    for ln in lines[:20]:
        c = strip_ansi(ln).strip()
        if c.startswith("# Vehicle:"):
            meta["vehicle"] = c.split(":", 1)[1].strip()
        elif c.startswith("# ID Filter:"):
            meta["id_filter"] = c.split(":", 1)[1].strip()
        elif c.startswith("# DBC decoding:"):
            meta["decode"] = "ENABLED" in c
        elif "canlog_" in c and "File:" in c:
            meta["filename"] = c.split("File:", 1)[1].strip() if "File:" in c else None
    return meta


def parse_note_line(line: str) -> Optional[tuple[int, str]]:
    clean = strip_ansi(line).strip()
    m = NOTE_RE.match(clean)
    if m:
        return int(m.group("ts")), m.group("note")
    return None


def parse_debug_can_line(line: str) -> Optional[str]:
    clean = strip_ansi(line).strip()
    m = DEBUG_CAN_RE.search(clean)
    return m.group("info") if m else None


# WiFi / wireless status from device menu 5 (full_status) or esp_status (menu 7)
# Outputs like: "IP: 192.168.1.42", "MAC: ..", "RSSI: -45 dBm", "WebREPL ready: ws://..."
WIFI_IP_RE = re.compile(r"IP:\s*([0-9.]+)")
WIFI_MAC_RE = re.compile(r"MAC:\s*([0-9A-Fa-f:]+)")
WIFI_RSSI_RE = re.compile(r"RSSI:\s*(-?\d+)")
WIFI_WEBREPL_RE = re.compile(r"ws://([0-9.]+):8266/")


def parse_wifi_status(lines: list[str]) -> dict[str, Any]:
    """Extract structured wifi info from device full_status / menu output. For status pane + wireless cmds."""
    info: dict[str, Any] = {"ip": None, "mac": None, "rssi": None, "webrepl_url": None, "connected": False}
    text = "\n".join(strip_ansi(l) for l in lines)
    if "Connected" in text or "IP:" in text:
        info["connected"] = True
    m = WIFI_IP_RE.search(text)
    if m:
        info["ip"] = m.group(1)
    m = WIFI_MAC_RE.search(text)
    if m:
        info["mac"] = m.group(1)
    m = WIFI_RSSI_RE.search(text)
    if m:
        info["rssi"] = int(m.group(1))
    m = WIFI_WEBREPL_RE.search(text)
    if m:
        info["webrepl_url"] = f"ws://{m.group(1)}:8266/"
    return info

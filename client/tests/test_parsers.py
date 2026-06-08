"""Parser verification (MVP). Run with pytest."""
from esp32_vehicle_client.comms.parsers import (
    strip_ansi,
    parse_frame_line,
    parse_kline_line,
    parse_note_line,
)
from esp32_vehicle_client.models.signal import DBC


def test_strip_ansi():
    colored = "\033[92m[001234] 0x2A0\033[0m foo"
    assert strip_ansi(colored) == "[001234] 0x2A0 foo"


def test_parse_frame_raw():
    line = "[0012345] 0x2A0 8  01 23 45 67 89 ab cd ef"
    f = parse_frame_line(line)
    assert f is not None
    assert f.can_id == 0x2A0
    assert f.dlc == 8
    assert f.data == bytes.fromhex("0123456789abcdef")
    assert f.ts_rel_ms == 12345


def test_parse_frame_with_decode():
    line = "[0000100] 0x2A0 8  03000000  | RoofState:3 Movement:1"
    f = parse_frame_line(line)
    assert f is not None
    assert "RoofState" in f.decoded


def test_parse_kline():
    line = "[0000500] KLINE RX: 84 40 13 b2 f0 03 7c (len=7)"
    k = parse_kline_line(line)
    assert k is not None
    assert k.direction == "RX"
    assert k.data == bytes.fromhex("844013b2f0037c")


def test_parse_note():
    line = "# NOTE [1234ms]: roof button pressed"
    note = parse_note_line(line)
    assert note == (1234, "roof button pressed")


def test_client_dbc_decode_integration():
    # Minimal DBC text for test
    dbc_text = """
BO_ 672 RoofStatus: 8 Vector__XXX
 SG_ RoofState : 0|4@1+ (1,0) [0|15] "" Vector__XXX
CM_ BO_ 672 "Roof module status";
CM_ SG_ 672 RoofState "4-bit state machine";
"""
    dbc = DBC()
    dbc.load_dbc(dbc_text)
    # data with RoofState = 3 in low nibble
    data = bytes([0x03, 0, 0, 0, 0, 0, 0, 0])
    dec = dbc.decode(672, data)
    assert "RoofState" in dec
    assert dec["RoofState"].value == 3

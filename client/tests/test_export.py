"""Export verification."""
from esp32_vehicle_client.models.frame import CANFrame
from esp32_vehicle_client.export.candump import to_candump
from esp32_vehicle_client.export.txt import to_enhanced_txt
import tempfile
import os


def test_candump_export():
    frames = [CANFrame(0x2A0, 2, b"\x01\x02", ts_rel_ms=100)]
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "t.log")
        to_candump(frames, p)
        with open(p) as f:
            content = f.read()
        assert "0x2A0#0102" in content or "2A0#0102" in content


def test_txt_export():
    frames = [CANFrame(0x123, 1, b"\xff", ts_rel_ms=5)]
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "t.txt")
        to_enhanced_txt(frames, p)
        with open(p) as f:
            assert "0x123" in f.read()

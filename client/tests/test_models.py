"""Model + DBC basic tests."""
from esp32_vehicle_client.models.frame import CANFrame
from esp32_vehicle_client.models.log import LogSession
from esp32_vehicle_client.models.signal import DBC


def test_canframe_str():
    f = CANFrame(can_id=0x2A0, dlc=8, data=b"\x03\x00", ts_rel_ms=42)
    s = str(f)
    assert "0x2A0" in s and "42" in s


def test_logsession():
    sess = LogSession(id="test.log")
    f = CANFrame(0x100, 1, b"\x01", ts_rel_ms=10)
    sess.append_frame(f)
    sess.add_note(10, "test note")
    assert len(sess) == 1
    assert len(sess.notes) == 1


def test_dbc_minimal():
    dbc = DBC()
    dbc.load_dbc("BO_ 100 Test: 8 X\n SG_ Sig : 0|8@1+ (1,0) [0|255] \"unit\" X\n")
    dec = dbc.decode(100, b"\x2A")
    assert "Sig" in dec
    assert dec["Sig"].value == 42

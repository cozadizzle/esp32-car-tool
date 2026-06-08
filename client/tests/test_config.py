"""Config + profile tests."""
from esp32_vehicle_client.config import load_config, get_profile


def test_default_profiles():
    cfg = load_config()
    p = get_profile(cfg, "volvo")
    assert p.bitrate == 250000
    assert "volvo" in p.dbc.lower()
    h = get_profile(cfg, "honda")
    assert h.bitrate == 500000

"""Config + profiles (toml based). MVP: in-memory profiles + simple load."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from typing import Optional

try:
    import tomllib  # py 3.11+
except ImportError:
    import tomli as tomllib  # type: ignore


DEFAULT_CONFIG = {
    "connection": {
        "port": None,
        "baud": 115200,
    },
    "ui": {
        "theme": "grok-night",
        "vim_mode": True,
    },
    "profiles": {
        "volvo": {
            "bitrate": 250000,
            "dbc": "volvo_c70_2000.dbc",
            "id_filter": None,
            "vehicle": "Volvo C70 2001",
            "notes": "Roof + CEM diag",
        },
        "honda": {
            "bitrate": 500000,
            "dbc": "honda_2003.dbc",
            "id_filter": [0x7E0, 0x7E8],  # DIAG_ID_FILTER
            "vehicle": "Honda CR-V 2003 AWD (K24A1)",
            "notes": "Powertrain/AWD + PCM diag",
        },
        "volvo_c70_radio_bench": {
            "bitrate": 250000,
            "dbc": "volvo_c70_2000.dbc",
            "id_filter": None,
            "vehicle": "Volvo C70 bench radio test (emulated car side)",
            "notes": "Bench gateway for aftermarket HU: SWC/climate/amp emulation. See bench-radio-emulate skill.",
        },
        "honda_crv_radio_bench": {
            "bitrate": 500000,
            "dbc": "honda_2003.dbc",
            "id_filter": None,
            "vehicle": "Honda CR-V 2003 bench radio test",
            "notes": "Bench gateway for aftermarket HU radio test.",
        },
        # Note: TUI /profile supports these; skill bench-radio-emulate uses them for end-to-end. Sim Control pane future in panes/.
    },
}


@dataclass
class Profile:
    name: str
    bitrate: int = 250000
    dbc: str = "volvo_c70_2000.dbc"
    id_filter: Optional[list[int]] = None
    vehicle: str = "Unknown"
    notes: str = ""


@dataclass
class AppConfig:
    port: Optional[str] = None
    baud: int = 115200
    profile: str = "volvo"
    theme: str = "grok-night"
    vim_mode: bool = True
    profiles: dict[str, Profile] = field(default_factory=dict)


def load_config(path: Optional[str] = None) -> AppConfig:
    """Load from toml if present, else defaults. MVP: very lightweight."""
    cfg = AppConfig()
    # Merge defaults
    profiles = {}
    for name, p in DEFAULT_CONFIG["profiles"].items():
        profiles[name] = Profile(
            name=name,
            bitrate=p["bitrate"],
            dbc=p["dbc"],
            id_filter=p.get("id_filter"),
            vehicle=p["vehicle"],
            notes=p.get("notes", ""),
        )
    cfg.profiles = profiles

    if path and os.path.exists(path):
        with open(path, "rb") as f:
            data = tomllib.load(f)
        # MVP: shallow merge only a few keys
        if "connection" in data:
            cfg.port = data["connection"].get("port", cfg.port)
            cfg.baud = data["connection"].get("baud", cfg.baud)
        if "ui" in data:
            cfg.theme = data["ui"].get("theme", cfg.theme)
            cfg.vim_mode = data["ui"].get("vim_mode", cfg.vim_mode)
    return cfg


def get_profile(cfg: AppConfig, name: str | None = None) -> Profile:
    name = name or cfg.profile
    return cfg.profiles.get(name, cfg.profiles["volvo"])


def save_config(cfg: AppConfig, path: str) -> None:
    """Write (minimal) config.toml for persistence (ui, connection, last profile).
    Phase1 item. Uses stdlib; no tomlkit required for basic.
    """
    lines = [
        "# esp32-vehicle-client config (auto or /config-save)",
        "[connection]",
        f'port = "{cfg.port or ""}"',
        f"baud = {cfg.baud}",
        "",
        "[ui]",
        f'theme = "{cfg.theme}"',
        f"vim_mode = {str(cfg.vim_mode).lower()}",
        "",
        "[profiles]",
        # simplified: only overrides; full profiles in code defaults
    ]
    # basic profile last used
    if cfg.profile:
        lines.append(f'last_profile = "{cfg.profile}"')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    # note: full roundtrip of custom profiles left for future (use tomli write or tomlkit)

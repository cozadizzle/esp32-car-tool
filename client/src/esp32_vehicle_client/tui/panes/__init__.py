"""Panes for TUI: Traffic (scrollback), SignalsLive (decoded watch), LogsMgmt, Status, CommandBar.
MVP: core Traffic/Status/Command inline in app.py for perf/integration; full panes implemented.
Import the functional ones: SignalsLive, LogsMgmt, TrafficScrollback (for future refactor).
"""
# Functional panes (import safe)
from .signals_live import SignalsLive
from .logs_mgmt import LogsMgmt
from .traffic import TrafficScrollback

# Stubs remain for status/command (defined inline in app.py to avoid circular/ layout tight coupling)
# from .status import StatusBar
# from .command_bar import CommandBar

__all__ = ["TrafficScrollback", "SignalsLive", "LogsMgmt"]

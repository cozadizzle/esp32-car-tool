"""Sim Control pane (for Bench Radio Test / gateway proxy).
Minimal stub for TUI: shows status, recent faults, quick inject guidance.
Integrated via app.py (import + compose + update calls from _do_bench_*).
Future: full Textual buttons, live diff table, auto refresh from device.get_sim_status.
"""
from __future__ import annotations
from typing import Any
from textual.widgets import Static
from rich.text import Text

class SimControl(Static):
    """Sim Control pane/modal content for start/stop/inject/status of bench radio profiles.
    Call update_status(dict from device.get_sim_status()) from app during bench.
    """
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._status = {"profile": "none", "active": False, "sent": 0, "recv": 0, "faults": []}
        self.border_title = "Sim Control (Bench Radio)"

    def update_status(self, st: dict) -> None:
        self._status = st or self._status
        self.refresh()

    def render(self) -> Text:
        t = Text()
        t.append("Bench Radio / Gateway Proxy\n", style="bold cyan")
        st = self._status
        active = "ACTIVE" if st.get("active") else "idle"
        t.append(f"Profile: {st.get('profile', 'none')} [{active}] dry={st.get('dry_run', False)}\n", style="green" if st.get("active") else "dim")
        t.append(f"Sent: {st.get('sent',0)} Recv: {st.get('recv',0)}\n", style="yellow")
        faults = st.get("faults", [])
        if faults:
            t.append("Faults/Diffs:\n", style="red bold")
            for f in faults[-3:]:
                t.append(f"  {f}\n", style="red")
        else:
            t.append("No faults (good bench health)\n", style="dim")
        t.append("\nCmds: /bench-radio-emulate volvo... | /bench-inject swc_vol_up | /bench-status | /bench-stop\n", style="dim italic")
        t.append("See skill bench-radio-emulate + BENCH_TESTING_GUIDE.md for end-to-end (SWC/climate/amp test on isolated HU).", style="dim")
        return t

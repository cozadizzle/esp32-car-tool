"""LogsMgmt pane: functional log management (list device logs, pull, export, local search).
Phase 1 item. Command driven primarily, but pane can be composed for overview + buttons future.
"""
from __future__ import annotations
from typing import Any, List, Optional
from textual.widgets import Static
from rich.text import Text
from ...models.log import LogSession
from ...models.frame import CANFrame, KlineFrame


class LogsMgmt(Static):
    """Pane for device + local log mgmt. Update via app after /list-logs /pull."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._device_logs: List[str] = []
        self._sessions: List[LogSession] = []
        self.border_title = "Logs Mgmt"

    def set_device_logs(self, logs: List[str]) -> None:
        self._device_logs = logs or []
        self.refresh()

    def add_session(self, sess: LogSession) -> None:
        self._sessions.append(sess)
        if len(self._sessions) > 5:
            self._sessions.pop(0)
        self.refresh()

    def render(self) -> Text:
        t = Text()
        t.append("Device Logs (use /list-logs /pull <name>):\n", style="bold cyan")
        if self._device_logs:
            for i, name in enumerate(self._device_logs[-10:]):
                t.append(f"  {name}\n", style="yellow")
        else:
            t.append("  (none listed yet)\n", style="dim")
        t.append("\nLocal Sessions (pulled/ streamed):\n", style="bold blue")
        if self._sessions:
            for s in self._sessions[-3:]:
                nframes = len(getattr(s, 'frames', []))
                t.append(f"  {s.id}: {nframes} frames, notes={len(getattr(s,'notes',[]))}\n", style="green")
        else:
            t.append("  (pull or stream to populate)\n", style="dim")
        t.append("\nExport: /export candump|txt|savvy  (saves ./exports/)\n", style="dim")
        t.append("Bench replay: /bench-replay <name> or /bench-replay-with-mods <name> --dry-run --sig ... (capture-replay + what-if mods, DBC sigs, timeline/diff)\n", style="dim")
        t.append("See /help + docs/CAN_BENCH_TESTING_PLAN.md for mod syntax, safety (BENCH confirm + dry), profiles.\n", style="dim italic")
        return t

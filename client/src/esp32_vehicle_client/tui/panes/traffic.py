"""TrafficScrollback pane (core live decoded scrollback).
MVP impl remains in app.py for tight integration with stream/append; this reexports for future split.
"""
from __future__ import annotations
from typing import Any
from textual.widgets import RichLog
from rich.text import Text
from ...models.frame import CANFrame, KlineFrame
from ...viz import render_frame


class TrafficScrollback(RichLog):
    """Dominant pane: live traffic like Grok scrollback. Rich rendered frames."""
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs, highlight=True, markup=False, wrap=False)
        self.auto_scroll = True

    def append_frame(self, frame: CANFrame | KlineFrame) -> None:
        txt = render_frame(frame)
        self.write(txt)
        if self.auto_scroll:
            self.scroll_end(animate=False)

    def append_generated(self, frame: CANFrame) -> None:
        """For replay-with-mods generated/modded frames: mark in timeline view as captured-vs-generated diff."""
        txt = render_frame(frame)
        # prefix to highlight what-if / replay generated vs orig captured
        p = Text("[GEN/MOD] ", style="bold magenta")
        p.append_text(txt)
        self.write(p)
        if self.auto_scroll:
            self.scroll_end(animate=False)

"""SignalsLive pane: richer live decoded signals watchlist (Phase 1).
Shows top/recent signals from traffic frames, with value + delta hint. DBC comments.
No plots yet (text sparklines future via viz). Grok-like side info pane.
"""
from __future__ import annotations
from collections import deque, OrderedDict
from typing import Any
from textual.widgets import Static
from rich.text import Text
from rich.table import Table
from ...models.frame import CANFrame


class SignalsLive(Static):
    """Reactive-ish live signals pane. Call update_from_frame on new CAN traffic."""
    MAX_WATCH = 12  # top-N recent or changing

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._signals: OrderedDict[str, dict] = OrderedDict()  # name -> {'val':, 'unit':, 'id':, 'comment':, 'count':}
        self._history: deque = deque(maxlen=50)  # for future spark
        self._last_update = 0
        self.border_title = "Signals Live (DBC)"

    def update_from_frame(self, frame: CANFrame) -> None:
        if not isinstance(frame, CANFrame) or not frame.decoded:
            return
        changed = False
        for name, sig in frame.decoded.items():
            key = f"{frame.id_hex}:{name}"
            prev = self._signals.get(key)
            entry = {
                "val": sig.value,
                "unit": sig.unit or "",
                "id": frame.id_hex,
                "comment": sig.comment or "",
                "count": (prev["count"] + 1 if prev else 1),
                "prev": prev["val"] if prev else None,
            }
            self._signals[key] = entry
            changed = True
            self._history.append((name, sig.value))
        if changed:
            # keep only recent N, prefer high count or just last seen
            if len(self._signals) > self.MAX_WATCH:
                # drop oldest inserted (OrderedDict preserves insert order)
                oldest = next(iter(self._signals))
                del self._signals[oldest]
            self.refresh()

    def render(self) -> Text:
        if not self._signals:
            t = Text("No decoded signals yet.\nLoad DBC + /listen or /pull\n(or /volvo-roof skill)", style="dim")
            return t
        table = Table(show_header=True, header_style="bold cyan", expand=True, padding=(0,1))
        table.add_column("ID:Sig", style="yellow", no_wrap=True)
        table.add_column("Value", style="bold green")
        table.add_column("Δ", style="dim")
        table.add_column("Note", style="dim")
        for key, e in list(self._signals.items())[-self.MAX_WATCH:]:
            delta = ""
            if e.get("prev") is not None and e["prev"] != e["val"]:
                try:
                    delta = f"{float(e['val']) - float(e['prev']):+.2f}"
                except Exception:
                    delta = "≠"
            note = (e["comment"][:20] + "…") if len(e.get("comment","")) > 20 else e.get("comment","")
            table.add_row(f"{key}", f"{e['val']}{e['unit']}", delta, note)
        # render table to Text via console capture? simplistic: use str + rich
        # For Textual Static, return Text; approximate
        out = Text()
        out.append("Live DBC Signals (recent/changing)\n", style="bold blue")
        for row in table.rows:
            # crude text rep since no direct render here
            cells = [str(c) for c in row.cells] if hasattr(row, 'cells') else []
            if cells:
                out.append(" | ".join(cells[:4]) + "\n", style="white")
        if not out.plain.strip().endswith("Signals"):
            # fallback simple list
            out = Text()
            out.append("Signals:\n", style="bold blue")
            for i, (k, e) in enumerate(list(self._signals.items())[-8:]):
                d = ""
                if e.get("prev") is not None:
                    d = f" (Δ from {e['prev']})"
                out.append(f" {k}={e['val']}{e['unit']}{d}\n", style="green")
        return out

"""Rich rendering helpers for frames / signals (used by TUI panes). MVP: simple."""
from rich.text import Text
from rich.panel import Panel
from .models.frame import CANFrame, KlineFrame


def render_frame(frame: CANFrame | KlineFrame, width: int = 100) -> Text:
    """Return rich Text for a frame row in scrollback. Enhanced for capture-replay timeline: GEN/modded frames from what-if replay stand out (diff vs captured orig)."""
    t = Text()
    if isinstance(frame, CANFrame):
        is_gen = (getattr(frame, 'src', None) == "GEN") or ("[MOD" in (frame.note or "")) or ("[INJECT]" in (frame.note or ""))
        prefix = "[GEN] " if is_gen else ""
        ts = f"[{frame.ts_rel_ms:08d}]" if frame.ts_rel_ms is not None else "[--------]"
        t.append(prefix + ts, style="bold magenta" if is_gen else "cyan")
        t.append(f" {frame.id_hex}", style="bold red" if is_gen else "yellow bold")
        t.append(f" {frame.dlc:1d} ", style="dim")
        t.append(frame.data.hex() or "", style="white")
        if frame.decoded:
            t.append(" | ", style="dim")
            for i, (nm, sig) in enumerate(frame.decoded.items()):
                if i > 0:
                    t.append(" ")
                t.append(f"{nm}:", style="magenta" if is_gen else "green")
                t.append(str(sig.value), style="bold magenta" if is_gen else "bold green")
                if sig.unit:
                    t.append(sig.unit, style="dim")
        if frame.note:
            t.append(f" [{frame.note}]", style="bold magenta" if is_gen else "magenta")
        if is_gen:
            t.append("  (what-if mod / replay-gen)", style="dim italic")
    else:
        t.append(str(frame), style="blue")
    return t

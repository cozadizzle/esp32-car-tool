"""Enhanced txt export (richer than device dump)."""
from ..models.frame import CANFrame, KlineFrame
from ..utils import frames_to_txt


def to_enhanced_txt(frames: list, path: str, title: str = "ESP32 Vehicle Capture") -> None:
    with open(path, "w") as f:
        f.write(frames_to_txt(frames, title))
        f.write("\n# End of enhanced export\n")

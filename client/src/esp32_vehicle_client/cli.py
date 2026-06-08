"""Basic CLI (non-TUI) entry and helpers. MVP: mostly defers to TUI."""
import argparse
from .tui.app import VehicleClientApp


def run_cli() -> int:
    """Future: rich non-interactive commands. For MVP just launches TUI."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=None)
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    app = VehicleClientApp(initial_port=args.port, baud=args.baud)
    app.run()
    return 0

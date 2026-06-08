"""Entry point for the ESP32 Vehicle Client TUI / CLI."""
import sys
import argparse
from .tui.app import VehicleClientApp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="esp32-vehicle-client",
        description="ESP32 Vehicle Multi-Tool Host TUI Client (MVP)",
    )
    parser.add_argument(
        "--port", "-p",
        default=None,
        help="Serial port (e.g. /dev/ttyUSB0 or COM3). If omitted, use /connect in TUI.",
    )
    parser.add_argument(
        "--baud", "-b", type=int, default=115200,
        help="Serial baud rate (default 115200, matches Thonny/device).",
    )
    parser.add_argument(
        "--profile", default="volvo",
        choices=["volvo", "honda", "custom"],
        help="Vehicle profile for defaults (bitrate, DBC, filters).",
    )
    parser.add_argument(
        "--no-tui", action="store_true",
        help="Reserved for future non-TUI CLI (currently launches TUI).",
    )

    args = parser.parse_args(argv)

    app = VehicleClientApp(
        initial_port=args.port,
        baud=args.baud,
        profile=args.profile,
    )
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

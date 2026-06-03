"""
CAN Logger for ESP32 Multi-Tool
Supports raw + decoded logging with DBC.

Usage:
    import can_logger
    can_logger.start(can, dbc_engine=dbc, decode=True)
    # ... in your loop
    can_logger.log_frame(error, msg)
    # when done
    can_logger.stop()
"""

import time
import os
import gc

class CANLogger:
    def __init__(self):
        self.logging = False
        self.file = None
        self.filename = None
        self.frame_count = 0
        self.start_ticks = 0
        self.decode_enabled = False
        self.dbc = None
        self.log_dir = "/logs"

        # New for diagnostic / reverse engineering work
        self.id_filter = None          # list of CAN IDs to log (None = log everything)
        self.session_notes = []        # user-added notes during session
        self.metadata = {}             # vehicle, target ECU, etc.

    def _ensure_log_dir(self):
        try:
            os.mkdir(self.log_dir)
        except OSError:
            pass  # already exists or cannot create

    def start(self, can_interface, dbc_engine=None, decode=True, filename=None,
              id_filter=None, vehicle=None, notes=None):
        """
        Start a new CAN logging session.

        id_filter: list of CAN IDs to log (e.g. [0x7E0, 0x7E8] for Honda diagnostics).
                   None = log everything.
        """
        if self.logging:
            self.stop()

        self._ensure_log_dir()

        if filename is None:
            t = time.localtime()
            ts = "{:04d}{:02d}{:02d}_{:02d}{:02d}{:02d}".format(
                t[0], t[1], t[2], t[3], t[4], t[5]
            )
            filename = "{}/canlog_{}.txt".format(self.log_dir, ts)

        self.filename = filename
        self.file = open(self.filename, "w")
        self.start_ticks = time.ticks_ms()
        self.frame_count = 0
        self.decode_enabled = decode and (dbc_engine is not None)
        self.dbc = dbc_engine if self.decode_enabled else None
        self.id_filter = id_filter
        self.session_notes = notes or []
        self.metadata = {
            "vehicle": vehicle or "Unknown",
            "started": time.time()
        }

        # Write header
        self.file.write("# CAN Log started\n")
        self.file.write(f"# Vehicle: {self.metadata['vehicle']}\n")
        self.file.write("# File: {}\n".format(self.filename))
        if self.id_filter:
            self.file.write(f"# ID Filter: {[hex(x) for x in self.id_filter]}\n")
        self.file.write("# Start ticks: {}\n".format(self.start_ticks))
        if self.dbc:
            self.file.write("# DBC decoding: ENABLED\n")
        else:
            self.file.write("# DBC decoding: DISABLED (raw only)\n")
        self.file.write("# Format: [rel_ms] ID DLC DATA [decoded...]\n")
        self.file.write("#\n")
        self.file.flush()

        self.logging = True
        print("CAN logging started -> {}".format(self.filename))
        if self.decode_enabled:
            print("  (with DBC decoding)")
        if self.id_filter:
            print(f"  (filtering to IDs: {[hex(x) for x in self.id_filter]})")

    def stop(self):
        if not self.logging:
            return

        if self.file:
            self.file.write("#\n")
            self.file.write("# Log ended. Total frames: {}\n".format(self.frame_count))
            self.file.flush()
            self.file.close()
            self.file = None

        print("CAN logging stopped. Saved: {}".format(self.filename))
        print("  Frames logged: {}".format(self.frame_count))

        self.logging = False
        self.decode_enabled = False
        self.dbc = None

        self.gc_collect(threshold_kb=64)  # Only collect if we're getting low on RAM

    def log_frame(self, error, msg):
        """
        Call this for every received CAN frame.
        Respects id_filter if set.
        """
        if not self.logging or not self.file or error != 0 or msg is None:
            return

        can_id = msg.can_id

        # Apply ID filter if active (very useful for diagnostic work)
        if self.id_filter and can_id not in self.id_filter:
            return

        try:
            rel_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            dlc = len(msg.data)
            data_hex = msg.data.hex() if dlc > 0 else ""

            # Build line more efficiently to reduce temporary strings
            line = "[{:08d}] {:03X} {}  {}".format(rel_ms, can_id, dlc, data_hex)

            if self.decode_enabled and self.dbc:
                # Use minimal decode on ESP32 to reduce memory allocations in hot path
                decoded = self.dbc.decode(can_id, msg.data, minimal=True)
                if decoded:
                    parts = [f"{k}:{v}" for k, v in decoded.items()]
                    line += "  | " + " ".join(parts)

            self.file.write(line + "\n")

            self.frame_count += 1
            if self.frame_count % 20 == 0:
                self.file.flush()

        except Exception as e:
            print("Logger error:", e)

    def add_note(self, note: str):
        """Add a timestamped note to the log (very useful during reverse engineering)."""
        if not self.logging or not self.file:
            return
        rel_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
        self.file.write(f"# NOTE [{rel_ms}ms]: {note}\n")
        self.file.flush()
        self.session_notes.append((rel_ms, note))
        print(f"[Logger] Note added: {note}")

    def log_kline(self, data: bytes, direction="RX"):
        """
        Log K-line traffic using the same logging system as CAN.
        This allows unified logging sessions that include both CAN and K-line traffic.
        Useful for correlating events across buses (e.g., K-line wakeup + CAN traffic).
        """
        if not self.logging or not self.file:
            return
        try:
            rel_ms = time.ticks_diff(time.ticks_ms(), self.start_ticks)
            hex_data = data.hex() if data else ""
            line = f"[{rel_ms:08d}] KLINE {direction}: {hex_data} (len={len(data) if data else 0})"
            self.file.write(line + "\n")
            self.frame_count += 1
            if self.frame_count % 20 == 0:
                self.file.flush()
        except Exception as e:
            print("Logger K-line error:", e)

    def list_logs(self):
        """List all saved log files."""
        try:
            files = os.listdir(self.log_dir)
            if not files:
                print("No logs found in {}".format(self.log_dir))
                return

            print("Saved CAN logs in {}:".format(self.log_dir))
            for f in sorted(files):
                if f.endswith(".txt"):
                    try:
                        size = os.stat("{}/{}".format(self.log_dir, f))[6]
                        print("  {}  ({} bytes)".format(f, size))
                    except:
                        print("  {}".format(f))
        except Exception as e:
            print("Error listing logs:", e)

    def dump_log(self, filename):
        """Print the contents of a log file to the terminal."""
        path = "{}/{}".format(self.log_dir, filename)
        try:
            with open(path, "r") as f:
                for line in f:
                    print(line.rstrip())
        except Exception as e:
            print("Could not dump {}: {}".format(filename, e))

    def gc_collect(self, threshold_kb: int | None = None, force: bool = False):
        """
        Smart garbage collection helper for ESP32.

        - If force=True: always runs gc.collect().
        - If threshold_kb is set: only collects if free RAM is below the threshold.
        - Otherwise: just runs gc.collect() (useful for manual calls).

        This is a high-impact, low-effort way to reduce fragmentation after
        long logging sessions or large memory operations.
        """
        if force:
            gc.collect()
            return

        if threshold_kb is not None:
            free_kb = gc.mem_free() // 1024
            if free_kb >= threshold_kb:
                return

        gc.collect()

    def get_status(self):
        if not self.logging:
            return "Not logging"
        return "Logging to {} ({} frames)".format(self.filename, self.frame_count)


# Global instance for easy use
logger = CANLogger()


# Convenience functions (forward all params for full functionality)
def start(can_interface, dbc_engine=None, decode=True, filename=None, id_filter=None, vehicle=None, notes=None):
    logger.start(can_interface, dbc_engine, decode, filename, id_filter, vehicle, notes)

def stop():
    logger.stop()

def log_frame(error, msg):
    logger.log_frame(error, msg)

def log_kline(data, direction="RX"):
    logger.log_kline(data, direction)

def add_note(note):
    logger.add_note(note)

def list_logs():
    logger.list_logs()

def dump_log(filename):
    logger.dump_log(filename)

def status():
    print(logger.get_status())

def gc_collect(threshold_kb=None, force=False):
    logger.gc_collect(threshold_kb, force)

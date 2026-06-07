"""
kline.py
KWP2000 K-line driver focused on Volvo (especially Convertible Top Module)
and hardened for general passive + active use (CEM, roof, Honda PCM etc).

Key changes (recv hardening Task 3): see recv_kwp_frame, _validate_frame, listen, send_kwp notes.
"""

from machine import UART, Pin
import time

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RESET  = "\033[0m"


class KLine:
    def __init__(self, tx_pin=17, rx_pin=16, baud=10400):
        self.tx_pin_num = tx_pin
        self.rx_pin_num = rx_pin
        self.baud = baud
        self.uart = None
        self.last_keep = 0
        self.KEEP_INTERVAL = 2000
        self._init_uart()

    def _init_uart(self):
        self.uart = UART(1, baudrate=self.baud, bits=8, parity=None, stop=1,
                         tx=self.tx_pin_num, rx=self.rx_pin_num,
                         txbuf=512, rxbuf=512)

    # ==================== WAKEUP ====================
    def _5baud_wakeup(self):
        print(f"{YELLOW}K-Line: Performing 5-baud wakeup...{RESET}")
        self.uart.deinit()
        time.sleep_ms(20)
        tx = Pin(self.tx_pin_num, Pin.OUT)
        for _ in range(5):
            tx.value(0)
            time.sleep_ms(200)
            tx.value(1)
            time.sleep_ms(200)
        time.sleep_ms(60)
        self._init_uart()
        print(f"{GREEN}K-Line: 5-baud wakeup done{RESET}")

    def wakeup(self):
        self._5baud_wakeup()
        time.sleep_ms(80)

    # ==================== RAW ====================
    def send(self, data: list):
        self.uart.write(bytes(data))

    def recv(self, timeout_ms=600):
        """
        Raw recv of whatever is available (for listen mode / passive).
        Unchanged high-level (used indirectly); now complemented by hardened
        recv_kwp_frame which falls back gracefully to raw/partials for signals
        that don't look like full frames (e.g. the sparse '02' bytes).
        """
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            if self.uart.any():
                return self.uart.read()
            time.sleep_ms(3)
        return None

    def recv_kwp_frame(self, timeout_ms=800):
        """
        Receive a full KWP2000 frame.
        Reads the format byte to determine length, then reads the rest.
        Returns the full frame bytes or None (or partial bytes for robustness).

        FIXED in 2026-06-07: now handles BOTH the project's non-standard framing
        (used by send_kwp: explicit extra len(data) byte after src, even though
        fmt low nibble already encodes the data length -- see asymmetry comment
        in send_kwp) AND classic/standard KWP2000/ISO14230 (length only in fmt
        low nibble; NO extra len byte after src). 

        Additional robustness:
        - Greedy uart.read() to catch available bytes in bursts (helps with
          sparse '02' low-volume status/keepalive traffic observed in Volvo/Honda tests).
        - Early return for raw/sparse/low-byte traffic (e.g. 0x02 not looking like
          0x8x fmt start) so passive listen catches real signals instead of
          forcing a frame assumption and timing out.
        - Adaptive length calc after reading dst/src (+peek 4th byte to decide
          classic vs nonstd variant).
        - Small backoffs (2ms sleeps) + progressive reads for stability on real
          ECUs (CEM 0x13, roof 0x46, Honda PCM etc).
        - Resync-friendly: prefers high-bit fmt starts for framing but still
          surfaces non-frame bytes as partials/raw.
        - Partials preserved on short timeouts (important for listen's 10-20ms polls).
        - See _validate_frame for new recv-side checksum support (send always had _checksum).

        The old self-doubting comments about "len(data) in header seems extra"
        and fixed remaining_len=3+(fmt&0x0F)+1 are resolved by the dual-path logic.
        """
        start = time.ticks_ms()
        # Wait for first byte (potential KWP fmt start 0x8x/0xCx or raw/sparse byte)
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            if self.uart.any():
                break
            time.sleep_ms(2)
        if not self.uart.any():
            return None
        # Greedy read: grab whatever is pending right now (better for dribble/sparse
        # traffic and bursts than read(1) + piecemeal). Old code used read(1) then loop.
        first = self.uart.read()
        if not first:
            return None
        fmt = first[0]
        frame = bytearray(first)

        # Special case for observed sparse/raw '02' and similar non-KWP-start bytes:
        # return immediately as raw/partial instead of assuming fmt len and waiting
        # for phantom bytes (which caused missed signals in prior tests).
        if len(frame) <= 2 and (fmt & 0x80) == 0:
            return bytes(frame)

        # Attempt full frame assembly only for plausible fmt (high bit set, typical for KWP).
        if (fmt & 0x80) != 0:
            fmt_len = fmt & 0x0F
            # Read dst + src + possible 4th (len or data[0]) with backoff
            hdr_start = time.ticks_ms()
            while len(frame) < 4 and time.ticks_diff(time.ticks_ms(), hdr_start) < min(300, timeout_ms):
                if self.uart.any():
                    more = self.uart.read(min(4 - len(frame), self.uart.any()))
                    if more:
                        frame.extend(more)
                else:
                    time.sleep_ms(2)
            # Decide variant: check if 4th byte matches the fmt low-nibble (nonstd extra len)
            # vs classic where 4th would be first data byte (unlikely to == len by chance).
            target = 0
            if len(frame) >= 3:
                if len(frame) >= 4 and frame[3] == fmt_len and fmt_len != 0:
                    # Non-standard variant (project send_kwp style for Volvo):
                    # bytes after fmt: dst, src, <lenbyte==fmt_len>, <data...>, cksum
                    # Current frame len>=4, need data_len + 1 more.
                    target = 4 + fmt_len + 1
                else:
                    # Classic KWP: bytes after fmt: dst, src, <data of fmt_len>, cksum
                    # (if 4th already read it is data[0])
                    target = 3 + fmt_len + 1
            # Read up to target (greedy when bytes available)
            if target > len(frame):
                rest_start = time.ticks_ms()
                while len(frame) < target and time.ticks_diff(time.ticks_ms(), rest_start) < timeout_ms:
                    if self.uart.any():
                        to_get = min(target - len(frame), self.uart.any())
                        more = self.uart.read(to_get)
                        if more:
                            frame.extend(more)
                    time.sleep_ms(2)
        return bytes(frame)

    def listen(self, duration_ms=None, print_raw=True, log_to_file=None, logger=None):
        """
        Continuously listen for K-line traffic (passive monitoring/sniffing).
        Useful for seeing what modules are saying on the bus without sending requests.
        Now more robust at catching real signals (incl. sparse '02' bytes) via
        hardened recv_kwp_frame.

        Args:
            duration_ms: If set, listen for this many ms then stop. None = until KeyboardInterrupt.
            print_raw: Print received bytes as hex.
            log_to_file: Optional file path to append raw traffic (timestamped).
            logger: Optional can_logger instance. If provided and active, K-line traffic
                    will be logged via logger.log_kline() for unified CAN + K-line sessions.
                    This takes precedence over log_to_file for integration.
        """
        print(f"{CYAN}K-Line Listen Mode - monitoring traffic...{RESET}")
        if duration_ms:
            print(f"Will stop after {duration_ms} ms")
        else:
            print("Press Ctrl+C to stop.")

        start = time.ticks_ms()
        count = 0
        parsed_count = 0  # new: track validated frames separately from raw/partials

        use_unified_logger = logger is not None and logger.logging

        f = None
        if not use_unified_logger and log_to_file:
            try:
                f = open(log_to_file, "a")
                f.write(f"# K-line listen started at {time.ticks_ms()}\n")
            except Exception as e:
                print(f"{RED}Could not open log file: {e}{RESET}")
                f = None

        if use_unified_logger:
            logger.add_note("K-line listen mode started")

        try:
            while True:
                if duration_ms and time.ticks_diff(time.ticks_ms(), start) > duration_ms:
                    break

                # Slightly longer per-poll timeout (20ms vs old 10) gives recv_kwp_frame
                # a better chance to assemble a multi-byte frame on slow/sparse K-line
                # (10400 baud ~0.96ms/byte + gaps) while still responsive for passive mode.
                # Hardened recv will surface raw bytes quickly for '02' etc.
                data = self.recv_kwp_frame(timeout_ms=20)
                if data:
                    count += 1
                    ts = time.ticks_ms()
                    hex_data = data.hex()
                    checksum_ok = self._validate_frame(data)
                    if checksum_ok:
                        parsed_count += 1
                    # Distinguish raw byte dumps / sparse / partials vs successfully parsed KWP frames.
                    # Always show the raw hex reliably (as before) + a clear note.
                    # This improves visibility for "aint catching k-line signal" cases.
                    looks_like_fmt = len(data) > 0 and (data[0] & 0x80) != 0
                    if checksum_ok:
                        note = " [parsed KWP frame, checksum OK]"
                    elif looks_like_fmt and len(data) >= 4:
                        note = " [possible KWP frame, checksum FAIL/incomplete]"
                    else:
                        note = " [raw bytes / sparse / partial (e.g. '02' status)]"
                    if print_raw:
                        print(f"{CYAN}[{ts}]{RESET} K-line RX: {hex_data} (len={len(data)}){note}")
                    if use_unified_logger:
                        logger.log_kline(data, direction="RX")
                    elif f:
                        f.write(f"[{ts}] RX: {hex_data}{note}\n")
                        if count % 10 == 0:
                            f.flush()
        except KeyboardInterrupt:
            print(f"\n{YELLOW}K-line listen stopped. Total RX: {count} (parsed frames: {parsed_count}){RESET}")
            if use_unified_logger:
                logger.add_note(f"K-line listen stopped. Total RX: {count} (parsed: {parsed_count})")
        finally:
            if f:
                f.write(f"# K-line listen ended. Total RX: {count} (parsed frames: {parsed_count})\n")
                f.close()
                print(f"{GREEN}Logged to {log_to_file}{RESET}")

    # ==================== KWP2000 CORE ====================
    def _checksum(self, data: list) -> int:
        return sum(data) & 0xFF

    def _validate_frame(self, frame: bytes) -> bool:
        """
        Receive-side checksum validation for KWP-ish frames (classic or nonstd variant).
        Returns True iff frame is >=4 bytes long and last byte matches sum of preceding bytes & 0xFF.
        FIXED in 2026-06-07: added recv checksum (previously only send side had _checksum;
        recv_kwp_frame had no validation and self-doubting length logic).
        Used by listen() to distinguish successfully parsed/validated KWP frames vs raw/partial/sparse bytes.
        Partial or garbage frames (e.g. lone '02') will return False here, as expected.
        """
        if not frame or len(frame) < 4:
            return False
        # cksum computed over everything except the final byte (standard for KWP)
        calc = self._checksum(list(frame[:-1]))
        return calc == frame[-1]

    def send_kwp(self, data: list, dst=0x13, src=0xF1):
        """
        Send KWP2000 request.
        dst = destination module address
        Common Volvo addresses:
            0x13 = CEM
            0x46 = Convertible Top Module (try this)

        NOTE on non-standard frame format used here (and why recv was hardened):
        fmt = 0x80 | len(data)
        header = [fmt, dst, src, len(data)]  # <-- explicit 'len(data)' byte is REDUNDANT
                                             # with the len already in fmt low-nibble.
        frame = header + data + [cksum]
        This format (with the extra len byte) is what the original send_kwp produced
        for tester_present, start_diag etc. (and was assumed in old recv_kwp_frame).
        Relay activate (84 40 13 B2 F0 03 7C) and keep_alive use raw send() because
        they are special cmds (sometimes with swapped-ish addr or different semantics).
        FIXED in 2026-06-07 (recv side): recv_kwp_frame + _validate_frame now tolerate
        both this variant *and* classic KWP (no extra len) for better real-ECU compat.
        """
        fmt = 0x80 | len(data)
        header = [fmt, dst, src, len(data)]
        frame = header + data + [self._checksum(header + data)]
        self.send(frame)
        return frame

    def recv_kwp(self, timeout_ms=800):
        """Receive a framed KWP2000 response (list or None).
        Delegates to recv_kwp_frame (now dual-format tolerant + cksum helper).
        Returns list(raw) even for partials (preserves prior behavior for callers);
        validated frames are preferred internally by listen() etc.
        """
        raw = self.recv_kwp_frame(timeout_ms)
        if raw:
            return list(raw)
        return None

    # ==================== HIGH LEVEL ====================
    def start_diagnostic_session(self, dst=0x13):
        return self.send_kwp([0x10, 0x81], dst=dst)

    def tester_present(self, dst=0x13):
        return self.send_kwp([0x3E], dst=dst)

    def read_data_by_local_id(self, local_id: int, dst=0x13):
        return self.send_kwp([0x21, local_id], dst=dst)

    # ==================== VOLVO CONVERTIBLE TOP ====================
    def talk_to_convertible_top(self, data: list):
        """Helper to talk directly to the convertible top module (0x46)"""
        print(f"{CYAN}Talking to Convertible Top Module (0x46)...{RESET}")
        self.send_kwp(data, dst=0x46)

    def activate_diagnostic_relay(self):
        cmd = [0x84, 0x40, 0x13, 0xB2, 0xF0, 0x03, 0x7C]
        self.send(cmd)
        print(f"{GREEN}K-Line → Diagnostic relay activate sent{RESET}")

    def keep_alive(self):
        cmd = [0x83, 0x13, 0x40, 0xF2, 0xF0, 0xB8]
        self.send(cmd)

    def update(self):
        now = time.ticks_ms()
        if time.ticks_diff(now, self.last_keep) > self.KEEP_INTERVAL:
            self.keep_alive()
            self.last_keep = now

    def close(self):
        self.uart.deinit()


# ============================================================
# HONDA-SPECIFIC K-LINE HELPERS (for 2003 CR-V / K-series PCM work)
# ============================================================
# On 2003-era Hondas, deep PCM access (memory, flashing) is often K-line based
# even when CAN is present for body/AWD. Use the generic methods below or raw send/recv.
# Common addresses (KWP2000 style over K-line):
#   Tester / external tool: 0xF1 (or 0x01 in some contexts)
#   PCM / ECU: often 0x7E physical or functional addressing varies; start with
#              the same 0x7E0-style IDs if the ECU responds, or use 0x13-style for some modules.
# Always start with 5-baud wakeup for sleepy modules, then 0x10 session start.
#
# Recommended flow for Honda PCM data (REPL or scripts):
#   kline.wakeup()
#   kline.send_kwp([0x10, 0x81], dst=0x7E)   # or experiment with dst
#   # then use listen() or recv_kwp while doing diag
# The unified logger (option 19 with bg CAN log) + new debug tools will help correlate.
#
# See honda_diagnostics.py (primarily CAN 0x7E0/0x7E8 path) and docs/2003_Honda_CRV_PCM_Research.md
# Note: HondaDiagnosticSession currently drives over the CAN object (isotp or single-frame).
# For pure K-line PCM work you will use kline.py + raw KWP frames for now.

HONDA_TESTER_ADDR = 0xF1
HONDA_PCM_ADDR    = 0x7E   # common starting point; verify with traffic / research

def honda_kline_session_start(kline_obj, dst=HONDA_PCM_ADDR):
    """Convenience: send a common default session start for Honda K-series."""
    return kline_obj.send_kwp([0x10, 0x81], dst=dst)
"""
kline.py
KWP2000 K-line driver focused on Volvo (especially Convertible Top Module)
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
        """Raw recv of whatever is available (for listen mode)."""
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
        Returns the full frame bytes or None.
        """
        start = time.ticks_ms()
        # Wait for first byte
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            if self.uart.any():
                break
            time.sleep_ms(1)
        if not self.uart.any():
            return None
        first = self.uart.read(1)
        if not first:
            return None
        fmt = first[0]
        length = fmt & 0x0F  # for normal format 0x80 | len
        if length == 0:
            # Some responses may have length in next byte, but for standard KWP it's in fmt
            length = 0  # will read until timeout or something; for now assume
        # Read the rest: addr (2) + len? + data + checksum
        # Standard: format, dst, src, data..., checksum
        # For len in fmt, total after format: len + 3 (dst src checksum? wait, the format includes the len of data?
        # From code: header = [fmt, dst, src, len(data)], then data, checksum
        # So total length after first byte: 3 + length (dst,src,len? No: the len in fmt is the data len?
        # Looking at send: fmt = 0x80 | len(data), header = [fmt, dst, src, len(data)] -- wait, the len(data) is redundant?
        # In standard KWP, the format byte has the length of the data field, then dst, src, data (length bytes), checksum.
        # The 'len(data)' in header in the code seems extra; the code has header = [fmt, dst, src, len(data)] then data + checksum
        # So the frame has the len(data) byte explicitly.
        # To receive: read first (fmt), then read 3 + (fmt & 0x0F) + 1 (checksum)
        remaining_len = 3 + (fmt & 0x0F) + 1  # dst, src, data_len_byte, data..., checksum
        rest_start = time.ticks_ms()
        rest = b''
        while len(rest) < remaining_len and time.ticks_diff(time.ticks_ms(), rest_start) < timeout_ms:
            if self.uart.any():
                rest += self.uart.read(min(remaining_len - len(rest), self.uart.any()))
            time.sleep_ms(1)
        if len(rest) < remaining_len:
            return first + rest  # partial
        return first + rest

    def listen(self, duration_ms=None, print_raw=True, log_to_file=None, logger=None):
        """
        Continuously listen for K-line traffic (passive monitoring/sniffing).
        Useful for seeing what modules are saying on the bus without sending requests.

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

                data = self.recv_kwp_frame(timeout_ms=10)
                if data:
                    count += 1
                    ts = time.ticks_ms()
                    hex_data = data.hex()
                    if print_raw:
                        print(f"{CYAN}[{ts}]{RESET} K-line RX: {hex_data} (len={len(data)})")
                    if use_unified_logger:
                        logger.log_kline(data, direction="RX")
                    elif f:
                        f.write(f"[{ts}] RX: {hex_data}\n")
                        if count % 10 == 0:
                            f.flush()
        except KeyboardInterrupt:
            print(f"\n{YELLOW}K-line listen stopped. Total frames: {count}{RESET}")
            if use_unified_logger:
                logger.add_note(f"K-line listen stopped. Total frames: {count}")
        finally:
            if f:
                f.write(f"# K-line listen ended. Total frames: {count}\n")
                f.close()
                print(f"{GREEN}Logged to {log_to_file}{RESET}")

    # ==================== KWP2000 CORE ====================
    def _checksum(self, data: list) -> int:
        return sum(data) & 0xFF

    def send_kwp(self, data: list, dst=0x13, src=0xF1):
        """
        Send KWP2000 request.
        dst = destination module address
        Common Volvo addresses:
            0x13 = CEM
            0x46 = Convertible Top Module (try this)
        """
        fmt = 0x80 | len(data)
        header = [fmt, dst, src, len(data)]
        frame = header + data + [self._checksum(header + data)]
        self.send(frame)
        return frame

    def recv_kwp(self, timeout_ms=800):
        """Receive a framed KWP2000 response."""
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
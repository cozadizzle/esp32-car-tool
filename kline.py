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
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            if self.uart.any():
                return self.uart.read()
            time.sleep_ms(3)
        return None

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
        raw = self.recv(timeout_ms)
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
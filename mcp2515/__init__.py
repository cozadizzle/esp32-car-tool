from machine import Pin, SPI
import time
from .constants import REG, MODE, BITRATE, ERROR, TXB, RXB


class CANMessage:
    def __init__(self, can_id: int = 0, data: bytes = b"", extended: bool = False):
        self.can_id = can_id
        self.data = data
        self.extended = extended
        self.timestamp = time.ticks_ms()


class MCP2515:
    def __init__(self, spi: SPI, cs: Pin, int_pin: Pin = None):
        self.spi = spi
        self.cs = cs
        self.int_pin = int_pin
        self.cs.init(Pin.OUT, value=1)
        if self.int_pin:
            self.int_pin.init(Pin.IN, Pin.PULL_UP)

    def _write_register(self, address: int, value: int):
        self.cs.value(0)
        self.spi.write(bytes([0x02, address, value]))
        self.cs.value(1)

    def _read_register(self, address: int) -> int:
        self.cs.value(0)
        self.spi.write(bytes([0x03, address]))
        data = self.spi.read(1)
        self.cs.value(1)
        return data[0]

    def _modify_register(self, address: int, mask: int, data: int):
        self.cs.value(0)
        self.spi.write(bytes([0x05, address, mask, data]))
        self.cs.value(1)

    def reset(self):
        self.cs.value(0)
        self.spi.write(b'\xC0')
        self.cs.value(1)
        time.sleep_ms(10)

    def begin(self, bitrate: int = 500000, clock: int = 8000000, mode: int = MODE.NORMAL) -> int:
        self.reset()
        self._write_register(REG.CANCTRL, MODE.CONFIG)

        key = (clock, bitrate)
        if key not in BITRATE:
            return ERROR.WRONG_BITRATE

        cnf1, cnf2, cnf3 = BITRATE[key]
        self._write_register(REG.CNF1, cnf1)
        self._write_register(REG.CNF2, cnf2)
        self._write_register(REG.CNF3, cnf3)

        self._write_register(REG.CANCTRL, mode)

        if (self._read_register(REG.CANSTAT) & 0xE0) != mode:
            return ERROR.FAILINIT
        return ERROR.OK

    # ==================== STATUS ====================
    def get_status(self) -> dict:
        canstat = self._read_register(REG.CANSTAT)
        eflg = self._read_register(REG.EFLG)
        canintf = self._read_register(REG.CANINTF)

        return {
            "mode": canstat & 0xE0,
            "last_interrupt": canstat & 0x0E,
            "error_flags": eflg,
            "interrupt_flags": canintf,
            "bus_off": bool(eflg & 0x20),
            "rx_overflow": bool(eflg & 0xC0),
            "tx_error_passive": bool(eflg & 0x10),
            "rx_error_passive": bool(eflg & 0x08),
        }

    def print_status(self):
        """Print human-readable status with colors"""
        status = self.get_status()
        
        BOLD   = "\033[1m"
        CYAN   = "\033[96m"
        YELLOW = "\033[93m"
        RESET  = "\033[0m"

        print(f"\n{BOLD}{CYAN}=== MCP2515 Status ==={RESET}")
        print(f"Mode: {YELLOW}{hex(status['mode'])}{RESET}")
        print(f"Last Interrupt: {YELLOW}{hex(status['last_interrupt'])}{RESET}")
        print(f"Bus Off: {YELLOW}{status['bus_off']}{RESET}")
        print(f"RX Overflow: {YELLOW}{status['rx_overflow']}{RESET}")
        print(f"TX Error Passive: {YELLOW}{status['tx_error_passive']}{RESET}")
        print(f"RX Error Passive: {YELLOW}{status['rx_error_passive']}{RESET}")
        print(f"Error Flags: {YELLOW}{hex(status['error_flags'])}{RESET}")
        print(f"Interrupt Flags: {YELLOW}{hex(status['interrupt_flags'])}{RESET}")
        print(f"{BOLD}{CYAN}======================{RESET}")

    def check_and_recover(self) -> bool:
        status = self.get_status()
        if status["bus_off"]:
            print(f"{YELLOW}[MCP2515] Bus-off detected! Recovering...{RESET}")
            self.reset()
            self._write_register(REG.CANCTRL, MODE.NORMAL)
            time.sleep_ms(50)
            return True
        return False

    # ==================== SEND ====================
    def send(self, msg: CANMessage) -> int:
        self.check_and_recover()  # Auto-recover if needed
        for i in range(3):
            if (self._read_register(TXB.CTRL[i]) & 0x08) == 0:
                can_id = msg.can_id
                if msg.extended:
                    self._write_register(TXB.SIDH[i], (can_id >> 21) & 0xFF)
                    self._write_register(TXB.SIDL[i], ((can_id >> 13) & 0xE0) | 0x08 | ((can_id >> 16) & 0x03))
                else:
                    self._write_register(TXB.SIDH[i], (can_id >> 3) & 0xFF)
                    self._write_register(TXB.SIDL[i], (can_id & 0x07) << 5)

                self._write_register(TXB.DLC[i], len(msg.data) & 0x0F)
                for j, b in enumerate(msg.data[:8]):
                    self._write_register(TXB.D0[i] + j, b)

                self._modify_register(TXB.CTRL[i], 0x08, 0x08)
                return ERROR.OK
        return ERROR.ALLTXBUSY

    # ==================== RECEIVE ====================
    def recv(self):
        for i in range(2):
            if self._read_register(RXB.CTRL[i]) & 0x01:
                sidh = self._read_register(RXB.SIDH[i])
                sidl = self._read_register(RXB.SIDL[i])

                if sidl & 0x08:
                    can_id = (sidh << 21) | ((sidl & 0xE0) << 13) | ((sidl & 0x03) << 16)
                    can_id |= (self._read_register(RXB.EID8[i]) << 8) | self._read_register(RXB.EID0[i])
                    extended = True
                else:
                    can_id = (sidh << 3) | (sidl >> 5)
                    extended = False

                dlc = self._read_register(RXB.DLC[i]) & 0x0F
                dlc = min(dlc, 8)
                data = bytearray(dlc)
                for j in range(dlc):
                    data[j] = self._read_register(RXB.D0[i] + j)

                self._modify_register(RXB.CTRL[i], 0x01, 0x00)
                return ERROR.OK, CANMessage(can_id, bytes(data), extended)  # bytes() here is cheap since we control the size

        return ERROR.NOMESSAGE, None

    def set_mode(self, mode: int):
        self._write_register(REG.CANCTRL, mode)

    def set_normal_mode(self):
        self.set_mode(MODE.NORMAL)

    def set_loopback_mode(self):
        self.set_mode(MODE.LOOPBACK)

    def set_listenonly_mode(self):
        self.set_mode(MODE.LISTENONLY)

"""
ISO-TP (ISO 15765-2) Transport Protocol implementation for MicroPython.

This module provides segmentation and reassembly of diagnostic messages
over CAN. It is essential for proper UDS/KWP2000 communication on vehicles
that use multi-frame messages (most modern ECUs, including many 2003+ Hondas).

Designed to work with the project's MCP2515 CAN driver.
"""

import time
from mcp2515 import CANMessage
from mcp2515.constants import ERROR

# ISO-TP Frame Types
SF = 0x00  # Single Frame
FF = 0x10  # First Frame
CF = 0x20  # Consecutive Frame
FC = 0x30  # Flow Control

# Flow Control Flow Status
FC_CONTINUE = 0x00
FC_WAIT     = 0x01
FC_OVERFLOW = 0x02

DEFAULT_BLOCK_SIZE = 8
DEFAULT_ST_MIN = 0  # 0 = as fast as possible (or 1ms minimum in practice)


class ISOTP:
    """
    ISO-TP (ISO 15765-2) handler for CAN.

    Supports single-frame and multi-frame messages with proper
    flow control on both transmit and receive sides.

    This implementation is lightweight and suitable for MicroPython
    on ESP32 when talking to ECUs that require ISO-TP (common for
    UDS and some KWP2000-over-CAN implementations).
    """

    def __init__(self, can_interface, tx_id, rx_id,
                 block_size=DEFAULT_BLOCK_SIZE,
                 st_min=DEFAULT_ST_MIN,
                 extended_addressing=False):
        self.can = can_interface
        self.tx_id = tx_id
        self.rx_id = rx_id
        self.block_size = block_size
        self.st_min = float(st_min)
        self.extended_addressing = extended_addressing

        # Reception state
        self._rx_buffer = bytearray()
        self._rx_expected_length = 0
        self._rx_next_seq = 0

        # Transmission state
        self._tx_block_count = 0

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def send(self, data: bytes, timeout_ms=2000):
        """
        Send data using ISO-TP. Handles segmentation automatically.
        Respects block size and separation time from Flow Control.
        """
        if len(data) <= 7:
            # Single Frame
            frame = bytearray([SF | len(data)]) + bytearray(data)
            msg = CANMessage(can_id=self.tx_id, data=bytes(frame))
            self.can.send(msg)
            return True

        # First Frame
        length = len(data)
        ff = bytearray([
            FF | ((length >> 8) & 0x0F),
            length & 0xFF
        ]) + bytearray(data[:6])

        msg = CANMessage(can_id=self.tx_id, data=bytes(ff))
        self.can.send(msg)

        # Wait for Flow Control
        fc = self._wait_for_flow_control(timeout_ms)
        if not fc:
            return False

        fs, block_size, st_min = fc
        if fs == FC_OVERFLOW:
            return False
        if fs == FC_WAIT:
            # Wait a bit and try again (simple implementation)
            time.sleep_ms(50)
            fc = self._wait_for_flow_control(timeout_ms)
            if not fc or fc[0] != FC_CONTINUE:
                return False
            fs, block_size, st_min = fc

        self.block_size = block_size if block_size > 0 else 0
        self.st_min = self._parse_st_min(st_min)

        # Send Consecutive Frames
        remaining = data[6:]
        seq = 1
        frames_in_block = 0

        while remaining:
            cf_data = remaining[:7]
            frame = bytearray([CF | (seq & 0x0F)]) + bytearray(cf_data)

            msg = CANMessage(can_id=self.tx_id, data=bytes(frame))
            self.can.send(msg)

            remaining = remaining[7:]
            seq = (seq + 1) & 0x0F
            frames_in_block += 1

            # Respect separation time
            if self.st_min > 0:
                if self.st_min < 1:
                    # sub-millisecond — best effort
                    time.sleep_ms(1)
                else:
                    time.sleep_ms(int(self.st_min))

            # Check if we need to wait for next Flow Control
            if self.block_size > 0 and frames_in_block >= self.block_size and remaining:
                fc = self._wait_for_flow_control(timeout_ms)
                if not fc:
                    return False
                fs, bs, st = fc
                if fs == FC_OVERFLOW:
                    return False
                if fs == FC_WAIT:
                    time.sleep_ms(50)
                    fc = self._wait_for_flow_control(timeout_ms)
                    if not fc or fc[0] != FC_CONTINUE:
                        return False
                    fs, bs, st = fc
                self.block_size = bs if bs > 0 else 0
                self.st_min = self._parse_st_min(st)
                frames_in_block = 0

        return True

    def _parse_st_min(self, st_min_byte):
        """Convert STmin byte to milliseconds (float for sub-ms)."""
        if st_min_byte <= 0x7F:
            return float(st_min_byte)
        elif 0xF1 <= st_min_byte <= 0xF9:
            return (st_min_byte - 0xF0) * 0.1  # 100-900 µs
        else:
            return 1.0  # fallback

    def recv(self, timeout_ms=2000):
        """
        Receive a full ISO-TP message.
        Returns the reassembled payload or None on timeout/error.
        Properly handles flow control and block size on the receiver side.
        """
        self._rx_buffer = bytearray()
        self._rx_expected_length = 0
        self._rx_next_seq = 0
        start = time.ticks_ms()
        frames_since_fc = 0

        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err != ERROR.OK or not msg or msg.can_id != self.rx_id:
                time.sleep_ms(1)
                continue

            data = msg.data
            if not data:
                continue

            frame_type = data[0] & 0xF0

            if frame_type == SF:
                length = data[0] & 0x0F
                payload = data[1:1 + length]
                return bytes(payload)

            elif frame_type == FF:
                self._rx_expected_length = ((data[0] & 0x0F) << 8) | data[1]
                self._rx_buffer = bytearray(data[2:])
                self._rx_next_seq = 1
                frames_since_fc = 0

                # Send initial Flow Control
                self._send_flow_control(FC_CONTINUE, self.block_size, int(self.st_min))
                continue

            elif frame_type == CF:
                seq = data[0] & 0x0F
                if seq != self._rx_next_seq:
                    self._send_flow_control(FC_WAIT)
                    return None

                self._rx_buffer.extend(data[1:])
                self._rx_next_seq = (self._rx_next_seq + 1) & 0x0F
                frames_since_fc += 1

                if len(self._rx_buffer) >= self._rx_expected_length:
                    return bytes(self._rx_buffer[:self._rx_expected_length])

                # Send Flow Control when block is complete
                if self.block_size > 0 and frames_since_fc >= self.block_size:
                    self._send_flow_control(FC_CONTINUE, self.block_size, int(self.st_min))
                    frames_since_fc = 0

            time.sleep_ms(1)

        return None

    # ------------------------------------------------------------------
    # INTERNAL HELPERS
    # ------------------------------------------------------------------

    def _send_flow_control(self, flow_status, block_size=None, st_min=None):
        bs = block_size if block_size is not None else self.block_size
        st = st_min if st_min is not None else self.st_min

        # Encode STmin properly (0x00-0x7F ms, 0xF1-0xF9 = 100-900 µs)
        st_byte = int(st)
        if st < 1 and st > 0:
            # Convert to 100µs units
            st_byte = 0xF0 + int(st * 10)
            if st_byte > 0xF9:
                st_byte = 0xF9

        frame = bytes([
            FC | flow_status,
            bs & 0xFF,
            st_byte & 0xFF
        ])
        msg = CANMessage(can_id=self.tx_id, data=frame)
        self.can.send(msg)

    def _wait_for_flow_control(self, timeout_ms):
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err == ERROR.OK and msg and msg.can_id == self.rx_id:
                data = msg.data
                if data and len(data) >= 3 and (data[0] & 0xF0) == FC:
                    fs = data[0] & 0x0F
                    bs = data[1]
                    st = data[2]
                    return (fs, bs, st)
            time.sleep_ms(1)
        return None

    def set_extended_addressing(self, enabled: bool):
        """Enable or disable extended addressing mode."""
        self.extended_addressing = enabled


# Convenience function for one-shot send/receive
def isotp_send_recv(can, tx_id, rx_id, data, timeout_ms=3000, **isotp_kwargs):
    isotp = ISOTP(can, tx_id, rx_id, **isotp_kwargs)
    if not isotp.send(data, timeout_ms):
        return None
    return isotp.recv(timeout_ms)


def create_isotp_from_session(diag_session, use_extended=False):
    """
    Helper to create an ISOTP instance from an existing HondaDiagnosticSession.
    Useful when you want to switch a session to use ISO-TP transparently.
    """
    if not HAS_ISOTP:
        raise RuntimeError("isotp.py not available")

    return ISOTP(
        diag_session.can,
        diag_session.ecu_address,
        diag_session.response_address,
        extended_addressing=use_extended
    )
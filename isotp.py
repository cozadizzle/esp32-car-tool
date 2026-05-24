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
    ISO-TP handler for sending and receiving multi-frame diagnostic messages over CAN.
    """

    def __init__(self, can_interface, tx_id, rx_id,
                 block_size=DEFAULT_BLOCK_SIZE,
                 st_min=DEFAULT_ST_MIN):
        self.can = can_interface
        self.tx_id = tx_id
        self.rx_id = rx_id
        self.block_size = block_size
        self.st_min = st_min

        # Reception state
        self._rx_buffer = bytearray()
        self._rx_expected_length = 0
        self._rx_next_seq = 0
        self._rx_last_fc_time = 0

        # Transmission state
        self._tx_buffer = bytearray()
        self._tx_next_seq = 0
        self._tx_remaining = 0
        self._tx_block_count = 0

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def send(self, data: bytes, timeout_ms=2000):
        """
        Send data using ISO-TP. Handles segmentation automatically.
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
            # For simplicity, we don't fully support WAIT yet
            return False

        self.block_size = block_size or self.block_size
        self.st_min = st_min or self.st_min

        # Send Consecutive Frames
        remaining = data[6:]
        seq = 1
        sent = 0

        while remaining:
            cf_data = remaining[:7]
            frame = bytearray([CF | (seq & 0x0F)]) + bytearray(cf_data)

            msg = CANMessage(can_id=self.tx_id, data=bytes(frame))
            self.can.send(msg)

            sent += len(cf_data)
            remaining = remaining[7:]
            seq = (seq + 1) & 0x0F

            # Respect block size
            if self.block_size > 0:
                self._tx_block_count += 1
                if self._tx_block_count >= self.block_size:
                    fc = self._wait_for_flow_control(timeout_ms)
                    if not fc or fc[0] != FC_CONTINUE:
                        return False
                    self._tx_block_count = 0

            # Respect separation time
            if self.st_min > 0:
                time.sleep_ms(self.st_min)

        return True

    def recv(self, timeout_ms=2000):
        """
        Receive a full ISO-TP message.
        Returns the reassembled payload or None on timeout/error.
        """
        self._rx_buffer = bytearray()
        self._rx_expected_length = 0
        self._rx_next_seq = 0
        start = time.ticks_ms()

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

                # Send Flow Control
                self._send_flow_control(FC_CONTINUE)
                continue

            elif frame_type == CF:
                seq = data[0] & 0x0F
                if seq != self._rx_next_seq:
                    # Sequence error - send wait or abort
                    self._send_flow_control(FC_WAIT)
                    return None

                self._rx_buffer.extend(data[1:])
                self._rx_next_seq = (self._rx_next_seq + 1) & 0x0F

                if len(self._rx_buffer) >= self._rx_expected_length:
                    return bytes(self._rx_buffer[:self._rx_expected_length])

                # Send flow control after block
                if self.block_size > 0 and (len(self._rx_buffer) % (7 * self.block_size) == 0):
                    self._send_flow_control(FC_CONTINUE)

            time.sleep_ms(1)

        return None

    # ------------------------------------------------------------------
    # INTERNAL HELPERS
    # ------------------------------------------------------------------

    def _send_flow_control(self, flow_status, block_size=None, st_min=None):
        bs = block_size if block_size is not None else self.block_size
        st = st_min if st_min is not None else self.st_min

        frame = bytes([
            FC | flow_status,
            bs,
            st
        ])
        msg = CANMessage(can_id=self.tx_id, data=frame)
        self.can.send(msg)

    def _wait_for_flow_control(self, timeout_ms):
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err == ERROR.OK and msg and msg.can_id == self.rx_id:
                data = msg.data
                if data and (data[0] & 0xF0) == FC:
                    fs = data[0] & 0x0F
                    bs = data[1]
                    st = data[2]
                    return (fs, bs, st)
            time.sleep_ms(1)
        return None


# Convenience function for one-shot send/receive
def isotp_send_recv(can, tx_id, rx_id, data, timeout_ms=3000):
    isotp = ISOTP(can, tx_id, rx_id)
    if not isotp.send(data, timeout_ms):
        return None
    return isotp.recv(timeout_ms)
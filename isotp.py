"""
ISO-TP (ISO 15765-2) Transport Protocol implementation for MicroPython on ESP32.

This module provides segmentation and reassembly of diagnostic messages
over CAN. It is essential for proper UDS/KWP2000 communication on vehicles
that use multi-frame messages (most modern ECUs, including many 2003+ Hondas).

Designed to work with the project's MCP2515 CAN driver (and any can.send/recv
interface returning (err, CANMessage) and accepting CANMessage).

================================================================================
ISO-TP (ISO 15765-2) QUICK REFERENCE FOR AUTOMOTIVE DIAGNOSTICS (UDS etc.)
================================================================================

Frame Format (first byte high nibble = N_PCI = Protocol Control Information):
  - SF (0x00): Single Frame.  Low nibble = data length (1..7 normal addr, 1..6 ext).
               Followed by up to 7/6 bytes of data. Used for short messages.
  - FF (0x10): First Frame.   Low nibble + byte[1] = 12-bit total message length
               (max 4095). Followed by first 6/5 data bytes. Receiver must reply
               with Flow Control.
  - CF (0x20): Consecutive Frame. Low nibble = sequence number (1..15, wraps).
               Followed by 7/6 data bytes. Must arrive in order.
  - FC (0x30): Flow Control.  Low nibble = FS (Flow Status):
                 0x00 CONTINUE_TO_SEND (CTS)
                 0x01 WAIT                (sender must pause, await next FC)
                 0x02 OVERFLOW            (abort, receiver can't accept)
               byte[1] = Block Size (BS): 0 = send all remaining w/o further FC.
                                          >0 = send at most this many CFs then wait FC.
               byte[2] = Separation Time min (STmin) per ISO:
                 0x00-0x7F : 0..127 milliseconds
                 0xF1-0xF9 : 100..900 microseconds (in 100us steps)
                 others    : reserved (treated as 1ms here)

Addressing modes (affects payload capacity and FC/CF frame layout):
  - Normal addressing (default): No address byte in CAN payload. Full 7/6/7 bytes.
  - Extended addressing: First byte after PCI (for SF/CF/FF) or after FS (for FC)
    is an N_AI "address" byte (e.g. target or source address). Reduces per-frame
    payload by 1 byte. Common with 11-bit CAN IDs for additional ECU selection.
    Also supports 29-bit CAN IDs (set extended_can_id=True; CAN ID itself carries
    part of addressing in some schemes like normal fixed).

  The module supports:
    * extended_addressing=True/False or int (the address byte for simple cases)
    * explicit tx_addr / rx_addr for asymmetric N_AI on request vs response
    * extended_can_id for 29-bit CAN IDs (propagated to CANMessage)

Flow Control handling (both TX and RX sides):
  - TX (send): After FF, and after every BS CFs (if BS>0), wait for FC from peer.
    Handles WAIT by blocking inside _wait_for_flow_control() until CTS/OVERFLOW
    or timeout. Multiple WAITs supported with safety timeout. OVERFLOW aborts.
  - RX (recv): After receiving FF, immediately send FC(CTS, our BS, our STmin).
    After every our BS CFs, send another FC. If BS=0 we still send the initial FC
    (to give our STmin), but no further ones.
  - STmin is applied on TX side between CF transmissions using time.ticks_us()
    + time.sleep_us() for accurate sub-millisecond timing (critical for some ECUs).

Error / robustness features:
  - Timeouts on FC waits (N_Bs-like), overall message timeout.
  - Sequence number checks on CF; on mismatch send FC(OVERFLOW) + abort (robust).
  - Stray/unexpected frames (extra FF while RX in progress, CF before FF, FC
    during RX data phase) are ignored or cause controlled abort + reset.
  - Address byte verification (if rx_addr configured) to filter wrong traffic.
  - Extended CAN ID matching on both RX paths.
  - No recursion; bounded loops + counters for WAITs/time.
  - Buffer reuse: single _rx_buffer (bytearray) + _tx_frame_buf (bytearray(8))
    to minimize allocations on memory-constrained ESP32.
  - Length checks (reject >4095 in send; large FF in recv sends OVERFLOW).

Timing notes:
  - Use time.ticks_ms / ticks_diff / ticks_us (monotonic, wrap-safe).
  - STmin delay measured from end of previous CAN send to start of next.
  - Overhead of MicroPython + MCP2515 means very small STmin (< frame tx time
    on bus) is "best effort"; we still enforce the minimum requested.

Integration:
  - Optional logger= (CANLogger instance) or log_hook=callable(err, msg, dir)
    for traffic capture. Hooks are called for every CAN frame sent/received
    *by this ISOTP instance* (useful when use_isotp=True bypasses normal paths
    in HondaDiagnosticSession, and to feed can_logger).
  - send/recv remain the core; new send_recv() helper for diag sessions.
  - create_isotp_from_session() for easy handoff from HondaDiagnosticSession.

Backward compatibility:
  - Original constructor args and send/recv/isotp_send_recv behavior preserved.
  - Old extended_addressing=bool still works (addr byte defaults to 0 if needed).
  - Returns True/False or payload/None unchanged.
  - Internal attrs like .block_size / .st_min kept (plus new .st_min_ms).

Lightweight for ESP32: No threads, no heavy objects, fixed small buffers,
polling (matches the project's MCP2515 driver style), defensive try/excepts
only around optional logging.

Typical usage with diagnostics:
    isotp = ISOTP(can, tx_id=0x7E0, rx_id=0x7E8, block_size=8, st_min=0)
    isotp.send(b'\\x22\\xf1\\x90')  # UDS ReadDID
    resp = isotp.recv(2000)
    # or
    resp = isotp.send_recv(uds_payload)

For extended addressing example:
    isotp = ISOTP(can, 0x7E0, 0x7E8, extended_addressing=0xF1, tx_addr=0xF1, rx_addr=0xF8)
    # or for 29-bit CAN IDs:
    isotp = ISOTP(can, 0x18DAF110, 0x18DA10F1, extended_can_id=True)

See ISO 15765-2, ISO 14229 (UDS), and project honda_diagnostics.py + can_logger.py.
"""

import time
from mcp2515 import CANMessage
from mcp2515.constants import ERROR

# ISO-TP Frame Types (N_PCI high nibble)
SF = 0x00  # Single Frame
FF = 0x10  # First Frame
CF = 0x20  # Consecutive Frame
FC = 0x30  # Flow Control

# Flow Control Flow Status (low nibble of FC PCI)
FC_CONTINUE = 0x00
FC_WAIT     = 0x01
FC_OVERFLOW = 0x02

DEFAULT_BLOCK_SIZE = 8
DEFAULT_ST_MIN = 0  # milliseconds (float supported); 0 = as fast as possible

# Module-level flag for optional import detection (used by create_... and honda_diagnostics)
HAS_ISOTP = True


class ISOTP:
    """
    ISO-TP (ISO 15765-2) handler for CAN.

    Full-featured yet lightweight implementation with:
    - Complete Flow Control (BS, STmin, WAIT with timeout, OVERFLOW) on TX+RX
    - Extended addressing (N_AI byte) + 11/29-bit CAN ID support
    - Accurate STmin via ticks_us/sleep_us (including 100-900µs range)
    - Memory-efficient buffer reuse (_rx_buffer + _tx_frame_buf)
    - Robust error handling (timeouts, seq errors, stray frames, addr match)
    - Optional logging hooks for can_logger integration
    - Clean API for diagnostic sessions (send_recv etc.)

    See module docstring for ISO-TP frame / timing / addressing details.
    """

    def __init__(self, can_interface, tx_id, rx_id,
                 block_size=DEFAULT_BLOCK_SIZE,
                 st_min=DEFAULT_ST_MIN,
                 extended_addressing=False,
                 extended_can_id=False,
                 tx_addr=None,
                 rx_addr=None,
                 logger=None,
                 log_hook=None):
        """
        Create ISO-TP endpoint.

        Args:
            can_interface: object with .send(CANMessage) -> err and .recv() -> (err, CANMessage|None)
            tx_id: CAN ID used for transmitted frames (requests)
            rx_id: CAN ID to listen for (responses)
            block_size: default BS to propose in our FC frames (0 = unlimited)
            st_min: default separation time in ms (float ok, e.g. 0.2 for 200µs)
            extended_addressing: False/True, or int=address byte (for backward compat)
            extended_can_id: if True, pass extended=True to all CANMessage (29-bit IDs)
            tx_addr: explicit N_AI byte to emit on TX frames (when using ext addressing)
            rx_addr: expected N_AI byte on incoming frames; mismatch -> ignore frame
            logger: optional CANLogger (or similar with .log_frame(err, msg)) for traffic
            log_hook: optional callable(err, msg, direction) called for every isotp CAN frame
        """
        self.can = can_interface
        self.tx_id = tx_id
        self.rx_id = rx_id

        # Addressing configuration (supports legacy + full control)
        self.extended_can_id = False
        self.extended_addressing = False
        self.tx_addr = None
        self.rx_addr = None
        self._configure_addressing(extended_addressing, extended_can_id, tx_addr, rx_addr)

        # Flow control parameters (our defaults; may be overridden per-transfer by peer FC)
        self.block_size = int(block_size) if block_size is not None else DEFAULT_BLOCK_SIZE
        if isinstance(st_min, int) and 0xF1 <= st_min <= 0xF9:
            self.st_min_ms = self._parse_st_min(st_min)
        else:
            self.st_min_ms = float(st_min) if st_min is not None else 0.0

        # For limited backward compat with old external code that read .st_min
        self.st_min = self.st_min_ms

        # Optional integration
        self.logger = logger
        self.log_hook = log_hook
        self.last_error = None

        # Reusable buffers for memory efficiency on ESP32 (avoid repeated allocs)
        self._rx_buffer = bytearray()
        self._tx_frame_buf = bytearray(8)

        # RX state machine (reset on every recv() call)
        self._rx_expected_length = 0
        self._rx_next_seq = 0

        # TX state (mostly per-send, kept for possible future streaming)
        self._tx_block_count = 0

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def send(self, data: bytes, timeout_ms=2000):
        """
        Send data using ISO-TP. Handles segmentation automatically.

        Respects block size (BS) and separation time (STmin) negotiated via
        Flow Control from the receiver. Supports WAIT frames (pauses until
        CTS or OVERFLOW or timeout). Uses accurate µs timing for STmin.

        Returns True on success, False on any error/timeout/overflow.
        Sets self.last_error on failure for diagnostics.
        """
        self.last_error = None
        if data is None:
            data = b""
        length = len(data)

        # Max length for classic ISO-TP (12-bit in FF)
        if length > 4095:
            self.last_error = "ISO-TP message too long (>4095 bytes)"
            return False

        ai_len = 1 if self._is_extended_addr() else 0
        sf_max = 7 - ai_len
        ff_max = 6 - ai_len
        cf_max = 7 - ai_len

        buf = self._tx_frame_buf

        if length <= sf_max:
            # === Single Frame ===
            buf[0] = SF | length
            off = 1
            if ai_len:
                buf[1] = self._get_tx_addr_byte()
                off = 2
            # copy data
            for i in range(length):
                buf[off + i] = data[i]
            frame_data = bytes(buf[:off + length])
            msg = CANMessage(can_id=self.tx_id, data=frame_data, extended=self.extended_can_id)
            self.can.send(msg)
            self._log_can(msg, "TX")
            return True

        # === Multi-frame: First Frame ===
        buf[0] = FF | ((length >> 8) & 0x0F)
        buf[1] = length & 0xFF
        off = 2
        if ai_len:
            buf[2] = self._get_tx_addr_byte()
            off = 3

        to_copy = min(ff_max, length)
        for i in range(to_copy):
            buf[off + i] = data[i]
        ff_data = bytes(buf[:off + to_copy])

        msg = CANMessage(can_id=self.tx_id, data=ff_data, extended=self.extended_can_id)
        self.can.send(msg)
        self._log_can(msg, "TX")
        last_send_us = time.ticks_us()

        # Wait for initial Flow Control (handles WAIT frames internally)
        fc = self._wait_for_flow_control(timeout_ms)
        if not fc:
            return False

        fs, block_size, st_byte = fc
        if fs == FC_OVERFLOW:
            self.last_error = "Receiver reported OVERFLOW (FC)"
            return False
        # Note: _wait_for_flow_control already swallows WAITs and waits for CTS/OVERFLOW
        if fs != FC_CONTINUE:
            self.last_error = f"Unexpected FC status 0x{fs:X} (expected CONTINUE)"
            return False

        self.block_size = block_size if block_size > 0 else 0
        self.st_min_ms = self._parse_st_min(st_byte)
        self.st_min = self.st_min_ms  # compat
        st_min_us = int(round(self.st_min_ms * 1000))

        # === Consecutive Frames ===
        remaining = data[to_copy:]
        seq = 1
        frames_in_block = 0
        send_start = time.ticks_ms()

        while remaining:
            # Overall timeout guard
            if time.ticks_diff(time.ticks_ms(), send_start) > timeout_ms:
                self.last_error = "Send timeout during consecutive frames"
                return False

            buf[0] = CF | (seq & 0x0F)
            off = 1
            if ai_len:
                buf[1] = self._get_tx_addr_byte()
                off = 2

            to_copy = min(cf_max, len(remaining))
            for i in range(to_copy):
                buf[off + i] = remaining[i]
            cf_data = bytes(buf[:off + to_copy])

            msg = CANMessage(can_id=self.tx_id, data=cf_data, extended=self.extended_can_id)
            self.can.send(msg)
            self._log_can(msg, "TX")
            last_send_us = time.ticks_us()

            remaining = remaining[to_copy:]
            seq = (seq + 1) & 0x0F
            frames_in_block += 1

            # Accurate STmin delay (from last send, using ticks_us for sub-ms)
            if remaining and st_min_us > 0:
                now = time.ticks_us()
                elapsed = time.ticks_diff(now, last_send_us)
                if elapsed < st_min_us:
                    time.sleep_us(st_min_us - elapsed)

            # Need another Flow Control before continuing?
            if self.block_size > 0 and frames_in_block >= self.block_size and remaining:
                fc = self._wait_for_flow_control(timeout_ms)
                if not fc:
                    return False
                fs, bs, st = fc
                if fs == FC_OVERFLOW:
                    self.last_error = "Receiver reported OVERFLOW (FC during block)"
                    return False
                if fs != FC_CONTINUE:
                    self.last_error = f"Unexpected FC status 0x{fs:X} during block"
                    return False
                self.block_size = bs if bs > 0 else 0
                self.st_min_ms = self._parse_st_min(st)
                self.st_min = self.st_min_ms
                st_min_us = int(round(self.st_min_ms * 1000))
                frames_in_block = 0

        return True

    # ------------------------------------------------------------------
    # STmin conversion (public for introspection if needed)
    # ------------------------------------------------------------------

    def _parse_st_min(self, st_min_byte):
        """
        Convert received STmin byte (from FC) to milliseconds (float).

        0x00-0x7F -> milliseconds
        0xF1-0xF9 -> 0.1 - 0.9 ms  (100-900 µs range)
        Reserved/other -> 1.0 ms fallback (conservative)
        """
        if not isinstance(st_min_byte, int):
            try:
                st_min_byte = int(st_min_byte)
            except Exception:
                return 1.0
        if 0 <= st_min_byte <= 0x7F:
            return float(st_min_byte)
        elif 0xF1 <= st_min_byte <= 0xF9:
            return (st_min_byte - 0xF0) * 0.1  # 100-900 µs
        else:
            return 1.0  # conservative per common practice

    def _encode_st_min(self, st_min_ms):
        """
        Convert our STmin (ms, float) into the byte value to put in FC frames.

        Used when we emit Flow Control (our chosen timing to the peer).
        """
        if st_min_ms is None or st_min_ms <= 0:
            return 0
        if st_min_ms < 1.0:
            units = int(round(st_min_ms * 10))
            if units < 1:
                units = 1
            if units > 9:
                units = 9
            return 0xF0 + units
        else:
            ms = int(st_min_ms)
            return min(ms, 0x7F)

    # ------------------------------------------------------------------
    # PUBLIC API (continued)
    # ------------------------------------------------------------------

    def recv(self, timeout_ms=2000):
        """
        Receive a full ISO-TP message (reassembled).

        Returns the payload bytes on success, or None on timeout / error.
        Always resets internal RX state at start.

        Robust against:
        - Sequence errors (sends FC OVERFLOW then aborts)
        - Stray frames (new FF during multi-frame RX, early CF, etc.)
        - Extended addressing (N_AI verification + correct payload offset)
        - 29-bit CAN ID filtering
        - Buffer/memory pressure (reuses _rx_buffer, trims on completion)

        Sets self.last_error on failure paths.
        """
        self.last_error = None
        self._reset_rx()
        start = time.ticks_ms()
        frames_since_fc = 0
        ai_len = 1 if self._is_extended_addr() else 0

        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err != ERROR.OK or not msg or msg.can_id != self.rx_id or msg.extended != self.extended_can_id:
                time.sleep_ms(1)
                continue

            # Log every CAN frame that reaches our address filter (for can_logger integration)
            self._log_can(msg, "RX")

            data = msg.data
            if not data or len(data) < 1:
                continue

            frame_type = data[0] & 0xF0

            if frame_type == SF:
                # Single Frame (may interrupt a previous multi-frame attempt)
                dl = data[0] & 0x0F
                off = 1
                if ai_len:
                    if len(data) < 2:
                        continue
                    if self.rx_addr is not None and data[1] != (self.rx_addr & 0xFF):
                        continue  # address mismatch - not for us
                    off = 2
                if dl == 0 or off + dl > len(data):
                    # malformed
                    continue
                # If we were in middle of a multi RX, reset (stray recovery)
                if self._rx_expected_length > 0:
                    self._reset_rx()
                return bytes(data[off:off + dl])

            elif frame_type == FF:
                # First Frame of a multi-frame message
                if self._rx_expected_length > 0:
                    # Stray / overlapping FF while previous transfer active: abort prev
                    self._send_flow_control(FC_OVERFLOW)
                    self._reset_rx()

                total_len = ((data[0] & 0x0F) << 8) | data[1]
                off = 2
                if ai_len:
                    if len(data) < 3:
                        continue
                    if self.rx_addr is not None and data[1] != (self.rx_addr & 0xFF):
                        continue
                    off = 3

                if total_len == 0 or total_len > 4095:
                    self.last_error = f"Invalid FF length {total_len}"
                    self._send_flow_control(FC_OVERFLOW)
                    self._reset_rx()
                    continue

                # Optional safety: very large messages can OOM on ESP32
                if total_len > 8192:
                    self.last_error = "FF declares impossibly large message"
                    self._send_flow_control(FC_OVERFLOW)
                    self._reset_rx()
                    continue

                self._rx_expected_length = total_len
                self._rx_buffer.clear()
                self._rx_buffer.extend(data[off:])
                self._rx_next_seq = 1
                frames_since_fc = 0

                # Immediately tell sender our capabilities (even if BS=0 we must send initial FC)
                self._send_flow_control(FC_CONTINUE, self.block_size, self.st_min_ms)
                continue

            elif frame_type == CF:
                if self._rx_expected_length == 0:
                    # Stray CF with no preceding FF - ignore (robustness)
                    continue

                seq = data[0] & 0x0F
                off = 1
                if ai_len:
                    if len(data) < 2:
                        continue
                    if self.rx_addr is not None and data[1] != (self.rx_addr & 0xFF):
                        continue
                    off = 2

                if seq != self._rx_next_seq:
                    # Sequence error - abort transfer (do not leave sender blocked)
                    self.last_error = f"CF sequence error: got {seq}, expected {self._rx_next_seq}"
                    self._send_flow_control(FC_OVERFLOW)
                    self._reset_rx()
                    return None

                self._rx_buffer.extend(data[off:])
                self._rx_next_seq = (self._rx_next_seq + 1) & 0x0F
                frames_since_fc += 1

                if len(self._rx_buffer) >= self._rx_expected_length:
                    result = bytes(self._rx_buffer[:self._rx_expected_length])
                    self._reset_rx()
                    return result

                # Time to send our next Flow Control?
                if self.block_size > 0 and frames_since_fc >= self.block_size:
                    self._send_flow_control(FC_CONTINUE, self.block_size, self.st_min_ms)
                    frames_since_fc = 0

            elif frame_type == FC:
                # Flow Control frame while we are the receiver of data? Stray - ignore.
                # (Our _wait_for_flow_control path consumes the ones we care about.)
                continue

            # small yield if we processed a non-terminating frame
            time.sleep_ms(1)

        self.last_error = "RX timeout"
        self._reset_rx()
        return None

    def send_recv(self, data: bytes, timeout_ms=2000):
        """
        Convenience for diagnostic sessions: send request then immediately recv response.

        Returns the response payload (or None). Cleaner than two calls in user code.
        """
        if not self.send(data, timeout_ms):
            return None
        return self.recv(timeout_ms)

    # ------------------------------------------------------------------
    # INTERNAL HELPERS
    # ------------------------------------------------------------------

    def _configure_addressing(self, ext_addr, ext_can, tx_a, rx_a):
        """Internal: apply extended addressing and CAN ID width settings (supports legacy calls)."""
        self.extended_can_id = bool(ext_can)

        if isinstance(ext_addr, int) and not isinstance(ext_addr, bool):
            # legacy: user passed an int as the address byte (e.g. extended_addressing=0xF1)
            self.extended_addressing = True
            if tx_a is None:
                tx_a = ext_addr
            if rx_a is None:
                rx_a = ext_addr
        else:
            self.extended_addressing = bool(ext_addr)

        self.tx_addr = tx_a if tx_a is not None else None
        self.rx_addr = rx_a if rx_a is not None else None

    def _is_extended_addr(self):
        """Whether N_AI address byte is used in the CAN data payload."""
        return bool(self.extended_addressing) or self.tx_addr is not None or self.rx_addr is not None

    def _get_tx_addr_byte(self):
        """The N_AI byte value to use when building TX frames (SF/FF/CF/FC)."""
        if self.tx_addr is not None:
            return int(self.tx_addr) & 0xFF
        if isinstance(self.extended_addressing, int):
            return int(self.extended_addressing) & 0xFF
        return 0  # sensible default when only bool flag was used

    def _reset_rx(self):
        """Clear RX reassembly state (called at start of recv + on errors)."""
        self._rx_buffer.clear()
        self._rx_expected_length = 0
        self._rx_next_seq = 0

    def _log_can(self, msg, direction="RX"):
        """
        Optional hook for traffic logging / can_logger integration.

        Called for every CAN frame this ISOTP instance sends or receives that
        matches our IDs. Safe: never lets logging errors affect protocol.
        """
        if msg is None:
            return
        if self.log_hook:
            try:
                self.log_hook(ERROR.OK, msg, direction)
            except Exception:
                pass
        if self.logger is not None:
            try:
                if hasattr(self.logger, "log_frame"):
                    self.logger.log_frame(ERROR.OK, msg)
                elif hasattr(self.logger, "log"):
                    self.logger.log(direction, msg)
            except Exception:
                pass

    def _send_flow_control(self, flow_status, block_size=None, st_min=None):
        """
        Emit a Flow Control frame (CTS / WAIT / OVERFLOW).

        Correctly includes N_AI address byte (if extended addressing) so that
        the peer sees a well-formed FC. Uses _encode_st_min for accurate µs range.
        """
        bs = block_size if block_size is not None else self.block_size
        if st_min is None:
            st_min = self.st_min_ms
        st_byte = self._encode_st_min(st_min)

        buf = self._tx_frame_buf
        if self._is_extended_addr():
            addr = self._get_tx_addr_byte()
            # FC layout with ext addr: [PCI|FS, N_AI, BS, STmin]
            buf[0] = FC | flow_status
            buf[1] = addr
            buf[2] = bs & 0xFF
            buf[3] = st_byte & 0xFF
            fc_data = bytes(buf[:4])
        else:
            # Normal: [PCI|FS, BS, STmin]
            buf[0] = FC | flow_status
            buf[1] = bs & 0xFF
            buf[2] = st_byte & 0xFF
            fc_data = bytes(buf[:3])

        msg = CANMessage(can_id=self.tx_id, data=fc_data, extended=self.extended_can_id)
        self.can.send(msg)
        self._log_can(msg, "TX")

    def _wait_for_flow_control(self, timeout_ms):
        """
        Wait (with polling) for a Flow Control frame on rx_id.

        Gracefully handles WAIT (0x01): keeps polling (with bounded total wait time)
        until we receive CONTINUE (0x00) or OVERFLOW (0x02), or overall timeout.

        This is the key to robust block-size handling and not getting stuck when
        ECUs send WAIT during long UDS operations (e.g. memory reads, security).

        Returns tuple (fs, bs, st_byte) or None.
        """
        if timeout_ms is None or timeout_ms <= 0:
            self.last_error = "Invalid timeout for FC wait"
            return None

        start = time.ticks_ms()
        wait_start = None
        MAX_WAIT_MS = 3000  # total time we tolerate a string of WAIT frames

        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err == ERROR.OK and msg and msg.can_id == self.rx_id and msg.extended == self.extended_can_id:
                data = msg.data
                if data and len(data) >= 3 and (data[0] & 0xF0) == FC:
                    is_ext = self._is_extended_addr()
                    min_len = 4 if is_ext else 3
                    if len(data) < min_len:
                        time.sleep_ms(1)
                        continue

                    if is_ext:
                        # Verify address byte if we have an expected rx_addr
                        if self.rx_addr is not None and data[1] != (self.rx_addr & 0xFF):
                            time.sleep_ms(1)
                            continue
                        fs = data[0] & 0x0F
                        bs = data[2]
                        st = data[3]
                    else:
                        fs = data[0] & 0x0F
                        bs = data[1]
                        st = data[2]

                    self._log_can(msg, "RX")

                    if fs == FC_WAIT:
                        if wait_start is None:
                            wait_start = time.ticks_ms()
                        if time.ticks_diff(time.ticks_ms(), wait_start) > MAX_WAIT_MS:
                            self.last_error = "Exceeded maximum WAIT time waiting for FC"
                            return None
                        # Swallow WAIT and keep waiting for the real CTS or OVERFLOW
                        time.sleep_ms(5)
                        continue

                    # CONTINUE or OVERFLOW - return to caller
                    return (fs, bs, st)

            time.sleep_ms(1)

        self.last_error = "Timeout waiting for Flow Control frame"
        return None

    def set_extended_addressing(self, enabled: bool):
        """Legacy compatibility. Prefer set_addressing() for new code."""
        self._configure_addressing(enabled, self.extended_can_id, self.tx_addr, self.rx_addr)

    def set_addressing(self, extended_addressing=None, extended_can_id=None,
                       tx_addr=None, rx_addr=None):
        """
        Full control over ISO-TP addressing (recommended for extended setups).

        - extended_addressing: bool or int (address byte)
        - extended_can_id: bool for 29-bit CAN IDs
        - tx_addr / rx_addr: explicit N_AI bytes (allows asymmetric request/response)
        """
        if extended_addressing is not None or tx_addr is not None or rx_addr is not None:
            ea = extended_addressing if extended_addressing is not None else self.extended_addressing
            ta = tx_addr if tx_addr is not None else self.tx_addr
            ra = rx_addr if rx_addr is not None else self.rx_addr
            self._configure_addressing(ea, self.extended_can_id, ta, ra)
        if extended_can_id is not None:
            self.extended_can_id = bool(extended_can_id)


# Convenience function for one-shot send/receive (backward compatible)
def isotp_send_recv(can, tx_id, rx_id, data, timeout_ms=3000, **isotp_kwargs):
    """
    One-shot helper: create ISOTP, send, recv, return response or None.

    All new addressing / logging kwargs are supported via **isotp_kwargs.
    """
    isotp = ISOTP(can, tx_id, rx_id, **isotp_kwargs)
    if not isotp.send(data, timeout_ms):
        return None
    return isotp.recv(timeout_ms)


def create_isotp_from_session(diag_session, use_extended=False, extended_can_id=False, **kwargs):
    """
    Helper to create an ISOTP instance from an existing HondaDiagnosticSession.
    Useful when you want to switch a session to use ISO-TP transparently.

    Now also supports extended_can_id and arbitrary ISOTP kwargs (logger etc).
    """
    # HAS_ISOTP is always True when this module is successfully imported
    return ISOTP(
        diag_session.can,
        diag_session.ecu_address,
        diag_session.response_address,
        extended_addressing=use_extended,
        extended_can_id=extended_can_id,
        **kwargs
    )
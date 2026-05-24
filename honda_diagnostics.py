"""
Honda Diagnostics Module
Foundation for deeper ECU communication on 2003-era K-series vehicles (K20/K24).

Target: 2003 Honda CR-V AWD (K24A1 PCM)

Long-term goals:
- Establish diagnostic sessions
- Implement security access (seed/key)
- Memory read / write
- Calibration (fuel map) access
- Eventually bootloader / flash operations

This module is being actively developed alongside research into dumping and
reverse engineering the PCM.
"""

from mcp2515 import CANMessage
from mcp2515.constants import ERROR
import time

# ============================================================
# DIAGNOSTIC SERVICE IDS (Common on early 2000s Honda ECUs)
# ============================================================
SERVICE_START_DIAGNOSTIC_SESSION = 0x10
SERVICE_ECU_RESET                = 0x11
SERVICE_READ_DATA_BY_IDENTIFIER  = 0x1A   # or 0x22 on some
SERVICE_READ_MEMORY_BY_ADDRESS   = 0x23
SERVICE_SECURITY_ACCESS          = 0x27
SERVICE_WRITE_DATA_BY_IDENTIFIER = 0x2E
SERVICE_ROUTINE_CONTROL          = 0x31
SERVICE_WRITE_MEMORY_BY_ADDRESS  = 0x3D
SERVICE_TESTER_PRESENT           = 0x3E

# Common Negative Response Codes (NRC)
NRC_GENERAL_REJECT               = 0x10
NRC_SERVICE_NOT_SUPPORTED        = 0x11
NRC_SUBFUNCTION_NOT_SUPPORTED    = 0x12
NRC_INCORRECT_MESSAGE_LENGTH     = 0x13
NRC_CONDITIONS_NOT_CORRECT       = 0x22
NRC_REQUEST_SEQUENCE_ERROR       = 0x24
NRC_REQUEST_OUT_OF_RANGE         = 0x31
NRC_SECURITY_ACCESS_DENIED       = 0x33
NRC_INVALID_KEY                  = 0x35
NRC_EXCEEDED_NUMBER_OF_ATTEMPTS  = 0x36
NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED = 0x37

# ============================================================
# SESSION TYPES (seen on K-series ECUs)
# ============================================================
SESSION_DEFAULT                  = 0x01
SESSION_PROGRAMMING              = 0x02   # Often required for deeper access on 2003-era ECUs


class HondaDiagnosticSession:
    """
    Class for managing diagnostic communication with a 2003-era Honda PCM/ECU (K-series).

    This is the foundation for eventual PCM unlocking, memory access, and calibration work.
    """

    def __init__(self, can_interface, ecu_address=0x7E0, response_address=0x7E8):
        self.can = can_interface
        self.ecu_address = ecu_address
        self.response_address = response_address
        self.session_active = False
        self.current_session = 0x01          # Default session
        self.security_level = 0

    # ------------------------------------------------------------------
    # LOW-LEVEL REQUEST / RESPONSE
    # ------------------------------------------------------------------

    def send_diagnostic_request(self, service, subfunction=None, data=b""):
        """
        Send a diagnostic request to the ECU.

        For 2003 K-series ECUs, many services are single-frame.
        Longer transfers will eventually need proper ISO-TP handling.
        """
        payload = bytearray([service])

        if subfunction is not None:
            payload.append(subfunction)

        if data:
            payload.extend(data)

        msg = CANMessage(can_id=self.ecu_address, data=bytes(payload))
        ret = self.can.send(msg)

        if ret != ERROR.OK:
            print("[HondaDiag] Failed to send request (error {})".format(ret))
            return None

        return self._wait_for_response(timeout_ms=800)

    def _wait_for_response(self, timeout_ms=800):
        """Wait for a diagnostic response from the ECU."""
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            err, msg = self.can.recv()
            if err == ERROR.OK and msg and msg.can_id == self.response_address:
                return self._parse_response(msg.data)
            time.sleep_ms(3)
        return None

    def _parse_response(self, data):
        """Parse a diagnostic response into a structured dict."""
        if not data or len(data) == 0:
            return None

        sid = data[0]

        if sid == 0x7F:  # Negative Response
            if len(data) >= 3:
                return {
                    "type": "negative",
                    "request_sid": data[1],
                    "nrc": data[2],
                    "nrc_name": self._nrc_to_string(data[2]),
                    "raw": data
                }
            return {"type": "negative", "raw": data}

        # Positive response (SID + 0x40)
        if sid >= 0x40:
            return {
                "type": "positive",
                "sid": sid - 0x40,
                "data": data[1:],
                "raw": data
            }

        return {"type": "raw", "data": data}

    def _nrc_to_string(self, nrc):
        """Convert a Negative Response Code to a readable string."""
        nrc_map = {
            NRC_GENERAL_REJECT: "General Reject",
            NRC_SERVICE_NOT_SUPPORTED: "Service Not Supported",
            NRC_SUBFUNCTION_NOT_SUPPORTED: "Subfunction Not Supported",
            NRC_INCORRECT_MESSAGE_LENGTH: "Incorrect Message Length",
            NRC_CONDITIONS_NOT_CORRECT: "Conditions Not Correct",
            NRC_REQUEST_SEQUENCE_ERROR: "Request Sequence Error",
            NRC_REQUEST_OUT_OF_RANGE: "Request Out of Range",
            NRC_SECURITY_ACCESS_DENIED: "Security Access Denied",
            NRC_INVALID_KEY: "Invalid Key",
            NRC_EXCEEDED_NUMBER_OF_ATTEMPTS: "Exceeded Number of Attempts",
            NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED: "Required Time Delay Not Expired",
        }
        return nrc_map.get(nrc, f"Unknown (0x{nrc:02X})")

    # ------------------------------------------------------------------
    # HIGH-LEVEL DIAGNOSTIC SERVICES
    # ------------------------------------------------------------------

    def start_diagnostic_session(self, session_type=0x01):
        """
        Start a diagnostic session.
        Common values on early 2000s Hondas:
            0x01 = Default
            0x02 = Programming / Development (often required for deeper access)
        """
        resp = self.send_diagnostic_request(0x10, subfunction=session_type)

        if resp and resp.get("type") == "positive":
            self.session_active = True
            self.current_session = session_type
            print("[HondaDiag] Diagnostic session started (type 0x{:02X})".format(session_type))
            return True

        print("[HondaDiag] Failed to start diagnostic session")
        return False

    def request_seed(self, level=0x01):
        """
        Request a security seed from the ECU.
        Level is usually 0x01 for programming/diagnostic access on K-series.
        """
        resp = self.send_diagnostic_request(0x27, subfunction=level)

        if resp and resp.get("type") == "positive":
            seed = resp.get("data", b"")
            print("[HondaDiag] Received seed ({} bytes)".format(len(seed)))
            return seed

        print("[HondaDiag] Failed to get security seed")
        return None

    def send_key(self, key, level=0x01):
        """
        Send the calculated key after receiving a seed.
        """
        resp = self.send_diagnostic_request(0x27, subfunction=level + 0x01, data=key)

        if resp and resp.get("type") == "positive":
            self.security_level = level
            print("[HondaDiag] Security access granted (level 0x{:02X})".format(level))
            return True

        print("[HondaDiag] Security access denied (NRC: {})".format(resp))
        return False

    def unlock_pcm(self, level=0x01):
        """
        High-level helper to unlock the PCM.
        You will need to provide the real seed->key algorithm for your ECU.
        """
        seed = self.request_seed(level)
        if seed is None:
            return False

        # This is where the real algorithm goes.
        # For many 2003 K-series ECUs it is a relatively simple (but obfuscated) function.
        key = self._calculate_key_from_seed(seed, level)

        return self.send_key(key, level)

    def _calculate_key_from_seed(self, seed, level):
        """
        Placeholder for the real seed-to-key algorithm.
        This is ECU-specific and often reverse-engineered from captures or
        by dumping the ECU firmware.
        """
        print("[HondaDiag] WARNING: Using placeholder key calculation for level 0x{:02X}".format(level))
        # TODO: Replace with actual algorithm once researched from your specific ECU.
        # Common patterns on early K-series include XOR, shifts, and table lookups.
        return b"\x00\x00\x00\x00"  # Obviously wrong – replace this

    # ------------------------------------------------------------------
    # MEMORY / DATA ACCESS (Future)
    # ------------------------------------------------------------------

    def read_data_by_identifier(self, did):
        """Read a data identifier (common on later K-series)."""
        resp = self.send_diagnostic_request(0x22, data=bytes([did >> 8, did & 0xFF]))
        return resp

    def tester_present(self, response_required=True):
        """
        Send Tester Present to keep the diagnostic session alive.
        Should be called periodically during long operations.
        """
        subfunction = 0x01 if response_required else 0x80  # 0x80 = no response
        resp = self.send_diagnostic_request(SERVICE_TESTER_PRESENT, subfunction=subfunction)
        return resp is not None and resp.get("type") == "positive"

    def read_memory_by_address(self, address, length, address_format=3):
        """
        Read memory from the ECU.

        address_format:
            2 = 16-bit address + 8-bit length (common on some ECUs)
            3 = 24-bit address + 8-bit length (seen on some K-series)
            4 = 32-bit address + 16-bit length

        This is highly ECU-dependent. You will likely need to experiment
        or reverse the exact format from a real tool or firmware.
        """
        print(f"[HondaDiag] ReadMemoryByAddress @ 0x{address:X} (len={length})")

        # Example format (adjust based on your ECU)
        if address_format == 3:
            addr_bytes = address.to_bytes(3, 'big')
            len_byte = length.to_bytes(1, 'big')
            data = addr_bytes + len_byte
        else:
            # Fallback simple format
            data = address.to_bytes(4, 'big') + length.to_bytes(2, 'big')

        resp = self.send_diagnostic_request(SERVICE_READ_MEMORY_BY_ADDRESS, data=data)
        return resp

    # ====================== SECURITY ACCESS ======================

    def request_seed(self, level=0x01):
        """
        Request a seed from the ECU for security access.
        Level 0x01 is common for programming/diagnostics on many Hondas.
        """
        # TODO: Real implementation needs correct subfunction bytes
        print("[HondaDiag] Requesting seed (level 0x{:02X})".format(level))
        # Placeholder
        return None

    def send_key(self, key, level=0x01):
        """
        Send the calculated key after receiving a seed.
        """
        print("[HondaDiag] Sending key for level 0x{:02X}".format(level))
        # Placeholder - real key algorithm is ECU-specific and often non-trivial
        return False

    def unlock(self, level=0x01):
        """
        High-level unlock attempt.
        Will need the actual seed->key algorithm for the target ECU.
        """
        seed = self.request_seed(level)
        if seed is None:
            print("[HondaDiag] Failed to get seed")
            return False

        # TODO: Implement or call the real key calculation function here
        key = self._calculate_key(seed, level)
        return self.send_key(key, level)

# ====================== HELPER FUNCTIONS ======================

def is_honda_ecu_address(can_id):
    """Quick check if an ID looks like a Honda diagnostic address."""
    return can_id in (0x7E0, 0x7E8, 0x7DF)


# ====================== EXAMPLE USAGE ======================
#
# from honda_diagnostics import HondaDiagnosticSession
#
# diag = HondaDiagnosticSession(can)
#
# if diag.start_diagnostic_session(SESSION_PROGRAMMING):
#     if diag.unlock_pcm(level=0x01):
#         print("PCM unlocked! Ready for memory access.")
#     else:
#         print("Unlock failed — need the real seed/key algorithm for this ECU")
#
# diag.tester_present(response_required=False)  # Keep session alive during long operations
#
# diag = HondaDiagnosticSession(can)          # can = your MCP2515 instance
#
# # 1. Start a diagnostic session (often required before security access)
# diag.start_diagnostic_session(0x02)         # Programming/development session on many Hondas
#
# # 2. Attempt to unlock the PCM
# if diag.unlock_pcm(level=0x01):
#     print("PCM successfully unlocked!")
#
#     # 3. Once unlocked, you can start reading memory / calibration areas
#     # data = diag.read_memory_by_address(0xXXXXXX, 256)
# else:
#     print("Failed to unlock PCM (seed/key algorithm not implemented yet)")
#
# NOTE: The real seed->key algorithm for your specific 2003 CR-V ECU still needs to be
# reverse engineered from either firmware dumps or diagnostic traffic.

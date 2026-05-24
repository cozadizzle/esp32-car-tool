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

# Optional ISO-TP support
try:
    from isotp import ISOTP
    HAS_ISOTP = True
except ImportError:
    HAS_ISOTP = False
    ISOTP = None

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
# These are defined per ISO 14229 (UDS) / ISO 14230 (KWP2000) and observed on Honda ECUs.
NRC_GENERAL_REJECT                  = 0x10
NRC_SERVICE_NOT_SUPPORTED           = 0x11
NRC_SUBFUNCTION_NOT_SUPPORTED       = 0x12
NRC_INCORRECT_MESSAGE_LENGTH        = 0x13
NRC_BUSY_REPEAT_REQUEST             = 0x21
NRC_CONDITIONS_NOT_CORRECT          = 0x22
NRC_REQUEST_SEQUENCE_ERROR          = 0x24
NRC_REQUEST_OUT_OF_RANGE            = 0x31
NRC_SECURITY_ACCESS_DENIED          = 0x33
NRC_INVALID_KEY                     = 0x35
NRC_EXCEEDED_NUMBER_OF_ATTEMPTS     = 0x36
NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED = 0x37
NRC_RESPONSE_PENDING                = 0x78   # ECU needs more time (common during long routines or memory ops)
NRC_SERVICE_NOT_SUPPORTED_IN_ACTIVE_SESSION = 0x7F  # Often seen when wrong session type (e.g. default vs programming)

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

    def __init__(self, can_interface, ecu_address=0x7E0, response_address=0x7E8, security: 'HondaSecurity' = None,
                 use_isotp=False):
        self.can = can_interface
        self.ecu_address = ecu_address
        self.response_address = response_address
        self.session_active = False
        self.current_session = 0x01          # Default session
        self.security_level = 0
        self.security = security or HondaSecurity()

        # ISO-TP support
        self.use_isotp = use_isotp and HAS_ISOTP
        self._isotp = None
        if self.use_isotp:
            self._isotp = ISOTP(can_interface, ecu_address, response_address)

    # ------------------------------------------------------------------
    # LOW-LEVEL REQUEST / RESPONSE
    # ------------------------------------------------------------------

    def send_diagnostic_request(self, service, subfunction=None, data=b""):
        """
        Send a diagnostic request to the ECU.

        If ISO-TP is enabled, longer messages will be segmented automatically.
        """
        payload = bytearray([service])

        if subfunction is not None:
            payload.append(subfunction)

        if data:
            payload.extend(data)

        full_data = bytes(payload)

        if self.use_isotp and self._isotp:
            # Use ISO-TP for sending (and receiving the response)
            if not self._isotp.send(full_data):
                print("[HondaDiag] ISO-TP send failed")
                return None
            response_data = self._isotp.recv(timeout_ms=2000)
            if response_data:
                return self._parse_response(response_data)
            return None
        else:
            # Classic single-frame (or manual multi-frame) mode
            msg = CANMessage(can_id=self.ecu_address, data=full_data)
            ret = self.can.send(msg)

            if ret != ERROR.OK:
                print("[HondaDiag] Failed to send request (error {})".format(ret))
                return None

            return self._wait_for_response(timeout_ms=800)

    def _wait_for_response(self, timeout_ms=800):
        """Wait for a diagnostic response from the ECU."""
        if self.use_isotp and self._isotp:
            # When using ISO-TP, responses are handled inside send_diagnostic_request
            return None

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

    def unlock_pcm(self, level=0x01, ecu_id: str = None):
        """
        High-level helper to unlock the PCM.
        If an ecu_id is provided (or previously set), it will attempt to use
        the registered keys from the HondaSecurity database.
        """
        seed = self.request_seed(level)
        if seed is None:
            return False

        key = self._calculate_key_from_seed(seed, level, ecu_id)
        return self.send_key(key, level)

    def _calculate_key_from_seed(self, seed, level, ecu_id: str = None):
        """
        Uses the HondaSecurity helper when possible.
        Falls back to a warning if no keys are available.
        """
        if self.security:
            try:
                return self.security.calculate_key(seed, level, ecu_id)
            except Exception as e:
                print(f"[HondaDiag] Security helper failed: {e}")

        print("[HondaDiag] WARNING: No keys available for ECU. Using placeholder.")
        return b"\x00\x00"

    # ------------------------------------------------------------------
    # MEMORY / DATA ACCESS (Future)
    # ------------------------------------------------------------------

    def read_data_by_identifier(self, did):
        """Read a data identifier (common on later K-series)."""
        resp = self.send_diagnostic_request(0x22, data=bytes([did >> 8, did & 0xFF]))
        return resp

    def tester_present(self, response_required=True):
        """
        Send Tester Present (0x3E) to keep the diagnostic session alive.
        Honda ECUs often require this during long operations (memory reads, etc.).
        """
        subfunction = 0x01 if response_required else 0x80  # 0x80 = suppress response
        resp = self.send_diagnostic_request(SERVICE_TESTER_PRESENT, subfunction=subfunction)
        return resp is not None and resp.get("type") == "positive"

    def keep_alive(self, interval_ms=2000):
        """
        Convenience method. In a real long-running operation you would
        call this periodically (e.g. every 1-2 seconds) to prevent the
        ECU from dropping the diagnostic session.
        """
        # In practice you would call tester_present(False) in a loop
        # or from a timer. This is here as a documented hook.
        return self.tester_present(response_required=False)

    # ------------------------------------------------------------------
    # ADVANCED DIAGNOSTIC HELPERS (Toward PCM Unlocking)
    # ------------------------------------------------------------------

    def enter_programming_session(self):
        """Common pattern on 2003-era Hondas to get deeper access."""
        return self.start_diagnostic_session(SESSION_PROGRAMMING)

    def get_ecu_identification(self):
        """
        Try to read ECU identification / calibration data.
        Very useful for determining which keys to use in security access.
        """
        # Try common Honda data identifiers
        for did in [0xF1, 0xF8, 0xF9, 0xFA]:  # Common on older Hondas
            resp = self.send_diagnostic_request(SERVICE_READ_DATA_BY_IDENTIFIER, data=bytes([did]))
            if resp and resp.get("type") == "positive":
                print(f"[HondaDiag] DID 0x{did:02X} response: {resp['data'].hex()}")
                return resp
        return None

    def read_memory_by_address(self, address, length, address_format=3):
        """
        Read memory from the ECU (service 0x23).

        For SH705x Keihin ECUs (used in 2003 CR-V K24A1), the exact address/length
        encoding varies. Common patterns seen in the wild:

        - 3-byte address + 1-byte length (very common on these MCUs)
        - Sometimes requires a programming session first
        - May return data in multiple frames (will need ISO-TP later)

        This method is still scaffolding — you will almost certainly need to
        adjust the framing after sniffing a working tool (HDS, PCMflash, etc.).
        """
        print(f"[HondaDiag] ReadMemoryByAddress @ 0x{address:X} (len={length})")

        if address_format == 3:
            addr_bytes = address.to_bytes(3, 'big')
            len_byte = length.to_bytes(1, 'big')
            data = addr_bytes + len_byte
        else:
            data = address.to_bytes(4, 'big') + length.to_bytes(2, 'big')

        resp = self.send_diagnostic_request(SERVICE_READ_MEMORY_BY_ADDRESS, data=data)
        return resp

    def write_memory_by_address(self, address, data, address_format=3):
        """
        Write memory (service 0x3D).

        Extremely dangerous on a real vehicle. On SH705x Keihin ECUs this
        usually requires:
        - Programming session active
        - Security access completed
        - Correct address/length encoding
        - Proper checksum handling (often done at a higher level)

        This is currently a stub for future development.
        """
        print(f"[HondaDiag] WriteMemoryByAddress @ 0x{address:X} (len={len(data)})")
        # Placeholder — real implementation will need research + validation
        return None

    def keep_session_alive(self, duration_seconds=30, interval_ms=1500):
        """
        Convenience method: sends TesterPresent periodically for a set duration.
        Useful during long memory dumps or when reverse engineering.
        """
        print(f"[HondaDiag] Keeping session alive for {duration_seconds}s...")
        end_time = time.ticks_add(time.ticks_ms(), duration_seconds * 1000)
        while time.ticks_diff(end_time, time.ticks_ms()) > 0:
            self.tester_present(response_required=False)
            time.sleep_ms(interval_ms)
        print("[HondaDiag] Keep-alive finished.")

    # ------------------------------------------------------------------
    # INTEGRATION WITH LOGGER (for reverse engineering)
    # ------------------------------------------------------------------

    def enable_logging(self, logger=None, decode_with_dbc=False):
        """
        Tie this diagnostic session into the project's can_logger.
        Useful when you want to automatically log all diagnostic traffic.
        """
        self._logger = logger
        self._log_decode = decode_with_dbc
        print("[HondaDiag] Diagnostic logging enabled.")

# ====================== HELPER FUNCTIONS ======================

def is_honda_ecu_address(can_id):
    """Quick check if an ID looks like a Honda diagnostic address."""
    return can_id in (0x7E0, 0x7E8, 0x7DF)


class HondaSecurity:
    """
    Lightweight key database + algorithm helper for Honda ECUs.

    Designed to eventually hold per-ECU calibration keys (like the ECUS_KEYS.txt
    used by HondaReflashTool) and support multiple security access algorithms.

    Current focus: 0x27 0x01 (the algorithm most relevant to 2002–2006 K-series).
    """

    def __init__(self):
        # Format: "ECU_ID_String" -> (k0, k1, k2)   # all 16-bit ints
        # Example real-world style (from public research):
        # "1K001-R9C-A530.." : (0x1222, 0x0818, 0x0223)
        self.key_database = {}

        # Future: support multiple algorithms by ID
        self.algorithms = {
            0x01: self._algo_0x01,
            # 0x41 will go here later
        }

    def register_key(self, ecu_id: str, k0: int, k1: int, k2: int):
        """Manually register a key set for a specific ECU/cal ID."""
        self.key_database[ecu_id] = (k0, k1, k2)

    def load_keys_from_dict(self, keys: dict):
        """Bulk load from a dictionary {ecu_id: (k0, k1, k2)}"""
        self.key_database.update(keys)

    def load_keys_from_text(self, text: str):
        """
        Load from a simple text format similar to ECUS_KEYS.txt:

        ECU_ID|Key1|Key2|Key3
        1K001-R9C-A530..|1222|0818|0223
        """
        for line in text.strip().splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('|')
            if len(parts) >= 4:
                ecu_id = parts[0].strip()
                try:
                    k0 = int(parts[1].strip(), 16)
                    k1 = int(parts[2].strip(), 16)
                    k2 = int(parts[3].strip(), 16)
                    self.register_key(ecu_id, k0, k1, k2)
                except ValueError:
                    pass

    def get_keys_for_ecu(self, ecu_id_string: str):
        """
        Look up keys. Tries exact match first, then prefix match
        (useful because real cal IDs often have extra characters).
        """
        if ecu_id_string in self.key_database:
            return self.key_database[ecu_id_string]

        # Try prefix match (common in real Honda key files)
        for key in self.key_database:
            if ecu_id_string.startswith(key) or key.startswith(ecu_id_string):
                return self.key_database[key]

        return (0x0000, 0x0000, 0x0000)

    def calculate_key(self, seed: bytes, level: int, ecu_id: str = None):
        """
        High-level entry point.
        If ecu_id is provided, it will look up the appropriate keys.
        """
        algo = self.algorithms.get(level)
        if not algo:
            print(f"[HondaSecurity] No algorithm registered for level 0x{level:02X}")
            return b"\x00\x00"

        if ecu_id:
            k0, k1, k2 = self.get_keys_for_ecu(ecu_id)
        else:
            k0, k1, k2 = 0, 0, 0   # caller must supply via other means for now

        return algo(seed, k0, k1, k2)

    # --- Algorithm implementations ---

    @staticmethod
    def _algo_0x01(seed: bytes, k0: int, k1: int, k2: int) -> bytes:
        """The 0x27 0x01 algorithm used on many 2002-2006 K-series ECUs."""
        if len(seed) != 2:
            return b"\x00\x00"

        s = int.from_bytes(seed, 'big')

        if k2 != 0:
            temp = (s * k1) % k2
        else:
            temp = s * k1

        key = (temp ^ (s + k0)) & 0xFFFF
        return key.to_bytes(2, 'big')


# ====================== EXAMPLE USAGE ======================
#
# from honda_diagnostics import HondaDiagnosticSession, HondaSecurity
#
# # Create a security helper and (later) load real keys
# security = HondaSecurity()
# # security.load_keys_from_text(open("my_ecu_keys.txt").read())
# # or
# # security.register_key("37820-PPA-A52", 0x1234, 0x5678, 0x9ABC)
#
# diag = HondaDiagnosticSession(can, security=security)
#
# if diag.start_diagnostic_session(SESSION_PROGRAMMING):
#     # Pass the ECU/cal ID string if you know it
#     if diag.unlock_pcm(level=0x01, ecu_id="37820-PPA-A52"):
#         print("PCM unlocked! Ready for memory access / fuel map work.")
#     else:
#         print("Unlock failed — seed/key not yet known for this ECU")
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

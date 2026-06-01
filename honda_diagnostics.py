"""
Honda Diagnostics Module
Foundation for deeper ECU communication on 2003-era K-series vehicles (K20/K24).

Target: 2003 Honda CR-V AWD (K24A1 PCM) with Keihin SH705x ECU.

Implemented services (expanded):
  0x10 - DiagnosticSessionControl (default + programming)
  0x11 - ECUReset (hard, key-off, soft)
  0x1A / 0x22 - ReadDataByIdentifier (legacy + UDS, with common Honda DIDs)
  0x23 - ReadMemoryByAddress (SH705x 3+1 and 4+2 formats + retry on 0x78)
  0x27 - SecurityAccess (seed/key with pluggable algorithms + key DB)
  0x2E - WriteDataByIdentifier
  0x31 - RoutineControl (start/stop/results)
  0x3D - WriteMemoryByAddress (stub + warnings)
  0x3E - TesterPresent + keep-alive helpers

Strong emphasis on:
- State tracking (session, security level, last errors)
- Proper NRC handling and pretty printing
- Practical comments for real-world 2003 Honda K-series behavior
- Backward compatibility with earlier scaffolding

Use in conjunction with research docs in docs/2003_Honda_CRV_PCM_Research.md
and example key files.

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
# These are UDS/KWP2000 style services observed on 2002-2006 K-series Keihin PCMs
# (SH705x based). Some older Hondas use legacy 0x1A for data identifiers instead of 0x22.
SERVICE_START_DIAGNOSTIC_SESSION = 0x10
SERVICE_ECU_RESET                = 0x11
SERVICE_READ_DATA_BY_IDENTIFIER  = 0x1A   # Legacy identifier read (still used on many 2003-era ECUs)
SERVICE_READ_DATA_BY_IDENTIFIER_UDS = 0x22  # Modern UDS variant; preferred for 2-byte DIDs
SERVICE_READ_MEMORY_BY_ADDRESS   = 0x23
SERVICE_SECURITY_ACCESS          = 0x27
SERVICE_WRITE_DATA_BY_IDENTIFIER = 0x2E
SERVICE_ROUTINE_CONTROL          = 0x31
SERVICE_WRITE_MEMORY_BY_ADDRESS  = 0x3D
SERVICE_TESTER_PRESENT           = 0x3E

# Common Honda diagnostic CAN IDs (very useful with can_logger.id_filter)
DIAG_REQUEST_ID  = 0x7E0
DIAG_RESPONSE_ID = 0x7E8
DIAG_FUNCTIONAL  = 0x7DF

# Ready-to-use filter for logging only diagnostic traffic
DIAG_ID_FILTER = (DIAG_REQUEST_ID, DIAG_RESPONSE_ID)

# RoutineControl subfunctions (0x31)
ROUTINE_START   = 0x01
ROUTINE_STOP    = 0x02
ROUTINE_REQUEST_RESULTS = 0x03

# ECUReset subfunctions (0x11)
RESET_HARD            = 0x01  # Immediate reset (power-on like)
RESET_KEY_OFF_ON      = 0x02  # Simulate key cycle
RESET_SOFT            = 0x03  # Software reset (if supported)
RESET_ENABLE_RAPID_POWER_SHUTDOWN = 0x04  # Rare, for specific use

# Common Honda / UDS Data Identifiers (DIDs) for 0x22 / 0x1A
# These are commonly supported on K-series ECUs for identification.
DID_ECU_IDENTIFICATION        = 0xF1   # Often returns calibration / part number string (legacy 0x1A style)
DID_CALIBRATION_ID            = 0xF8   # Calibration data identifier
DID_ECU_SERIAL                = 0xF9
DID_VIN                       = 0xFA   # Or standard UDS 0xF190
DID_STANDARD_VIN              = 0xF190 # UDS standard VIN DID (2 bytes)
DID_ECU_PART_NUMBER           = 0xF187
DID_SYSTEM_NAME               = 0xF197
# Add more as discovered from real traffic or dumps. Many Honda DIDs are 1-byte on older ECUs.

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

    Target: Keihin PCMs using Hitachi/Renesas SH705x MCUs (e.g. K24A1 in 2003 CR-V).
    Protocol mix: CAN (0x7E0/0x7E8) for basic diagnostics; deeper memory/flash ops
    often require K-line (see kline.py) or specific session + security.

    Features:
    - Session management (default vs programming)
    - Security access (0x27 seed/key) with pluggable algorithms + key DB
    - Data identifier reads (0x1A legacy + 0x22 UDS)
    - Memory read (0x23) with SH705x-friendly address formats
    - Support for ECUReset, WriteDataByID, RoutineControl (new)
    - Negative Response Code (NRC) handling and pretty-printing
    - State tracking for safer operation (current session, security level, last errors)
    - Optional ISO-TP (via isotp.py) for multi-frame transfers

    This class is designed to be extended for PCM unlocking, full memory dumps,
    and eventual calibration editing / reflashing work.
    """

    def __init__(self, can_interface, ecu_address=0x7E0, response_address=0x7E8, security: 'HondaSecurity' = None,
                 use_isotp=False):
        self.can = can_interface
        self.ecu_address = ecu_address
        self.response_address = response_address

        # --- Enhanced session state tracking ---
        self.session_active = False
        self.current_session = SESSION_DEFAULT
        self.security_level = 0
        self.last_response = None          # Most recent parsed response dict (for inspection / logging)
        self.last_error = None             # Last error string or NRC description
        self._in_programming_session = False  # Convenience flag for methods that require it

        self.security = security or HondaSecurity()

        # ISO-TP support (for longer diagnostic payloads on some Honda ECUs)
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
        Updates internal state (last_response, last_error) on every call for
        easier debugging and state machine use.
        """
        self.last_error = None
        payload = bytearray([service])

        if subfunction is not None:
            payload.append(subfunction)

        if data:
            payload.extend(data)

        full_data = bytes(payload)

        if self.use_isotp and self._isotp:
            if not self._isotp.send(full_data):
                self.last_error = "ISO-TP send failed"
                print("[HondaDiag] " + self.last_error)
                return None
            response_data = self._isotp.recv(timeout_ms=2000)
            if response_data:
                resp = self._parse_response(response_data)
                self.last_response = resp
                if resp and resp.get("type") == "negative":
                    self.last_error = resp.get("nrc_name", "Negative response")
                return resp
            self.last_error = "ISO-TP no response"
            return None
        else:
            msg = CANMessage(can_id=self.ecu_address, data=full_data)
            ret = self.can.send(msg)

            if ret != ERROR.OK:
                self.last_error = f"Send failed (error {ret})"
                print("[HondaDiag] " + self.last_error)
                return None

            resp = self._wait_for_response(timeout_ms=800)
            self.last_response = resp
            if resp and resp.get("type") == "negative":
                self.last_error = resp.get("nrc_name", f"NRC 0x{resp.get('nrc',0):02X}")
            elif resp is None:
                self.last_error = "No response / timeout"
            return resp

    def _wait_for_response(self, timeout_ms=800):
        """Wait for a diagnostic response from the ECU (single-frame path)."""
        if self.use_isotp and self._isotp:
            # Responses handled in send path for ISO-TP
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
            NRC_BUSY_REPEAT_REQUEST: "Busy Repeat Request",
            NRC_CONDITIONS_NOT_CORRECT: "Conditions Not Correct",
            NRC_REQUEST_SEQUENCE_ERROR: "Request Sequence Error",
            NRC_REQUEST_OUT_OF_RANGE: "Request Out of Range",
            NRC_SECURITY_ACCESS_DENIED: "Security Access Denied",
            NRC_INVALID_KEY: "Invalid Key",
            NRC_EXCEEDED_NUMBER_OF_ATTEMPTS: "Exceeded Number of Attempts",
            NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED: "Required Time Delay Not Expired",
            NRC_RESPONSE_PENDING: "Response Pending (0x78 - ECU needs more time)",
            NRC_SERVICE_NOT_SUPPORTED_IN_ACTIVE_SESSION: "Service Not Supported In Active Session",
        }
        return nrc_map.get(nrc, f"Unknown (0x{nrc:02X})")

    # ------------------------------------------------------------------
    # HIGH-LEVEL DIAGNOSTIC SERVICES
    # ------------------------------------------------------------------

    def start_diagnostic_session(self, session_type=SESSION_DEFAULT):
        """
        Start a DiagnosticSessionControl (0x10) session.

        On 2003-era K-series / SH705x ECUs:
        - 0x01 (Default): Basic access, many services restricted.
        - 0x02 (Programming): Required before security access (0x27) and
          memory operations (0x23/0x3D) in most observed cases.

        Updates internal state (current_session, session_active, _in_programming_session).
        """
        resp = self.send_diagnostic_request(SERVICE_START_DIAGNOSTIC_SESSION, subfunction=session_type)

        if resp and resp.get("type") == "positive":
            self.session_active = True
            self.current_session = session_type
            self._in_programming_session = (session_type == SESSION_PROGRAMMING)
            print("[HondaDiag] Diagnostic session started (type 0x{:02X})".format(session_type))
            return True

        # Record the failure reason for caller inspection
        if resp and resp.get("type") == "negative":
            self.last_error = f"Session start failed: {resp.get('nrc_name')}"
            print(f"[HondaDiag] Failed to start session 0x{session_type:02X}: {resp.get('nrc_name')}")
        else:
            print("[HondaDiag] Failed to start diagnostic session (no/timeout response)")
        return False

    def request_seed(self, level=0x01):
        """
        Request a security seed (SecurityAccess 0x27, subfunction = level).

        On K-series Keihin ECUs, level 0x01 is the primary diagnostic unlock level.
        A programming session is almost always required first.

        Returns the raw seed bytes on success, None on failure (check self.last_error).
        """
        resp = self.send_diagnostic_request(SERVICE_SECURITY_ACCESS, subfunction=level)

        if resp and resp.get("type") == "positive":
            seed = resp.get("data", b"")
            print("[HondaDiag] Received seed ({} bytes)".format(len(seed)))
            return seed

        if resp and resp.get("type") == "negative":
            print(f"[HondaDiag] Seed request failed: {resp.get('nrc_name')}")
        else:
            print("[HondaDiag] Failed to get security seed (timeout or no response)")
        return None

    def send_key(self, key, level=0x01):
        """
        Send the calculated key (SecurityAccess 0x27, subfunction = level+1).

        On success, updates self.security_level.
        """
        resp = self.send_diagnostic_request(SERVICE_SECURITY_ACCESS, subfunction=level + 0x01, data=key)

        if resp and resp.get("type") == "positive":
            self.security_level = level
            print("[HondaDiag] Security access granted (level 0x{:02X})".format(level))
            return True

        if resp and resp.get("type") == "negative":
            print(f"[HondaDiag] Security access denied: {resp.get('nrc_name')}")
        else:
            print("[HondaDiag] Security access denied (no response)")
        return False

    def unlock_pcm(self, level=0x01, ecu_id: str = None):
        """
        High-level helper: request seed + send key in one call.

        Best practice on these ECUs:
        1. Start programming session (enter_programming_session)
        2. Call unlock_pcm (optionally with ecu_id from get_ecu_identification)
        3. Then perform memory or routine operations.

        Returns True on success. Check self.last_error / self.security_level on failure.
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

    def read_data_by_identifier(self, did, use_legacy_0x1a=False):
        """
        ReadDataByIdentifier (0x22) or legacy ReadDataByLocalIdentifier (0x1A).

        Parameters:
            did: Data Identifier. For UDS 0x22 this is a 16-bit value (e.g. 0xF190 for VIN).
                 For legacy 0x1A on older Hondas, this is often a single byte (0xF1 etc).
            use_legacy_0x1a: If True, uses SERVICE_READ_DATA_BY_IDENTIFIER (0x1A) instead of 0x22.
                             Many 2003-era Keihin ECUs respond better to 0x1A with 1-byte DIDs.

        Returns the raw parsed response dict. On positive response, the 'data' field
        contains the DID echo + value (for 0x22) or just the value (for 0x1A).

        Common Honda DIDs (see constants at top of file):
            DID_ECU_IDENTIFICATION, DID_CALIBRATION_ID, DID_VIN, etc.

        Example:
            resp = diag.read_data_by_identifier(0xF190, use_legacy_0x1a=False)
            if resp and resp["type"] == "positive":
                value = resp["data"]
        """
        if use_legacy_0x1a:
            # Legacy 1-byte DID path (very common on 2002-2004 Hondas)
            payload = bytes([did & 0xFF]) if isinstance(did, int) else did
            resp = self.send_diagnostic_request(SERVICE_READ_DATA_BY_IDENTIFIER, data=payload)
        else:
            # Standard UDS 2-byte DID
            if isinstance(did, int):
                payload = bytes([did >> 8, did & 0xFF])
            else:
                payload = did
            resp = self.send_diagnostic_request(SERVICE_READ_DATA_BY_IDENTIFIER_UDS, data=payload)

        # Store a convenience parsed form if positive
        if resp and resp.get("type") == "positive":
            raw = resp.get("data", b"")
            # For caller convenience we attach a helper view (does not alter raw)
            resp["_parsed_did"] = {
                "did": did,
                "value": raw[2:] if len(raw) > 2 and not use_legacy_0x1a else raw,
                "legacy": use_legacy_0x1a
            }
        return resp

    def read_ecu_identification_data(self):
        """
        Convenience wrapper around multiple common DIDs used to fingerprint
        the PCM (critical for selecting the correct security keys).

        Tries a mix of legacy 0x1A and UDS 0x22 DIDs.
        Returns the first successful positive response or None.
        """
        candidates = [
            (DID_ECU_IDENTIFICATION, True),   # Legacy
            (DID_CALIBRATION_ID, True),
            (DID_VIN, True),
            (DID_STANDARD_VIN, False),
            (DID_ECU_PART_NUMBER, False),
        ]
        for did, legacy in candidates:
            resp = self.read_data_by_identifier(did, use_legacy_0x1a=legacy)
            if resp and resp.get("type") == "positive":
                print(f"[HondaDiag] DID 0x{did:04X} (legacy={legacy}): {resp['data'].hex()}")
                return resp
        return None

    # ------------------------------------------------------------------
    # COMMON DIAGNOSTIC SERVICES (new in this expansion)
    # ------------------------------------------------------------------

    def ecu_reset(self, reset_type=RESET_HARD, suppress_response=False):
        """
        ECUReset (service 0x11).

        Instructs the PCM to perform a reset. Common on Honda ECUs after
        programming operations or to recover from certain locked states.

        Subfunctions (see RESET_* constants):
            RESET_HARD (0x01)           : Hard reset (most reliable)
            RESET_KEY_OFF_ON (0x02)     : Simulate ignition key cycle
            RESET_SOFT (0x03)           : Soft reset if supported by the ECU

        After a successful reset the diagnostic session is usually terminated
        by the ECU. This method clears our local session state on positive response.

        suppress_response: rarely used; if True sends subfunction with high bit set
                           (implementation-dependent on Honda).
        """
        sub = reset_type
        if suppress_response:
            sub |= 0x80

        print(f"[HondaDiag] ECUReset type=0x{reset_type:02X}")
        resp = self.send_diagnostic_request(SERVICE_ECU_RESET, subfunction=sub)

        if resp and resp.get("type") == "positive":
            # ECU has (or will) reset → our session context is now invalid
            self.session_active = False
            self.current_session = SESSION_DEFAULT
            self.security_level = 0
            self._in_programming_session = False
            print("[HondaDiag] ECU reset acknowledged. Local session state cleared.")
            self.gc_collect(threshold_kb=64)
            return True

        if resp and resp.get("type") == "negative":
            print(f"[HondaDiag] ECUReset refused: {resp.get('nrc_name')}")
        return False

    def write_data_by_identifier(self, did, value, use_legacy_0x1a=False):
        """
        WriteDataByIdentifier (0x2E).

        Writes a value to a data identifier. On 2003-era Hondas this is
        occasionally used for:
        - Writing VIN or calibration strings (dangerous if wrong)
        - Setting certain configuration / adaptation values
        - Rarely for immobilizer or option bytes

        **Warning**: Incorrect writes can brick the PCM or affect vehicle
        operation. Always verify with Read first and have a full backup.

        did/value encoding mirrors read_data_by_identifier.
        Returns True on positive response (0x6E + echoed DID).
        """
        if use_legacy_0x1a:
            payload = bytes([did & 0xFF]) + (value if isinstance(value, (bytes, bytearray)) else bytes(value))
        else:
            if isinstance(did, int):
                did_bytes = bytes([did >> 8, did & 0xFF])
            else:
                did_bytes = did
            val_bytes = value if isinstance(value, (bytes, bytearray)) else bytes(value)
            payload = did_bytes + val_bytes

        resp = self.send_diagnostic_request(SERVICE_WRITE_DATA_BY_IDENTIFIER, data=payload)

        if resp and resp.get("type") == "positive":
            print(f"[HondaDiag] WriteDataByIdentifier 0x{did:04X} succeeded")
            return True

        if resp and resp.get("type") == "negative":
            print(f"[HondaDiag] WriteDataByIdentifier failed: {resp.get('nrc_name')}")
        return False

    def routine_control(self, routine_id, control_type=ROUTINE_START, data=b""):
        """
        RoutineControl (service 0x31) - basic start / stop / results support.

        Used on Honda ECUs for:
        - Triggering internal self-tests or actuator tests
        - Starting memory checksum / erase routines (pre-flash)
        - Calibration verification routines
        - Immobilizer / key programming sequences (some vehicles)

        control_type:
            ROUTINE_START (0x01)           : Start the routine
            ROUTINE_STOP (0x02)            : Stop / abort
            ROUTINE_REQUEST_RESULTS (0x03) : Ask for results of previously started routine

        routine_id: 2-byte identifier (ECU-specific; common values discovered via
                    logging or commercial tools).

        Returns the parsed response. On success for START/STOP the data field
        may be empty or contain a status byte. For REQUEST_RESULTS it usually
        contains the routine output.

        Many routines require programming session + security access.
        The ECU may reply with NRC 0x78 (pending) while the routine runs.
        """
        if isinstance(routine_id, int):
            rid_bytes = bytes([routine_id >> 8, routine_id & 0xFF])
        else:
            rid_bytes = routine_id

        payload = rid_bytes + (data if isinstance(data, (bytes, bytearray)) else bytes(data))

        print(f"[HondaDiag] RoutineControl 0x{routine_id:04X} control=0x{control_type:02X}")
        resp = self.send_diagnostic_request(SERVICE_ROUTINE_CONTROL, subfunction=control_type, data=payload)

        if resp and resp.get("type") == "positive":
            print(f"[HondaDiag] Routine 0x{routine_id:04X} control 0x{control_type:02X} accepted")
            return resp

        if resp and resp.get("type") == "negative":
            print(f"[HondaDiag] RoutineControl failed: {resp.get('nrc_name')}")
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
        """
        Convenience wrapper: starts the Programming session (0x02).

        On K-series Keihin ECUs this is the gateway to security access and
        Read/WriteMemoryByAddress. Updates _in_programming_session flag.
        """
        success = self.start_diagnostic_session(SESSION_PROGRAMMING)
        if success:
            self._in_programming_session = True
        return success

    def get_ecu_identification(self):
        """
        Legacy convenience method. Prefer read_ecu_identification_data() or
        read_data_by_identifier() for new code.

        Kept for backward compatibility with existing callers.
        """
        # Delegate to the improved implementation
        return self.read_ecu_identification_data()

    def read_memory_by_address(self, address, length, address_format="auto", max_retries=1):
        """
        ReadMemoryByAddress (service 0x23).

        **Critical for 2003-era Honda K24A1 / SH705x Keihin ECUs**:
        These MCUs (SH7055/SH7058 1MB internal flash) typically use a non-standard
        (pre-UDS-full) encoding for 0x23 that does *not* use the UDS "format byte"
        (memorySizeLength/memoryAddressLength nibbles).

        Observed / reported working patterns (in priority order for this ECU family):

        1. 3-byte big-endian address + 1-byte length   (most common on 2002-2006 Keihin)
           address_format=3 or "3" or "auto" (default tries this first)
        2. 4-byte address + 2-byte length              (more "standard" UDS-like, less common here)
        3. Sometimes a 1-byte "mode" prefix before the address (rare, tool-specific)

        Requirements on real hardware:
        - Usually MUST be in programming session (0x02) and have completed SecurityAccess.
        - Response may be multi-frame → enable ISO-TP or implement manual segmentation.
        - ECU may return NRC 0x78 (Response Pending) or 0x22 (Conditions Not Correct) if preconditions unmet.
        - Large reads are slow and the session must be kept alive with TesterPresent (0x3E).

        This implementation provides flexible formatting + basic retry for 0x78 handling.

        Returns the parsed response (positive contains the memory bytes after any echo).
        """
        print(f"[HondaDiag] ReadMemoryByAddress @ 0x{address:08X} (len={length}) format={address_format}")

        # Build the address + length payload according to observed Honda/SH705x conventions
        if address_format in (3, "3", "auto"):
            addr_bytes = address.to_bytes(3, 'big')
            len_bytes = length.to_bytes(1, 'big')
            payload = addr_bytes + len_bytes
        elif address_format in (4, "4"):
            addr_bytes = address.to_bytes(4, 'big')
            len_bytes = length.to_bytes(2, 'big')
            payload = addr_bytes + len_bytes
        else:
            # Fallback / custom - treat address_format as explicit length tuple if desired later
            addr_bytes = address.to_bytes(4, 'big')
            len_bytes = length.to_bytes(2, 'big')
            payload = addr_bytes + len_bytes

        for attempt in range(max_retries + 1):
            resp = self.send_diagnostic_request(SERVICE_READ_MEMORY_BY_ADDRESS, data=payload)

            if resp and resp.get("type") == "positive":
                self.gc_collect(threshold_kb=48)
                return resp

            if resp and resp.get("type") == "negative":
                nrc = resp.get("nrc")
                if nrc == NRC_RESPONSE_PENDING and attempt < max_retries:
                    print("[HondaDiag] 0x78 Response Pending - waiting briefly and retrying...")
                    time.sleep_ms(150)
                    continue
                print(f"[HondaDiag] ReadMemory failed: {resp.get('nrc_name')}")
                return resp

            # Timeout or other
            if attempt < max_retries:
                time.sleep_ms(50)
                continue
            return resp

        return resp

    def write_memory_by_address(self, address, data, address_format=3):
        """
        WriteMemoryByAddress (service 0x3D).

        **EXTREMELY DANGEROUS** on a real vehicle. Incorrect writes to flash
        or RAM on an SH705x Keihin PCM will almost certainly brick the ECU
        and may leave the vehicle undrivable.

        Typical preconditions on 2003 K-series:
        - Programming session (0x02) active
        - Security access (0x27) completed at appropriate level
        - Correct 3-byte addr + 1-byte len encoding (see read_memory_by_address)
        - Often an erase routine (via 0x31) must be run first for flash areas
        - Checksum / signature updates usually required after writes

        This remains a stub. Future implementation will include safety guards,
        address range validation against known memory maps, and optional
        read-verify after write.
        """
        print(f"[HondaDiag] WriteMemoryByAddress @ 0x{address:X} (len={len(data)})  [STUB - NOT EXECUTED]")
        # Real implementation will require extensive validation + research
        self.last_error = "write_memory_by_address is a stub (refusing to execute)"

        self.gc_collect(threshold_kb=48)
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

    def get_session_status(self):
        """
        Return a snapshot of current diagnostic session state.
        Extremely useful when debugging or building higher-level state machines.
        """
        return {
            "session_active": self.session_active,
            "current_session": f"0x{self.current_session:02X}",
            "security_level": self.security_level,
            "in_programming": self._in_programming_session,
            "last_error": self.last_error,
            "last_response_type": self.last_response.get("type") if self.last_response else None,
            "use_isotp": self.use_isotp,
        }

    def reset_local_state(self):
        """Force-clear all tracked diagnostic session state (use after power cycle or manual ECU reset)."""
        self.session_active = False
        self.current_session = SESSION_DEFAULT
        self.security_level = 0
        self._in_programming_session = False
        self.last_error = None
        self.last_response = None
        print("[HondaDiag] Local session state reset.")

    def gc_collect(self, threshold_kb: int | None = None, force: bool = False):
        """
        Smart garbage collection helper for ESP32.

        - force=True → always collect
        - threshold_kb → only collect if free RAM is below this (in KB)
        - Otherwise just collect

        Recommended after large memory reads or long diagnostic sessions.
        """
        import gc

        if force:
            gc.collect()
            return

        if threshold_kb is not None:
            free_kb = gc.mem_free() // 1024
            if free_kb >= threshold_kb:
                return

        gc.collect()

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

    def get_diagnostic_id_filter(self):
        """Returns the recommended ID filter for logging only diagnostic traffic on this ECU."""
        return (self.ecu_address, self.response_address)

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

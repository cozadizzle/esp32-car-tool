"""
Honda session proxy (MVP).
Allows host to orchestrate the device's HondaDiagnosticSession via REPL exec.
Keys can be loaded from host files (e.g. docs/example_ecus_keys.txt).
"""
from dataclasses import dataclass
from typing import Optional


@dataclass
class HondaSessionProxy:
    ecu_address: int = 0x7E0
    response_address: int = 0x7E8
    use_isotp: bool = True

    def build_start_code(self, level: int = 0x01) -> str:
        return (
            "from honda_diagnostics import HondaDiagnosticSession, DIAG_ID_FILTER\n"
            "import can_logger\n"
            f"diag = HondaDiagnosticSession(can, ecu_address=0x{self.ecu_address:X}, "
            f"response_address=0x{self.response_address:X}, use_isotp={self.use_isotp})\n"
            "can_logger.start(can, dbc_engine=dbc, decode=True, id_filter=DIAG_ID_FILTER, vehicle='Honda')\n"
            f"print('Honda session ready; starting diag level {level}...')\n"
            f"ok = diag.start_diagnostic_session(0x01)\n"
            "print('Session started:', ok)\n"
            "print('Last error:', diag.last_error)\n"
        )

    # More methods (unlock, read_mem etc) can be built as strings for exec_repl in device facade.

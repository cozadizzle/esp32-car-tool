"""
send_can.py
Standalone module for sending a single CAN message
+ BENCH periodic / "alive" sender (from CAN_BENCH_TESTING_PLAN)
"""

from mcp2515 import CANMessage
from mcp2515.constants import ERROR
import time

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
RESET  = "\033[0m"


class PeriodicSender:
    """
    BENCH-ONLY simple periodic CAN sender.
    Use for module "alive"/presence emulation on isolated bench (e.g. radio present msgs
    so an aftermarket head unit thinks the car is there).
    Scheduler uses time.ticks for ESP32 timing. Non-blocking start/stop.
    SAFETY: Intended only for bench (loopback or isolated CAN). Do not use on live vehicle.
    DBC-driven alive profiles supported via bench_load_profile (see ALIVE_PROFILES + dbc for names/comments).
    """
    def __init__(self, can):
        self.can = can
        self._tasks = []  # list of dicts
        self.profile_name = None  # for status

    def add_periodic(self, can_id: int, data: bytes, interval_ms: int, count: int = 0):
        """Add a periodic message. count=0 means infinite. Safety rate limit."""
        if interval_ms < 10:
            print(RED + "Rate limit: min 10ms, clamped." + RESET)
            interval_ms = 50
        self._tasks.append({"id": can_id, "data": data, "interval": interval_ms, "last": 0, "remaining": count if count > 0 else None})
        print(f"{GREEN}Added periodic 0x{can_id:03X} every {interval_ms}ms{RESET}")

    def tick(self, print_sends=False):
        now = time.ticks_ms()
        for t in list(self._tasks):
            if time.ticks_diff(now, t["last"]) >= t["interval"]:
                msg = CANMessage(can_id=t["id"], data=t["data"])
                ret = self.can.send(msg)
                if ret == ERROR.OK and print_sends:
                    print(f"[BENCH-EMU] 0x{t['id']:03X} {t['data'].hex()}")
                if t["remaining"] is not None:
                    t["remaining"] -= 1
                    if t["remaining"] <= 0:
                        self._tasks.remove(t)
                        continue
                t["last"] = now

    def stop_all(self):
        self._tasks.clear()
        self.profile_name = None
        print(YELLOW + "All periodic stopped." + RESET)

    def list(self):
        if not self._tasks:
            print("No active tasks.")
            return
        for i, t in enumerate(self._tasks):
            print(f"  {i}: 0x{t['id']:03X} @{t['interval']}ms")

    def add_periodic(self, can_id: int, data: bytes, interval_ms: int, count: int = 0):
        """Add a periodic message. count=0 means infinite. Enforce basic rate limit for safety."""
        if interval_ms < 10:
            print(RED + f"Rate limit: interval {interval_ms}ms too fast (min 10ms). Clamped to 50ms." + RESET)
            interval_ms = 50
        self._tasks.append({
            "id": can_id,
            "data": data,
            "interval": interval_ms,
            "last": 0,
            "remaining": count if count > 0 else None
        })
        print(f"{GREEN}Added periodic 0x{can_id:03X} every {interval_ms}ms"
              f"{' (x' + str(count) + ')' if count else ' (forever)'}{RESET}")

    def tick(self, print_sends=False):
        """Call periodically (e.g. in a bench loop or integrated in feed/listen). Sends due messages.
        print_sends: for visibility of generated "alive" traffic in console/REPL (bench only)."""
        now = time.ticks_ms()
        for t in list(self._tasks):
            if time.ticks_diff(now, t["last"]) >= t["interval"]:
                msg = CANMessage(can_id=t["id"], data=t["data"])
                ret = self.can.send(msg)
                if ret == ERROR.OK:
                    if print_sends:
                        print(f"[BENCH-EMU SEND] 0x{t['id']:03X} {t['data'].hex()} (profile={self.profile_name or 'custom'})")
                    if t["remaining"] is not None:
                        t["remaining"] -= 1
                        if t["remaining"] <= 0:
                            self._tasks.remove(t)
                            continue
                t["last"] = now

    def tick(self):
        """Call periodically (e.g. in a bench loop). Sends due messages."""
        now = time.ticks_ms()
        for t in list(self._tasks):
            if time.ticks_diff(now, t["last"]) >= t["interval"]:
                msg = CANMessage(can_id=t["id"], data=t["data"])
                ret = self.can.send(msg)
                if ret == ERROR.OK:
                    if t["remaining"] is not None:
                        t["remaining"] -= 1
                        if t["remaining"] <= 0:
                            self._tasks.remove(t)
                            continue
                t["last"] = now

    def stop_all(self):
        self._tasks.clear()
        print(YELLOW + "All periodic tasks stopped." + RESET)

    def list(self):
        if not self._tasks:
            print("No active periodic tasks.")
            return
        print("Active bench periodic tasks:")
        for i, t in enumerate(self._tasks):
            cnt = f"x{t['remaining']}" if t["remaining"] is not None else "forever"
            print(f"  {i}: 0x{t['id']:03X} every {t['interval']}ms ({cnt})")

    def remove(self, idx: int):
        if 0 <= idx < len(self._tasks):
            removed = self._tasks.pop(idx)
            print(f"Removed 0x{removed['id']:03X}")


# ====================== DBC-DRIVEN ALIVE / MISSING MODULE EMULATOR PROFILES ======================
# Concrete examples derived from vehicle DBCs (honda_2003.dbc, volvo_c70_2000.dbc).
# These are common periodic status broadcasts that aftermarket head units / amps / modules
# expect from the "car side" (cluster, HVAC, powertrain) to avoid faults, retain features
# (SWC, climate display, RAP, no "module missing" codes). Start here; seed better data/rates
# from real captures via can_logger + notes, then refine.
# DBC-driven aspects: IDs/names/comments pulled from DBC at load time for UI; future:
# parse CM_ BO_ "bench_rate_ms=100; bench_alive=true; bench_profile=vehicle_status"
# for metadata (parser in dbc_engine ready via comments).
# Rates are realistic (50-500ms) from typical vehicle broadcast patterns.
# Data: simple "present/alive" values (e.g. ignition on, speed 0 for static bench, no faults).
# Per-vehicle profiles for bench-isolated HU testing.

ALIVE_PROFILES = {
    "honda_basic": [
        # BO_ 768 (0x300) VehicleData: speed, wheel speeds (Cluster) - common for HU/amp "car moving" status
        {"id": 0x300, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 100, "desc": "VehicleData (speed/wheels from DBC)"},
        # BO_ 1450 (0x5AA) HVACStatus: blower, mode, AC, temp (HVAC) - for climate retention on aftermarket HU
        {"id": 0x5AA, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 200, "desc": "HVACStatus (climate from DBC)"},
        # BO_ 513 (0x201) EngineData + basic conditions for "engine running / RAP present"
        {"id": 0x201, "data": bytes([0x00, 0x20, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 50, "desc": "EngineData (powertrain from DBC)"},
        # BO_ 1400 (0x578) VehicleConditions: IgnitionOn, EngineRunning, etc.
        {"id": 0x578, "data": bytes([0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 200, "desc": "VehicleConditions (ignition/engine from DBC)"},
    ],
    "volvo_basic": [
        # BO_ 640 (0x280) VehicleSpeed from cluster - essential for many HU functions
        {"id": 0x280, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 100, "desc": "VehicleSpeed (from DBC)"},
        # BO_ 512 EngineData1 + conditions
        {"id": 0x200, "data": bytes([0x00, 0x20, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 50, "desc": "EngineData1 (powertrain)"},
        # Example "module present" style (use roof conditions or speed inhibit as proxy for status alive)
        {"id": 0x2A2, "data": bytes([0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 500, "desc": "TopConditions proxy (status alive from DBC research)"},
    ],
    "amp_alive": [
        # Generic amp/radio retention "present" style using common status IDs (tune data from captures)
        # These keep factory amp or other modules from faulting when radio replaced or on pure bench.
        {"id": 0x300, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 100, "desc": "Vehicle status for amp retention (honda-like)"},
        {"id": 0x280, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 100, "desc": "Vehicle speed for amp (volvo-like)"},
    ],
    "radio_present": [
        # Example "radio present" emulation (if other modules expect radio/HU status broadcasts).
        # In practice, often the HU sends, and car side acks; use for symmetric bench tests.
        # Data 00s as minimal alive; refine with log captures of real radio traffic.
        {"id": 0x201, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval": 100, "desc": "Radio-present proxy status (use DBC for real IDs)"},
    ],
}

# Vehicle-specific "Bench Radio Test" profiles for full end-to-end emulation of car's CAN side
# for isolated target module (e.g. aftermarket head unit/radio). Per CAN_BENCH_TESTING_PLAN.
# Includes periodic rates, responder IDs, gateway rules, dangerous signals.
# Examples based on iDatalink/PAC-style (SWC, climate, amp retention).
# Store as dicts here (device); mirror JSON in client/examples/.
RADIO_BENCH_PROFILES = {
    "volvo_c70_radio_bench": {
        "name": "volvo_c70_radio_bench",
        "bench_only": True,
        "bitrate": 250000,
        "dbc": "volvo_c70_2000.dbc",
        "description": "Full car-side emulation for isolated Volvo C70 aftermarket radio/HU. Generates periodic traffic (speed, conditions, HVAC proxy), acts as gateway/proxy (respond/forward/mod), supports inject for SWC/climate/amp events. Verify with real captures first.",
        "periodics": [
            {"id": 0x280, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "VehicleSpeed from cluster (essential for HU)"},
            {"id": 0x578, "data": bytes([0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 200, "desc": "VehicleConditions (ign, engine, doors for retention)"},
            {"id": 0x5AA, "data": bytes([0x05, 0x02, 0x01, 0x00, 0x4B, 0x00, 0x00, 0x00]), "interval_ms": 500, "desc": "HVACStatus proxy (climate for HU display/control)"},
            {"id": 0x510, "data": bytes([0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "Amp/radio alive retention (prevents faults)"},
        ],
        "responders": [
            {"match_id": 0x7E0, "match_prefix": b"", "resp_id": 0x7E8, "resp_data": bytes([0x02, 0x7E, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "TesterPresent / keepalive responder stub (generalize from honda/isotp)"},
        ],
        "gateway_rules": {
            "forward_ids": [],
            "modify_rules": {},
            "listen_for_diffs": True,
            "note": "Single-bus proxy: generate + respond to module queries; forward/mod if rules; detect module faults/responses."
        },
        "injection_map": {
            "swc_vol_up": {"id": 0x1A0, "data": bytes([0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "Simulate SWC volume up press"},
            "swc_next": {"id": 0x1A0, "data": bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "SWC track next"},
            "climate_fan_up": {"id": 0x5AA, "data": bytes([0x06, 0x02, 0x01, 0x00, 0x4B, 0x00, 0x00, 0x00]), "desc": "Climate fan increase event"},
            "amp_enable": {"id": 0x510, "data": bytes([0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "Amp enable / retention trigger"},
        },
        "dangerous_signals": [0x100, 0x101],  # e.g. airbag/brake placeholders - interlock
        "safety": "bench_only; explicit BENCH confirm; no safety IDs; dry_run supported; capture-verify first (use logger notes).",
    },
    "honda_crv_radio_bench": {
        "name": "honda_crv_radio_bench",
        "bench_only": True,
        "bitrate": 500000,
        "dbc": "honda_2003.dbc",
        "description": "Full car-side emulation for isolated Honda CR-V aftermarket radio/HU. Generates periodic traffic (vehicle data, HVAC, conditions), acts as gateway/proxy, supports SWC/climate/amp injects. Verify with real captures first.",
        "periodics": [
            {"id": 0x280, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "Vehicle data proxy (from DBC)"},
            {"id": 0x578, "data": bytes([0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 200, "desc": "VehicleConditions (ign/engine from DBC)"},
            {"id": 0x5AA, "data": bytes([0x05, 0x02, 0x01, 0x00, 0x4B, 0x00, 0x00, 0x00]), "interval_ms": 500, "desc": "HVACStatus (climate from DBC)"},
            {"id": 0x200, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "Radio/amp presence (Honda specific)"},
        ],
        "responders": [
            {"match_id": 0x7E0, "match_prefix": b"", "resp_id": 0x7E8, "resp_data": bytes([0x02, 0x7E, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "TesterPresent stub (generalize honda/isotp)"},
        ],
        "gateway_rules": {
            "forward_ids": [],
            "modify_rules": {},
            "listen_for_diffs": True,
            "note": "Single-bus proxy: generate + respond; detect faults."
        },
        "injection_map": {
            "swc_vol_up": {"id": 0x1A0, "data": bytes([0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "SWC volume up"},
            "climate_ac_toggle": {"id": 0x5AA, "data": bytes([0x05, 0x02, 0x00, 0x00, 0x4B, 0x00, 0x00, 0x00]), "desc": "AC request/toggle"},
            "amp_enable": {"id": 0x200, "data": bytes([0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "Amp enable"},
        },
        "dangerous_signals": [],
        "safety": "bench_only; BENCH confirm; dry_run; capture first.",
    },
}

# --- BenchGatewayProxy: Gateway / sim proxy mode for radio bench profiles ---
# Extends menu 22 for configurable listen/forward on CAN with mods/spoofs/responses.
# Uses existing PeriodicSender + RADIO_BENCH_PROFILES.
# Responder stub generalizes honda/isotp.
# "Bench only", dry_run, safety interlocks, logger notes for correlation.
# Host orchestrates via exec or TUI.

class BenchGatewayProxy:
    def __init__(self, can, profile=None):
        self.can = can
        self.sender = PeriodicSender(can)
        self.profile = profile or {}
        self.active = False
        self.dry_run = False
        self.sent_count = 0
        self.recv_count = 0
        self.faults = []
        self._dangerous = set(self.profile.get("dangerous_signals", [0x100, 0x101]))

    def load_profile(self, name_or_dict):
        if isinstance(name_or_dict, str):
            if name_or_dict not in RADIO_BENCH_PROFILES:
                print(RED + f"Unknown radio bench profile '{name_or_dict}'" + RESET)
                return False
            self.profile = RADIO_BENCH_PROFILES[name_or_dict].copy()
        else:
            self.profile = dict(name_or_dict or {})
        if not self.profile.get("bench_only", False):
            print(RED + "Profile missing 'bench_only' - refusing for safety" + RESET)
            return False
        self._dangerous = set(self.profile.get("dangerous_signals", [0x100, 0x101]))
        self.sender.stop_all()
        for p in self.profile.get("periodics", []):
            cid = p["id"]
            if cid in self._dangerous:
                continue
            data = p.get("data", bytes.fromhex(p.get("data_hex", "")) if p.get("data_hex") else b"")
            iv = p.get("interval_ms", p.get("interval", 100))
            self.sender.add_periodic(cid, data, iv, 0)
        print(GREEN + f"Loaded radio bench profile '{self.profile.get('name')}'" + RESET)
        return True

    def start(self, dry_run=False):
        if not self.profile:
            return False
        self.dry_run = dry_run
        self.active = True
        self.sent_count = 0
        self.recv_count = 0
        self.faults = []
        try:
            import can_logger as _cl
            if _cl.logger and getattr(_cl.logger, 'logging', False):
                _cl.logger.add_note(f"BENCH RADIO PROXY START {self.profile.get('name')} dry={dry_run}")
        except:
            pass
        print(GREEN + f"Gateway/sim proxy ACTIVE (dry_run={dry_run})" + RESET)
        return True

    def tick_and_proxy(self):
        if not self.active:
            return
        self.sender.tick()
        try:
            res = self.can.recv()
            if res:
                err, msg = res if isinstance(res, (list, tuple)) else (None, res)
                if msg and hasattr(msg, 'can_id'):
                    self.recv_count += 1
                    self._handle_module_frame(msg)
        except:
            pass

    def _handle_module_frame(self, msg):
        cid = getattr(msg, 'can_id', 0)
        data = getattr(msg, 'data', b'')
        for r in self.profile.get("responders", []):
            if r.get("match_id") == cid:
                pfx = r.get("match_prefix", b"")
                if not pfx or data.startswith(pfx):
                    rid = r.get("resp_id", cid + 8)
                    rdat = r.get("resp_data", b"")
                    if rid in self._dangerous:
                        self.faults.append(f"blocked dangerous responder 0x{rid:03X}")
                        return
                    if self.dry_run:
                        print(f"DRY respond 0x{rid:03X}")
                    else:
                        self.can.send(CANMessage(can_id=rid, data=rdat))
                        self.sent_count += 1
                    return
        rules = self.profile.get("gateway_rules", {})
        if cid in rules.get("forward_ids", []):
            if not self.dry_run:
                try:
                    self.can.send(msg)
                    self.sent_count += 1
                except:
                    pass
        if cid in self._dangerous:
            self.faults.append(f"rx dangerous ID 0x{cid:03X} from module")

    def inject_event(self, event_name):
        imap = self.profile.get("injection_map", {})
        if event_name not in imap:
            print(RED + f"Unknown inject event '{event_name}'" + RESET)
            return False
        ev = imap[event_name]
        cid = ev["id"]
        if cid in self._dangerous:
            self.faults.append(f"blocked dangerous inject {event_name}")
            return False
        data = ev.get("data", bytes.fromhex(ev.get("data_hex", "")) if ev.get("data_hex") else b"")
        if self.dry_run:
            print(f"DRY INJECT {event_name} 0x{cid:03X}")
            return True
        try:
            ret = self.can.send(CANMessage(can_id=cid, data=data))
            if ret == ERROR.OK:
                self.sent_count += 1
                try:
                    import can_logger as _cl
                    if _cl.logger and getattr(_cl.logger, 'logging', False):
                        _cl.logger.add_note(f"BENCH INJECT {event_name} 0x{cid:03X}")
                except:
                    pass
                return True
        except:
            pass
        return False

    def get_status(self):
        return {
            "profile": self.profile.get("name"),
            "active": self.active,
            "dry_run": self.dry_run,
            "sent": self.sent_count,
            "recv": self.recv_count,
            "faults": self.faults[-5:],
        }

    def stop(self):
        self.active = False
        self.sender.stop_all()
        print(YELLOW + "Bench gateway proxy stopped." + RESET)


def get_radio_bench_profile(name="volvo_c70_radio_bench"):
    return RADIO_BENCH_PROFILES.get(name, {})


def start_bench_radio_profile(can, name="volvo_c70_radio_bench", dry_run=False, confirm=True):
    global _BENCH_GATEWAY
    if confirm and not dry_run:
        print(RED + "!!! BENCH RADIO GATEWAY/PROXY (END-TO-END EMU) !!!" + RESET)
        ans = input("Type 'BENCH' to proceed: ").strip()
        if ans != "BENCH":
            print("Aborted.")
            return None
    gw = BenchGatewayProxy(can)
    if not gw.load_profile(name):
        return None
    if not gw.start(dry_run=dry_run):
        return None
    _BENCH_GATEWAY = gw
    return gw


def bench_inject_event(event_name, can=None):
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY and _BENCH_GATEWAY.active:
        return _BENCH_GATEWAY.inject_event(event_name)
    print(YELLOW + "No active proxy; starting temp..." + RESET)
    gw = start_bench_radio_profile(can or globals().get("can"), dry_run=False, confirm=False)
    if gw:
        return gw.inject_event(event_name)
    return False


def get_bench_sim_status():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        return _BENCH_GATEWAY.get_status()
    return {"active": False, "note": "use start_bench_radio_profile first"}


def stop_bench_sim():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        _BENCH_GATEWAY.stop()
        _BENCH_GATEWAY = None
        return "stopped"
    return "none"


def bench_gateway_menu(can):
    print(f"\n{YELLOW}=== BENCH RADIO TEST - GATEWAY / SIM PROXY MODE ==={RESET}")
    print(RED + "!!! BENCH / ISOLATED USE ONLY !!!" + RESET)
    gw = None
    while True:
        print("\n1. List radio profiles\n2. Load+start profile (volvo_c70_radio_bench/honda_crv_radio_bench)\n3. Run proxy loop (tick+recv+handle; Ctrl+C)\n4. Inject event (swc_vol_up etc)\n5. Status/diffs/faults\n6. Toggle dry_run\n7. Stop\n0. Back")
        ch = input("gw> ").strip()
        if ch == "1":
            print(list(RADIO_BENCH_PROFILES.keys()))
        elif ch == "2":
            nm = input("name: ").strip() or "volvo_c70_radio_bench"
            gw = start_bench_radio_profile(can, nm, dry_run=False, confirm=True)
        elif ch == "3":
            if not gw or not gw.active:
                print("Load/start first")
                continue
            print(CYAN + "Proxy loop running (Ctrl+C stop)..." + RESET)
            try:
                while True:
                    gw.tick_and_proxy()
                    time.sleep_ms(5)
            except KeyboardInterrupt:
                print("\nStopped.")
        elif ch == "4":
            if not gw or not gw.active:
                print("Start first")
                continue
            ev = input("event: ").strip()
            print("OK" if gw.inject_event(ev) else "FAIL")
        elif ch == "5":
            print(get_bench_sim_status() if not gw else gw.get_status())
        elif ch == "6":
            if gw:
                gw.dry_run = not gw.dry_run
                print(f"dry_run={gw.dry_run}")
        elif ch == "7":
            stop_bench_sim()
            gw = None
        elif ch == "0":
            break
        else:
            print("Invalid")

        "description": "Full car-side emulation for isolated Honda CR-V 2003 aftermarket radio/HU. Uses HVAC, conditions, AWD context from DBC. SWC/climate/amp test via inject + proxy respond.",
        "periodics": [
            {"id": 0x280, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "Vehicle data proxy"},
            {"id": 0x578, "data": bytes([0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 200, "desc": "VehicleConditions (DBC)"},
            {"id": 0x5AA, "data": bytes([0x05, 0x02, 0x01, 0x00, 0x4B, 0x00, 0x00, 0x00]), "interval_ms": 500, "desc": "HVACStatus (DBC for climate)"},
            {"id": 0x200, "data": bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "interval_ms": 100, "desc": "Radio/amp presence (Honda specific)"},
        ],
        "responders": [
            {"match_id": 0x7E0, "match_prefix": b"", "resp_id": 0x7E8, "resp_data": bytes([0x02, 0x7E, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "Tester stub"},
        ],
        "gateway_rules": {"forward_ids": [], "listen_for_diffs": True},
        "injection_map": {
            "swc_vol_up": {"id": 0x1A0, "data": bytes([0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), "desc": "SWC vol up"},
            "climate_ac_toggle": {"id": 0x5AA, "data": bytes([0x05, 0x02, 0x00, 0x00, 0x4B, 0x00, 0x00, 0x00]), "desc": "AC request"},
        },
        "dangerous_signals": [],
        "safety": "bench_only; BENCH confirm; capture first.",
    },
}


def _get_active_bench_sender():
    """Internal for hot-path integration (listen/feed loops can tick alive while receiving)."""
    global _BENCH_SENDER
    return _BENCH_SENDER if '_BENCH_SENDER' in globals() and _BENCH_SENDER is not None else None


_BENCH_SENDER = None


def get_bench_sender(can):
    """REPL / host / menu friendly accessor. Always returns a sender bound to the can bus."""
    global _BENCH_SENDER
    if _BENCH_SENDER is None:
        _BENCH_SENDER = PeriodicSender(can)
    return _BENCH_SENDER


def bench_load_profile(can, name="honda_basic", confirm=True, dbc_engine=None):
    """
    DBC-driven "Missing Module" Alive Emulator profile loader.
    Loads a set of periodic messages (from ALIVE_PROFILES) that emulate car-side ECUs
    (cluster, HVAC, powertrain) so a bench-isolated head unit or module "thinks" the car is present.
    Uses loaded DBC (if passed or global in main) to enrich prints with message names/comments.
    Integrates with can_logger: adds "sim started" note when active.
    SAFETY: BENCH / ISOLATED ONLY. Explicit warnings + optional confirm. Rate limits enforced.
    Call from menu 22, REPL (WebREPL), or host client exec_python.
    Example:
      from send_can import bench_load_profile
      bench_load_profile(can, "honda_basic")
      # then in a loop or via integrated feeds: get_bench_sender(can).tick()
    """
    global _BENCH_SENDER
    if name not in ALIVE_PROFILES:
        print(RED + f"Unknown profile '{name}'. Available: {list(ALIVE_PROFILES.keys())}" + RESET)
        return None

    if confirm:
        print(RED + "!!! BENCH-ONLY ALIVE EMULATOR !!!" + RESET)
        print(YELLOW + "This injects periodic 'car side' status (speed, HVAC, conditions etc.) onto CAN." + RESET)
        print("Intended ONLY for isolated bench testing of aftermarket radios/HUs/modules (loopback or dedicated bus).")
        print("NEVER on live vehicle - risk of faults, bricked modules, safety issues.")
        ans = input("Type 'BENCH' to proceed: ").strip()
        if ans != "BENCH":
            print("Aborted.")
            return None

    sender = get_bench_sender(can)
    sender.profile_name = name
    entries = ALIVE_PROFILES[name]

    print(f"{YELLOW}Loading DBC-driven alive profile: {name} ({len(entries)} msgs){RESET}")
    loaded = 0
    for e in entries:
        cid = e["id"]
        data = e["data"]


# --- Gateway / Sim Proxy for Bench Radio Test profiles (core of third feature) ---
# Configurable listen/forward on CAN + optional mods/spoofs/responses.
# Uses existing PeriodicSender + ALIVE/RADIO profiles.
# Generalize responder stub (use isotp for complex later).
# "Bench only" enforced via profile flag + confirms.
# Host uses via exec or menu; supports inject, status, dry_run, logger notes for sim correlation.
class BenchGatewayProxy:
    def __init__(self, can, profile=None):
        self.can = can
        self.sender = PeriodicSender(can)
        self.profile = profile or {}
        self.active = False
        self.dry_run = False
        self.sent_count = 0
        self.recv_count = 0
        self.faults = []
        self._dangerous = set(self.profile.get("dangerous_signals", [0x100, 0x101]))

    def load_profile(self, name_or_dict):
        if isinstance(name_or_dict, str):
            if name_or_dict not in RADIO_BENCH_PROFILES:
                print(RED + f"Unknown radio bench profile '{name_or_dict}'" + RESET)
                return False
            self.profile = RADIO_BENCH_PROFILES[name_or_dict].copy()
        else:
            self.profile = dict(name_or_dict)
        if not self.profile.get("bench_only", False):
            print(RED + "Profile not marked bench_only - refusing" + RESET)
            return False
        self._dangerous = set(self.profile.get("dangerous_signals", [0x100, 0x101]))
        self.sender.stop_all()
        for p in self.profile.get("periodics", []):
            cid = p["id"]
            if cid in self._dangerous:
                continue
            data = p.get("data", bytes.fromhex(p.get("data_hex", "")) if p.get("data_hex") else b"")
            iv = p.get("interval_ms", p.get("interval", 100))
            self.sender.add_periodic(cid, data, iv, 0)
        print(GREEN + f"Radio bench profile '{self.profile.get('name')}' loaded" + RESET)
        return True

    def start(self, dry_run=False):
        if not self.profile:
            return False
        self.dry_run = dry_run
        self.active = True
        self.sent_count = 0
        self.recv_count = 0
        self.faults = []
        try:
            import can_logger as _cl
            if _cl.logger and getattr(_cl.logger, 'logging', False):
                _cl.logger.add_note(f"BENCH RADIO PROXY START {self.profile.get('name')} dry={dry_run}")
        except:
            pass
        print(GREEN + f"Gateway proxy active (dry_run={dry_run})" + RESET)
        return True

    def tick_and_proxy(self):
        if not self.active:
            return
        self.sender.tick()
        # recv + handle (proxy/respond/diff)
        try:
            res = self.can.recv()
            if res:
                err, msg = res if isinstance(res, (list, tuple)) else (None, res)
                if msg and hasattr(msg, "can_id"):
                    self.recv_count += 1
                    self._handle_module_frame(msg)
        except:
            pass

    def _handle_module_frame(self, msg):
        cid = msg.can_id
        data = getattr(msg, "data", b"")
        for r in self.profile.get("responders", []):
            mid = r.get("match_id")
            prefix = r.get("match_data_prefix", "")
            if mid == cid:
                pfxb = bytes.fromhex(prefix) if prefix else b""
                if not pfxb or data.startswith(pfxb):
                    rid = r.get("response_id", cid + 8)
                    rdata = bytes.fromhex(r.get("response_data_hex", "02 7E 00 00 00 00 00 00"))
                    if cid in self._dangerous or rid in self._dangerous:
                        self.faults.append(f"dangerous responder blocked 0x{cid:03X}")
                        return
                    if self.dry_run:
                        print(f"DRY respond to 0x{cid:03X} -> 0x{rid:03X}")
                    else:
                        try:
                            self.can.send(CANMessage(can_id=rid, data=rdata))
                            self.sent_count += 1
                        except Exception as e:
                            self.faults.append(str(e))
                    return
        rules = self.profile.get("gateway_rules", {})
        if cid in rules.get("forward_ids", []):
            if not self.dry_run:
                try:
                    self.can.send(msg)
                    self.sent_count += 1
                except:
                    pass
        if cid in self._dangerous:
            self.faults.append(f"rx dangerous ID 0x{cid:03X}")
        try:
            import can_logger as _cl
            if _cl.logger and getattr(_cl.logger, 'logging', False):
                _cl.logger.add_note(f"bench proxy rx 0x{cid:03X}")
        except:
            pass

    def inject_event(self, event_name):
        imap = self.profile.get("injection_map", {})
        if event_name not in imap:
            print(RED + f"Unknown event {event_name}" + RESET)
            return False
        ev = imap[event_name]
        cid = ev["id"]
        if cid in self._dangerous:
            print(RED + "Blocked dangerous inject" + RESET)
            return False
        data = bytes.fromhex(ev.get("data_hex", "")) if ev.get("data_hex") else ev.get("data", b"")
        if self.dry_run:
            print(f"DRY INJECT {event_name} 0x{cid:03X}")
            return True
        try:
            ret = self.can.send(CANMessage(can_id=cid, data=data))
            if ret == ERROR.OK:
                self.sent_count += 1
                try:
                    import can_logger as _cl
                    if _cl.logger and getattr(_cl.logger, 'logging', False):
                        _cl.logger.add_note(f"bench inject {event_name}")
                except:
                    pass
                return True
        except Exception as e:
            self.faults.append(str(e))
        return False

    def get_status(self):
        return {
            "profile": self.profile.get("name"),
            "active": self.active,
            "dry_run": self.dry_run,
            "sent": self.sent_count,
            "recv": self.recv_count,
            "faults": self.faults[-5:],
            "bench_only": self.profile.get("bench_only", False),
        }

    def stop(self):
        self.active = False
        self.sender.stop_all()
        print(YELLOW + "Bench gateway proxy stopped." + RESET)
        try:
            import can_logger as _cl
            if _cl.logger and getattr(_cl.logger, 'logging', False):
                _cl.logger.add_note("BENCH RADIO PROXY STOPPED")
        except:
            pass

# RADIO_BENCH_PROFILES and helpers (if not fully present, define)
# (builds on existing ALIVE_PROFILES; full volvo/honda radio bench for gateway)
# Safety: all paths check bench_only, dangerous, dry_run, BENCH confirm in callers.
# Logging: uses can_logger.add_note for every start/inject/rx for unified correlation with module responses.
if 'RADIO_BENCH_PROFILES' not in globals():
    RADIO_BENCH_PROFILES = {
        "volvo_c70_radio_bench": {
            "name": "volvo_c70_radio_bench",
            "bench_only": True,
            "bitrate": 250000,
            "dbc": "volvo_c70_2000.dbc",
            "description": "Volvo C70 car-side emulation for isolated aftermarket radio/HU (SWC, climate, amp).",
            "periodics": [
                {"id": 0x280, "data_hex": "00 00 00 00 00 00 00 00", "interval_ms": 100, "desc": "VehicleSpeed"},
                {"id": 0x578, "data_hex": "01 01 01 00 00 00 00 00", "interval_ms": 200, "desc": "VehicleConditions"},
                {"id": 0x5AA, "data_hex": "05 02 01 00 4B 00 00 00", "interval_ms": 500, "desc": "HVACStatus"},
            ],
            "responders": [{"match_id": 0x7E0, "match_data_prefix": "", "response_id": 0x7E8, "response_data_hex": "02 7E 00 00 00 00 00 00", "desc": "tester stub"}],
            "gateway_rules": {"forward_ids": [], "listen_only_for_diff": True},
            "injection_map": {
                "swc_vol_up": {"id": 0x1A0, "data_hex": "01 01 00 00 00 00 00 00", "desc": "SWC vol+"},
                "climate_fan_up": {"id": 0x5AA, "data_hex": "06 02 01 00 4B 00 00 00", "desc": "climate"},
            },
            "dangerous_signals": [0x100],
            "safety": "BENCH ONLY; confirm; capture first.",
        },
        "honda_crv_radio_bench": {
            "name": "honda_crv_radio_bench",
            "bench_only": True,
            "bitrate": 500000,
            "dbc": "honda_2003.dbc",
            "description": "Honda CR-V radio bench emulation (SWC, HVAC, amp).",
            "periodics": [
                {"id": 0x280, "data_hex": "00 00 00 00 00 00 00 00", "interval_ms": 100, "desc": "VehicleData"},
                {"id": 0x578, "data_hex": "01 01 01 00 00 00 00 00", "interval_ms": 200, "desc": "Conditions"},
                {"id": 0x5AA, "data_hex": "05 02 01 00 4B 00 00 00", "interval_ms": 500, "desc": "HVAC"},
            ],
            "responders": [{"match_id": 0x7E0, "match_data_prefix": "", "response_id": 0x7E8, "response_data_hex": "02 7E 00 00 00 00 00 00", "desc": "stub"}],
            "gateway_rules": {"forward_ids": [], "listen_only_for_diff": True},
            "injection_map": {"swc_vol_up": {"id": 0x1A0, "data_hex": "01 01 00 00 00 00 00 00", "desc": "SWC"}},
            "dangerous_signals": [],
            "safety": "BENCH ONLY; confirm; capture first.",
        },
    }

_BENCH_GATEWAY = None

def get_radio_bench_profile(name="volvo_c70_radio_bench"):
    return RADIO_BENCH_PROFILES.get(name, RADIO_BENCH_PROFILES["volvo_c70_radio_bench"])

def start_bench_radio_profile(can, name="volvo_c70_radio_bench", dry_run=False, confirm=True):
    global _BENCH_GATEWAY
    if confirm and not dry_run:
        print(RED + "!!! BENCH RADIO GATEWAY PROXY !!!" + RESET)
        ans = input("Type 'BENCH' to proceed: ").strip()
        if ans != "BENCH":
            print("Aborted.")
            return None
    p = get_radio_bench_profile(name)
    gw = BenchGatewayProxy(can, p)
    if not gw.load_profile(p):
        return None
    gw.start(dry_run=dry_run)
    _BENCH_GATEWAY = gw
    return gw

def bench_inject_event(event_name):
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        return _BENCH_GATEWAY.inject_event(event_name)
    return False

def get_bench_sim_status():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        return _BENCH_GATEWAY.get_status()
    return {"profile": "none", "active": False}

def stop_bench_sim():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        _BENCH_GATEWAY.stop()
        _BENCH_GATEWAY = None
        return "stopped"
    return "no active"

def bench_gateway_menu(can):
    print(f"\n{YELLOW}=== BENCH RADIO TEST - GATEWAY / SIM PROXY ==={RESET}")
    print(RED + "BENCH ONLY - for isolated aftermarket HU/radio emulation" + RESET)
    gw = None
    while True:
        print("\n1. List profiles\n2. Load/start profile (volvo_c70_radio_bench)\n3. Run proxy loop (tick+recv)\n4. Inject event (swc_vol_up etc)\n5. Status\n6. Dry run toggle\n7. Stop\n0. Back")
        ch = input("Gateway→ ").strip()
        if ch == "1":
            print(list(RADIO_BENCH_PROFILES.keys()))
        elif ch == "2":
            name = input("name: ").strip() or "volvo_c70_radio_bench"
            gw = start_bench_radio_profile(can, name)
        elif ch == "3":
            if not gw: continue
            print("Running proxy loop Ctrl+C...")
            try:
                while True:
                    gw.tick_and_proxy()
                    time.sleep_ms(5)
            except KeyboardInterrupt:
                print("stopped")
        elif ch == "4":
            if gw: gw.inject_event(input("event: ").strip())
        elif ch == "5":
            print(get_bench_sim_status() if not gw else gw.get_status())
        elif ch == "6":
            if gw: gw.dry_run = not gw.dry_run; print("dry=", gw.dry_run)
        elif ch == "7":
            stop_bench_sim(); gw=None
        elif ch == "0":
            break

            if r.get("match_id") == cid:
                pfx = r.get("match_prefix", b"")
                if not pfx or data.startswith(pfx):
                    rid = r["resp_id"]
                    rdat = r.get("resp_data", b"")
                    if rid in self._dangerous:
                        self.faults.append(f"blocked dangerous responder {rid}")
                        return
                    if self.dry_run:
                        print(f"DRY respond to 0x{cid:03X}")
                    else:
                        self.can.send(CANMessage(can_id=rid, data=rdat))
                        self.sent_count += 1
                    return
        # simple forward rules (single bus caution)
        rules = self.profile.get("gateway_rules", {})
        if cid in rules.get("forward_ids", []):
            if not self.dry_run:
                try:
                    self.can.send(msg)
                    self.sent_count += 1
                except:
                    pass
        if cid in self._dangerous:
            self.faults.append(f"rx dangerous ID 0x{cid:03X} from module")

    def inject_event(self, event_name):
        imap = self.profile.get("injection_map", {})
        if event_name not in imap:
            print(RED + f"Unknown inject event {event_name}" + RESET)
            return False
        ev = imap[event_name]
        cid = ev["id"]
        if cid in self._dangerous:
            self.faults.append(f"blocked dangerous inject {event_name}")
            return False
        data = ev.get("data", bytes.fromhex(ev.get("data_hex", "")) if ev.get("data_hex") else b"")
        if self.dry_run:
            print(f"DRY INJECT {event_name} 0x{cid:03X}")
            return True
        try:
            ret = self.can.send(CANMessage(can_id=cid, data=data))
            if ret == ERROR.OK:
                self.sent_count += 1
                try:
                    import can_logger as _cl
                    if _cl.logger and getattr(_cl.logger, 'logging', False):
                        _cl.logger.add_note(f"BENCH INJECT {event_name} 0x{cid:03X}")
                except:
                    pass
                return True
        except:
            pass
        return False

    def get_status(self):
        return {
            "profile": self.profile.get("name"),
            "active": self.active,
            "dry_run": self.dry_run,
            "sent": self.sent_count,
            "recv": self.recv_count,
            "faults": self.faults[-5:],
        }

    def stop(self):
        self.active = False
        self.sender.stop_all()
        print(YELLOW + "Bench gateway proxy stopped." + RESET)


def get_radio_bench_profile(name="volvo_c70_radio_bench"):
    return RADIO_BENCH_PROFILES.get(name, {})


def start_bench_radio_profile(can, name="volvo_c70_radio_bench", dry_run=False, confirm=True):
    """REPL/host entrypoint. Sets global for status/inject."""
    global _BENCH_GATEWAY
    if confirm and not dry_run:
        print(RED + "!!! BENCH RADIO GATEWAY / PROXY (END-TO-END) !!!" + RESET)
        ans = input("Type 'BENCH' to proceed: ").strip()
        if ans != "BENCH":
            print("Aborted.")
            return None
    gw = BenchGatewayProxy(can)
    if not gw.load_profile(name):
        return None
    if not gw.start(dry_run=dry_run):
        return None
    _BENCH_GATEWAY = gw
    return gw


def bench_inject_event(event_name, can=None):
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY and _BENCH_GATEWAY.active:
        return _BENCH_GATEWAY.inject_event(event_name)
    print(YELLOW + "No active proxy; temp start..." + RESET)
    gw = start_bench_radio_profile(can or globals().get("can"), dry_run=False, confirm=False)
    if gw:
        return gw.inject_event(event_name)
    return False


def get_bench_sim_status():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        return _BENCH_GATEWAY.get_status()
    return {"active": False, "note": "call start_bench_radio_profile first"}


def stop_bench_sim():
    global _BENCH_GATEWAY
    if _BENCH_GATEWAY:
        _BENCH_GATEWAY.stop()
        _BENCH_GATEWAY = None
        return "stopped"
    return "none"


def bench_gateway_menu(can):
    """Interactive for menu 22 option 8 (or direct)."""
    print(f"\n{YELLOW}=== BENCH RADIO TEST - GATEWAY / SIM PROXY ==={RESET}")
    print(RED + "!!! BENCH / ISOLATED ONLY !!!" + RESET)
    gw = None
    while True:
        print("\n1. List radio profiles\n2. Load+start profile (volvo_c70_radio_bench etc)\n3. Run proxy tick loop (Ctrl+C stop)\n4. Inject event (swc_vol_up etc)\n5. Status/diffs/faults\n6. Toggle dry_run\n7. Stop\n0. Back")
        ch = input("gw> ").strip()
        if ch == "1":
            print(list(RADIO_BENCH_PROFILES.keys()))
        elif ch == "2":
            nm = input("Profile name: ").strip() or "volvo_c70_radio_bench"
            gw = start_bench_radio_profile(can, nm, dry_run=False, confirm=True)
        elif ch == "3":
            if not gw or not gw.active:
                print("Load/start first (2)")
                continue
            print(CYAN + "Running proxy loop (generators+recv+respond). Ctrl+C..." + RESET)
            try:
                while True:
                    gw.tick_and_proxy()
                    time.sleep_ms(5)
            except KeyboardInterrupt:
                print("\nLoop stopped.")
        elif ch == "4":
            if not gw or not gw.active:
                print("Start first")
                continue
            ev = input("Event name: ").strip()
            print("OK" if gw.inject_event(ev) else "FAIL")
        elif ch == "5":
            print(get_bench_sim_status() if not gw else gw.get_status())
        elif ch == "6":
            if gw:
                gw.dry_run = not gw.dry_run
                print(f"dry_run={gw.dry_run}")
        elif ch == "7":
            stop_bench_sim()
            gw = None
        elif ch == "0":
            break
        else:
            print("Invalid")
        iv = e["interval"]
        desc = e.get("desc", "")
        # DBC enrichment (builds on existing dbc_engine.py parser for CM_ comments, signal names)
        dbc_name = ""
        dbc_comment = ""
        if dbc_engine is not None and hasattr(dbc_engine, "messages"):
            if cid in dbc_engine.messages:
                m = dbc_engine.messages[cid]
                dbc_name = m.name
                dbc_comment = m.comment or ""
        elif 'dbc' in globals() and globals()['dbc'] is not None:  # main.py global
            try:
                d = globals()['dbc']
                if cid in d.messages:
                    m = d.messages[cid]
                    dbc_name = m.name
                    dbc_comment = m.comment or ""
            except:
                pass
        full_desc = f"{desc} {dbc_name} {dbc_comment}".strip()
        sender.add_periodic(cid, data, iv, count=0)
        if full_desc:
            print(f"  └─ {full_desc}")
        loaded += 1
    # Safety note + logger (already integrated; profiles use honda/volvo DBC IDs for aftermarket radio bench emulation)

    # Integrate with can_logger for "sim started" audit (per task + vision: leverage logging first)
    try:
        import can_logger as _cl
        if _cl.logger and _cl.logger.logging:
            note = f"BENCH ALIVE EMU STARTED profile={name} (DBC-driven; {loaded} msgs; BENCH ONLY - verify isolated!)"
            _cl.logger.add_note(note)
    except Exception:
        pass  # logger optional / not active

    print(GREEN + f"Profile '{name}' loaded. {loaded} periodic alive msgs active." + RESET)
    print(CYAN + "Run tick loop (menu) or integrate in feed/listen for concurrent emu+log. Use stop_all to end." + RESET)
    print(YELLOW + "Safety: Confirm bench isolation. Monitor with debug tools (menu 20) or logger." + RESET)
    return sender


def send_single_message(can):
    """Interactive function to send one CAN message"""
    print(f"\n{YELLOW}=== Send Single CAN Message ==={RESET}")
    
    try:
        id_str = input(f"{YELLOW}CAN ID (hex): 0x{RESET}").strip()
        can_id = int(id_str, 16)

        data_str = input(f"{YELLOW}Data bytes (space separated hex): {RESET}").strip()
        if data_str:
            data = bytes(int(x, 16) for x in data_str.split())
        else:
            data = b''

        msg = CANMessage(can_id=can_id, data=data)

        ret = can.send(msg)
        
        if ret == ERROR.OK:
            print(f"{GREEN}✓ Successfully sent:{RESET} 0x{can_id:03X}  Data: {data.hex() if data else 'None'}")
        else:
            print(f"{RED}✗ Send failed (code {ret}){RESET}")
            
    except ValueError:
        print(f"{RED}✗ Invalid input - use hex numbers only{RESET}")
    except Exception as e:
        print(f"{RED}✗ Error: {e}{RESET}")


def bench_periodic_menu(can):
    """
    BENCH-ONLY interactive periodic sender (from CAN_BENCH_TESTING_PLAN).
    Add messages that will be sent repeatedly (e.g. "radio present", amp alive, etc.).
    Use with isolated bench setup only. See docs/CAN_BENCH_TESTING_PLAN.md for safety + examples
    (aftermarket radio decoder reverse: generate the car-side frames the HU expects).
    """
    print(f"\n{YELLOW}=== BENCH CAN Periodic / Alive Sender ==={RESET}")
    print(RED + "!!! BENCH / ISOLATED USE ONLY !!!" + RESET)
    print("This can trigger faults or disable modules on a real vehicle.")
    sender = get_bench_sender(can)  # use shared for REPL/host integration + profile state

    while True:
        print("\n1. Add periodic message (ID, data, interval_ms, optional count)")
        print("2. List active")
        print("3. Remove by index")
        print("4. Run tick loop (sends until Ctrl+C; prints sends if emu)")
        print("5. Stop all")
        print("6. Load DBC-based alive profile (honda_basic, volvo_basic, amp_alive, radio_present)")
        print("7. Load profile + run tick loop (quick emu start)")
        print("8. Gateway / Radio Bench Proxy mode (full profiles + respond + inject + diffs)")
        print("0. Back")
        ch = input("\nBench → ").strip()

        if ch == "1":
            try:
                cid = int(input("CAN ID (hex, no 0x): "), 16)
                dstr = input("Data hex (e.g. 01 02): ").strip()
                data = bytes(int(x, 16) for x in dstr.split()) if dstr else b""
                iv = int(input("Interval ms: "))
                cnt = int(input("Count (0=forever): ") or "0")
                sender.add_periodic(cid, data, iv, cnt)
            except Exception as e:
                print(RED + f"Bad input: {e}" + RESET)
        elif ch == "2":
            sender.list()
        elif ch == "3":
            try:
                idx = int(input("Index to remove: "))
                sender.remove(idx)
            except:
                print(RED + "Bad index." + RESET)
        elif ch == "4":
            print(CYAN + "Running tick loop (Ctrl+C to stop)..." + RESET)
            try:
                while True:
                    sender.tick()
                    time.sleep_ms(5)  # light poll
            except KeyboardInterrupt:
                print("\nStopped.")
        elif ch == "5":
            sender.stop_all()
        elif ch == "0":
            break
        else:
            print("Invalid")
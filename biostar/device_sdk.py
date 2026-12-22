"""Small binding to the official 64-bit Suprema Device SDK, v2.8.1+."""
import ctypes as c
from dataclasses import dataclass
from ipaddress import IPv4Address
from pathlib import Path

from .api import BioStarError
from .ports import Port

PULSE_MS = 1200


class Signal(c.Structure):
    _fields_ = [("signalID", c.c_uint32), ("count", c.c_uint16), ("onDuration", c.c_uint16),
                ("offDuration", c.c_uint16), ("delay", c.c_uint16)]


class Relay(c.Structure):
    _fields_ = [("relayIndex", c.c_uint8), ("reserved", c.c_uint8 * 3), ("signal", Signal)]


class Payload(c.Union):
    _fields_ = [("relay", Relay), ("storage", c.c_uint8 * 24)]


class Action(c.Structure):
    _fields_ = [("deviceID", c.c_uint32), ("type", c.c_uint8), ("stopFlag", c.c_uint8),
                ("delay", c.c_uint16), ("payload", Payload)]


@dataclass(frozen=True)
class Target:
    controller: int
    port: Port
    index: int


def target_for(catalog, port):
    if not port or port.kind not in ("OUT", "RLY") or catalog.reason(port):
        raise BioStarError("Izvēlies brīvu sirēnas izeju vai releju.")
    device = catalog.devices[port.device_id]
    model = device.model.name
    parent = catalog.parents.get(device.id)
    controller = parent or device.id
    root = catalog.devices.get(controller)
    if (model not in ("DM-20", "CS-40") or (model == "DM-20") != bool(parent)
            or not root or not root.model or root.model.name != "CS-40" or controller in catalog.parents):
        raise BioStarError("Nepieciešams CS-40 vai tam tieši piesaistīts DM-20.")
    for key in (device.id, controller):
        if (not key.isascii() or not key.isdecimal() or not 0 < int(key) < 0xffffffff
                or key in catalog.partial or key in catalog.unavailable or catalog.statuses.get(key) != "1"):
            raise BioStarError(f"Ierīce #{key} nav tiešsaistē vai dati nav pilnīgi.")
    return Target(int(controller), port, port.index + (4 if port.kind == "OUT" else 0))


def relay_action(target):
    # BS2Action, relay only. Never latch a siren on a lost connection.
    action = Action()
    action.deviceID = int(target.port.device_id)
    action.type = 6
    action.payload.relay.relayIndex = target.index
    action.payload.relay.signal.count = 1
    action.payload.relay.signal.onDuration = PULSE_MS
    return action


def _check(name, code):
    if code != 0:
        raise BioStarError(f"Suprema SDK · {name} · kļūda {code}")


class DeviceSDK:
    """All calls are serialized on a dedicated worker."""
    def __init__(self):
        self.context = None
        self.connected = {}

    def _initialize(self, path):
        if not Path(path).is_absolute() or c.sizeof(c.c_void_p) != 8:
            raise BioStarError("Izvēlies oficiālo 64 bitu SDK bibliotēku un lieto 64 bitu Python.")
        try:
            lib = c.CDLL(path)
            ptr, u32 = c.c_void_p, c.c_uint32
            for name, result, args in (
                ("BS2_AllocateContext", ptr, []), ("BS2_ReleaseContext", None, [ptr]),
                ("BS2_Initialize", c.c_int, [ptr]),
                ("BS2_ConnectDeviceViaIP", c.c_int, [ptr, c.c_char_p, c.c_uint16, c.POINTER(u32)]),
                ("BS2_DisconnectDevice", c.c_int, [ptr, u32]),
                ("BS2_RunAction", c.c_int, [ptr, u32, c.POINTER(Action)]),
            ):
                fn = getattr(lib, name)
                fn.restype, fn.argtypes = result, args
        except (OSError, AttributeError) as exc:
            raise BioStarError("Neizdevās ielādēt Suprema Device SDK vai tā atkarības.") from exc
        ctx = lib.BS2_AllocateContext()
        if not ctx:
            raise BioStarError("Neizdevās izveidot SDK kontekstu.")
        code = lib.BS2_Initialize(ctx)
        if code:
            lib.BS2_ReleaseContext(ctx)
            _check("Initialize", code)
        self.lib, self.context = lib, ctx

    def connect(self, path, controller, address):
        ip, _, port = address.partition(":")
        try:
            ip = str(IPv4Address(ip))
            port = int(port or 51211)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError as exc:
            raise BioStarError("Nederīga kontroliera IPv4 adrese vai ports.") from exc
        if controller in self.connected:
            if self.connected[controller] != (ip, port):
                raise BioStarError("Šim kontrolierim jau ir cita SDK adrese.")
            return
        if (ip, port) in self.connected.values():
            raise BioStarError("Šī SDK adrese jau pieder citam kontrolierim.")
        if not self.context:
            self._initialize(path)
        actual = c.c_uint32()
        _check("ConnectDeviceViaIP", self.lib.BS2_ConnectDeviceViaIP(
            self.context, ip.encode("ascii"), port, c.byref(actual)))
        if actual.value != controller:
            self.lib.BS2_DisconnectDevice(self.context, actual.value)
            raise BioStarError("SDK kontroliera ID nesakrīt ar BioStar datiem.")
        self.connected[controller] = (ip, port)

    def pulse(self, target):
        if target.controller not in self.connected:
            raise BioStarError("Nav SDK savienojuma.")
        action = relay_action(target)
        _check("RunAction", self.lib.BS2_RunAction(self.context, target.controller, c.byref(action)))

    def close(self):
        if self.context:
            for controller in self.connected:
                self.lib.BS2_DisconnectDevice(self.context, controller)
            self.connected.clear()
            self.lib.BS2_ReleaseContext(self.context)
            self.context = None

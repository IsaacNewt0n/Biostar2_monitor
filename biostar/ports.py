"""Read-only terminal inventory. Physical port numbers start at zero."""
import re
from dataclasses import dataclass, field

from .api import BioStarError, SessionExpired


@dataclass(frozen=True)
class Model:
    name: str
    inputs: int
    outputs: int
    relays: int
    aux: int = 0


# Suprema board specifications and the BS2Action numbering table are linked in README.
# A supervised input is still one terminal. Wiegand is a separate interface.
MODELS = (
    Model("DM-20", 8, 6, 4), Model("CS-40", 8, 8, 4, 2), Model("CS-20", 6, 6, 4, 3),
    Model("OM-120", 0, 0, 12, 2), Model("IM-120", 12, 0, 2, 2), Model("Secure I/O 2", 2, 0, 1),
    Model("DI-24", 6, 6, 4, 3),
    *(Model(name, 2, 0, 1) for name in (
        "BioEntry P2", "BioEntry W2", "XPass 2", "XPass S2", "BioLite N2", "FaceStation 2",
        "FaceStation F2", "X-Station 2",
    )),
    *(Model(name, 3, 0, 1) for name in ("BioEntry W3", "BioStation 2a", "BioStation 3", "XPass Q2")),
    *(Model(name, 0, 0, 0) for name in ("BioEntry R2", "XPass D2", "Rosslare AY-12K")),
)


def _key(value):
    return re.sub("[^A-Z0-9]", "", str(value).upper())


_BY_NAME = {_key(m.name): m for m in MODELS}
_ALIASES = {
    "DOORMODULE20": "DM20", "DOORMODULE": "DM20", "CORESTATION40": "CS40",
    "CORESTATION": "CS40", "CORESTATION20": "CS20", "DOORINTERFACE24": "DI24",
    "OUTPUTMODULE120": "OM120", "INPUTMODULE120": "IM120", "SIO2": "SECUREIO2",
    "AY12K": "ROSSLAREAY12K",
}


def _ref(value):
    if isinstance(value, dict):
        value = value.get("id")
    return str(value).strip() if type(value) in (str, int) else ""


def _index(value):
    number = _ref(value)
    return int(number) if number.isascii() and number.isdecimal() and len(number) <= 3 else None


WIEGAND = Model("Wiegand", 0, 0, 0)
_READER_NAME = re.compile(r"^\s*\(S\)\s+(.+?)\s+(IN|OUT)\s+(\d{1,2})(?:\s*\(\d+\))?\s*$", re.I)


def device_model(row):
    version = row.get("version")
    kind = row.get("device_type_id")
    candidates = [
        version.get("product_name") if isinstance(version, dict) else None,
        row.get("product_name"), row.get("model"),
        kind.get("type_name") if isinstance(kind, dict) else kind,
        kind.get("name") if isinstance(kind, dict) else None,
    ]
    # Numeric REST type IDs are not necessarily SDK enum values.
    if not any(isinstance(v, str) and v and not v.isdecimal() for v in candidates):
        candidates = [row.get("name")]
    for value in candidates:
        key = _key(value)
        model = _BY_NAME.get(_ALIASES.get(key, key))
        if model:
            return model
    if any(_key(value) in {"WIEGAND", "WIEGANDREADER", "WIEGANDDEVICE", "WIEGANDSLAVE"}
           for value in candidates) or _READER_NAME.fullmatch(str(row.get("name", ""))):
        return WIEGAND
    return None


@dataclass(frozen=True)
class Port:
    device_id: str
    kind: str
    index: int

    @property
    def label(self):
        return f"{self.kind}{self.index}"

    def __str__(self):
        return f"{self.label} · #{self.device_id}"


@dataclass
class Device:
    id: str
    name: str
    model: Model | None

    @property
    def title(self):
        model = self.model.name if self.model else "Nezināms modelis"
        prefix = f"{model} · " if _key(model) not in _key(self.name) else ""
        return f"{prefix}{self.name} · #{self.id}"

    def ports(self):
        if self.model:
            for kind, count in (("OUT", self.model.outputs), ("RLY", self.model.relays)):
                for number in range(count):
                    yield Port(self.id, kind, number)


def _rows(value):
    if isinstance(value, dict):
        if "rows" in value or "total" in value:
            value = value.get("rows")
        else:
            return [value] if value else []
    return value if isinstance(value, list) else []


def _parent(row):
    parent = _ref(row.get("parent_device_id"))
    return "" if parent == "0" else parent


def _devices(rows, parent=""):
    for row in rows:
        if isinstance(row, dict):
            if parent and not _parent(row):
                row = {**row, "parent_device_id": parent}
            yield row
            yield from _devices(_rows(row.get("slave_devices")), _ref(row))


@dataclass
class PortCatalog:
    devices: dict[str, Device] = field(default_factory=dict)
    occupied: dict[Port, str] = field(default_factory=dict)
    readers: dict[str, str] = field(default_factory=dict)
    parents: dict[str, str] = field(default_factory=dict)
    statuses: dict[str, str] = field(default_factory=dict)
    preferred: dict[str, str] = field(default_factory=dict)
    unavailable: dict[str, str] = field(default_factory=dict)
    partial: dict[str, str] = field(default_factory=dict)
    error: str = ""

    def reason(self, port):
        if self.error:
            return self.error
        device = self.devices.get(port.device_id)
        if not device or port not in device.ports():
            return "Pieslēgvieta nav pieejama"
        if port in self.occupied:
            return self.occupied[port]
        return self.unavailable.get(port.device_id, "")

    def _uncertain(self, device_id):
        message = "Nepilnīgi BioStar pieslēgvietu dati"
        if device_id:
            self.unavailable[device_id] = message
        else:
            self.error = message

    def _reserve(self, ref, kind, number, reason):
        device_id, index = _ref(ref), _index(number)
        if not device_id or index is None:
            if kind != "IN":
                self._uncertain(device_id)
            return
        device = self.devices.get(device_id)
        if not device or not device.model:
            return
        model = device.model
        # These controllers encode TTL OUTn as an additional relay at index 4+n.
        if kind == "RLY" and model.name in ("CS-40", "DM-20", "CS-20") and index >= 4:
            kind, index = "OUT", index - 4
        port = Port(device_id, kind, index)
        if kind != "IN" and port not in device.ports():
            self._uncertain(device_id)
            return
        self.occupied.setdefault(port, reason)

    def _actions(self, row, owner):
        actions = row.get("trigger_actions")
        if actions and not isinstance(actions, (dict, list)):
            self._uncertain("")
        if isinstance(actions, dict):
            if "total" in actions and str(len(_rows(actions))) != str(actions["total"]):
                self._uncertain("")
            if "rows" in actions and not isinstance(actions["rows"], list) and str(actions.get("total")) != "0":
                self._uncertain("")
        for action in _rows(actions):
            if not isinstance(action, dict):
                self._uncertain(_ref(row))
                continue
            if str(action.get("input_type")) == "2":
                self._reserve(action.get("input_device_id"), "IN", action.get("input_port"), owner)
            output_type = str(action.get("output_type", "")).lower()
            target = action.get("output_device_id")
            if output_type in ("6", "relay"):
                self._reserve(target, "RLY", action.get("output_relay"), owner)
            elif output_type in ("7", "ttl", "output"):
                self._reserve(target, "OUT", action.get("output_index", action.get("output_relay")), owner)
            elif "output_relay" in action and _index(output_type) not in range(16):
                self._uncertain(_ref(target))

    def _device_usage(self, row):
        owner = str(row.get("name") or _ref(row))
        self._actions(row, f"Darbība · {owner}")
        io = row.get("wiegand_io")
        if isinstance(io, dict):
            for key, label, kind in (("wiegand_buzzer", "skaņa", "OUT"), ("wiegand_leds", "LED", "OUT"),
                                     ("wiegand_tamper", "sabotāžas sensors", "IN")):
                for link in _rows(io.get(key)):
                    if isinstance(link, dict) and link:
                        index = link.get("input_index" if kind == "IN" else "output_index")
                        self._reserve(link.get("device_id"), kind, index, f"Wiegand {label} · {owner}")

    def _door_usage(self, door):
        name = str(door.get("name") or _ref(door))
        for key, label, kind in (("relay_output_id", "Slēdzene", "RLY"), ("sensor_input_id", "Sensors", "IN"),
                                 ("exit_button_input_id", "Izejas poga", "IN")):
            link = door.get(key)
            if not link:
                continue
            if not isinstance(link, dict):
                if kind != "IN":
                    self._uncertain("")
                continue
            ref = link.get("device_id")
            self.preferred.setdefault(_ref(door), _ref(ref))
            index = link.get("relay_index" if kind == "RLY" else "input_index")
            self._reserve(ref, kind, index, f"{label} · {name}")
        self._actions(door, f"Durvju darbība · {name}")

    def _readers(self, rows, doors):
        links = {}
        for door in doors:
            for field_name, direction in (("entry_device_id", "Ieeja"), ("exit_device_id", "Izeja")):
                key = _ref(door.get(field_name))
                if key:
                    name = door.get("name") or _ref(door)
                    links.setdefault(key, []).append(f"{direction} · {name}")
        ports = {}
        for row in rows:
            number = _index(row.get("wiegand_port"))
            if number is not None:
                ports[_ref(row)] = number
        for key, device in self.devices.items():
            if device.model not in (WIEGAND, _BY_NAME["ROSSLAREAY12K"]):
                continue
            match = _READER_NAME.fullmatch(device.name)
            number = ports.get(key)
            source = ""
            if number is None and match:
                number = int(match[3])
                source = " (pēc nosaukuma)"
            port = f"W{number}{source}" if number is not None else "Ports nav zināms"
            usage = " / ".join(links.get(key, []))
            if not usage and match:
                usage = "Ieeja" if match[2].upper() == "IN" else "Izeja"
                usage += " (pēc nosaukuma)" if not source else ""
            self.readers[key] = f"{port} · {usage or 'Durvis nav zināmas'}"

    @classmethod
    def from_rows(cls, devices, doors, *, checked=None):
        # A periodic list response may omit fields that were only present in
        # the detail read. Keep those reservations until the next full check.
        catalog = cls()
        if devices is None or doors is None:
            catalog.error = "Nav aktuālu ierīču vai durvju datu"
        rows = list(_devices(devices or []))
        for row in rows:
            key = _ref(row)
            if not key:
                catalog._uncertain("")
                continue
            if _parent(row):
                catalog.parents[key] = _parent(row)
            if row.get("status") is not None:
                catalog.statuses[key] = str(row["status"])
            model = device_model(row)
            if checked and key in checked.devices:
                old_model = checked.devices[key].model
                if model and old_model and model != old_model:
                    catalog._uncertain(key)
                model = model or old_model
            existing = catalog.devices.get(key)
            if existing and existing.model and model and existing.model != model:
                catalog._uncertain(key)
            if not existing or not existing.model:
                catalog.devices[key] = Device(key, str(row.get("name") or "Ierīce"), model)
        catalog._readers(rows, doors or [])
        for door in doors or []:
            catalog._door_usage(door)
        for row in rows:
            catalog._device_usage(row)
        if checked:
            for port, reason in checked.occupied.items():
                if port.device_id in catalog.devices:
                    catalog.occupied.setdefault(port, reason)
            catalog.unavailable.update(checked.unavailable)
            catalog.partial.update(checked.partial)
            catalog.error = catalog.error or checked.error
        for device in catalog.devices.values():
            if device.model and device.model.name in ("CS-20", "DI-24"):
                for index in (1, 3):
                    catalog.occupied.setdefault(Port(device.id, "RLY", index), "Slēdzenes relejs")
        return catalog

    def check_controllers(self, devices, offline):
        # Modules can be nested in slave_devices, separate rows with a parent
        # reference, or both. Their actions may be stored on the controller.
        rows = list(_devices(devices))
        parents = {_ref(row): _parent(row) for row in rows if _parent(row)}
        controllers = {_ref(row) for row in rows if row.get("trigger_actions") is not None}
        for key in self.devices:
            if key in self.readers:
                continue
            current, seen = key, set()
            while current in parents and current not in seen:
                seen.add(current)
                current = parents[current]
            if current in seen or current in self.unavailable:
                self._uncertain(key)
            elif current in offline:
                self.partial[key] = f"Kontrolieris #{current} nav savienots ar BioStar."
            elif current not in controllers:
                self._uncertain(key)


def read_ports(client, cancelled):
    """Only request missing detail fields while editing or validating the selection."""
    if cancelled.is_set():
        return None
    doors = client.list_doors()
    if cancelled.is_set():
        return None
    devices = client.list_devices()
    offline = set()
    offline_doors = set()

    def detail_or_summary(row, fetch, failures):
        try:
            return fetch(_ref(row))
        except SessionExpired:
            raise
        except BioStarError as exc:
            if "device is not connected to biostar" not in str(exc).casefold():
                raise
            failures.add(_ref(row))
            return row

    full_doors = []
    for row in doors:
        if cancelled.is_set():
            return None
        if "relay_output_id" not in row or "trigger_actions" not in row:
            detail = detail_or_summary(row, client.door, offline_doors)
            if _ref(detail) != _ref(row):
                raise BioStarError("BioStar neatgrieza izvēlēto durvju konfigurāciju.")
            row = {**row, **detail}
        if "relay_output_id" not in row and _ref(row) not in offline_doors:
            raise BioStarError(f"Trūkst slēdzenes konfigurācijas durvīm ID {_ref(row)}.")
        full_doors.append(row)
    full_devices = []
    for row in devices:
        if cancelled.is_set():
            return None
        if device_model(row) != WIEGAND and not _parent(row) and (row.get("trigger_actions") is None or not device_model(row)):
            detail = detail_or_summary(row, client.device, offline)
            row = {**row, **detail}
        full_devices.append(row)
    catalog = PortCatalog.from_rows(full_devices, full_doors)
    catalog.check_controllers(full_devices, offline)
    if offline_doors:
        # A door action can address a different module from its lock.
        for key in catalog.devices:
            catalog.partial.setdefault(key, f"Nav visu darbību datu par {len(offline_doors)} durvīm.")
    return catalog

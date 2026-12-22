"""Read-only terminal inventory. Physical port numbers start at zero."""
import re
from dataclasses import dataclass, field

from .api import BioStarError, SessionExpired
from .wiegand import ReaderInfo, api_port, device_key, dm20_slot, name_hint, reader_source, reader_title, type_labels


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
_READER_MODELS = (WIEGAND, _BY_NAME["ROSSLAREAY12K"])


def _hardware_model(row):
    candidates = list(type_labels(row))
    # Numeric REST type IDs are not necessarily SDK enum values.
    if not any(isinstance(v, str) and v and not v.isdecimal() for v in candidates):
        candidates = [row.get("name")]
    for value in candidates:
        if not value:
            continue
        key = _key(value)
        model = _BY_NAME.get(_ALIASES.get(key, key))
        if model:
            return model
    return None


def device_model(row):
    return _hardware_model(row) or (WIEGAND if reader_source(row) else None)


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


@dataclass(frozen=True)
class DoorConnections:
    sensor: Port | None
    lock: Port | None
    timeout: int | None
    outputs: frozenset[Port]
    actions_reported: bool


@dataclass
class Device:
    id: str
    name: str
    model: Model | None
    reported_type: str = ""

    @property
    def display_name(self):
        return reader_title(self.name, self.id) if self.model in _READER_MODELS else self.name

    @property
    def title(self):
        model = self.model.name if self.model else "Nezināms modelis"
        prefix = f"{model} · " if _key(model) not in _key(self.name) else ""
        return f"{prefix}{self.display_name} · #{self.id}"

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
    parent = device_key(_ref(row.get("parent_device_id")))
    return "" if parent == "0" else parent


def _devices(rows, parent=""):
    for row in rows:
        if isinstance(row, dict):
            if parent and not _parent(row):
                row = {**row, "parent_device_id": parent}
            yield row
            yield from _devices(_rows(row.get("slave_devices")), _ref(row))
            for field_name in ("wiegand_devices", "wiegand_readers"):
                for child in _rows(row.get(field_name)):
                    if isinstance(child, dict) and _ref(child):
                        yield {**child, "is_wiegand_device": True, "parent_device_id": _parent(child) or _ref(row)}


def _door_readers(doors):
    for door in doors:
        for field_name, direction in (("entry_device_id", "Ieeja"), ("exit_device_id", "Izeja")):
            value = door.get(field_name)
            for ref in _rows(value) if isinstance(value, (list, dict)) else [value]:
                if isinstance(ref, dict) and "device_id" in ref and "id" not in ref:
                    ref = ref["device_id"]
                key = device_key(_ref(ref))
                if key and key not in {"0", "-1", "4294967295"}:
                    usage = f"{direction} · {door.get('name') or _ref(door)}"
                    yield key, ref if isinstance(ref, dict) else {}, usage


@dataclass
class PortCatalog:
    devices: dict[str, Device] = field(default_factory=dict)
    occupied: dict[Port, str] = field(default_factory=dict)
    reader_info: dict[str, ReaderInfo] = field(default_factory=dict)
    parents: dict[str, str] = field(default_factory=dict)
    statuses: dict[str, str] = field(default_factory=dict)
    preferred: dict[str, str] = field(default_factory=dict)
    unavailable: dict[str, str] = field(default_factory=dict)
    partial: dict[str, str] = field(default_factory=dict)
    error: str = ""

    @property
    def readers(self):
        return {key: info.summary for key, info in self.reader_info.items()}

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
        device_id, index = device_key(_ref(ref)), _index(number)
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
        return port

    def _actions(self, row, owner):
        actions = row.get("trigger_actions")
        recognized = isinstance(actions, list) or (isinstance(actions, dict) and bool(actions))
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
                port = self._reserve(target, "RLY", action.get("output_relay"), owner)
            elif output_type in ("7", "ttl", "output"):
                port = self._reserve(target, "OUT", action.get("output_index", action.get("output_relay")), owner)
            else:
                if _index(output_type) not in range(16):
                    recognized = False
                    if "output_relay" in action:
                        self._uncertain(_ref(target))
                continue
            if port is None:
                recognized = False
        return recognized and not self.error and not self.unavailable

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

    def _door_links(self, door):
        name = str(door.get("name") or _ref(door))
        links = {}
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
            self.preferred.setdefault(_ref(door), device_key(_ref(ref)))
            index = link.get("relay_index" if kind == "RLY" else "input_index")
            links[key] = self._reserve(ref, kind, index, f"{label} · {name}")
        return links

    def door_connections(self, door):
        # Isolate a single door. Other doors, device rules and the lock must
        # never count as a matching action, even on the same controller.
        probe = PortCatalog(devices=self.devices)
        reported = probe._actions(door, "Durvju darbība")
        outputs = frozenset(port for port in probe.occupied if port.kind in ("RLY", "OUT"))
        links = probe._door_links(door)
        timeout = str(door.get("open_timeout", "")).strip()
        return DoorConnections(
            links.get("sensor_input_id"), links.get("relay_output_id"),
            int(timeout) if timeout.isascii() and timeout.isdecimal() and len(timeout) <= 5 else None,
            outputs, reported,
        )

    def _readers(self, rows, doors, checked):
        # A summary, a nested slave and a door can all describe the same reader.
        records, links, hardware = {}, {}, set()
        for row in rows:
            records.setdefault(device_key(_ref(row)), []).append(row)
        for key, ref, usage in _door_readers(doors):
            if ref:
                model = _hardware_model(ref)
                if model and model not in _READER_MODELS:
                    hardware.add(key)
            records.setdefault(key, []).append(ref)
            links.setdefault(key, []).append(usage)

        modules = {key for key, dev in self.devices.items() if dev.model == _BY_NAME["DM20"]}
        for key, entries in records.items():
            device = self.devices.get(key)
            if not key or (device and device.model and device.model not in _READER_MODELS):
                continue
            if key in hardware:
                continue
            previous = checked.reader_info.get(key) if checked else None
            parent = self.parents.get(key) or next((_parent(row) for row in entries if _parent(row)), "")
            names = [str(row["name"]) for row in entries if row.get("name")]
            hints = (name_hint(name) for name in names)
            direction, number = next((hint for hint in hints if hint != ("", None)), ("", None))
            source = next((s for row in entries if row and (s := reader_source(row))), "")
            if not source and direction and number is not None and (parent or key in links):
                source = "Nosaukums un BioStar piesaiste"
            if not source and parent in modules and key in links:
                source = "DM-20 un durvju lasītāja piesaiste"
            slot = dm20_slot(key, parent, modules, records, bool(source or parent or direction or key in links))
            if not source and slot:
                source = "Lasītāja ID sakrīt ar DM-20 kanālu"
            if not source and previous:
                source = previous.source
            if not source and device and device.model in _READER_MODELS:
                source = "BioStar ierīces tips"
            if not source:
                continue

            port = next((n for row in entries if row and (n := api_port(row)) is not None), None)
            origin = ""
            if port is None and previous and previous.port is not None and not previous.port_source:
                port = previous.port
            if port is None and slot:
                port, origin = slot[1], "pēc ID"
            if port is None and number is not None:
                port, origin = number, "pēc nosaukuma"
            if port is None and previous:
                port, origin = previous.port, previous.port_source
            if parent:
                self.parents[key] = parent
            elif slot:
                self.parents[key] = slot[0]
            elif previous and checked.parents.get(key) in self.devices:
                self.parents[key] = checked.parents[key]
            if not device or not device.model or device.name == "Ierīce":
                name = names[0] if names else (checked.devices[key].name if previous else "Lasītājs")
                self.devices[key] = Device(key, name, WIEGAND, device.reported_type if device else "")
            if key not in self.statuses:
                status = next((row["status"] for row in entries if row.get("status") is not None), None)
                if status is not None:
                    self.statuses[key] = str(status)
            self.reader_info[key] = ReaderInfo(source, port, origin, direction,
                                               tuple(dict.fromkeys(links.get(key, []))), bool(slot and not parent))

    @classmethod
    def from_rows(cls, devices, doors, *, checked=None):
        # A periodic list response may omit fields that were only present in
        # the detail read. Keep those reservations until the next full check.
        catalog = cls()
        if devices is None or doors is None:
            catalog.error = "Nav aktuālu ierīču vai durvju datu"
        rows = list(_devices(devices or []))
        for row in rows:
            key = device_key(_ref(row))
            if not key:
                catalog._uncertain("")
                continue
            if _parent(row):
                catalog.parents[key] = _parent(row)
            if row.get("status") is not None:
                catalog.statuses[key] = str(row["status"])
            model = _hardware_model(row)
            if checked and key in checked.devices:
                old_model = checked.devices[key].model
                if model and old_model and model != old_model:
                    catalog._uncertain(key)
                model = model or old_model
            existing = catalog.devices.get(key)
            if existing and existing.model and model and existing.model != model:
                catalog._uncertain(key)
            physical = model and model not in _READER_MODELS
            if not existing or not existing.model or (existing.model in _READER_MODELS and physical):
                name = row.get("name") or (existing.name if existing else "Ierīce")
                reported = _ref(row.get("device_type_id")) or (existing.reported_type if existing else "")
                catalog.devices[key] = Device(key, str(name), model, reported)
        catalog._readers(rows, doors or [], checked)
        for door in doors or []:
            catalog._door_links(door)
            catalog._actions(door, f"Durvju darbība · {door.get('name') or _ref(door)}")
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
        parents = {device_key(_ref(row)): _parent(row) for row in rows if _parent(row)}
        controllers = {device_key(_ref(row)) for row in rows if row.get("trigger_actions") is not None}
        for key in self.devices:
            if key in self.reader_info:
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


def read_ports(client, cancelled, *, strict=False):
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
            failures.add(device_key(_ref(row)))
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
        if strict and (not isinstance(row.get("relay_output_id"), dict)
                       or not isinstance(row.get("trigger_actions"), (list, dict))):
            raise BioStarError(f"SDK · nepilnīgi durvju dati ID {_ref(row)}.")
        full_doors.append(row)
    # Resolve door-only type information before requesting physical hardware details.
    readers = PortCatalog.from_rows(devices, full_doors).reader_info
    full_devices = []
    for row in devices:
        if cancelled.is_set():
            return None
        if (device_key(_ref(row)) not in readers and not _parent(row)
                and (row.get("trigger_actions") is None or not device_model(row))):
            detail = detail_or_summary(row, client.device, offline)
            row = {**row, **detail}
        full_devices.append(row)
    catalog = PortCatalog.from_rows(full_devices, full_doors)
    if strict:
        for door in full_doors:
            details = catalog.door_connections(door)
            if not details.lock or not details.actions_reported:
                raise BioStarError(f"SDK · nepārbaudīta slēdzene vai darbības durvīm ID {_ref(door)}.")
    catalog.check_controllers(full_devices, offline)
    if offline_doors:
        # A door action can address a different module from its lock.
        for key in catalog.devices:
            catalog.partial.setdefault(key, f"Nav visu darbību datu par {len(offline_doors)} durvīm.")
    return catalog

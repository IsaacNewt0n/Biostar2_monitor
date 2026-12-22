"""Read-only Wiegand reader identification from BioStar inventory records."""
import re
import unicodedata
from dataclasses import dataclass


def device_key(value: str) -> str:
    """Compare signed REST references with unsigned 32-bit device IDs locally."""
    if value.startswith("-") and re.fullmatch(r"-[0-9]{1,10}", value) and -(1 << 31) <= int(value) < -1:
        return str((1 << 32) + int(value))
    return value


def _text(value):
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value)
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf").strip()


def _number(value):
    if isinstance(value, dict):
        value = value.get("index", value.get("id"))
    if type(value) not in (int, str):
        return None
    match = re.fullmatch(r"(?:W(?:IEGAND)?\s*)?([0-9]{1,2})", str(value).strip(), re.I)
    return int(match[1]) if match else None


# A direction in an arbitrary device name is not proof of a reader.
_SLAVE = re.compile(r"^[\[(]\s*[SЅW]\s*[\])]", re.I)
_SUFFIX = re.compile(r"(?:[\[(]\s*(?:ID\s*[:#]?\s*)?(-?[0-9]+)\s*[\])]|[·#]\s*#?(-?[0-9]+))$", re.I)
_DIRECTION = re.compile(r"(?:^|[\W_])(IN|OUT)[\W_]*([0-9]{1,2})?\s*$", re.I)
_READER_TYPE = re.compile(
    r"(?:WIEGAND(?:CARD)?(?:READER|DEVICE|SLAVE|SLAVEREADER|INPUT|IN)?|WGREADER|AY12K|ROSSLAREAY12K)[0-9]*$"
)
_WIEGAND_NAME = re.compile(r"\bWIEGAND(?:[ _-]+(?:CARD[ _-]+)?(?:READER|DEVICE|SLAVE))?\b", re.I)
_CHANNEL = re.compile(r"\bWIEGAND(?:[ _-]+(?:READER|PORT|INPUT))?[ _:#-]*([0-9]{1,2})\b", re.I)


def type_labels(row):
    version = row.get("version")
    if isinstance(version, dict):
        yield version.get("product_name")
    yield row.get("product_name")
    yield row.get("model")
    for field in ("device_type_id", "device_type"):
        kind = row.get(field)
        if isinstance(kind, dict):
            for key in ("type_name", "name", "display_name"):
                yield kind.get(key)
        else:
            yield kind


def _has_id_suffix(name, key):
    match = _SUFFIX.search(name)
    return bool(match and device_key(match[1] or match[2]) == key)


def reader_title(name, key):
    """Omit the repeated device ID in narrow tree columns."""
    text = _text(name)
    if _has_id_suffix(text, key):
        text = _SUFFIX.sub("", text)
    return " ".join(_SLAVE.sub("", text).split()) or name


def name_hint(name):
    """Return a possible direction and port, independently of the model."""
    label = _SUFFIX.sub("", _text(name))
    match = _DIRECTION.search(label)
    if match:
        return ("Ieeja" if match[1].upper() == "IN" else "Izeja"), _number(match[2])
    channel = _CHANNEL.search(label)
    return "", _number(channel[1]) if channel else None


def api_port(row):
    io = row.get("wiegand_io")
    fields = [row.get("wiegand_port"), row.get("wiegand_port_index"), row.get("wiegand_index")]
    if isinstance(io, dict):
        fields.extend((io.get("wiegand_port"), io.get("port_index")))
    for field in fields:
        index = _number(field)
        if index is not None:
            return index
    return None


def reader_source(row):
    """Positive evidence only. A controller can itself support Wiegand."""
    if any(_READER_TYPE.fullmatch(re.sub("[^A-Z0-9]", "", _text(label).upper()))
           for label in type_labels(row) if label):
        return "BioStar ierīces tips"
    if any(str(row.get(field)).lower() in ("1", "true") for field in ("is_wiegand_reader", "is_wiegand_device")):
        return "BioStar lasītāja pazīme"
    if api_port(row) is not None:
        return "BioStar Wiegand ports"
    io = row.get("wiegand_io")
    if row.get("parent_device_id") and isinstance(io, dict) and any(
        io.get(key) for key in ("wiegand_tamper", "wiegand_leds", "wiegand_buzzer")
    ):
        return "Wiegand lasītāja pieslēgumi"
    name = _text(row.get("name"))
    direction, number = name_hint(name)
    if direction and number is not None and (
        _SLAVE.match(name) or _has_id_suffix(name, device_key(str(row.get("id", ""))))
    ):
        return "Lasītāja nosaukums"
    if _CHANNEL.search(name) or name.casefold() == "wiegand":
        return "Wiegand nosaukums"
    if _WIEGAND_NAME.search(name) and (
        direction or number is not None or "reader" in name.casefold() or "device" in name.casefold()
    ):
        return "Wiegand nosaukums"
    return ""


def dm20_slot(key, parent, modules, keys, corroborated):
    """Only use the observed ID pattern if the matching DM-20 is actually listed."""
    if not re.fullmatch(r"[0-9]{1,10}", key):
        return None
    tag, base = divmod(int(key), 1 << 30)
    module = str(base)
    if tag not in (1, 2) or module not in modules or (parent and parent != module):
        return None
    other_port_id = str(base + (3 - tag) * (1 << 30))
    if not corroborated and other_port_id not in keys:
        return None
    return module, tag - 1


@dataclass(frozen=True)
class ReaderInfo:
    source: str
    port: int | None
    port_source: str
    direction: str
    doors: tuple[str, ...]
    inferred_parent: bool = False

    @property
    def summary(self):
        port = "Ports nav zināms" if self.port is None else f"W{self.port}"
        if self.port_source:
            port += f" ({self.port_source})"
        usage = " / ".join(self.doors)
        if not usage and self.direction:
            usage = self.direction
            if self.port_source != "pēc nosaukuma":
                usage += " (pēc nosaukuma)"
        return f"{port} · {usage or 'Durvis nav zināmas'}"

    @property
    def description(self):
        source = self.source + (" · modulis pēc ID sakritības" if self.inferred_parent else "")
        return f"Wiegand · {self.summary}\n{source}"

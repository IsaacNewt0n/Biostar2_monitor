"""Presentation of the BioStar event journal. Labels never trigger door actions."""
from .guard import (
    CLOSED, FORCED, FORCED_ALARM, FORCED_CLEAR, HELD, HELD_ALARM, HELD_CLEAR,
    OPENED, event_code, event_doors, event_timestamp,
)

DEVICE_STATUS = {
    "0": ("Atvienota", "warning"),
    "1": ("Tiešsaistē", "ok"),
    "2": ("Sinhronizācijas kļūda", "danger"),
}

# Suprema BS2Event main codes. Only authentication uses the subcode mask below.
DOOR_EVENTS = {
    0x5000: ("Durvis atbloķētas", "info"),
    0x5100: ("Durvis bloķētas", "muted"),
    OPENED: ("Durvis atvērtas", "warning"),
    CLOSED: ("Durvis aizvērtas", "ok"),
    FORCED: ("Neatļauta atvēršana", "danger"),
    FORCED_ALARM: ("Neatļautas atvēršanas trauksme", "danger"),
    FORCED_CLEAR: ("Atvēršanas trauksme atcelta", "ok"),
    HELD: ("Pārāk ilgi atvērtas", "danger"),
    HELD_ALARM: ("Ilgstošas atvēršanas trauksme", "danger"),
    HELD_CLEAR: ("Ilgstošas atvēršanas trauksme atcelta", "ok"),
}
AUTH_EVENTS = {
    0x1000: ("Verifikācija veiksmīga", "ok"),
    0x1100: ("Verifikācija neizdevās", "warning"),
    0x1200: ("Verifikācija piespiedu kārtā", "danger"),
    0x1300: ("Identifikācija veiksmīga", "ok"),
    0x1400: ("Identifikācija neizdevās", "warning"),
    0x1500: ("Identifikācija piespiedu kārtā", "danger"),
    0x1600: ("Dubultā autentifikācija veiksmīga", "ok"),
    0x1700: ("Dubultā autentifikācija neizdevās", "warning"),
    0x1800: ("Nereģistrēts identifikators", "warning"),
    0x1900: ("Piekļuve liegta", "danger"),
}


def display_ref(value, *keys):
    if isinstance(value, list):
        return ", ".join(display_ref(item, *keys) for item in value) or "—"
    if isinstance(value, dict):
        return next((str(value[key]) for key in keys if value.get(key) not in (None, "")), "—")
    return "—" if value is None or value == "" else str(value)


def event_card_id(event):
    value = event.get("card_id")
    if isinstance(value, dict):
        value = value.get("card_id")
    if type(value) not in (str, int):
        return "—"
    return str(value).strip() or "—"


def event_type_names(rows):
    names = {}
    for row in rows:
        code = event_code({"event_type_id": row})
        name = row.get("name")
        if code is not None and isinstance(name, str) and name.strip():
            names[code] = name.strip()
    return names


def event_row(event, door_names, type_names):
    timestamp = event_timestamp(event)
    when = timestamp.astimezone().strftime("%d.%m.%Y %H:%M:%S") if timestamp else "—"
    code = event_code(event)
    raw_type = event.get("event_type_id")
    raw_code = display_ref(raw_type, "code", "id")
    server_name = raw_type.get("name") if isinstance(raw_type, dict) else None
    if code in DOOR_EVENTS:
        label, tone = DOOR_EVENTS[code]
        group = "doors"
    elif code is not None and 0 <= code <= 0xFFFF and (code & 0xFF00) in AUTH_EVENTS:
        label, tone = AUTH_EVENTS[code & 0xFF00]
        group = "auth"
    else:
        label = str(server_name or type_names.get(code) or "Cits notikums")
        tone, group = "muted", "other"
    doors = list(event_doors(event))
    door_label = ", ".join(name or door_names.get(key) or key for key, name in doors)
    user = event.get("user_id")
    device = event.get("device_id")
    cells = (
        when, display_ref(user, "name", "user_id", "id"), event_card_id(event),
        display_ref(device, "name", "id"), door_label or "—", raw_code, label,
    )
    extra = [display_ref(user, "user_id", "id"), display_ref(device, "id"),
             *(key for key, _ in doors), str(server_name or type_names.get(code, ""))]
    return cells, tone, group, " ".join((*cells, *extra)).casefold()

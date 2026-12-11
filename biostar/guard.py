from dataclasses import dataclass
from datetime import datetime, timezone


OPENED, CLOSED = 0x5200, 0x5300
FORCED, HELD = 0x5400, 0x5500
FORCED_ALARM, FORCED_CLEAR = 0x5600, 0x5700
HELD_ALARM, HELD_CLEAR = 0x5800, 0x5900

ALARM_LABELS = {
    FORCED: "Neatļauta atvēršana",
    HELD: "Pārāk ilgi atvērtas",
}
ALARM_START = {FORCED: FORCED, FORCED_ALARM: FORCED, HELD: HELD, HELD_ALARM: HELD}
ALARM_CLEAR = {FORCED_CLEAR: FORCED, HELD_CLEAR: HELD}


@dataclass(frozen=True)
class GuardDoorSettings:
    location: str = ""
    notifications: frozenset[int] = frozenset(ALARM_LABELS)
    siren_output: str = ""


def door_states(events):
    readings = []
    for event in events:
        event_type = event.get("event_type_id")
        code = event_type.get("code") if isinstance(event_type, dict) else event_type
        try:
            code = int(str(code), 16 if str(code).lower().startswith("0x") else 10)
            timestamp = datetime.fromisoformat(str(event.get("datetime")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if code not in (OPENED, CLOSED) and code not in ALARM_START and code not in ALARM_CLEAR:
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        doors = event.get("door_id")
        for door in doors if isinstance(doors, list) else [doors]:
            door_id = door.get("id") if isinstance(door, dict) else door
            if type(door_id) not in (int, str) or not str(door_id).strip():
                continue
            name = door.get("name") if isinstance(door, dict) else None
            readings.append((timestamp, code, str(door_id), name))

    states = {}
    # API snapshots are newest first, including entries with equal timestamps.
    for timestamp, code, door_id, name in sorted(reversed(readings), key=lambda row: row[0]):
        state = states.setdefault(door_id, {"name": None, "sensor": None, "alarms": {}, "cleared": {}})
        if name:
            state["name"] = name
        if code == OPENED:
            state["sensor"] = "Atvērtas"
        elif code == CLOSED:
            state["sensor"] = "Aizvērtas"
            state["alarms"].clear()
            state["cleared"].update(dict.fromkeys(ALARM_LABELS, timestamp))
        elif code in ALARM_START:
            state["alarms"].setdefault(ALARM_START[code], timestamp)
        else:
            kind = ALARM_CLEAR[code]
            state["alarms"].pop(kind, None)
            state["cleared"][kind] = timestamp
        state["time"] = timestamp
    return states

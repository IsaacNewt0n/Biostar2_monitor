from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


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
SENSOR_LABELS = {"open": "Atvērtas", "closed": "Aizvērtas"}
MIN_HELD_SECONDS = 30
MAX_HELD_SECONDS = 60
MAX_AUTO_RESET_ATTEMPTS = 3


@dataclass(frozen=True)
class GuardDoorSettings:
    location: str = ""
    notifications: frozenset[int] = frozenset(ALARM_LABELS)
    siren_output: str = "OUT1"
    held_seconds: int = 45
    reset_on_close: bool = False


def sensor_status(door):
    value = str(door.get("sensor_status")).strip().lower()
    return value if value in SENSOR_LABELS else None


@dataclass
class GuardDoorState:
    name: str | None = None
    sensor: str | None = None
    opened_at: datetime | None = None
    alarms: dict[int, datetime] = field(default_factory=dict)
    alarm_since_closure: bool = False
    reset_attempts_left: int = 0
    held_reset: bool = False
    last_event: datetime | None = None
    last_codes: set[int] = field(default_factory=set)

    def clear_alarms(self):
        self.alarms.clear()
        self.alarm_since_closure = False
        self.reset_attempts_left = 0
        self.held_reset = self.sensor == "open"

    def start_alarm(self, kind, timestamp):
        self.alarms.setdefault(kind, timestamp)
        self.alarm_since_closure = True

    def set_sensor(self, status, timestamp, reset_on_close):
        if status == "closed":
            attempts = MAX_AUTO_RESET_ATTEMPTS if self.alarm_since_closure else self.reset_attempts_left
            self.sensor = status
            self.opened_at = None
            self.clear_alarms()
            if reset_on_close:
                self.reset_attempts_left = attempts
        elif self.sensor != "open":
            self.sensor = status
            self.opened_at = timestamp
            self.held_reset = False
            self.reset_attempts_left = 0

    def held_deadline(self, settings):
        if self.opened_at is not None and not self.held_reset and HELD not in self.alarms:
            return self.opened_at + timedelta(seconds=settings.held_seconds)
        return None

    def apply_event(self, timestamp, code, name, reset_on_close):
        if self.last_event is not None and timestamp < self.last_event:
            return
        if timestamp != self.last_event:
            self.last_event = timestamp
            self.last_codes.clear()
        if code in self.last_codes:
            return
        self.last_codes.add(code)
        if name:
            self.name = name
        if code in (OPENED, CLOSED):
            self.set_sensor("open" if code == OPENED else "closed", timestamp, reset_on_close)
        elif code in ALARM_START:
            self.start_alarm(ALARM_START[code], timestamp)
        else:
            kind = ALARM_CLEAR[code]
            self.alarms.pop(kind, None)
            if kind == HELD:
                self.held_reset = self.sensor == "open"


def update_door_states(states, events, doors, observed_at, auto_reset_doors=frozenset()):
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
        event_doors = event.get("door_id")
        for door in event_doors if isinstance(event_doors, list) else [event_doors]:
            door_id = door.get("id") if isinstance(door, dict) else door
            if type(door_id) not in (int, str) or not str(door_id).strip():
                continue
            name = door.get("name") if isinstance(door, dict) else None
            readings.append((timestamp, code, str(door_id), name))

    # API snapshots are newest first, including entries with equal timestamps.
    for timestamp, code, door_id, name in sorted(reversed(readings), key=lambda row: row[0]):
        states.setdefault(door_id, GuardDoorState()).apply_event(timestamp, code, name, door_id in auto_reset_doors)

    for door_id, door in doors.items():
        status = sensor_status(door)
        if status:
            states.setdefault(door_id, GuardDoorState()).set_sensor(status, observed_at, door_id in auto_reset_doors)

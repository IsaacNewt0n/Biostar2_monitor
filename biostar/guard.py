from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .ports import Port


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
FORCED_EVENT_LABELS = {
    FORCED: ALARM_LABELS[FORCED],
    FORCED_ALARM: "Neatļautas atvēršanas trauksme",
}


@dataclass(frozen=True)
class GuardDoorSettings:
    location: str = ""
    notifications: frozenset[int] = frozenset(ALARM_LABELS)
    siren_port: Port | None = None
    held_seconds: int = 45
    reset_on_close: bool = False


def sensor_status(door):
    value = str(door.get("sensor_status")).strip().lower()
    return value if value in SENSOR_LABELS else None


def event_code(event):
    event_type = event.get("event_type_id")
    value = event_type.get("code") if isinstance(event_type, dict) else event_type
    try:
        return int(str(value), 16 if str(value).lower().startswith("0x") else 10)
    except ValueError:
        return None


def event_timestamp(event):
    try:
        timestamp = datetime.fromisoformat(str(event.get("datetime")).replace("Z", "+00:00"))
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=timezone.utc)


def event_doors(event):
    references = event.get("door_id") or event.get("door_id_list")
    for door in references if isinstance(references, list) else [references]:
        value = door.get("id") if isinstance(door, dict) else door
        door_id = str(value).strip() if type(value) in (str, int) else ""
        name = door.get("name") if isinstance(door, dict) else None
        if door_id or name:
            yield door_id, str(name or "")


@dataclass(frozen=True)
class ForcedDoorEvent:
    timestamp: datetime
    door_id: str
    door_name: str
    code: int
    identity: tuple[str, str, str]


def forced_door_events(events):
    for event in events:
        code = event_code(event)
        if code not in FORCED_EVENT_LABELS:
            continue
        timestamp = event_timestamp(event)
        if timestamp is None:
            continue
        device = event.get("device_id")
        device_id = device.get("id") if isinstance(device, dict) else device
        identity = str(event.get("id") or ""), str(device_id or ""), str(event.get("index") or "")
        for door_id, name in list(event_doors(event)) or [("", "")]:
            yield ForcedDoorEvent(timestamp, door_id, name, code, identity)


@dataclass(frozen=True)
class AlarmReport:
    timestamp: datetime
    code: int | None

    @property
    def label(self):
        if self.code is None:
            return "Monitor taimeris"
        category = "trauksme" if self.code in (FORCED_ALARM, HELD_ALARM) else "notikums"
        return f"BioStar {category}"

    @property
    def source(self):
        return self.label if self.code is None else f"{self.label} · {self.code}"


@dataclass
class GuardDoorState:
    name: str | None = None
    sensor: str | None = None
    sensor_source: str | None = None
    opened_at: datetime | None = None
    alarms: dict[int, datetime] = field(default_factory=dict)
    # Local review survives a sensor close and a remote clear. Never use
    # this field to drive a relay or to decide whether to call clear_alarm.
    pending_forced: datetime | None = None
    # Keep one observation per kind for diagnosis after closure or reset.
    reports: dict[int, AlarmReport] = field(default_factory=dict)
    alarm_since_closure: bool = False
    reset_attempts_left: int = 0
    held_reset: bool = False
    last_event: datetime | None = None
    last_codes: set[int] = field(default_factory=set)

    @property
    def needs_review(self):
        return self.pending_forced is not None and FORCED not in self.alarms

    @property
    def alerts(self):
        if self.needs_review:
            return {**self.alarms, FORCED: self.pending_forced}
        return self.alarms

    def clear_alarms(self):
        self.alarms.clear()
        self.alarm_since_closure = False
        self.reset_attempts_left = 0
        self.held_reset = self.sensor == "open"

    def start_alarm(self, kind, timestamp, *, code=None):
        # A later BioStar alarm can explain a local timer or a door event.
        # Keep the original notification time and never downgrade an alarm.
        previous = self.reports.get(kind)
        if kind not in self.alarms or not previous or previous.code is None or (
            previous.code == kind and code in (FORCED_ALARM, HELD_ALARM)
        ):
            self.reports[kind] = AlarmReport(timestamp, code)
        self.alarms.setdefault(kind, timestamp)
        # A local countdown alone gives us no BioStar alarm to reset.
        if code is not None:
            self.alarm_since_closure = True
        self.reset_attempts_left = 0

    def set_sensor(self, status, timestamp, reset_on_close, *, source):
        self.sensor_source = source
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

    def apply_event(self, timestamp, code, name, reset_on_close, *, monitored):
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
            self.set_sensor("open" if code == OPENED else "closed", timestamp, reset_on_close, source="event")
        elif code in ALARM_START:
            kind = ALARM_START[code]
            self.start_alarm(kind, timestamp, code=code)
            if monitored and kind == FORCED:
                self.pending_forced = self.alarms[FORCED]
        else:
            kind = ALARM_CLEAR[code]
            self.alarms.pop(kind, None)
            if kind == HELD:
                self.held_reset = self.sensor == "open"


def update_door_states(states, events, doors, observed_at, auto_reset_doors=frozenset(), *, monitored=frozenset()):
    # A previous direct reading is no longer current if this poll omits the sensor.
    for state in states.values():
        if state.sensor_source == "sensor":
            state.sensor_source = "stale"
    readings = []
    for event in events:
        code = event_code(event)
        if code not in (OPENED, CLOSED) and code not in ALARM_START and code not in ALARM_CLEAR:
            continue
        timestamp = event_timestamp(event)
        if timestamp is not None:
            readings.extend((timestamp, code, door_id, name) for door_id, name in event_doors(event) if door_id)

    # API snapshots are newest first, including entries with equal timestamps.
    readings.reverse()
    readings.sort(key=lambda row: row[0])
    for timestamp, code, door_id, name in readings:
        states.setdefault(door_id, GuardDoorState()).apply_event(
            timestamp, code, name, door_id in auto_reset_doors, monitored=door_id in monitored,
        )

    for door_id, door in doors.items():
        status = sensor_status(door)
        if status:
            states.setdefault(door_id, GuardDoorState()).set_sensor(
                status, observed_at, door_id in auto_reset_doors, source="sensor",
            )

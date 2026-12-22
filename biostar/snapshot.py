"""Collect independent read-only views. A missing feed never looks like an empty one."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .api import BioStarError, SessionExpired
from .overview import event_type_names


@dataclass
class Snapshot:
    client: object
    devices: list | None
    events: list | None
    doors: list | None
    observed_at: datetime
    errors: dict[str, str]
    type_names: dict[int, str] | None = None
    more_events: bool = False
    requested_at: datetime | None = None


def read_snapshot(client, *, load_types=False):
    requested_at = datetime.now(timezone.utc)
    errors = {}

    def fetch(label, read):
        try:
            return read()
        except SessionExpired:
            raise
        except BioStarError as exc:
            errors[label] = str(exc)
            return None

    devices = fetch("Ierīces", client.list_devices)
    end = datetime.now(timezone.utc)
    journal = fetch("Notikumi", lambda: client.search_events(end - timedelta(hours=24), end))
    events, more = journal if journal is not None else (None, False)
    doors = fetch("Durvis", client.list_doors)
    if devices is None and events is None and doors is None:
        raise BioStarError(next(iter(errors.values())))
    observed = datetime.now(timezone.utc)
    names = None
    if load_types:
        # This optional catalogue may be unavailable to a monitoring-only account.
        try:
            names = event_type_names(client.list_event_types())
        except SessionExpired:
            raise
        except BioStarError:
            names = {}
    return Snapshot(client, devices, events, doors, observed, errors, names, more, requested_at)

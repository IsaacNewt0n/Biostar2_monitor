from datetime import datetime, timedelta, timezone

from .guard import CLOSED, FORCED, FORCED_CLEAR, HELD, HELD_CLEAR, OPENED


class DemoClient:
    def __init__(self):
        self.doors = {
            "1": {"id": "1", "name": "Galvenā ieeja", "sensor_status": "open", "siren_on": True},
            "2": {"id": "2", "name": "Darbnīca", "sensor_status": "open", "siren_on": True},
            "3": {"id": "3", "name": "Noliktava", "sensor_status": "closed", "siren_on": False},
        }
        self.started = datetime.now(timezone.utc)
        self.door_events = []
        for seconds, door_id, code in (
            (80, "3", CLOSED), (65, "2", OPENED), (20, "2", HELD),
            (11, "1", OPENED), (10, "1", FORCED),
        ):
            self.record_door_event(door_id, code, self.started - timedelta(seconds=seconds))

    def list_doors(self):
        return [door.copy() for door in self.doors.values()]

    def door(self, door_id):
        return self.doors[door_id]

    def door_command(self, door_id, command):
        door = self.doors[door_id]
        if command == "clear_alarm":
            door["siren_on"] = False
            now = datetime.now(timezone.utc)
            self.record_door_event(door_id, FORCED_CLEAR, now)
            self.record_door_event(door_id, HELD_CLEAR, now)
        else:
            door["locked"] = command == "lock"

    def record_door_event(self, door_id, code, timestamp):
        self.door_events.append({
            "datetime": timestamp.isoformat(),
            "door_id": {"id": door_id, "name": self.doors[door_id]["name"]},
            "event_type_id": {"code": str(code)},
        })

    def set_door_sensor(self, door_id, event):
        door = self.doors[door_id]
        status = "closed" if event == CLOSED else "open"
        now = datetime.now(timezone.utc)
        if status != door["sensor_status"]:
            door["sensor_status"] = status
            self.record_door_event(door_id, CLOSED if event == CLOSED else OPENED, now)
        if event == FORCED:
            door["siren_on"] = True
            self.record_door_event(door_id, FORCED, now)

    def snapshot(self):
        devices = [
            {"id": "11001", "name": "CoreStation • Galvenā ieeja", "status": "1"},
            {"id": "11002", "name": "BioEntry • Darbnīca", "status": "1"},
            {"id": "11003", "name": "FaceStation • Noliktava", "status": "0"},
        ]
        events = [
            {
                "datetime": (self.started - timedelta(minutes=3 + offset * 11)).isoformat(),
                "user_id": {"name": f"Demo lietotājs {offset // 2 + 1}"},
                "card_id": f"00042{offset:03d}" if offset % 3 != 2 else None,
                "device_id": devices[offset % 2],
                "door_id": [{"name": ("Galvenā ieeja", "Darbnīca")[offset % 2]}],
                "event_type_id": {"code": "20736"},
            }
            for offset in range(12)
        ]
        events.extend(reversed(self.door_events))
        return devices, sorted(events, key=lambda event: event["datetime"], reverse=True)[:200]

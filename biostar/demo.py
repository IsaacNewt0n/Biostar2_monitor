from datetime import datetime, timedelta, timezone

from .guard import CLOSED, FORCED, FORCED_CLEAR, HELD, HELD_CLEAR, OPENED


class DemoClient:
    def __init__(self):
        self.doors = {
            "1": {"id": "1", "name": "Galvenā ieeja", "sensor_status": "closed"},
            "2": {"id": "2", "name": "Darbnīca", "sensor_status": "open"},
            "3": {"id": "3", "name": "Noliktava"},
        }

    def list_doors(self):
        return list(self.doors.values())

    def door(self, door_id):
        return self.doors[door_id]

    def door_command(self, door_id, command):
        door = self.doors[door_id]
        if command == "clear_alarm":
            door["alarm"] = False
        else:
            door["locked"] = command == "lock"

    def snapshot(self):
        devices = [
            {"id": "11001", "name": "CoreStation • Galvenā ieeja", "status": "1"},
            {"id": "11002", "name": "BioEntry • Darbnīca", "status": "1"},
            {"id": "11003", "name": "FaceStation • Noliktava", "status": "0"},
        ]
        now = datetime.now(timezone.utc)
        events = [
            {
                "datetime": (now - timedelta(minutes=3 + offset * 11)).isoformat(),
                "user_id": {"name": f"Demo lietotājs {offset // 2 + 1}"},
                "card_id": f"00042{offset:03d}" if offset % 3 != 2 else None,
                "device_id": devices[offset % 2],
                "door_id": [{"name": ("Galvenā ieeja", "Darbnīca")[offset % 2]}],
                "event_type_id": {"code": "20736"},
            }
            for offset in range(12)
        ]
        for seconds, door_id, name, code in (
            (10, "1", "A korpuss / Galvenā ieeja", FORCED),
            (11, "1", "A korpuss / Galvenā ieeja", OPENED),
            (20, "2", "B korpuss / Darbnīca", HELD),
            (65, "2", "B korpuss / Darbnīca", OPENED),
            (80, "3", "B korpuss / Noliktava", CLOSED),
        ):
            events.append({
                "datetime": (now - timedelta(seconds=seconds)).isoformat(),
                "door_id": [{"id": door_id, "name": name}],
                "event_type_id": {"code": str(code)},
            })
        for door_id, code in (("1", FORCED_CLEAR), ("2", HELD_CLEAR)):
            if self.doors[door_id].get("alarm") is False:
                events.append({
                    "datetime": now.isoformat(),
                    "door_id": {"id": door_id},
                    "event_type_id": {"code": str(code)},
                })
        return devices, sorted(events, key=lambda event: event["datetime"], reverse=True)

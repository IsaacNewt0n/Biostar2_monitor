from datetime import datetime, timedelta, timezone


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
        return devices, [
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

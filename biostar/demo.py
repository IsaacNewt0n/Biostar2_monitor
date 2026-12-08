from datetime import datetime, timedelta, timezone


class DemoClient:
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

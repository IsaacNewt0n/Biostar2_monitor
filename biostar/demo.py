from datetime import datetime, timedelta, timezone

from .guard import CLOSED, FORCED, FORCED_ALARM, FORCED_CLEAR, HELD, HELD_CLEAR, OPENED, event_code, event_timestamp


class DemoClient:
    def __init__(self):
        self.doors = {
            "1": {"id": "1", "name": "Galvenā ieeja", "sensor_status": "open", "siren_on": True},
            "2": {"id": "2", "name": "Darbnīca", "sensor_status": "open", "siren_on": True},
            "3": {"id": "3", "name": "Noliktava", "sensor_status": "closed", "siren_on": False},
        }
        for door_id, door in self.doors.items():
            controller = {"id": f"1100{door_id}"}
            door["relay_output_id"] = {"device_id": controller, "relay_index": "0"}
            door["sensor_input_id"] = {"device_id": controller, "input_index": "0"}
            door["exit_button_input_id"] = {"device_id": controller, "input_index": "1"}
            door["trigger_actions"] = []
            door["open_timeout"] = "45"
        self.doors["2"].update(entry_device_id={"id": "21001"}, exit_device_id={"id": "21002"})
        self.started = datetime.now(timezone.utc)
        self.door_events = []
        for seconds, door_id, code in (
            (16 * 86400 + 4, "3", FORCED), (16 * 86400, "3", CLOSED),
            (2 * 86400 + 7, "2", FORCED_ALARM), (2 * 86400, "2", CLOSED),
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
            "device_id": self.devices()[int(door_id) - 1],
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
        now = datetime.now(timezone.utc)
        events, _ = self.search_events(now - timedelta(days=1), now)
        return self.devices(), events

    def list_devices(self):
        return self.devices()

    def list_event_types(self):
        return []

    @staticmethod
    def devices():
        return [
            {"id": "11001", "name": "CS-40 · Galvenā ieeja", "status": "1",
             "device_type_id": {"name": "CoreStation 40"}, "trigger_actions": [
                 {"output_device_id": {"id": "11001"}, "output_type": "6", "output_relay": "6"},
             ]},
            {"id": "11002", "name": "DM-20 · Darbnīca", "status": "1",
             "parent_device_id": {"id": "11001"}, "device_type_id": {"name": "DM-20"}, "trigger_actions": [],
             "slave_devices": [
                 {"id": "21001", "name": "(S) Darbnīca IN 0", "device_type_id": {"name": "Wiegand Reader"},
                  "wiegand_port": 0},
                 {"id": "21002", "name": "(S) Darbnīca OUT 1", "wiegand_port": 1},
             ],
             "wiegand_io": {"wiegand_buzzer": {"device_id": {"id": "11002"}, "output_index": "0"}}},
            {"id": "11003", "name": "DM-20 · Noliktava", "status": "0",
             "parent_device_id": {"id": "11001"}, "device_type_id": {"name": "DM-20"}, "trigger_actions": []},
        ]

    def search_events(self, start, end, *, limit=200, offset=0, event_codes=()):
        devices = self.devices()
        events = [
            {
                "datetime": (self.started - timedelta(minutes=3 + offset * 11)).isoformat(),
                "user_id": {"name": f"Demo lietotājs {offset // 2 + 1}"},
                "card_id": f"00042{offset:03d}" if offset % 3 != 2 else None,
                "device_id": devices[offset % 2],
                "door_id": [{"id": str(offset % 2 + 1), "name": ("Galvenā ieeja", "Darbnīca")[offset % 2]}],
                "event_type_id": {"code": "4102"},
            }
            for offset in range(12)
        ]
        events.extend(reversed(self.door_events))
        matching = [
            event for event in events
            if (not event_codes or event_code(event) in event_codes)
            and start <= event_timestamp(event) <= end
        ]
        matching.sort(key=lambda event: event["datetime"], reverse=True)
        return matching[offset:offset + limit], offset + limit < len(matching)

import unittest
from datetime import datetime, timedelta, timezone

from biostar.guard import CLOSED, FORCED, HELD, OPENED, GuardDoorSettings, update_door_states


class GuardStateTest(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.states = {}

    def event(self, door_id, code, seconds=0):
        return {
            "door_id": {"id": door_id},
            "event_type_id": {"code": str(code)},
            "datetime": (self.start + timedelta(seconds=seconds)).isoformat(),
        }

    def update(self, events=(), doors=None, seconds=0):
        update_door_states(self.states, events, doors or {}, self.start + timedelta(seconds=seconds))

    def test_deadlines_follow_each_opening_and_survive_shorter_event_snapshots(self):
        events = [self.event("2", OPENED, 1), self.event("1", OPENED)]
        self.update(events, seconds=3)
        first, second = self.states["1"], self.states["2"]
        self.update(events[:1], {"1": {"sensor_status": "open"}}, seconds=10)
        self.assertEqual(first.held_deadline(GuardDoorSettings(held_seconds=30)), self.start + timedelta(seconds=30))
        self.assertEqual(second.held_deadline(GuardDoorSettings(held_seconds=60)), self.start + timedelta(seconds=61))

    def test_current_sensor_and_closure_event_clear_only_their_own_door(self):
        events = [
            self.event("2", HELD, 10), self.event("1", FORCED, 1),
            self.event("2", OPENED), self.event("1", OPENED),
        ]
        self.update(events, {"1": {"sensor_status": "closed"}}, seconds=11)
        first, second = self.states["1"], self.states["2"]
        self.assertEqual(first.sensor, "closed")
        self.assertFalse(first.alarms)
        self.assertIn(HELD, second.alarms)
        self.update([self.event("2", CLOSED, 12), *events], seconds=13)
        self.assertEqual(second.sensor, "closed")
        self.assertFalse(second.alarms)
        self.assertIsNone(second.held_deadline(GuardDoorSettings()))

    def test_manual_reset_ignores_replayed_alarm_and_rearms_after_reopening(self):
        events = [self.event("1", FORCED, 1), self.event("1", OPENED)]
        self.update(events, seconds=2)
        first = self.states["1"]
        first.clear_alarms()
        self.update(events, seconds=3)
        self.assertFalse(first.alarms)
        self.assertIsNone(first.held_deadline(GuardDoorSettings()))

        self.update([self.event("1", OPENED, 5), self.event("1", CLOSED, 4), *events], seconds=6)
        self.assertEqual(first.held_deadline(GuardDoorSettings()), self.start + timedelta(seconds=50))

    def test_sensor_without_events_starts_countdown_on_first_open_reading(self):
        self.update(doors={"1": {"sensor_status": "open"}}, seconds=5)
        self.update(doors={"1": {"sensor_status": "open"}}, seconds=10)
        self.assertEqual(self.states["1"].held_deadline(GuardDoorSettings()), self.start + timedelta(seconds=50))


if __name__ == "__main__":
    unittest.main()

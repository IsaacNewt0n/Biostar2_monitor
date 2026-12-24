import unittest
from datetime import datetime, timedelta, timezone

from biostar.guard import (
    CLOSED, FORCED, FORCED_ALARM, FORCED_CLEAR, HELD, HELD_ALARM, MAX_AUTO_RESET_ATTEMPTS, OPENED,
    GuardDoorSettings, update_door_states,
)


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

    def update(self, events=(), doors=None, seconds=0, auto_reset_doors=frozenset()):
        update_door_states(
            self.states, events, doors or {}, self.start + timedelta(seconds=seconds), auto_reset_doors,
        )

    def test_short_forced_incident_survives_close_and_clear_only_while_monitored(self):
        events = [
            self.event("2", CLOSED, 4), self.event("1", FORCED_CLEAR, 4),
            self.event("1", CLOSED, 3), self.event("1", FORCED_ALARM, 2),
            self.event("1", FORCED, 1), self.event("2", FORCED, 1),
        ]
        update_door_states(self.states, events, {}, self.start + timedelta(seconds=5), monitored={"1"})
        first, second = self.states["1"], self.states["2"]
        self.assertFalse(first.alarms)
        self.assertTrue(first.needs_review)
        self.assertEqual(first.alerts, {FORCED: self.start + timedelta(seconds=1)})
        self.assertFalse(second.alerts)
        first.clear_alarms()
        self.assertTrue(first.needs_review)
        first.pending_forced = None
        update_door_states(self.states, events, {}, self.start + timedelta(seconds=6), monitored={"1", "2"})
        self.assertFalse(first.alerts)
        self.assertFalse(second.alerts)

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

    def test_alarm_report_preserves_notification_time_and_most_specific_biostar_evidence(self):
        self.update([self.event("1", OPENED)])
        state = self.states["1"]
        deadline = self.start + timedelta(seconds=30)
        state.start_alarm(HELD, deadline)
        self.assertEqual(state.reports[HELD].source, "Monitor taimeris")
        self.update([self.event("1", HELD, 40)])
        self.assertEqual(state.reports[HELD].source, "BioStar notikums · 21760")
        self.update([self.event("1", HELD, 42), self.event("1", HELD_ALARM, 41)])
        self.assertEqual(state.alarms, {HELD: deadline})
        self.assertEqual(state.reports[HELD].source, "BioStar trauksme · 22528")
        self.assertEqual(state.reports[HELD].timestamp, self.start + timedelta(seconds=41))
        self.update([self.event("1", CLOSED, 43)])
        self.assertFalse(state.alarms)
        self.assertEqual(state.reports[HELD].code, HELD_ALARM)
        self.update([self.event("1", OPENED, 44)])
        state.start_alarm(HELD, self.start + timedelta(seconds=74))
        self.assertIsNone(state.reports[HELD].code)

    def test_forced_report_after_reset_is_separate_from_the_next_incident(self):
        self.update([self.event("1", FORCED_ALARM, 2), self.event("1", FORCED, 1)])
        state = self.states["1"]
        self.assertEqual(state.reports[FORCED].source, "BioStar trauksme · 22016")
        state.clear_alarms()
        self.assertFalse(state.alarms)
        self.assertEqual(state.reports[FORCED].code, FORCED_ALARM)
        self.update([self.event("1", FORCED, 3)])
        self.assertEqual(state.reports[FORCED].source, "BioStar notikums · 21504")

    def test_auto_reset_applies_only_to_enabled_door_after_an_alarm_and_close(self):
        events = [
            self.event("1", CLOSED, 3), self.event("2", CLOSED, 3), self.event("3", CLOSED, 3),
            self.event("1", FORCED_CLEAR, 2), self.event("1", FORCED, 1), self.event("2", FORCED, 1),
            self.event("1", OPENED), self.event("2", OPENED), self.event("3", OPENED),
        ]
        self.update(events, seconds=3, auto_reset_doors={"1", "3"})
        first, second, third = (self.states[door_id] for door_id in ("1", "2", "3"))
        self.assertEqual(first.reset_attempts_left, MAX_AUTO_RESET_ATTEMPTS)
        self.assertFalse(first.alarms)
        self.assertEqual(second.reset_attempts_left, 0)
        self.assertEqual(third.reset_attempts_left, 0)

    def test_reset_attempts_are_preserved_on_replay_and_cancelled_when_reopened(self):
        events = [self.event("1", CLOSED, 2), self.event("1", FORCED, 1), self.event("1", OPENED)]
        self.update(events, seconds=2, auto_reset_doors={"1"})
        first = self.states["1"]
        first.reset_attempts_left -= 1
        self.update(events, {"1": {"sensor_status": "closed"}}, seconds=3, auto_reset_doors={"1"})
        self.assertEqual(first.reset_attempts_left, MAX_AUTO_RESET_ATTEMPTS - 1)

        self.update([self.event("1", OPENED, 4), *events], seconds=5, auto_reset_doors={"1"})
        self.assertEqual(first.reset_attempts_left, 0)

    def test_local_timer_needs_no_remote_reset_unless_biostar_also_reports_an_event(self):
        for door in ("391", "392"):
            self.update([self.event(door, OPENED)])
            self.states[door].start_alarm(HELD, self.start + timedelta(seconds=30))
        self.update([self.event("391", CLOSED, 45), self.event("392", CLOSED, 45),
                     self.event("392", HELD_ALARM, 40)], auto_reset_doors={"391", "392"})
        self.assertFalse(self.states["391"].alarms)
        self.assertEqual(self.states["391"].reset_attempts_left, 0)
        self.assertEqual(self.states["392"].reset_attempts_left, MAX_AUTO_RESET_ATTEMPTS)

    def test_manual_reset_prevents_an_extra_command_on_close(self):
        events = [self.event("1", FORCED, 1), self.event("1", OPENED)]
        self.update(events, seconds=2, auto_reset_doors={"1"})
        first = self.states["1"]
        first.clear_alarms()
        self.update(events, {"1": {"sensor_status": "closed"}}, seconds=3, auto_reset_doors={"1"})
        self.assertEqual(first.reset_attempts_left, 0)


if __name__ == "__main__":
    unittest.main()

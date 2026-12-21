import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from biostar.api import BioStarClient
from biostar.demo import DemoClient
from biostar.guard import CLOSED, FORCED, FORCED_ALARM, FORCED_CLEAR, FORCED_EVENT_LABELS, HELD, forced_door_events


class GuardHistoryTest(unittest.TestCase):
    def test_api_query_loads_forced_event_codes_without_reusing_the_live_snapshot_limit(self):
        client = BioStarClient.__new__(BioStarClient)
        event = {"event_type_id": {"code": str(FORCED)}}
        client._request = Mock(return_value=({"EventCollection": {"total": "3", "rows": [event]}}, None))
        end = datetime(2026, 12, 21, tzinfo=timezone.utc)
        start = end - timedelta(days=7)

        self.assertEqual(client.search_events(start, end, limit=1, offset=1, event_codes=FORCED_EVENT_LABELS),
                         ([event], True))
        client._request.assert_called_once_with("/api/events/search", {"Query": {
            "limit": 1,
            "offset": 1,
            "conditions": [
                {"column": "datetime", "operator": 3, "values": ["2026-12-14T00:00:00.000Z", "2026-12-21T00:00:00.000Z"]},
                {"column": "event_type_id", "operator": 2, "values": [str(FORCED), str(FORCED_ALARM)]},
            ],
            "orders": [{"column": "datetime", "descending": True}],
        }})

    def test_history_keeps_openings_and_alarm_events_and_skips_clear_and_held_events(self):
        events = [
            {"id": "1", "event_type_id": {"code": "0x5400"}, "door_id_list": [{"id": 3, "name": "Noliktava"}]},
            {"id": "2", "event_type_id": str(FORCED_ALARM), "door_id": [{"id": "3"}, 4]},
            {"id": "3", "event_type_id": FORCED_CLEAR, "door_id": "3"},
            {"id": "4", "event_type_id": CLOSED, "door_id": "3"},
            {"id": "5", "event_type_id": HELD, "door_id": "3"},
            {"id": "6", "event_type_id": FORCED},
        ]
        history = list(forced_door_events(dict(event, datetime="2026-12-20T05:30:00Z") for event in events))
        self.assertEqual(
            [(item.door_id, item.door_name, item.code) for item in history],
            [("3", "Noliktava", FORCED), ("3", "", FORCED_ALARM), ("4", "", FORCED_ALARM), ("", "", FORCED)],
        )

    def test_demo_records_remain_after_close_and_reset_across_pages(self):
        client = DemoClient()
        client.set_door_sensor("3", FORCED)
        client.set_door_sensor("3", CLOSED)
        client.door_command("3", "clear_alarm")
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=30)
        page1, more1 = client.search_events(start, end, limit=2, event_codes=FORCED_EVENT_LABELS)
        page2, more2 = client.search_events(start, end, limit=2, offset=2, event_codes=FORCED_EVENT_LABELS)
        self.assertTrue(more1)
        self.assertFalse(more2)
        self.assertEqual([item.door_id for item in forced_door_events(page1 + page2)], ["3", "1", "2", "3"])

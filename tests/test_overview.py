import unittest
from unittest.mock import Mock

from biostar.api import BioStarError, SessionExpired
from biostar.demo import DemoClient
from biostar.guard import CLOSED, FORCED, OPENED
from biostar.overview import event_row, event_type_names
from biostar.snapshot import read_snapshot


class OverviewTest(unittest.TestCase):
    def test_journal_preserves_code_and_card_including_leading_zeros_and_indexes_ids(self):
        event = {
            "event_type_id": {"code": "0x1006"}, "card_id": {"card_id": "00042"},
            "user_id": {"name": "Testa lietotājs", "user_id": "12345"},
            "door_id_list": [{"id": 3}, {"id": 2, "name": "Darbnīca"}],
            "device_id": {"id": 11001, "name": "Lasītājs"},
        }
        cells, tone, group, text = event_row(event, {"3": "Noliktava"}, {})
        self.assertEqual((tone, group), ("ok", "auth"))
        self.assertEqual(cells[2:], ("00042", "Lasītājs", "Noliktava, Darbnīca", "0x1006", "Verifikācija veiksmīga"))
        self.assertIn("12345", text)
        self.assertIn("11001", text)

    def test_locked_opened_forced_and_denied_are_separate(self):
        for code, label, group in (
            (0x5100, "Durvis bloķētas", "doors"), (CLOSED, "Durvis aizvērtas", "doors"),
            (OPENED, "Durvis atvērtas", "doors"), (FORCED, "Neatļauta atvēršana", "doors"),
            (0x1901, "Piekļuve liegta", "auth"),
        ):
            with self.subTest(code=code):
                cells, _, actual_group, _ = event_row({"event_type_id": code}, {}, {})
                self.assertEqual((cells[6], actual_group), (label, group))

    def test_optional_catalogue_resolves_unknown_codes_without_affecting_alarm_labels(self):
        names = event_type_names([{"code": "123", "name": "Local event"}, {"code": "bad", "name": "?"}])
        self.assertEqual(names, {123: "Local event"})
        self.assertEqual(event_row({"event_type_id": 123}, {}, names)[0][6], "Local event")
        self.assertEqual(event_row({"event_type_id": 456}, {}, names)[0][6], "Cits notikums")
        self.assertEqual(event_row({"event_type_id": FORCED}, {}, {FORCED: "Other"})[0][6], "Neatļauta atvēršana")
        self.assertEqual(event_row({}, {}, {})[0][5], "—")

    def test_catalogue_requested_only_at_sign_in_and_optional(self):
        client = DemoClient()
        client.list_event_types = Mock(side_effect=BioStarError("Test"))
        snapshot = read_snapshot(client, load_types=True)
        self.assertEqual(snapshot.type_names, {})
        self.assertTrue(snapshot.events)
        self.assertFalse(snapshot.errors)
        self.assertIsNone(read_snapshot(client).type_names)
        client.list_event_types.assert_called_once_with()

    def test_partial_failures_keep_other_feeds_and_an_empty_feed_is_not_an_error(self):
        client = DemoClient()
        client.list_devices = Mock(side_effect=BioStarError("Nav tiesību"))
        client.list_doors = Mock(return_value=[])
        snapshot = read_snapshot(client)
        self.assertIsNone(snapshot.devices)
        self.assertTrue(snapshot.events)
        self.assertEqual(snapshot.doors, [])
        self.assertEqual(snapshot.errors, {"Ierīces": "Nav tiesību"})
        client.list_doors = client.search_events = client.list_devices
        with self.assertRaises(BioStarError):
            read_snapshot(client)

    def test_session_expiration_invalidates_the_whole_snapshot(self):
        for name in ("list_devices", "list_doors", "search_events", "list_event_types"):
            with self.subTest(name=name), self.assertRaises(SessionExpired):
                client = DemoClient()
                setattr(client, name, Mock(side_effect=SessionExpired()))
                read_snapshot(client, load_types=True)

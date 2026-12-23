import json
import unittest
from datetime import datetime, timedelta, timezone
from http.client import IncompleteRead
from io import BytesIO
from unittest.mock import Mock, call
from urllib.error import HTTPError

from biostar.api import BioStarClient, BioStarError, RequestRejected, SessionExpired


def reply(body):
    response = BytesIO(json.dumps(body).encode())
    response.headers = {}
    return response


class BioStarClientTest(unittest.TestCase):
    def setUp(self):
        self.client = BioStarClient.__new__(BioStarClient)
        self.client.address = "https://biostar.example"
        self.client.session = "test-session"
        self.client.opener = Mock()
        self.open = self.client.opener.open

    def test_device_pages_follow_reported_total_even_if_server_limits_page_size(self):
        self.client._request = Mock(side_effect=[
            ({"DeviceCollection": {"total": "3", "rows": [{"id": 8}, {"id": 9}]}}, None),
            ({"DeviceCollection": {"rows": [{"id": "10"}]}}, None),
            ({"EventCollection": {"total": "0"}}, None),
        ])
        self.assertEqual(self.client.snapshot(), ([{"id": 8}, {"id": 9}, {"id": "10"}], []))
        self.assertEqual(self.client._request.call_args_list[:2], [
            call("/api/devices?limit=200&offset=0"),
            call("/api/devices?limit=200&offset=2"),
        ])

    def test_door_pages_without_total(self):
        rows = [{"id": index} for index in range(200)]
        self.client._request = Mock(side_effect=[
            ({"DoorCollection": {"rows": rows}}, None),
            ({"DoorCollection": {"rows": [{"id": "200"}]}}, None),
        ])
        self.assertEqual(self.client.list_doors(), rows + [{"id": "200"}])
        self.client._request.assert_called_with("/api/doors?limit=200&offset=200")

    def test_invalid_or_repeated_door_rows_fail_instead_of_truncating_or_looping(self):
        for rows in ([], [{}], [{"id": True}], [{"id": " "}], [{"id": "x"}],
                     [{"id": "1"}], [{"id": 2}, {"id": "2"}]):
            with self.subTest(rows=rows), self.assertRaises(BioStarError):
                self.client._request = Mock(side_effect=[
                    ({"DoorCollection": {"total": 3, "rows": [{"id": 1}]}}, None),
                    ({"DoorCollection": {"rows": rows}}, None),
                ])
                self.client.list_doors()

    def test_event_type_catalogue(self):
        rows = [{"code": "21504", "name": "Forced Open"}]
        self.client._request = Mock(return_value=({"EventTypeCollection": {"rows": rows}}, None))
        self.assertEqual(self.client.list_event_types(), rows)
        self.client._request.assert_called_once_with("/api/event_types?setting_all=true")

    def test_event_search_normalizes_utc_offsets_and_naive_utc_values(self):
        self.client._request = Mock(return_value=({"EventCollection": {"rows": []}}, None))
        start = datetime(2026, 1, 1, 1, tzinfo=timezone(timedelta(hours=2)))
        self.client.search_events(start, datetime(2026, 1, 1, 3))
        query = self.client._request.call_args.args[1]["Query"]
        self.assertEqual(query["conditions"][0]["values"],
                         ["2025-12-31T23:00:00.000Z", "2026-01-01T03:00:00.000Z"])

    def test_command_preserves_path_and_session_and_accepts_zero_number_or_string(self):
        for code in (0, "0"):
            self.open.return_value = reply({"Response": {"code": code}})
            self.client.door_command("1", "clear_alarm")
            request = self.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://biostar.example/api/doors/1/clear_alarm")
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.get_header("Bs-session-id"), "test-session")
            self.assertEqual(json.loads(request.data), {})

    @staticmethod
    def unsupported():
        return HTTPError("", 400, "", {}, reply({"Response": {"message": "Request is not supported"}}))

    def test_door_391_unsupported_clear_uses_one_door_collection(self):
        self.open.side_effect = [self.unsupported(), reply({
            "Response": {"code": 0}, "DoorResponse": {"rows": [{"id": "391", "code": "0"}]},
        })]
        self.client.door_command("391", "clear_alarm")
        first, second = [entry.args[0] for entry in self.open.call_args_list]
        self.assertTrue(first.full_url.endswith("/api/doors/391/clear_alarm"))
        self.assertEqual(second.full_url, "https://biostar.example/api/doors/clear_alarm")
        self.assertEqual(second.get_method(), "POST")
        self.assertEqual(second.get_header("Bs-session-id"), "test-session")
        self.assertEqual(json.loads(second.data), {"DoorCollection": {"rows": [{"id": 391}]}})

    def test_fallback_requires_explicit_target_success(self):
        for rows in (None, [], [{"id": 391, "code": 9}], [{"id": 390, "code": 0}],
                     [{"id": 391, "code": 0}, {"id": 392, "code": 0}]):
            body = {"Response": {"code": 0}}
            if rows is not None:
                body["DoorResponse"] = {"rows": rows}
            self.open.side_effect = [self.unsupported(), reply(body)]
            with self.subTest(rows=rows), self.assertRaises(RequestRejected):
                self.client.door_command("391", "clear_alarm")

    def test_no_fallback_for_unrelated_errors_or_other_commands(self):
        for command, error in (("lock", self.unsupported()), ("unlock", self.unsupported()),
                               ("clear_alarm", HTTPError("", 400, "", {}, BytesIO(b"{}"))),
                               ("clear_alarm", HTTPError("", 403, "", {}, BytesIO(b"{}"))),
                               ("clear_alarm", TimeoutError())):
            self.open.reset_mock()
            self.open.side_effect = [error]
            with self.assertRaises(BioStarError):
                self.client.door_command("391", command)
            self.open.assert_called_once()

    def test_session_expiration_during_fallback(self):
        self.open.side_effect = [self.unsupported(), HTTPError("", 401, "", {}, BytesIO(b""))]
        with self.assertRaises(SessionExpired):
            self.client.door_command("391", "clear_alarm")

    def test_http_success_with_invalid_or_failed_result_does_not_confirm_command(self):
        for body in ({}, {"Response": None}, {"Response": {}}, {"Response": {"code": False}},
                     {"Response": {"code": "3"}}, {"Response": {"code": "0", "status": "fail"}}):
            with self.subTest(body=body), self.assertRaises(BioStarError):
                self.open.return_value = reply(body)
                self.client.door_command("1", "clear_alarm")

    def test_401_only_expires_an_authenticated_session(self):
        self.open.side_effect = HTTPError("", 401, "", {}, BytesIO(b""))
        with self.assertRaises(SessionExpired):
            self.client.list_doors()
        self.client.session = None
        self.open.side_effect = HTTPError("", 401, "", {}, BytesIO(b""))
        with self.assertRaisesRegex(BioStarError, "lietotājvārdu"):
            self.client.login("user", "dummy")

    def test_expired_session_in_http_error_or_api_error(self):
        error = {"Response": {"code": "1", "message": "Login  required"}}
        self.open.side_effect = [HTTPError("", 400, "", {}, reply(error)), reply(error)]
        for _ in range(2):
            with self.assertRaises(SessionExpired):
                self.client.list_devices()

    def test_truncated_response_or_non_json_error_becomes_api_error(self):
        self.open.side_effect = [IncompleteRead(b"data"), HTTPError("", 403, "", {}, BytesIO(b"<html>"))]
        with self.assertRaises(BioStarError):
            self.client.list_devices()
        with self.assertRaisesRegex(BioStarError, "HTTP 403"):
            self.client.list_devices()

    def test_explicit_door_result_must_match_even_after_overall_success(self):
        for row in ({"id": 5, "code": "1004"}, {"id": 9, "code": 0}, {"id": "5"}):
            with self.subTest(row=row), self.assertRaises(BioStarError):
                self.open.return_value = reply({"Response": {"code": 0}, "DoorResponse": {"rows": [row]}})
                self.client.door_command("5", "unlock")
        self.open.return_value = reply({"DoorResponse": {"rows": [{"id": 5, "code": "0"}]}})
        self.client.door_command("5", "unlock")

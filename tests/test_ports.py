import unittest
from threading import Event
from unittest.mock import Mock

from biostar.api import BioStarClient, BioStarError
from biostar.demo import DemoClient
from biostar.ports import Port, PortCatalog, device_model, read_ports


class PortsTest(unittest.TestCase):
    def test_connections_do_not_count_the_lock_or_another_door_or_device_rule_as_an_output(self):
        catalog = read_ports(DemoClient(), Event())
        before = catalog.occupied.copy()
        door = {
            "id": "2", "open_duration": "5", "open_timeout": "60",
            "relay_output_id": {"device_id": {"id": 11002}, "relay_index": 0},
            "sensor_input_id": {"device_id": "11002", "input_index": "3"},
            "trigger_actions": {"total": 3, "rows": [
                {"output_type": "6", "output_device_id": 11002, "output_relay": "5"},
                {"output_type": "7", "output_device_id": {"id": "11002"}, "output_index": 1},
                {"output_type": "relay", "output_device_id": 11001, "output_relay": "1"},
            ]},
        }
        data = catalog.door_connections(door)
        self.assertEqual(data.timeout, 60)
        self.assertEqual(data.lock, Port("11002", "RLY", 0))
        self.assertEqual(data.sensor, Port("11002", "IN", 3))
        self.assertTrue(data.actions_reported)
        self.assertEqual(data.outputs, {Port("11002", "OUT", 1), Port("11001", "RLY", 1)})
        self.assertEqual(catalog.occupied, before)

    def test_missing_and_partial_action_data_are_not_presented_as_an_empty_list(self):
        catalog = read_ports(DemoClient(), Event())
        for value in (None, {}, "", "invalid", {"rows": [], "total": 1}, [{}], [{"output_type": "6"}],
                      [{"output_type": "relay", "output_device_id": "999", "output_relay": 1}]):
            with self.subTest(value=value):
                data = catalog.door_connections({"id": 1, "open_duration": "12", "trigger_actions": value})
                self.assertFalse(data.actions_reported)
                self.assertIsNone(data.timeout)
        self.assertIsNone(catalog.door_connections({"open_timeout": {"id": 123}}).timeout)
        for empty in ([], {"total": "0", "rows": None}):
            self.assertTrue(catalog.door_connections({"trigger_actions": empty}).actions_reported)

    def test_device_models_and_physical_count(self):
        for name, counts in (
            ("DM20", (8, 6, 4, 0)), ("CS-40", (8, 8, 4, 2)), ("CoreStation 20", (6, 6, 4, 3)),
            ("OM-120", (0, 0, 12, 2)), ("IM-120", (12, 0, 2, 2)), ("SIO2", (2, 0, 1, 0)),
            ("AY-12K", (0, 0, 0, 0)), ("BioEntry W2", (2, 0, 1, 0)), ("BioStation 3", (3, 0, 1, 0)),
        ):
            with self.subTest(model=name):
                m = device_model({"device_type_id": {"type_name": name}})
                self.assertEqual((m.inputs, m.outputs, m.relays, m.aux), counts)
        self.assertIsNone(device_model({"name": "Patvaļīgs DM20 nosaukums", "device_type_id": {"id": 7}}))
        self.assertIsNone(device_model({"name": "DM20", "model": "Unknown"}))

    def test_separate_devices_submodules_and_shared_sdk_relay_indices(self):
        devices = [{
            "id": 8, "version": {"product_name": "CoreStation 40"},
            "slave_devices": [{"id": "9", "device_type_id": {"name": "DM-20"}}],
            "trigger_actions": [
                {"output_type": "6", "output_relay": "5", "output_device_id": {"id": 9}},
                {"output_type": 10, "output_relay": 0, "output_device_id": {"id": 9}},
            ],
        }, {"id": 10, "model": "OM120"}]
        doors = [{"id": 3, "name": "Vārti", "relay_output_id": {"device_id": {"id": 8}, "relay_index": 0}}]
        catalog = PortCatalog.from_rows(devices, doors)
        self.assertEqual(len(list(catalog.devices["9"].ports())), 10)
        self.assertIn("Vārti", catalog.reason(Port("8", "RLY", 0)))
        self.assertIn("Darbība", catalog.reason(Port("9", "OUT", 1)))
        self.assertFalse(catalog.reason(Port("8", "OUT", 1)))
        self.assertFalse(catalog.reason(Port("9", "RLY", 0)))
        self.assertFalse(catalog.reason(Port("10", "RLY", 5)))
        self.assertTrue(catalog.reason(Port("10", "OUT", 1)))
        self.assertTrue(catalog.reason(Port("9", "IN", 1)))
        self.assertTrue(catalog.reason(Port("9", "OUT", 6)))

    def test_door_wiegand_and_trigger_reservations_in_demo(self):
        catalog = read_ports(DemoClient(), Event())
        for port, kind in ((Port("11002", "OUT", 0), "Wiegand"), (Port("11001", "OUT", 2), "Darbība"),
                           (Port("11001", "IN", 0), "Sensors"), (Port("11003", "IN", 1), "Izejas poga"),
                           (Port("11002", "RLY", 0), "Slēdzene")):
            self.assertIn(kind, catalog.occupied[port])

    def test_read_missing_detail_only_and_cancel(self):
        client = Mock()
        client.list_doors.return_value = [{"id": 2}]
        client.list_devices.return_value = [{"id": 1, "model": "CS40"}]
        client.door.return_value = {"id": "2", "relay_output_id": {"device_id": 1, "relay_index": 3}}
        client.device.return_value = {"id": "1", "trigger_actions": {"total": 0, "rows": None}}
        catalog = read_ports(client, Event())
        self.assertIn(Port("1", "RLY", 3), catalog.occupied)
        self.assertFalse(catalog.reason(Port("1", "RLY", 2)))
        client.device.assert_called_once_with("1")
        client.door.assert_called_once_with("2")
        cancel = Event()
        cancel.set()
        self.assertIsNone(read_ports(client, cancel))
        client.device.assert_called_once()
        client.door.return_value = {"id": "8"}
        with self.assertRaises(BioStarError):
            read_ports(client, Event())

    def test_no_port_for_unknown_conflicting_or_malformed_config(self):
        port = Port("1", "OUT", 1)
        device = {"id": 1, "model": "DM20"}
        for rows, doors in (
            ([{"id": 1, "name": "Unknown"}], []),
            ([device, {"id": 1, "model": "CS40"}], []),
            ([device], [{"id": 5, "relay_output_id": {"device_id": {"id": 1}, "relay_index": "invalid"}}]),
            ([device], None),
            ([{**device, "trigger_actions": [{"output_type": 6, "output_relay": 5}]}], []),
            ([{**device, "trigger_actions": {"total": 2, "rows": []}}], []),
            ([{**device, "trigger_actions": {"rows": "invalid"}}], []),
        ):
            self.assertTrue(PortCatalog.from_rows(rows, doors).reason(port))

    def test_incomplete_or_missing_parent_blocks_both_flat_and_nested_modules(self):
        client = Mock()
        client.list_doors.return_value = []
        controller = {"id": 8, "model": "CS40", "slave_devices": [{"id": 10, "model": "DM20"}]}
        slave = {"id": 9, "model": "DM20", "parent_device_id": {"id": "8"}}
        client.list_devices.return_value = [slave]
        self.assertTrue(read_ports(client, Event()).reason(Port("9", "OUT", 1)))
        client.list_devices.return_value = [controller, slave]
        client.device.return_value = {"id": 8, "trigger_actions": None}
        result = read_ports(client, Event())
        for device_id in ("8", "9", "10"):
            self.assertTrue(result.reason(Port(device_id, "OUT", 1)))
        client.device.return_value = {"id": 8, "trigger_actions": []}
        result = read_ports(client, Event())
        self.assertFalse(result.reason(Port("9", "OUT", 1)))
        self.assertFalse(result.reason(Port("10", "OUT", 1)))

    def test_abbreviated_poll_keeps_detail_model_and_door_actions_until_rechecked(self):
        client = Mock()
        devices = [{"id": 1, "name": "Controller"}]
        doors = [{"id": 2, "relay_output_id": {"device_id": 1, "relay_index": 0}}]
        client.list_devices.return_value = devices
        client.list_doors.return_value = doors
        client.device.return_value = {"id": 1, "model": "CS40", "trigger_actions": []}
        client.door.return_value = {"id": 2, "trigger_actions": [
            {"output_type": 6, "output_relay": 5, "output_device_id": 1}
        ]}
        checked = read_ports(client, Event())
        polled = PortCatalog.from_rows(devices, doors, checked=checked)
        self.assertIn("Durvju darbība", polled.reason(Port("1", "OUT", 1)))
        self.assertFalse(polled.reason(Port("1", "OUT", 2)))
        self.assertTrue(PortCatalog.from_rows([], doors, checked=checked).reason(Port("1", "OUT", 2)))
        client.door.return_value = {"id": 2, "trigger_actions": []}
        self.assertFalse(read_ports(client, Event()).reason(Port("1", "OUT", 1)))

    def test_api_details_validate_id_and_never_send_a_control_command(self):
        client = BioStarClient.__new__(BioStarClient)
        client._request = Mock(return_value=({"Device": {"id": 23}}, None))
        self.assertEqual(client.device("23"), {"id": 23})
        client._request.assert_called_once_with("/api/devices/23")
        with self.assertRaises(BioStarError):
            client.device("2/invalid")
        with self.assertRaises(BioStarError):
            client.device("24")

    def test_virtual_reader_names_and_explicit_door_direction(self):
        rows = [{"id": 8, "model": "DM20"},
                {"id": 9, "name": "(S) 58.RK   Vārti IN  0 (9)", "parent_device_id": {"id": 8}},
                {"id": 10, "name": "(S) 58.RK Vārti OUT 1"},
                {"id": 11, "name": "Vārti OUT 1"},
                {"id": 12, "model": "CS40", "name": "(S) Vārti IN 0"}]
        catalog = PortCatalog.from_rows(rows, [{"id": 4, "name": "Vārti", "exit_device_id": {"id": 9}}])
        self.assertEqual(set(catalog.readers), {"9", "10"})
        self.assertEqual(catalog.parents["9"], "8")
        self.assertIn("W0 (pēc nosaukuma) · Izeja · Vārti", catalog.readers["9"])
        self.assertIn("W1 (pēc nosaukuma) · Izeja", catalog.readers["10"])
        self.assertFalse(list(catalog.devices["9"].ports()))

import unittest
from threading import Event
from unittest.mock import Mock

from biostar.ports import Port, PortCatalog, WIEGAND, device_model, read_ports


MODULE = 740001234
ENTRY = MODULE + (1 << 30)
EXIT = MODULE + (2 << 30)
SIGNED_EXIT = EXIT - (1 << 32)


class WiegandTest(unittest.TestCase):
    def test_variant_names_without_device_metadata(self):
        for name in (
            f"(S) A.2   Vārti IN  0 ({ENTRY})",
            f"( S ) A.2 Vārti IN0 ( {ENTRY} )",
            f"[s] A.2 Vārti In-0 ({ENTRY})",
            f"A.2 Vārti IN 0 ({ENTRY})",
            "(S)A.2 Vārti IN\u00a00\u200b",
        ):
            with self.subTest(name=name):
                catalog = PortCatalog.from_rows([{"id": ENTRY, "name": name, "device_type_id": {"id": 123}}], [])
                self.assertIn("W0 (pēc nosaukuma) · Ieeja", catalog.readers[str(ENTRY)])
                self.assertNotIn(str(ENTRY), catalog.parents)
        catalog = PortCatalog.from_rows([{"id": EXIT, "name": f"(S) Vārti OUT1 ({SIGNED_EXIT})"}], [])
        self.assertIn("W1 (pēc nosaukuma) · Izeja", catalog.readers[str(EXIT)])
        self.assertEqual(catalog.devices[str(EXIT)].display_name, "Vārti OUT1")

    def test_cross_reference_unsigned_signed_nested_and_door_only(self):
        devices = [{"id": MODULE, "model": "DM-20", "slave_devices": {"rows": [
            {"id": SIGNED_EXIT, "name": "Lasītājs B"},
        ]}}, {"id": str(EXIT), "status": 1}]
        doors = [{"id": 50, "name": "Sānu vārti", "entry_device_id": {"id": ENTRY, "name": "Lasītājs A"},
                  "exit_device_id": {"id": SIGNED_EXIT}}]
        catalog = PortCatalog.from_rows(devices, doors)
        self.assertEqual(len(catalog.devices), 3)
        self.assertEqual(catalog.readers[str(ENTRY)], "W0 (pēc ID) · Ieeja · Sānu vārti")
        self.assertEqual(catalog.readers[str(EXIT)], "W1 (pēc ID) · Izeja · Sānu vārti")
        self.assertEqual(catalog.statuses[str(EXIT)], "1")
        self.assertEqual(catalog.devices[str(EXIT)].name, "Lasītājs B")
        self.assertEqual(catalog.parents, {str(ENTRY): str(MODULE), str(EXIT): str(MODULE)})
        self.assertTrue(catalog.reader_info[str(ENTRY)].inferred_parent)
        self.assertFalse(catalog.reader_info[str(EXIT)].inferred_parent)

    def test_typed_device_and_door_override_name_and_id_hints(self):
        devices = [{"id": MODULE, "model": "DM20"}, {"id": 89, "model": "CS40"},
                   {"id": ENTRY, "name": "(S) Vārti IN 0", "parent_device_id": {"id": 89},
                    "wiegand_io": {"port_index": "2"}}]
        doors = [{"id": 3, "name": "Vārti", "exit_device_id": ENTRY}]
        catalog = PortCatalog.from_rows(devices, doors)
        self.assertEqual(catalog.readers[str(ENTRY)], "W2 · Izeja · Vārti")
        self.assertEqual(catalog.parents[str(ENTRY)], "89")
        self.assertTrue(catalog.reason(Port(str(ENTRY), "OUT", 1)))

    def test_abbreviated_poll_keeps_verified_type_port_and_parent(self):
        full = [{"id": 9, "model": "DM20", "wiegand_readers": {"rows": [
            {"id": 100, "name": "A", "wiegand_port": 0}
        ]}}]
        checked = PortCatalog.from_rows(full, [])
        short = [{"id": 9, "model": "DM20"}, {"id": 100, "name": "A"}]
        polled = PortCatalog.from_rows(short, [{"id": 5, "entry_device_id": 100}], checked=checked)
        self.assertEqual(polled.readers["100"], "W0 · Ieeja · 5")
        self.assertEqual(polled.parents["100"], "9")
        removed = PortCatalog.from_rows(short[:1], [], checked=checked)
        self.assertNotIn("100", removed.readers)

    def test_device_type_in_door_skips_reader_detail_request(self):
        client = Mock()
        client.list_devices.return_value = [{"id": 7, "name": "A"}]
        client.list_doors.return_value = [{
            "id": 42, "relay_output_id": None, "trigger_actions": [],
            "entry_device_id": {"id": 7, "device_type": {"name": "Wiegand Card Reader"}},
            "exit_device_id": {"id": 8, "device_type_id": {"type_name": "Wiegand_Reader"}, "wiegand_port": "W1"},
        }]
        catalog = read_ports(client, Event())
        client.device.assert_not_called()
        self.assertEqual(catalog.readers["7"], "Ports nav zināms · Ieeja · 42")
        self.assertEqual(catalog.readers["8"], "W1 · Izeja · 42")
        self.assertFalse(catalog.unavailable)

    def test_capability_or_large_id_does_not_make_an_unknown_device_a_reader(self):
        for row in ({"wiegand": {"wiegand_inputs": [{"id": 2}]}},
                    {"card": {"use_wiegand": True}, "is_wiegand_reader": "false"},
                    {"id": 7, "name": "Vārti OUT 1"}, {"name": "Wiegand formāts"}):
            self.assertIsNone(device_model(row))
        rows = [{"id": MODULE, "model": "DM20", "name": "(S) Vārti IN 0", "wiegand_port": 1},
                {"id": ENTRY, "name": "Cita ierīce"}, {"id": 4, "name": "(S) OUT 1", "model": "XPass 2"}]
        catalog = PortCatalog.from_rows(rows, [{"id": 6, "entry_device_id": 4}])
        self.assertFalse(catalog.readers)
        self.assertEqual(catalog.devices[str(MODULE)].model.name, "DM-20")
        self.assertEqual(catalog.devices["4"].model.name, "XPass 2")
        self.assertNotEqual(catalog.devices[str(ENTRY)].model, WIEGAND)

    def test_controller_output_stays_reserved_when_wiegand_io_uses_it(self):
        module = {"id": MODULE, "model": "DM20", "parent_device_id": 8, "wiegand_io": {
            "wiegand_buzzer": {"device_id": MODULE, "output_index": "0"}
        }}
        reader = {"id": SIGNED_EXIT, "parent_device_id": MODULE, "wiegand_io": {
            "wiegand_leds": [{"device_id": {"id": MODULE}, "output_index": "1"}]
        }}
        catalog = PortCatalog.from_rows([{"id": 8, "model": "CS40"}, module, reader], [])
        self.assertEqual(list(catalog.readers), [str(EXIT)])
        self.assertIn("Wiegand skaņa", catalog.reason(Port(str(MODULE), "OUT", 0)))
        self.assertIn("Wiegand LED", catalog.reason(Port(str(MODULE), "OUT", 1)))
        self.assertEqual(catalog.reason(Port(str(MODULE), "OUT", 2)), "")

    def test_id_pair_detects_two_readers_without_assigning_entry_or_exit(self):
        rows = [{"id": MODULE, "model": "DM20"}, {"id": ENTRY}, {"id": SIGNED_EXIT}]
        catalog = PortCatalog.from_rows(rows, [])
        self.assertEqual(catalog.readers[str(ENTRY)], "W0 (pēc ID) · Durvis nav zināmas")
        self.assertEqual(catalog.readers[str(EXIT)], "W1 (pēc ID) · Durvis nav zināmas")
        self.assertFalse(PortCatalog.from_rows(rows[1:], []).readers)

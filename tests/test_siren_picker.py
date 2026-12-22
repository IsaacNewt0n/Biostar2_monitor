import os
import unittest
from time import monotonic
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from biostar.api import BioStarError
from biostar.demo import DemoClient
from biostar.guard import GuardDoorSettings
from biostar.guard_selection import GuardSelection
from biostar.ports import Port, PortCatalog
from biostar.theme import STYLE


class SirenPickerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.demo = DemoClient()
        self.demo.door_command = Mock()
        self.names = {key: door["name"] for key, door in self.demo.doors.items()}
        self.original = {"1": GuardDoorSettings(siren_port=Port("11001", "OUT", 1))}
        self.dialog = GuardSelection(self.names, None, self.original, client=self.demo,
                                     catalog=PortCatalog.from_rows(self.demo.devices(), self.demo.list_doors()))
        self.picker = self.dialog.picker
        self.dialog.show()
        self.wait()
        self.dialog.search.setText("Darbnīca")

    def wait(self):
        deadline = monotonic() + 4
        while self.dialog.job:
            self.assertLess(monotonic(), deadline)
            QTest.qWait(10)

    def tearDown(self):
        self.dialog.reject()
        self.dialog.deleteLater()
        self.app.processEvents()
        self.demo.door_command.assert_not_called()

    def select_device(self, device_id):
        self.picker.device.setCurrentIndex(self.picker.device.findData(device_id))

    def item(self, label):
        combo = self.picker.output
        return next(combo.model().item(i) for i in range(combo.count()) if combo.itemData(i).label == label)

    def test_device_specific_noneditable_choices_and_disabled_busy_ports(self):
        self.assertFalse(self.picker.output.isEditable())
        self.assertFalse(self.picker.device.isEditable())
        self.assertEqual(self.picker.device.findData("21001"), -1)
        self.assertEqual(self.picker.device.currentData(), "11002")
        self.assertEqual(self.picker.output.count(), 10)
        self.assertTrue(self.item("OUT1").isEnabled())
        self.assertFalse(self.item("OUT0").isEnabled())
        self.assertFalse(self.item("RLY0").isEnabled())
        self.select_device("11001")
        self.assertEqual(self.picker.output.count(), 12)
        self.assertFalse(self.item("OUT2").isEnabled())
        self.assertFalse(self.item("OUT1").isEnabled())
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.assertIsNone(self.picker.chosen)
        self.assertTrue(self.item("OUT7").isEnabled())

    def test_unsaved_assignment_hidden_owner_release_and_cancel(self):
        self.picker.output.setCurrentIndex(self.item("RLY1").row())
        self.assertEqual(self.picker.chosen, Port("11002", "RLY", 1))
        self.dialog.list.currentItem().setCheckState(Qt.CheckState.Unchecked)
        self.dialog.search.setText("Noliktava")
        self.select_device("11002")
        self.assertFalse(self.item("RLY1").isEnabled())
        self.dialog.search.setText("Darbnīca")
        self.assertEqual(self.picker.output.currentText(), "RLY1")
        self.picker.remove.click()
        self.dialog.search.setText("Noliktava")
        self.select_device("11002")
        self.assertTrue(self.item("RLY1").isEnabled())
        self.dialog.reject()
        self.assertEqual(list(self.original), ["1"])

    def test_same_number_on_another_device_is_allowed_and_restored(self):
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.dialog.held_seconds.setValue(60)
        self.dialog.reset_on_close.setChecked(True)
        self.dialog.apply.click()
        self.wait()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)
        saved = self.dialog.settings["2"]
        self.assertEqual(saved.siren_port, Port("11002", "OUT", 1))
        self.assertEqual(saved.held_seconds, 60)
        self.assertTrue(saved.reset_on_close)
        self.assertEqual(self.dialog.settings["1"].siren_port, self.original["1"].siren_port)

    def test_new_reservation_while_settings_open_blocks_save(self):
        self.picker.output.setCurrentIndex(self.item("RLY2").row())
        self.demo.doors["3"]["relay_output_id"] = {"device_id": {"id": 11002}, "relay_index": 2}
        self.dialog.apply.click()
        self.wait()
        self.assertTrue(self.dialog.isVisible())
        self.assertIn("Slēdzene", self.dialog.count.text())
        self.assertFalse(self.item("RLY2").isEnabled())
        self.picker.output.setCurrentIndex(self.item("RLY3").row())
        self.dialog.apply.click()
        self.wait()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(self.dialog.settings["2"].siren_port, Port("11002", "RLY", 3))

    def test_no_assignment_if_refresh_fails(self):
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.demo.list_devices = Mock(side_effect=BioStarError("Nav tiesību"))
        self.dialog.apply.click()
        self.wait()
        self.assertTrue(self.dialog.isVisible())
        self.assertIn("Nav tiesību", self.dialog.count.text())
        self.assertFalse(self.picker.output.isEnabled())
        self.assertIn("Izejas  6", self.picker.counts.text())
        self.picker.remove.click()
        self.dialog.apply.click()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)

    def test_retry_after_interrupted_read_rechecks_pending_assignment(self):
        self.picker.output.setCurrentIndex(self.item("RLY2").row())
        self.demo.list_devices = Mock(side_effect=[BioStarError("Tīkla kļūda"), self.demo.devices()])
        self.dialog.apply.click()
        self.wait()
        self.assertTrue(self.dialog.retry.isVisible())
        self.demo.doors["3"]["relay_output_id"] = {"device_id": {"id": 11002}, "relay_index": 2}
        self.dialog.retry.click()
        self.wait()
        self.assertFalse(self.dialog.retry.isVisible())
        self.assertFalse(self.item("RLY2").isEnabled())
        self.dialog.apply.click()
        self.assertTrue(self.dialog.isVisible())
        self.assertIn("Slēdzene", self.dialog.count.text())

    def offline_controller(self, index):
        devices = self.demo.devices()
        devices[index].pop("parent_device_id", None)
        devices[index].pop("trigger_actions")
        self.demo.list_devices = Mock(return_value=devices)
        self.demo.device = Mock(side_effect=BioStarError("HTTP 500. Device is not connected to biostar"))
        self.dialog.refresh_ports()
        self.wait()

    def test_unrelated_offline_device_does_not_block_dm20(self):
        self.offline_controller(2)
        self.assertTrue(self.picker.output.isEnabled())
        self.assertFalse(self.item("RLY0").isEnabled())
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.assertFalse(self.picker.confirm.isVisible())
        self.dialog.apply.click()
        self.wait()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)

    def test_offline_dm20_requires_confirmation_and_preserves_known_occupancy(self):
        self.offline_controller(1)
        self.assertFalse(self.item("RLY0").isEnabled())
        self.assertFalse(self.item("OUT0").isEnabled())
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.dialog.apply.click()
        self.assertTrue(self.dialog.isVisible())
        self.assertTrue(self.picker.confirm.isVisible())
        self.picker.confirm.click()
        self.picker.output.setCurrentIndex(self.item("RLY1").row())
        self.assertFalse(self.picker.confirm.isChecked())
        self.picker.confirm.click()
        self.dialog.apply.click()
        self.wait()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(self.dialog.settings["2"].siren_port, Port("11002", "RLY", 1))

    def test_offline_door_during_save_requires_review(self):
        self.picker.output.setCurrentIndex(self.item("OUT1").row())
        self.demo.doors["3"].pop("trigger_actions")
        self.demo.door = Mock(side_effect=BioStarError("HTTP 500. Device is not connected to BioStar"))
        self.dialog.apply.click()
        self.wait()
        self.assertTrue(self.dialog.isVisible())
        self.assertTrue(self.picker.confirm.isVisible())
        self.assertFalse(self.item("RLY0").isEnabled())

import os
import unittest
from datetime import timedelta
from time import monotonic
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from biostar.api import BioStarError, RequestRejected, SessionExpired
from biostar.guard import CLOSED, FORCED, HELD, HELD_ALARM, OPENED, GuardDoorSettings
from biostar.guard_selection import GuardSelection
from biostar.ports import Port
from biostar.snapshot import read_snapshot
from biostar.theme import STYLE
from biostar.window import MonitorWindow


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.window = MonitorWindow()
        self.window.guard_sound.setChecked(False)
        self.window.show()
        self.window.demo.click()
        self.wait_for(lambda: self.window.job is None)
        self.demo = self.window.client
        self.window.apply_guard_selection(set(self.window.guard_names()))

    def tearDown(self):
        self.wait_for(lambda: self.window.job is None)
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait_for(self, condition):
        deadline = monotonic() + 4
        while not condition():
            self.assertLess(monotonic(), deadline)
            QTest.qWait(10)

    @staticmethod
    def visible(table, column):
        return [table.item(row, column).text() for row in range(table.rowCount()) if not table.isRowHidden(row)]

    def test_new_session_starts_empty_and_selection_never_includes_new_doors_implicitly(self):
        w = self.window
        w.reset()
        w.demo.click()
        self.wait_for(lambda: w.job is None)
        self.assertFalse(w.guard_selection)
        self.assertFalse(w.guard_notices)
        self.assertFalse(w.guard_window.isVisible())
        self.assertEqual(w.guard.rowCount(), 0)
        w.alarm_count.parentWidget().click()
        self.assertTrue(w.choose_first.isVisible())
        dialog = GuardSelection(w.guard_names(), w.guard_selection, w.guard_settings, w)
        self.assertEqual(dialog.selection(), set())
        dialog.reject()
        w.apply_guard_selection(set(w.guard_names()))
        snapshot = read_snapshot(w.client)
        snapshot.doors.append({"id": "4", "name": "Jaunas durvis", "sensor_status": "closed"})
        w.on_snapshot(snapshot)
        self.assertIn("4", w.guard_names())
        self.assertCountEqual(self.visible(w.guard, 0), ["1", "2", "3"])

    def test_late_first_event_read_skips_closed_history_but_tracks_active_forced(self):
        w = self.window
        w.reset()
        self.demo.set_door_sensor("3", FORCED)
        self.demo.set_door_sensor("3", CLOSED)
        self.demo.door_command = Mock()
        with patch.object(self.demo, "search_events", side_effect=BioStarError("Pārtraukums")):
            w.on_snapshot(read_snapshot(self.demo))
        w.guard_settings["3"] = GuardDoorSettings(reset_on_close=True)
        w.apply_guard_selection({"1", "3"})
        w.on_snapshot(read_snapshot(self.demo))
        self.wait_for(lambda: w.job is None)
        self.assertFalse(w.guard_states["3"].alerts)
        self.assertIsNotNone(w.guard_states["1"].pending_forced)
        self.demo.door_command.assert_not_called()

    def test_both_alarms_close_into_one_local_review_and_new_incident_reappears(self):
        w = self.window
        w.apply_guard_selection({"3"})
        w.guard_settings["3"] = GuardDoorSettings(reset_on_close=True)
        self.demo.door_command = Mock(wraps=self.demo.door_command)
        self.demo.set_door_sensor("3", FORCED)
        w.on_snapshot(read_snapshot(self.demo))
        state = w.guard_states["3"]
        state.opened_at -= timedelta(seconds=46)
        w.tick_guard()
        w.guard.selectRow(0)
        self.assertFalse(w.review_button.isEnabled())
        self.assertEqual(w.guard_alarm_count.text(), "2")
        for column, key in ((3, "held"), (7, "forced")):
            w.guard_filter.setCurrentIndex(w.guard_filter.findData(key))
            self.assertIn("Aktīva", self.visible(w.guard, column)[0])
        self.demo.set_door_sensor("3", CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.wait_for(lambda: w.job is None)
        self.assertFalse(self.demo.doors["3"]["siren_on"])
        self.assertEqual(w.guard_alarm_count.text(), "0")
        self.assertEqual(w.review_count.text(), "1")
        self.assertEqual(self.visible(w.guard, 3), ["—"])
        self.assertIn("Jāapstiprina", self.visible(w.guard, 7)[0])
        w.dismiss_guard_notice()
        w.review_count.parentWidget().click()
        self.assertEqual(self.visible(w.guard, 0), ["3"])
        w.guard.selectRow(0)
        w.review_button.click()
        w.on_snapshot(read_snapshot(self.demo))
        self.assertFalse(state.alerts)
        self.assertFalse(self.visible(w.guard, 0))
        self.demo.door_command.assert_called_once_with("3", "clear_alarm")
        w.guard_settings["3"] = GuardDoorSettings()
        self.demo.set_door_sensor("3", FORCED)
        self.demo.set_door_sensor("3", CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertTrue(state.needs_review)
        self.assertEqual(self.visible(w.guard, 0), ["3"])
        self.assertEqual(len(w.guard_notices), 1)

    def test_summary_buttons_and_device_filters_survive_refresh(self):
        w = self.window
        self.demo.door_command = Mock()
        w.search.setText("absent")
        self.assertTrue(w.no_matches[w.events].isVisible())
        QTest.mouseClick(w.online_count.parentWidget(), Qt.MouseButton.LeftButton)
        self.assertIs(w.tabs.currentWidget(), w.devices)
        self.assertEqual(self.visible(w.devices, 1), ["11001", "11002"])
        w.device_filter.setCurrentIndex(w.device_filter.findData("warning"))
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(self.visible(w.devices, 1), ["11003"])
        w.readers_only.setChecked(True)
        self.assertTrue(w.no_matches[w.devices].isVisible())
        w.no_matches[w.devices].click()
        self.assertEqual(len(self.visible(w.devices, 1)), 5)
        w.event_count.parentWidget().click()
        self.assertIs(w.tabs.currentWidget(), w.events)
        self.assertFalse(w.no_matches[w.events].isVisible())
        self.demo.door_command.assert_not_called()

    def test_guard_summary_clears_hidden_selection_and_restores_all(self):
        w = self.window
        w.guard_search.setText("Noliktava")
        w.guard.selectRow(2)
        self.assertIn("ID 3", w.selected_label.toolTip())
        w.alarm_count.parentWidget().click()
        self.assertEqual(w.guard_filter.currentData(), "attention")
        self.assertFalse(w.guard_reset.isEnabled())
        self.assertFalse(w.sdk_button.isEnabled())
        self.assertEqual(len(self.visible(w.guard, 0)), 2)
        w.guard_open_count.parentWidget().click()
        self.assertEqual(w.guard_filter.currentData(), "open")
        w.guard_search.setText("missing")
        self.assertTrue(w.no_matches[w.guard].isVisible())
        w.no_matches[w.guard].click()
        self.assertEqual(len(self.visible(w.guard, 0)), 3)
        self.assertFalse(w.guard_reset.isEnabled())
        self.assertEqual(w.guard_alarm_count.text(), "2")

    def test_switch_views_search_and_reset(self):
        w = self.window
        self.assertTrue(w.login.isHidden())
        self.assertEqual(w.alarm_count.text(), "2")
        w.category.setCurrentIndex(w.category.findData("alarms"))
        self.assertEqual(self.visible(w.events, 4), ["Galvenā ieeja", "Darbnīca"])
        w.category.setCurrentIndex(0)
        w.search.setText("00042001")
        self.assertEqual(self.visible(w.events, 2), ["00042001"])
        w.tabs.setCurrentIndex(1)
        w.search.setText("11003")
        self.assertEqual(self.visible(w.devices, 2), ["Atvienota"])
        w.reset()
        self.assertFalse(w.login.isHidden())
        self.assertFalse(w.search.text())
        self.assertFalse(w.events.rowCount())
        self.assertFalse(w.guard_window.isVisible())

    def arm_demo_sdk(self):
        w = self.window
        self.demo.set_door_sensor("2", CLOSED)
        w.guard_settings["2"] = GuardDoorSettings(siren_port=Port("11002", "RLY", 1))
        w.on_snapshot(read_snapshot(self.demo))
        w.guard.selectRow(self.visible(w.guard, 0).index("2"))
        w.sdk_button.click()
        self.wait_for(lambda: not w.sirens.pending)
        self.assertIn("2", w.sirens.routes, w.sirens.status.text())

    def test_sdk_demo_alarms_close_and_reset(self):
        w = self.window
        self.demo.door_command = Mock()
        w.sirens.sdk.connect = Mock()
        w.sirens.sdk.pulse = Mock()
        self.arm_demo_sdk()
        self.assertEqual(w.sirens.demo_pulses, 0)
        self.demo.set_door_sensor("2", FORCED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(w.sirens.demo_pulses, 1)
        self.demo.set_door_sensor("2", CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.demo.set_door_sensor("2", OPENED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(w.sirens.demo_pulses, 1)
        w.guard_states["2"].start_alarm(HELD, w.guard_states["2"].opened_at)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(w.sirens.demo_pulses, 2)
        self.assertTrue(w.guard_states["2"].needs_review)
        w.review_button.click()
        self.assertEqual(set(w.guard_states["2"].alerts), {HELD})
        w.guard_states["2"].clear_alarms()
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(w.sirens.demo_pulses, 2)
        w.sirens.sdk.connect.assert_not_called()
        w.sirens.sdk.pulse.assert_not_called()
        self.demo.door_command.assert_not_called()
        w.sdk_button.click()
        self.assertFalse(w.sirens.routes)

    def test_sdk_conflict_disarms_before_new_pulse(self):
        w = self.window
        self.arm_demo_sdk()
        self.demo.doors["1"]["relay_output_id"] = {"device_id": 11002, "relay_index": 1}
        self.demo.set_door_sensor("2", FORCED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertFalse(w.sirens.routes)
        self.assertEqual(w.sirens.demo_pulses, 0)

    def test_sdk_worker_with_simulated_client_skips_slow_snapshot_and_disarms_on_error(self):
        w = self.window
        w.timer.stop()
        client = Mock(wraps=self.demo)
        self.demo.set_door_sensor("2", CLOSED)
        w.guard_settings["2"] = GuardDoorSettings(siren_port=Port("11002", "RLY", 1))
        w.on_snapshot(read_snapshot(client))
        w.guard.selectRow(self.visible(w.guard, 0).index("2"))
        sdk = w.sirens.sdk = Mock()
        with patch("biostar.sdk_sirens.QFileDialog.getOpenFileName", return_value=("test.dll", "")), \
                patch("biostar.sdk_sirens.QInputDialog.getText", return_value=("192.0.2.1", True)), \
                patch("biostar.sdk_sirens.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            w.sdk_button.click()
        self.wait_for(lambda: not w.sirens.pending)
        sdk.connect.assert_called_once_with("test.dll", 11001, "192.0.2.1")
        self.demo.set_door_sensor("2", FORCED)
        delayed = read_snapshot(client)
        delayed.requested_at -= timedelta(seconds=5)
        w.on_snapshot(delayed)
        sdk.pulse.assert_not_called()
        target = w.sirens.routes["2"]
        w.on_snapshot(read_snapshot(client))
        self.wait_for(lambda: not w.sirens.pulses)
        sdk.pulse.assert_called_once_with(target)
        sdk.pulse.side_effect = BioStarError("Test failure")
        w.on_snapshot(read_snapshot(client))
        self.wait_for(lambda: not w.sirens.routes)
        self.assertIn("Test failure", w.sirens.status.text())
        client.door_command.assert_not_called()

    def test_guard_filters_preserve_alarms_and_never_target_a_hidden_selection(self):
        w = self.window
        w.guard.selectRow(0)
        self.assertTrue(w.guard_reset.isEnabled())
        w.guard_search.setText("NOLIKTAVA")
        self.assertEqual(self.visible(w.guard, 0), ["3"])
        self.assertFalse(w.guard_reset.isEnabled())
        self.assertFalse(w.siren_check_button.isEnabled())
        self.assertIn("Slēptas", w.guard_status.text())
        self.assertEqual(w.guard_alarm_count.text(), "2")
        w.guard_search.clear()
        w.guard_filter.setCurrentIndex(w.guard_filter.findData("alarm"))
        self.assertCountEqual(self.visible(w.guard, 0), ["1", "2"])
        w.on_snapshot(read_snapshot(self.demo))
        self.assertCountEqual(self.visible(w.guard, 0), ["1", "2"])

    def test_siren_diagnosis_is_pinned_to_one_door_and_only_reads_on_request(self):
        w = self.window
        self.demo.door_command = Mock()
        self.demo.door = Mock(wraps=self.demo.door)
        w.guard_settings["2"] = GuardDoorSettings(siren_port=Port("11002", "RLY", 1), held_seconds=30)
        self.demo.doors["2"]["trigger_actions"] = [
            {"output_type": "relay", "output_device_id": 11001, "output_relay": 1},
            {"output_type": "relay", "output_device_id": 11002, "output_relay": 5},
        ]
        w.guard.selectRow(self.visible(w.guard, 0).index("2"))
        w.siren_check_button.click()
        check = w.siren_check
        self.wait_for(lambda: check.job is None)
        self.assertIn("BioStar notikums · 21760", check.reports[HELD].text())
        self.assertIn("RLY0 · #11002", check.lock.text())
        self.assertIn("RLY1 · #11001", check.outputs.text())
        self.assertIn("OUT1 · #11002", check.outputs.text())
        self.assertIn("nav redzama RLY1 · #11002", check.finding.text())
        self.assertIn("Aiztures atšķiras", check.finding.text())
        w.guard.selectRow(self.visible(w.guard, 0).index("1"))
        self.demo.set_door_sensor("2", CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertIn("beidzies", check.reports[HELD].text())
        self.demo.door.assert_called_once_with("2")
        self.demo.doors["2"]["trigger_actions"].append(
            {"output_type": "6", "output_device_id": 11002, "output_relay": 1},
        )
        check.refresh.click()
        self.wait_for(lambda: check.job is None)
        self.demo.door.assert_called_with("2")
        self.assertIn("Spaile ir durvju darbību sarakstā", check.finding.text())
        self.demo.door_command.assert_not_called()
        w.reset()
        self.assertIsNone(w.siren_check)

    def test_siren_diagnosis_invalidates_old_data_on_error_or_wrong_door(self):
        w = self.window
        self.demo.door_command = Mock()
        w.guard.selectRow(self.visible(w.guard, 0).index("1"))
        w.siren_check_button.click()
        check = w.siren_check
        self.wait_for(lambda: check.job is None)
        self.assertIn("RLY0", check.lock.text())
        self.demo.door = Mock(side_effect=[BioStarError("Nav tiesību"), self.demo.doors["2"]])
        for error in ("Nav tiesību", "neatgrieza izvēlēto durvju"):
            check.refresh.click()
            self.wait_for(lambda: check.job is None)
            self.assertIn(error, check.finding.text())
            self.assertEqual(check.lock.text(), "Nav datu")
            self.assertEqual(check.outputs.text(), "Nav datu")
        self.demo.door_command.assert_not_called()
        check.close()

    def test_slow_door_read_does_not_replace_another_doors_diagnosis(self):
        from threading import Event
        w = self.window
        started, release, finished = Event(), Event(), Event()
        original = self.demo.door

        def delayed(door_id):
            if door_id == "1":
                started.set()
                release.wait(timeout=4)
                finished.set()
            return original(door_id)

        self.demo.door = delayed
        w.guard.selectRow(self.visible(w.guard, 0).index("1"))
        w.siren_check_button.click()
        try:
            self.wait_for(started.is_set)
            w.guard.selectRow(self.visible(w.guard, 0).index("2"))
            w.siren_check_button.click()
            self.assertEqual(w.siren_check.door_id, "2")
        finally:
            release.set()
        self.wait_for(finished.is_set)
        self.wait_for(lambda: w.siren_check.job is None)
        QTest.qWait(20)
        self.assertEqual(w.siren_check.door_id, "2")
        self.assertIn("#11002", w.siren_check.lock.text())
        w.siren_check.close()

    def test_monitor_held_timer_does_not_actuate_and_later_alarm_updates_notice_only_once(self):
        w = self.window
        self.demo.door_command = Mock()
        self.demo.set_door_sensor("3", OPENED)
        w.on_snapshot(read_snapshot(self.demo))
        state = w.guard_states["3"]
        state.opened_at -= timedelta(seconds=46)
        w.tick_guard()
        self.assertIn("Monitor taimeris", w.guard_notice_text.text())
        self.assertFalse(self.demo.doors["3"]["siren_on"])
        started = state.alarms[HELD]
        w.guard_window.hide()
        self.demo.record_door_event("3", HELD_ALARM, state.last_event + timedelta(microseconds=1))
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(state.alarms, {HELD: started})
        self.assertIn("BioStar trauksme · 22528", w.guard_notice_text.text())
        self.assertNotIn("Monitor taimeris", w.guard_notice_text.text())
        self.assertFalse(w.guard_window.isVisible())
        self.demo.door_command.assert_not_called()

    def test_filter_in_settings_cannot_edit_an_invisible_door(self):
        dialog = GuardSelection(self.window.guard_names(), None, {}, self.window)
        dialog.search.setText("Noliktava")
        self.assertEqual(dialog.editing_door, "3")
        dialog.held_seconds.setValue(60)
        dialog.search.setText("missing")
        self.assertIsNone(dialog.editing_door)
        self.assertFalse(dialog.reset_on_close.isEnabled())
        self.assertEqual(dialog.settings["3"].held_seconds, 60)

    def test_live_conflict_removes_port_from_pending_notice_without_reopening_alert(self):
        w = self.window
        w.guard_settings["1"] = GuardDoorSettings(siren_port=Port("11001", "RLY", 2))
        w.guard_window.hide()
        w.on_snapshot(read_snapshot(self.demo))
        self.assertIn("RLY2 · #11001", w.guard_notice_text.text())
        self.demo.doors["3"]["relay_output_id"] = {"device_id": 11001, "relay_index": 2}
        w.on_snapshot(read_snapshot(self.demo))
        self.assertIn("Aizņemta", self.visible(w.guard, 5))
        self.assertNotIn("RLY2", w.guard_notice_text.text())
        self.assertFalse(w.guard_window.isVisible())
        self.assertEqual(len(w.guard_notices), 2)
        w.dismiss_guard_notice()
        w.on_snapshot(read_snapshot(self.demo))
        self.assertFalse(w.guard_notices)

    def test_partial_snapshot_does_not_invent_new_alarms_or_run_stale_resets(self):
        w = self.window
        w.guard_settings["1"] = GuardDoorSettings(reset_on_close=True)
        self.demo.door_command = Mock()
        self.demo.set_door_sensor("1", CLOSED)
        search = self.demo.search_events
        self.demo.search_events = Mock(side_effect=BioStarError("Pārtraukums"))
        w.on_snapshot(read_snapshot(self.demo))
        self.assertTrue(w.guard_stale)
        self.assertIn(FORCED, w.guard_states["1"].alarms)
        self.demo.door_command.assert_not_called()
        self.demo.search_events = search
        w.on_snapshot(read_snapshot(self.demo))
        self.wait_for(lambda: w.job is None)
        self.assertFalse(w.guard_stale)
        self.assertFalse(w.guard_states["1"].alarms)
        self.demo.door_command.assert_called_once_with("1", "clear_alarm")

    def test_missing_sensor_stops_local_timer_and_refuses_to_retry_a_stale_close(self):
        w = self.window
        self.demo.list_doors = Mock(side_effect=BioStarError("Test"))
        self.demo.door_command = Mock()
        w.guard_states["3"].reset_attempts_left = 1
        snapshot = read_snapshot(self.demo)
        w.on_snapshot(snapshot)
        self.assertEqual(w.guard_states["1"].sensor_source, "stale")
        w.expire_guard_timers(snapshot.observed_at + timedelta(minutes=5))
        self.assertNotIn(HELD, w.guard_states["1"].alarms)
        self.demo.door_command.assert_not_called()
        self.demo.set_door_sensor("1", CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.assertEqual(w.guard_states["1"].sensor_source, "event")
        self.assertFalse(w.guard_states["1"].alarms)

    def test_door_dialog_allows_monitoring_and_expires_with_session(self):
        w = self.window
        observed = []

        def poll():
            dialog = w.door_dialog
            if dialog is None:
                return
            if dialog.job or w.job:
                QTimer.singleShot(10, poll)
                return
            observed.append((w.timer.isActive(), w.guard_timer.isActive(), bool(w.guard_states["1"].alarms)))
            if len(observed) == 1:
                self.demo.set_door_sensor("1", CLOSED)
                w.reload()
                QTimer.singleShot(10, poll)
            else:
                self.demo.search_events = Mock(side_effect=SessionExpired("Test"))
                w.reload()

        timeout = QTimer(w)
        timeout.setSingleShot(True)
        timeout.timeout.connect(lambda: w.door_dialog.reject() if w.door_dialog else None)
        timeout.start(4000)
        QTimer.singleShot(10, poll)
        w.open_doors()
        timeout.stop()
        self.wait_for(lambda: w.job is None)
        self.assertEqual(observed, [(True, True, True), (True, True, False)])
        self.assertIsNone(w.client)
        self.assertFalse(w.guard_timer.isActive())

    def test_rejected_auto_reset_is_not_replayed_on_next_poll(self):
        w = self.window
        w.guard_settings["1"] = GuardDoorSettings(reset_on_close=True)
        self.demo.door_command = Mock(side_effect=RequestRejected("HTTP 400. Request is not supported"))
        self.demo.set_door_sensor("1", CLOSED)
        for _ in range(3):
            w.on_snapshot(read_snapshot(self.demo))
            self.wait_for(lambda: w.job is None)
        self.demo.door_command.assert_called_once_with("1", "clear_alarm")
        self.assertIn("HTTP 400", w.guard_reset_status.text())
        self.assertFalse(w.guard_states["1"].alarms)

    def test_two_auto_resets_retry_only_the_failed_door(self):
        w = self.window
        self.demo.door_command = Mock(side_effect=[BioStarError("Kļūme"), None, None])
        for door_id in ("1", "2"):
            w.guard_settings[door_id] = GuardDoorSettings(reset_on_close=True)
            self.demo.set_door_sensor(door_id, CLOSED)
        w.on_snapshot(read_snapshot(self.demo))
        self.wait_for(lambda: w.job is None)
        self.assertIn("Kļūme", w.guard_reset_status.text())
        calls = self.demo.door_command.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0], calls[1])
        w.on_snapshot(read_snapshot(self.demo))
        self.wait_for(lambda: w.job is None)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1], calls[0])

    def test_controller_tree_filter_poll_and_disconnect(self):
        w = self.window
        w.tabs.setCurrentWidget(w.modules)
        tree = w.modules
        module = tree.nodes["11002"]
        self.assertIs(module.parent(), tree.nodes["11001"])
        self.assertEqual(module.childCount(), 20)
        self.assertIs(tree.nodes["21001"].parent(), module)
        self.assertIn("Wiegand", tree.nodes["21001"].text(0))
        self.assertEqual(tree.nodes["21002"].text(3), "W1 · Izeja · Darbnīca")
        w.search.setText("11002 out1")
        self.assertTrue(module.isExpanded())
        self.assertTrue(tree.nodes["11003"].isHidden())
        visible = [module.child(i) for i in range(module.childCount()) if not module.child(i).isHidden()]
        self.assertEqual([item.text(0) for item in visible], ["OUT1"])
        self.assertIn("Sirēna", visible[0].text(3))
        w.search.clear()
        w.on_snapshot(read_snapshot(self.demo))
        self.assertTrue(tree.nodes["11002"].isExpanded())
        w.reset()
        self.assertFalse(tree.topLevelItemCount())

    def test_nested_and_cyclic_device_links(self):
        from biostar.ports import PortCatalog
        tree = self.window.modules
        catalog = PortCatalog.from_rows([
            {"id": 1, "model": "CS40", "slave_devices": [{"id": 2, "model": "DM20"}]},
            {"id": 3, "parent_device_id": 4}, {"id": 4, "parent_device_id": 3},
        ], [])
        self.assertEqual(tree.display(catalog, {}, {}, ""), 4)
        self.assertIs(tree.nodes["2"].parent(), tree.nodes["1"])
        self.assertEqual(tree.topLevelItemCount(), 3)

    def test_quiet_poll_skips_slow_requests_and_ignores_disconnect(self):
        from threading import Event
        w = self.window
        self.assertEqual(w.timer.interval(), 1000)
        gate = Event()
        original = self.demo.list_devices
        self.demo.list_devices = Mock(side_effect=lambda: (gate.wait(4), original())[1])
        try:
            self.wait_for(lambda: self.demo.list_devices.called)
            self.assertTrue(w.progress.isHidden())
            self.assertTrue(w.guard_select.isEnabled())
            self.assertTrue(w.disconnect.isEnabled())
            w.poll()
            self.assertEqual(self.demo.list_devices.call_count, 1)
            w.disconnect.click()
        finally:
            gate.set()
        self.wait_for(lambda: not w.pool.activeThreadCount())
        self.app.processEvents()
        self.assertIsNone(w.client)
        self.assertFalse(w.timer.isActive())

    def test_background_poll_updates_open_door_and_keeps_selection(self):
        w = self.window
        w.guard.selectRow(0)
        selected = w.selected_guard_door()
        self.demo.set_door_sensor("3", FORCED)
        self.wait_for(lambda: FORCED in w.guard_states["3"].alarms)
        self.assertEqual(w.selected_guard_door(), selected)
        self.assertIsNone(w.poll_job)
        self.assertIn("Ik sekundi", w.status.text())

    def test_reader_filter_uses_one_inventory_for_flat_and_tree_views(self):
        w = self.window
        w.tabs.setCurrentWidget(w.devices)
        self.assertEqual(w.device_count.text(), "5")
        w.readers_only.click()
        self.assertCountEqual(self.visible(w.devices, 1), ["21001", "21002"])
        self.assertIn("Wiegand · W1 · Izeja · Darbnīca", self.visible(w.devices, 3))
        w.search.setText("wiegand 21002")
        self.assertEqual(self.visible(w.devices, 1), ["21002"])
        w.tabs.setCurrentWidget(w.modules)
        w.on_snapshot(read_snapshot(self.demo))
        tree = w.modules
        self.assertFalse(tree.nodes["21002"].isHidden())
        self.assertTrue(tree.nodes["21001"].isHidden())
        self.assertTrue(tree.nodes["11002"].isExpanded())
        self.assertTrue(tree.nodes["11001"].isExpanded())
        self.assertTrue(tree.nodes["11003"].isHidden())
        self.assertIn("Wiegand", tree.nodes["21002"].toolTip(0))
        w.reset()
        self.assertFalse(w.readers_only.isChecked())

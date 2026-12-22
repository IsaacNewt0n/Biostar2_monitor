"""Opt-in, per-session siren control. Only a fresh poll can renew a pulse."""
from datetime import datetime, timezone
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, QThreadPool
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from .api import BioStarError
from .demo import DemoClient
from .device_sdk import DeviceSDK, target_for
from .jobs import Job
from .ports import read_ports


class Sirens(QObject):
    def __init__(self, window, button, status):
        super().__init__(window)
        self.window, self.button, self.status = window, button, status
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.sdk = DeviceSDK()
        self.path = ""
        self.routes = {}
        self.pending = {}
        self.pulses = {}
        self.since = {}
        self.active = set()
        self.demo_pulses = 0
        self.button.clicked.connect(self.toggle)

    def selection(self):
        w = self.window
        key = w.selected_guard_door()
        self.button.setEnabled(bool(key and w.client))
        self.button.setText("Apturēt SDK" if key in self.routes or key in self.pending else "SDK sirēna…")

    def show(self, text):
        active = ", ".join(sorted(self.routes))
        self.status.setText((f"SDK ieslēgts durvīm ID {active}   ·   " if active else "") + text)
        self.status.setVisible(bool(self.status.text()))
        self.selection()

    def cancel(self, key):
        self.active.discard(key)
        for jobs in (self.pending, self.pulses):
            if key in jobs:
                jobs.pop(key)[1].set()
        self.routes.pop(key, None)
        self.since.pop(key, None)
        if not self.routes and not self.pending:
            sdk, self.sdk = self.sdk, DeviceSDK()
            self.pool.start(sdk.close)
            self.path = ""

    def reset(self):
        for key in set(self.routes) | set(self.pending):
            self.cancel(key)
        self.path = ""
        self.demo_pulses = 0
        self.show("")

    def valid(self, key, target):
        w = self.window
        settings = w.guard_settings.get(key)
        if (w.guard_stale or w.doors_missing or key not in w.guard_catalog or not settings
                or (w.guard_selection is not None and key not in w.guard_selection)
                or settings.siren_port != target.port):
            return False
        try:
            return target_for(w.port_catalog, settings.siren_port) == target
        except BioStarError:
            return False

    def toggle(self):
        w = self.window
        key, client = w.selected_guard_door(), w.client
        if key in self.routes or key in self.pending:
            self.cancel(key)
            self.show(f"ID {key} · SDK impulsi apturēti.")
            return
        if not key or not client:
            return
        demo = isinstance(client, DemoClient)
        state = w.guard_states.get(key)
        settings = w.guard_settings.get(key)
        try:
            if not demo and w.test_mode.isChecked():
                raise BioStarError("SDK vadībai nepieciešama BioStar TLS pārbaude.")
            target = target_for(w.port_catalog, settings.siren_port if settings else None)
            if not self.valid(key, target) or not state or state.sensor != "closed" or state.alarms:
                raise BioStarError("Vispirms pārbaudi datus un aizver durvis.")
        except BioStarError as exc:
            self.show(str(exc))
            return
        parent = w.guard_window
        address = ""
        if not demo:
            if not self.path:
                path, _ = QFileDialog.getOpenFileName(
                    parent, "Izvēlies uzticamu Suprema Device SDK bibliotēku", "", "Suprema SDK (*.dll *.so)")
                if not path:
                    return
                self.path = path
            address, ok = QInputDialog.getText(
                parent, "Suprema Device SDK", f"CS-40 #{target.controller} IPv4 adrese un ports (noklusējums 51211)")
            if not ok:
                return
            answer = QMessageBox.question(
                parent, "Ieslēgt fizisko sirēnu?",
                f"Durvis ID {key} · CS-40 #{target.controller} · {target.port}\n"
                "Abu trauksmju laikā Monitor atkārtos 1,2 s impulsus. "
                "Tiešs SDK savienojums var traucēt BioStar savienojumam.\n\n"
                "Vai pārbaudīji savienojumu saderību un apstiprini, ka šī spaile paredzēta tikai sirēnai "
                "un nevada slēdzeni?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if client is not w.client or not self.valid(key, target) or key in self.pending:
            return
        sdk, path, stop = self.sdk, self.path, Event()

        def prepare():
            catalog = read_ports(client, stop, strict=True)
            if stop.is_set():
                return
            if target_for(catalog, target.port) != target:
                raise BioStarError("Mainījusies spailes piesaiste.")
            if not demo and not stop.is_set():
                sdk.connect(path, target.controller, address.strip())
            return key, target

        job = Job(prepare)
        self.pending[key] = job, stop
        job.signals.done.connect(self.ready)
        job.signals.failed.connect(self.failed)
        self.show(f"ID {key} · pārbauda SDK piesaisti…")
        self.pool.start(job)

    def ready(self, result):
        if not result:
            return
        key, target = result
        if key not in self.pending or self.sender() is not self.pending[key][0].signals:
            return
        state = self.window.guard_states.get(key)
        if not self.valid(key, target) or not state or state.sensor != "closed" or state.alarms:
            self.cancel(key)
            self.show(f"ID {key} · dati mainījušies, SDK nav ieslēgts.")
            return
        self.pending.pop(key)
        self.routes[key] = target
        self.since[key] = datetime.now(timezone.utc)
        self.show(f"{target.port} · gaida jaunu trauksmi.")

    def failed(self, message, _expired):
        for key, (job, _) in {**self.pending, **self.pulses}.items():
            if self.sender() is job.signals:
                self.cancel(key)
                self.show(f"ID {key} · SDK apturēts. {message}")
                return

    def reconcile(self, *, fresh=False):
        w = self.window
        for key, target in list(self.routes.items()):
            state = w.guard_states.get(key)
            if not self.valid(key, target) or not state or state.sensor_source == "stale":
                self.cancel(key)
                self.show(f"ID {key} · SDK apturēts. Pārbaudi datus un piesaisti.")
                continue
            if (state.sensor != "open" or not state.opened_at or state.opened_at < self.since[key]
                    or not any(t >= self.since[key] for t in state.alarms.values())):
                if key in self.pulses:
                    self.pulses.pop(key)[1].set()
                if key in self.active:
                    self.active.remove(key)
                    self.show(f"ID {key} · impulsu atjaunošana pārtraukta.")
                continue
            if fresh and key not in self.pulses:
                self.active.add(key)
                if isinstance(w.client, DemoClient):
                    self.demo_pulses += 1
                    self.show(f"Demonstrācija · SDK impulss · {target.port}")
                else:
                    self.send(key, target)

    def send(self, key, target):
        sdk, stop, deadline = self.sdk, Event(), monotonic() + 0.8

        def run():
            if not stop.is_set() and monotonic() < deadline:
                sdk.pulse(target)
                return key, True
            return key, False

        job = Job(run)
        self.pulses[key] = job, stop
        job.signals.done.connect(self.sent)
        job.signals.failed.connect(self.failed)
        self.pool.start(job)

    def sent(self, result):
        key, sent = result
        if key in self.pulses and self.sender() is self.pulses[key][0].signals:
            self.pulses.pop(key)
            detail = "SDK pieņēma impulsu" if sent else "Impulss izlaists aizkaves dēļ"
            self.show(f"{detail} · {self.routes[key].port} · {datetime.now():%H:%M:%S}")

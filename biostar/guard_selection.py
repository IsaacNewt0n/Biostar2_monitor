from dataclasses import replace
from threading import Event

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout,
)

from .guard import ALARM_LABELS, MAX_HELD_SECONDS, MIN_HELD_SECONDS, GuardDoorSettings
from .jobs import Job
from .ports import PortCatalog, read_ports
from .siren_picker import SirenPicker
from .widgets import heading, search_box


class GuardSelection(QDialog):
    def __init__(self, names, selection, settings, parent=None, *, catalog=None, client=None):
        super().__init__(parent)
        self.setWindowTitle("Izvēlies uzraugāmās durvis")
        self.resize(955, 665)
        self.initial = settings.copy()
        self.settings = settings.copy()
        self.client = client
        self.job = None
        self.cancelled = Event()
        self.expired = False
        self.validating = False
        self.editing_door = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(10)
        head = QHBoxLayout()
        heading(head, "Uzraudzības iestatījumi", subtitle="BIOSTAR 2   /   APSARDZE", symbol="settings")
        layout.addLayout(head)
        columns = QHBoxLayout()
        columns.setSpacing(18)
        layout.addLayout(columns, 1)
        fields = QVBoxLayout()
        columns.addLayout(fields, 11)
        self.picker = SirenPicker(names, self.settings, catalog or PortCatalog())
        columns.addWidget(self.picker, 10)
        self.search = search_box("Meklē pēc nosaukuma vai durvju ID")
        fields.addWidget(self.search)

        tools = QHBoxLayout()
        for label, state in (("Atzīmēt redzamās", Qt.CheckState.Checked),
                             ("Noņemt redzamās", Qt.CheckState.Unchecked)):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=state: self.check_visible(value))
            tools.addWidget(button)
        fields.addLayout(tools)
        self.list = QListWidget()
        fields.addWidget(self.list, 1)
        for door_id, name in sorted(names.items(), key=lambda pair: (pair[1].casefold(), pair[0])):
            item = QListWidgetItem(f"{name} · ID {door_id}", self.list)
            item.setData(Qt.ItemDataRole.UserRole, door_id)
            checked = selection is None or door_id in selection
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.current_door = QLabel(objectName="muted")
        self.current_door.setTextFormat(Qt.TextFormat.PlainText)
        self.current_door.setWordWrap(True)
        fields.addWidget(self.current_door)
        parameters = QFormLayout()
        self.location = QLineEdit(placeholderText="Korpuss, stāvs vai telpa")
        self.location.setMaxLength(120)
        parameters.addRow("Atrašanās vieta", self.location)
        self.held_seconds = QSpinBox()
        self.held_seconds.setRange(MIN_HELD_SECONDS, MAX_HELD_SECONDS)
        self.held_seconds.setSuffix(" s")
        self.held_seconds.setToolTip("Monitor aizture no durvju atvēršanas līdz brīdinājumam.")
        parameters.addRow("Atvērtu durvju aizture", self.held_seconds)
        self.reset_on_close = QCheckBox("Atiestatīt trauksmi BioStar pēc aizvēršanas")
        self.reset_on_close.setToolTip("Nosūta to pašu durvju komandu, ko poga «Atiestatīt trauksmi…».")
        parameters.addRow(self.reset_on_close)
        self.notifications = {}
        for kind, label in ALARM_LABELS.items():
            checkbox = QCheckBox(label)
            parameters.addRow("Paziņot par" if not self.notifications else "", checkbox)
            self.notifications[kind] = checkbox
        fields.addLayout(parameters)
        footer = QHBoxLayout()
        self.count = QLabel(objectName="muted")
        self.count.setTextFormat(Qt.TextFormat.PlainText)
        self.count.setWordWrap(True)
        footer.addWidget(self.count, 1)
        self.retry = QPushButton("Pārbaudīt vēlreiz")
        self.retry.clicked.connect(lambda: self.refresh_ports())
        self.retry.hide()
        footer.addWidget(self.retry)
        buttons = QDialogButtonBox()
        self.apply = buttons.addButton("Lietot", QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply.setObjectName("primary")
        buttons.addButton("Atcelt", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        self.search.textChanged.connect(self.filter_items)
        self.list.itemChanged.connect(self.update_count)
        self.list.currentItemChanged.connect(self.edit_parameters)
        self.list.setCurrentRow(0)
        if not self.list.count():
            self.edit_parameters(None)
        self.update_count()
        self.search.setFocus()
        if self.client is not None:
            self.refresh_ports()

    def refresh_ports(self, *, validating=False):
        self.retry.hide()
        self.validating = validating
        self.picker.loading = True
        self.picker.render()
        self.apply.setEnabled(not validating)
        if validating:
            self.count.setText("Vēlreiz pārbauda pieslēgvietu aizņemtību…")
        client, cancelled = self.client, self.cancelled
        self.job = Job(lambda: read_ports(client, cancelled))
        self.job.signals.done.connect(self.ports_loaded)
        self.job.signals.failed.connect(self.ports_failed)
        # Keep the five-second guard poll independent of device detail reads.
        QThreadPool.globalInstance().start(self.job)

    def ports_failed(self, message, expired):
        if self.cancelled.is_set():
            return
        if expired:
            self.expired = True
            self.reject()
            return
        self.ports_loaded(replace(self.picker.catalog, error=message))

    def ports_loaded(self, catalog):
        if self.cancelled.is_set() or catalog is None:
            return
        self.job = None
        self.picker.loading = False
        self.apply.setEnabled(True)
        self.retry.setVisible(bool(catalog.error or catalog.unavailable or catalog.partial))
        self.update_count()
        previous = self.picker.catalog
        for port, reason in previous.occupied.items():
            if port.device_id in catalog.partial:
                catalog.occupied.setdefault(port, reason)
        self.picker.confirmed = {
            port for port in self.picker.confirmed
            if previous.partial.get(port.device_id) == catalog.partial.get(port.device_id)
            and not catalog.reason(port)
        }
        self.picker.catalog = catalog
        target = self.picker.device.currentData()
        if not self.validating and self.editing_door and not self.picker.chosen:
            target = catalog.preferred.get(self.editing_door, target)
        self.picker.show_devices(target)
        if self.validating:
            self.validating = False
            self.save_parameters()
            if self.check_assignments():
                super().accept()

    def done(self, result):
        self.cancelled.set()
        super().done(result)

    def save_parameters(self):
        if self.editing_door is not None:
            enabled = frozenset(kind for kind, box in self.notifications.items() if box.isChecked())
            self.settings[self.editing_door] = GuardDoorSettings(
                location=self.location.text().strip(),
                notifications=enabled,
                siren_port=self.picker.chosen,
                held_seconds=self.held_seconds.value(),
                reset_on_close=self.reset_on_close.isChecked(),
            )

    def edit_parameters(self, item, previous=None):
        self.save_parameters()
        self.current_door.setText(f"Iestatījumi · {item.text()}" if item else "Nav atrastas durvis")
        self.editing_door = item.data(Qt.ItemDataRole.UserRole) if item else None
        settings = self.settings.get(self.editing_door, GuardDoorSettings())
        self.location.setText(settings.location)
        self.picker.set_door(self.editing_door, settings.siren_port)
        self.held_seconds.setValue(settings.held_seconds)
        self.reset_on_close.setChecked(settings.reset_on_close)
        for field in (self.location, self.held_seconds, self.reset_on_close):
            field.setEnabled(item is not None)
        for kind, box in self.notifications.items():
            box.setChecked(kind in settings.notifications)
            box.setEnabled(item is not None)

    def check_assignments(self):
        owners = {}
        for door_id, settings in self.settings.items():
            port = settings.siren_port
            if port is None:
                continue
            reason = self.picker.catalog.reason(port)
            duplicate = port in owners
            if duplicate:
                reason = f"Izvēlēts arī durvīm ID {owners[port]}"
            owners[port] = door_id
            changed = self.initial.get(door_id, GuardDoorSettings()).siren_port != port
            if changed and not reason and port.device_id in self.picker.catalog.partial and port not in self.picker.confirmed:
                self.count.setText(f"Durvis ID {door_id} · {port} · Pārbaudi piesaisti BioStar un atzīmē apstiprinājumu.")
                return False
            if reason and (duplicate or changed):
                self.count.setText(f"Durvis ID {door_id} · {port} · {reason}. Izvēlies citu pieslēgvietu vai noņem piesaisti.")
                return False
        return True

    def accept(self):
        if self.validating or self.cancelled.is_set():
            return
        self.save_parameters()
        if not self.check_assignments():
            return
        if self.client is not None and any(
            item.siren_port and item.siren_port != self.initial.get(key, GuardDoorSettings()).siren_port
            for key, item in self.settings.items()
        ):
            if self.job is not None:
                return
            self.refresh_ports(validating=True)
            return
        super().accept()

    def selection(self):
        return {
            self.list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.list.count())
            if self.list.item(index).checkState() == Qt.CheckState.Checked
        }

    def filter_items(self, text):
        query = text.strip().casefold()
        first = -1
        for index in range(self.list.count()):
            item = self.list.item(index)
            item.setHidden(query not in item.text().casefold())
            if first == -1 and not item.isHidden():
                first = index
        if not self.list.currentItem() or self.list.currentItem().isHidden():
            self.list.setCurrentRow(first)

    def check_visible(self, state):
        self.list.blockSignals(True)
        try:
            for index in range(self.list.count()):
                item = self.list.item(index)
                if not item.isHidden():
                    item.setCheckState(state)
        finally:
            self.list.blockSignals(False)
        self.update_count()

    def update_count(self):
        self.count.setText(f"Atzīmētas {len(self.selection())} no {self.list.count()} durvīm")

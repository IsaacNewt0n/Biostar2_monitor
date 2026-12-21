from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout,
)

from .widgets import heading, search_box
from .guard import ALARM_LABELS, MAX_HELD_SECONDS, MIN_HELD_SECONDS, GuardDoorSettings


class GuardSelection(QDialog):
    def __init__(self, names, selection, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Izvēlies uzraugāmās durvis")
        self.resize(560, 665)
        self.settings = settings.copy()
        self.editing_door = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(10)
        head = QHBoxLayout()
        heading(head, "Uzraudzības iestatījumi", subtitle="BIOSTAR 2   /   APSARDZE", symbol="settings")
        layout.addLayout(head)
        self.search = search_box("Meklē pēc nosaukuma vai durvju ID")
        layout.addWidget(self.search)

        tools = QHBoxLayout()
        for label, state in (("Atzīmēt redzamās", Qt.CheckState.Checked),
                             ("Noņemt redzamās", Qt.CheckState.Unchecked)):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=state: self.check_visible(value))
            tools.addWidget(button)
        layout.addLayout(tools)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        for door_id, name in sorted(names.items(), key=lambda pair: (pair[1].casefold(), pair[0])):
            item = QListWidgetItem(f"{name} · ID {door_id}", self.list)
            item.setData(Qt.ItemDataRole.UserRole, door_id)
            checked = selection is None or door_id in selection
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.current_door = QLabel(objectName="muted")
        self.current_door.setTextFormat(Qt.TextFormat.PlainText)
        self.current_door.setWordWrap(True)
        layout.addWidget(self.current_door)
        parameters = QFormLayout()
        self.location = QLineEdit(placeholderText="Korpuss, stāvs vai telpa")
        self.location.setMaxLength(120)
        parameters.addRow("Atrašanās vieta", self.location)
        self.held_seconds = QSpinBox()
        self.held_seconds.setRange(MIN_HELD_SECONDS, MAX_HELD_SECONDS)
        self.held_seconds.setSuffix(" s")
        self.held_seconds.setToolTip("Monitor aizture no durvju atvēršanas līdz brīdinājumam.")
        parameters.addRow("Atvērtu durvju aizture", self.held_seconds)
        self.siren_output = QLineEdit(placeholderText="Piemēram, DM-20 / OUT1")
        self.siren_output.setMaxLength(64)
        self.siren_output.setToolTip("Kontrolierī konfigurētās sirēnas izejas apzīmējums.")
        parameters.addRow("Sirēnas izeja", self.siren_output)
        self.reset_on_close = QCheckBox("Atiestatīt trauksmi BioStar pēc aizvēršanas")
        self.reset_on_close.setToolTip("Nosūta to pašu durvju komandu, ko poga «Atiestatīt trauksmi…».")
        parameters.addRow(self.reset_on_close)
        self.notifications = {}
        for kind, label in ALARM_LABELS.items():
            checkbox = QCheckBox(label)
            parameters.addRow("Paziņot par" if not self.notifications else "", checkbox)
            self.notifications[kind] = checkbox
        layout.addLayout(parameters)
        self.count = QLabel()
        layout.addWidget(self.count)
        buttons = QDialogButtonBox()
        buttons.addButton("Lietot", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("primary")
        buttons.addButton("Atcelt", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.search.textChanged.connect(self.filter_items)
        self.list.itemChanged.connect(self.update_count)
        self.list.currentItemChanged.connect(self.edit_parameters)
        self.list.setCurrentRow(0)
        if not self.list.count():
            self.edit_parameters(None)
        self.update_count()
        self.search.setFocus()

    def save_parameters(self):
        if self.editing_door is not None:
            enabled = frozenset(kind for kind, box in self.notifications.items() if box.isChecked())
            self.settings[self.editing_door] = GuardDoorSettings(
                location=self.location.text().strip(),
                notifications=enabled,
                siren_output=self.siren_output.text().strip(),
                held_seconds=self.held_seconds.value(),
                reset_on_close=self.reset_on_close.isChecked(),
            )

    def edit_parameters(self, item, previous=None):
        self.save_parameters()
        self.current_door.setText(f"Iestatījumi · {item.text()}" if item else "Nav atrastas durvis")
        self.editing_door = item.data(Qt.ItemDataRole.UserRole) if item else None
        settings = self.settings.get(self.editing_door, GuardDoorSettings())
        self.location.setText(settings.location)
        self.siren_output.setText(settings.siren_output)
        self.held_seconds.setValue(settings.held_seconds)
        self.reset_on_close.setChecked(settings.reset_on_close)
        for field in (self.location, self.siren_output, self.held_seconds, self.reset_on_close):
            field.setEnabled(item is not None)
        for kind, box in self.notifications.items():
            box.setChecked(kind in settings.notifications)
            box.setEnabled(item is not None)

    def accept(self):
        self.save_parameters()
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

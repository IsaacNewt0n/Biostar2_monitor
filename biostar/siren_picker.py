from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QListView, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from .widgets import COLORS


def _label(text="", style="muted"):
    label = QLabel(text, objectName=style)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _combo(title):
    combo = QComboBox()
    combo.setAccessibleName(title)
    combo.setView(QListView())
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMaxVisibleItems(16)
    return combo


class SirenPicker(QFrame):
    def __init__(self, names, settings, catalog):
        super().__init__(objectName="card")
        self.names = names
        self.settings = settings
        self.catalog = catalog
        self.door_id = None
        self.chosen = None
        self.loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(9)
        layout.addWidget(_label("SIRĒNAS ATZĪME MONITOR", "brand"))
        layout.addWidget(_label(
            "Atzīme viena pati neieslēdz releju. Vadībai izmanto «SDK sirēna…» vai BioStar → Door → Alarm.",
        ))
        self.device = _combo("Sirēnas ierīce")
        layout.addWidget(self.device)
        self.counts = _label()
        layout.addWidget(self.counts)
        self.output = _combo("Sirēnas izeja vai relejs")
        layout.addWidget(self.output)
        selection = QHBoxLayout()
        self.current = _label()
        selection.addWidget(self.current, 1)
        self.remove = QPushButton("Noņemt")
        self.remove.setToolTip("Noņemt šīm durvīm izvēlēto Monitor piesaisti")
        self.remove.clicked.connect(self.clear)
        selection.addWidget(self.remove)
        layout.addLayout(selection)

        self.used = QTableWidget(0, 2)
        self.used.setHorizontalHeaderLabels(["Spaile", "Lietojums"])
        self.used.setAccessibleName("Aizņemtās pieslēgvietas")
        self.used.setShowGrid(False)
        self.used.setAlternatingRowColors(True)
        self.used.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.used.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.used.verticalHeader().hide()
        self.used.verticalHeader().setDefaultSectionSize(34)
        self.used.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.used.setColumnWidth(0, 80)
        self.used.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.used, 1)
        self.note = _label()
        layout.addWidget(self.note)
        self.confirm = QCheckBox("Piesaisti pārbaudīju BioStar")
        layout.addWidget(self.confirm)
        self.confirmed = set()
        self.confirm.toggled.connect(self.confirm_choice)
        self.device.currentIndexChanged.connect(self.render)
        self.output.currentIndexChanged.connect(self.select_output)

    def confirm_choice(self, checked):
        if checked:
            self.confirmed.add(self.chosen)
        else:
            self.confirmed.discard(self.chosen)

    def set_door(self, door_id, chosen):
        self.door_id = door_id
        self.chosen = chosen
        self.setEnabled(door_id is not None)
        target = chosen.device_id if chosen else self.catalog.preferred.get(door_id)
        self.show_devices(target)

    def show_devices(self, target):
        with QSignalBlocker(self.device):
            self.device.clear()
            for device in sorted(self.catalog.devices.values(), key=lambda dev: (dev.name.casefold(), dev.id)):
                if device.id not in self.catalog.reader_info:
                    self.device.addItem(device.title, device.id)
            index = self.device.findData(target)
            if index >= 0:
                self.device.setCurrentIndex(index)
            elif self.device.count() > 1:
                self.device.setCurrentIndex(-1)
            self.device.setPlaceholderText("Izvēlies ierīci…" if self.device.count() else "Ierīces nav pieejamas")
        self.render()

    def reserved(self):
        used = self.catalog.occupied.copy()
        for door_id, settings in self.settings.items():
            if door_id != self.door_id and settings.siren_port:
                owner = self.names.get(door_id, f"ID {door_id}")
                used.setdefault(settings.siren_port, f"Sirēna · {owner}")
        return used

    def clear(self):
        self.chosen = None
        self.render()

    def select_output(self):
        port = self.output.currentData()
        if port and not self.loading and port not in self.reserved() and not self.catalog.reason(port):
            self.chosen = port
        self.render()

    def render(self):
        key = self.device.currentData()
        device = self.catalog.devices.get(key)
        model = device.model if device else None
        self.device.setToolTip(self.device.currentText())
        counts = "Modelim nav zināmas pieslēgvietas" if device else "Vispirms izvēlies ierīci"
        if model:
            counts = f"Ieejas  {model.inputs}     Izejas  {model.outputs}     Releji  {model.relays}"
            if model.aux:
                counts += f"     AUX IN  {model.aux}"
        self.counts.setText(counts)
        used = self.reserved()
        with QSignalBlocker(self.output):
            self.output.clear()
            self.output.setPlaceholderText("Izvēlies izeju vai releju…")
            selected = -1
            for port in device.ports() if device else ():
                reason = used.get(port) or self.catalog.reason(port)
                text = f"{port.label}   ·   Aizņemta" if port in used else port.label
                if reason:
                    text += f"   ·   {reason}"
                self.output.addItem(text, port)
                index = self.output.count() - 1
                if reason:
                    item = self.output.model().item(index)
                    item.setEnabled(False)
                    item.setForeground(QColor("#93a4ba"))
                    item.setToolTip(reason)
                elif port == self.chosen:
                    selected = index
            self.output.setCurrentIndex(selected)
        self.output.setEnabled(bool(self.output.count()) and not self.loading and not self.catalog.error)
        self.device.setEnabled(bool(self.device.count()) and not self.loading)
        self.remove.setEnabled(self.chosen is not None and not self.loading)
        selected = f"Monitor atzīme  {self.chosen}" if self.chosen else "Nav atzīmes"
        conflict = self.chosen and (used.get(self.chosen) or self.catalog.reason(self.chosen))
        self.current.setText(selected)
        self.current.setStyleSheet(f"color: {COLORS['warning' if conflict else 'ok']};" if self.chosen else "")
        rows = sorted((p.kind, p.index, p.label, reason) for p, reason in used.items() if p.device_id == key)
        self.used.setRowCount(len(rows))
        for index, (_, _, name, reason) in enumerate(rows):
            port_item = QTableWidgetItem(name)
            port_item.setForeground(QColor(COLORS["warning"]))
            self.used.setItem(index, 0, port_item)
            item = QTableWidgetItem(reason)
            item.setToolTip(reason)
            self.used.setItem(index, 1, item)
        warning = self.catalog.error or self.catalog.unavailable.get(key) or conflict
        partial = self.catalog.partial.get(key)
        with QSignalBlocker(self.confirm):
            self.confirm.setVisible(bool(partial and self.chosen and self.chosen.device_id == key and not conflict))
            self.confirm.setChecked(self.chosen in self.confirmed)
            self.confirm.setEnabled(not self.loading)
        if self.loading:
            self.note.setText("Pārbauda BioStar pieslēgvietas…")
        elif warning:
            self.note.setText(f"Izvēle ierobežota. {warning}")
        elif partial and model:
            warning = partial
            self.note.setText(f"{partial} Aizņemtība pārbaudīta daļēji. Pirms izvēles pārbaudi spaili BioStar.")
        elif device and not model:
            self.note.setText("Modeli nevar noteikt. Lai nepieļautu kļūdu, pieslēgvietu izvēle ir atspējota.")
        elif model and not self.output.count():
            self.note.setText("Šai ierīcei nav sirēnai piemērotu izeju vai releju.")
        else:
            self.note.setText("Aizņemtās spailes nevar izvēlēties. Sarakstā redzamas Monitor un BioStar API uzrādītās piesaistes.")
        self.note.setStyleSheet(f"color: {COLORS['warning']};" if warning else "")

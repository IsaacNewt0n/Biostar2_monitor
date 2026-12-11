from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout,
)

from .demo import DemoClient
from .jobs import Job


ACTIONS = {
    "unlock": "Atbloķēt",
    "lock": "Bloķēt",
    "clear_alarm": "Dzēst trauksmi",
}


class DoorDialog(QDialog):
    def __init__(self, client, pool, parent):
        super().__init__(parent)
        self.client = client
        self.pool = pool
        self.job = None
        self.expired = False
        self.doors = []
        self.setWindowTitle("Durvju vadība")
        self.resize(540, 440)
        layout = QVBoxLayout(self)
        self.filter = QLineEdit(placeholderText="Durvju ID vai nosaukums")
        self.filter.textChanged.connect(self.filter_doors)
        layout.addWidget(self.filter)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.selection_changed)
        layout.addWidget(self.list)
        self.sensor = QLabel("Durvju sensors: —")
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.sensor)
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        self.refresh = QPushButton("Atjaunot")
        self.refresh.clicked.connect(self.refresh_doors)
        buttons.addWidget(self.refresh)
        self.actions = {}
        for command, label in ACTIONS.items():
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, action=command: self.send_command(action))
            buttons.addWidget(button)
            self.actions[command] = button
        layout.addLayout(buttons)
        self.timer = QTimer(self, interval=5000)
        self.timer.timeout.connect(self.update_sensor)
        self.refresh_doors()
        self.timer.start()

    def selected_id(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def filter_doors(self):
        previous = self.selected_id()
        query = self.filter.text().strip().casefold()
        self.list.clear()
        for door in self.doors:
            door_id = str(door.get("id", ""))
            name = str(door.get("name") or "")
            if door_id.isascii() and door_id.isdecimal() and (
                query in door_id or query in name.casefold()
            ):
                item = QListWidgetItem(f"{name or 'Durvis'} · ID {door_id}", self.list)
                item.setData(Qt.ItemDataRole.UserRole, door_id)
                if door_id == previous:
                    self.list.setCurrentItem(item)

    def selection_changed(self):
        self.sensor.setText("Durvju sensors: —")
        self.update_buttons()
        self.update_sensor()

    def update_buttons(self):
        available = self.job is None
        self.refresh.setEnabled(available)
        self.filter.setEnabled(available)
        self.list.setEnabled(available)
        for button in self.actions.values():
            button.setEnabled(available and self.selected_id() is not None)

    def start_job(self, action, callback):
        if self.job is not None:
            return
        self.job = Job(action)
        self.job.signals.done.connect(lambda result: self.completed(callback, result))
        self.job.signals.failed.connect(self.failed)
        self.update_buttons()
        self.pool.start(self.job)

    def completed(self, callback, result):
        self.job = None
        self.update_buttons()
        callback(result)

    def failed(self, message, expired):
        self.job = None
        self.expired = expired
        self.sensor.setText("Durvju sensors: nav datu")
        self.message.setText(message)
        self.update_buttons()
        if expired:
            self.reject()

    def refresh_doors(self):
        self.message.setText("Ielādē durvju sarakstu…")
        self.start_job(self.client.list_doors, self.show_doors)

    def show_doors(self, doors):
        self.doors = doors
        prefix = "Demonstrācija · " if isinstance(self.client, DemoClient) else ""
        self.message.setText(f"{prefix}Izvēlies durvis no saraksta.")
        self.filter_doors()

    def update_sensor(self):
        door_id = self.selected_id()
        if door_id is not None and self.job is None:
            self.start_job(lambda: self.client.door(door_id), self.show_sensor)

    def show_sensor(self, door):
        value = door.get("sensor_status")
        label = {"open": "Atvērtas", "closed": "Aizvērtas"}.get(str(value).strip().lower())
        self.sensor.setText(f"Durvju sensors: {label or 'nav datu'}")

    def send_command(self, command):
        item = self.list.currentItem()
        if item is None or self.job is not None:
            return
        door_id = self.selected_id()
        self.timer.stop()
        try:
            if QMessageBox.question(
                self, "Apstiprini durvju komandu", f"{ACTIONS[command]} — {item.text()}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
            self.message.setText("Nosūta durvju komandu…")
            self.start_job(lambda: self.client.door_command(door_id, command), self.command_completed)
        finally:
            self.timer.start()

    def command_completed(self, _):
        self.message.setText("Komanda pieņemta.")
        self.update_sensor()

    def done(self, result):
        if self.job is None:
            self.timer.stop()
            super().done(result)

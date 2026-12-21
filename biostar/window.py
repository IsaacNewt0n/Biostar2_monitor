from datetime import datetime, timezone
from math import ceil

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QThreadPool, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGraphicsOpacityEffect, QGridLayout,
    QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .api import BioStarClient, BioStarError, SessionExpired
from .demo import DemoClient
from .doors import DoorDialog
from .guard import (
    ALARM_LABELS, CLOSED, FORCED, HELD, OPENED, SENSOR_LABELS, GuardDoorSettings, update_door_states,
)
from .guard_history import GuardHistory
from .guard_selection import GuardSelection
from .jobs import Job


DEVICE_STATUS = {"0": "Atvienota", "1": "Tiešsaistē", "2": "Sinhronizācijas kļūda"}


def display_ref(value, *keys):
    if isinstance(value, list):
        return ", ".join(display_ref(item, *keys) for item in value) or "—"
    if isinstance(value, dict):
        return next((str(value[key]) for key in keys if value.get(key)), "—")
    return "—" if value is None or value == "" else str(value)


def local_time(value):
    if not value:
        return "—"
    try:
        timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone().strftime("%d.%m.%Y %H:%M:%S")
    except ValueError:
        return str(value)


def event_card_id(event):
    value = event.get("card_id")
    if isinstance(value, dict):
        value = value.get("card_id")
    if type(value) not in (str, int):
        return "—"
    card_id = str(value).strip()
    return card_id or "—"


class MonitorWindow(QMainWindow):
    def __init__(self, *, test_mode=False):
        super().__init__()
        self.client = None
        self.job = None
        self.ca_file = None
        self.guard_selection = None
        self.guard_settings = {}
        self.guard_notices = []
        self.guard_catalog = {}
        self.guard_states = {}
        self.guard_updated = None
        self.guard_stale = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.setMinimumSize(720, 600)
        self.resize(1040, 710)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(14)
        layout.addWidget(self.label("SUPREMA  /  BIOSTAR 2", "brand"))
        layout.addWidget(self.label("Piekļuves kontroles pārskats", "title"))
        layout.addWidget(self.connection_panel())

        overview = QWidget()
        cards = QHBoxLayout(overview)
        cards.setContentsMargins(0, 0, 0, 0)
        self.device_count = self.card(cards, "Reģistrētās ierīces")
        self.online_count = self.card(cards, "Ierīces tiešsaistē")
        self.event_count = self.card(cards, "Ielādētie notikumi · pēdējās 24 h")
        layout.addWidget(overview)

        tools = QHBoxLayout()
        self.status = self.label("Ievadi servera adresi vai atver demonstrāciju.", "muted")
        self.status.setWordWrap(True)
        tools.addWidget(self.status, 1)
        self.refresh = QPushButton("Atjaunot")
        self.refresh.clicked.connect(self.reload)
        self.disconnect = QPushButton("Atvienot")
        self.disconnect.clicked.connect(self.reset)
        tools.addWidget(self.refresh)
        self.doors_button = QPushButton("Durvis…")
        self.doors_button.clicked.connect(self.open_doors)
        tools.addWidget(self.doors_button)
        guard_button = QPushButton("Apsardze…", objectName="guardSelect")
        guard_button.clicked.connect(self.show_guard_window)
        tools.addWidget(guard_button)
        tools.addWidget(self.disconnect)
        layout.addLayout(tools)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.tabs = QTabWidget()
        self.events = self.table(["Laiks (lokālais)", "Lietotājs", "Kartes ID", "Ierīce", "Durvis", "Kods"])
        self.events.horizontalHeaderItem(2).setToolTip(
            "Kartes ID no konkrētā BioStar notikuma. — nozīmē, ka kartes ID nav pieejams."
        )
        self.devices = self.table(["Ierīce", "ID", "Statuss"])
        self.tabs.addTab(self.events, "Notikumu žurnāls")
        self.tabs.addTab(self.devices, "Ierīces")
        self.guard_window = QDialog(self)
        self.guard_window.setWindowTitle("BioStar 2 Monitor · Apsardze")
        self.guard_window.resize(1090, 590)
        self.guard_history = GuardHistory(self.guard_window)
        guard_layout = QVBoxLayout(self.guard_window)
        guard_layout.setContentsMargins(14, 14, 14, 14)
        guard_layout.setSpacing(10)
        guard_header = QHBoxLayout()
        guard_header.addWidget(self.label("Durvju uzraudzība", "guardTitle"), 1)
        self.guard_select = QPushButton("Izvēlēties durvis…", objectName="guardSelect")
        self.guard_select.clicked.connect(self.open_guard_selection)
        self.guard_history_button = QPushButton("Neatļautas atvēršanas vēsture…")
        self.guard_history_button.clicked.connect(self.open_guard_history)
        self.guard_sound = QCheckBox("Trauksmes skaņa")
        self.guard_sound.setChecked(True)
        guard_header.addWidget(self.guard_sound)
        guard_header.addWidget(self.guard_history_button)
        guard_header.addWidget(self.guard_select)
        guard_layout.addLayout(guard_header)
        summary = QHBoxLayout()
        self.guard_door_count = self.card(summary, "Uzraudzītās durvis")
        self.guard_open_count = self.card(summary, "Pēdējoreiz atvērtas")
        self.guard_alarm_count = self.card(summary, "Aktīvās trauksmes")
        guard_layout.addLayout(summary)
        self.guard_pulse = QVariantAnimation(self, duration=460)
        self.guard_pulse.setStartValue(QColor("#ffaca5"))
        self.guard_pulse.setEndValue(QColor("#ff7f77"))
        self.guard_pulse.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.guard_pulse.valueChanged.connect(
            lambda color: self.guard_alarm_count.setStyleSheet(f"color: {color.name()};")
        )
        self.guard_status = self.label("Nav savienojuma.", "muted")
        self.guard_status.setWordWrap(True)
        guard_layout.addWidget(self.guard_status)
        self.guard_notice = QFrame(objectName="guardNotice")
        notice_layout = QHBoxLayout(self.guard_notice)
        self.guard_notice_text = self.label("", "guardNoticeText")
        self.guard_notice_text.setWordWrap(True)
        notice_layout.addWidget(self.guard_notice_text, 1)
        dismiss = QPushButton("Apstiprināt")
        dismiss.clicked.connect(self.dismiss_guard_notice)
        notice_layout.addWidget(dismiss)
        self.guard_notice.hide()
        guard_layout.addWidget(self.guard_notice)
        self.guard = self.table(["Durvju ID", "Durvis un atrašanās vieta", "Sensora stāvoklis",
                                 "Aktīvās trauksmes", "Pēdējais notikums", "Sirēnas izeja", "Taimeris"])
        self.guard.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.guard.horizontalHeaderItem(2).setToolTip("Pēdējais zināmais durvju sensora stāvoklis.")
        self.guard.horizontalHeaderItem(6).setToolTip(
            "Atlikušās sekundes / iestatītā aizture līdz Monitor trauksmei."
        )
        header = self.guard.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 76), (2, 155), (3, 202), (4, 154), (5, 144), (6, 105)):
            self.guard.setColumnWidth(column, width)
        guard_layout.addWidget(self.guard, 1)
        self.guard_reset = QPushButton("Atiestatīt trauksmi…")
        self.guard_reset.clicked.connect(self.reset_guard_alarm)
        self.guard.itemSelectionChanged.connect(self.update_guard_reset)
        guard_actions = QHBoxLayout()
        self.guard_demo_controls = QWidget()
        demo_actions = QHBoxLayout(self.guard_demo_controls)
        demo_actions.setContentsMargins(0, 0, 0, 0)
        demo_actions.addWidget(QLabel("Demonstrācija"))
        for code, label in ((OPENED, "Atvērt"), (FORCED, "Atvērt piespiedu kārtā"), (CLOSED, "Aizvērt")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, event=code: self.simulate_guard_sensor(event))
            demo_actions.addWidget(button)
        self.guard_demo_siren = QLabel()
        demo_actions.addWidget(self.guard_demo_siren)
        self.guard_demo_controls.hide()
        guard_actions.addWidget(self.guard_demo_controls)
        guard_actions.addStretch()
        guard_actions.addWidget(self.guard_reset)
        guard_layout.addLayout(guard_actions)
        self.guard_reset_status = self.label("", "muted")
        self.guard_reset_status.setWordWrap(True)
        guard_layout.addWidget(self.guard_reset_status)
        layout.addWidget(self.tabs, 1)
        self.effect = QGraphicsOpacityEffect(self.tabs)
        self.effect.setOpacity(1)
        self.tabs.setGraphicsEffect(self.effect)
        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(240)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.timer = QTimer(self)
        self.timer.setInterval(5_000)
        self.timer.timeout.connect(self.reload)
        self.guard_timer = QTimer(self, interval=1_000)
        self.guard_timer.timeout.connect(self.tick_guard)
        self.test_mode.setChecked(test_mode)
        self.test_mode.toggled.connect(self.update_test_mode)
        self.update_test_mode(test_mode)

    @staticmethod
    def label(text, style):
        label = QLabel(text)
        label.setObjectName(style)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    def connection_panel(self):
        panel = QFrame(objectName="connection")
        grid = QGridLayout(panel)
        grid.setContentsMargins(14, 12, 14, 12)
        self.address = QLineEdit()
        self.address.setPlaceholderText("https://biostar.example")
        self.username = QLineEdit()
        self.username.setPlaceholderText("Lietotājvārds")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Parole")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.connect_server)
        self.connect_button = QPushButton("Pieslēgties", objectName="primary")
        self.connect_button.clicked.connect(self.connect_server)
        self.cert_button = QPushButton("PEM sertifikāts…")
        self.cert_button.clicked.connect(self.select_certificate)
        self.test_mode = QCheckBox("Tests bez sertifikāta pārbaudes")
        self.test_mode.setToolTip("Izmanto tikai ar testa serveri un testa kontu.")
        self.demo = QPushButton("Demonstrācija")
        self.demo.clicked.connect(self.start_demo)

        grid.addWidget(self.label("BioStar serveris", "muted"), 0, 0, 1, 2)
        grid.addWidget(self.address, 1, 0, 1, 2)
        grid.addWidget(self.username, 1, 2)
        grid.addWidget(self.password, 1, 3)
        grid.addWidget(self.connect_button, 1, 4)
        grid.addWidget(self.cert_button, 2, 0)
        grid.addWidget(self.test_mode, 2, 1, 1, 3)
        grid.addWidget(self.demo, 2, 4)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)
        return panel

    def card(self, layout, title):
        card = QFrame(objectName="card")
        box = QVBoxLayout(card)
        box.setContentsMargins(15, 11, 15, 11)
        box.addWidget(self.label(title, "muted"))
        metric = self.label("—", "metric")
        box.addWidget(metric)
        layout.addWidget(card, 1)
        return metric

    @staticmethod
    def table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(34)
        return table

    @staticmethod
    def populate(table, rows):
        table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, value in enumerate(row):
                table.setItem(index, column, QTableWidgetItem(value))

    def select_certificate(self):
        path, _ = QFileDialog.getOpenFileName(self, "Izvēlies uzticamu PEM sertifikātu",
                                              "", "Sertifikāti (*.pem *.crt *.cer)")
        if path:
            self.ca_file = path
            self.cert_button.setText("PEM izvēlēts")
            self.cert_button.setToolTip(path)
        elif self.ca_file:
            self.ca_file = None
            self.cert_button.setText("PEM sertifikāts…")
            self.cert_button.setToolTip("")

    def connect_server(self):
        if self.job or self.client:
            return
        address = self.address.text()
        username = self.username.text().strip()
        password = self.password.text()
        if not (address.strip() and username and password):
            self.status.setText("Ievadi servera adresi, lietotājvārdu un paroli.")
            return
        self.password.clear()
        ca_file = self.ca_file
        verify = not self.test_mode.isChecked()

        def connect():
            client = BioStarClient(address, ca_file, verify=verify)
            client.login(username, password)
            return self.read_snapshot(client)

        self.start_job(connect, "Pieslēdzas BioStar serverim…")

    def start_demo(self):
        if self.job or self.client:
            return
        client = DemoClient()
        self.start_job(lambda: self.read_snapshot(client), "Ielādē demonstrāciju…")

    @staticmethod
    def read_snapshot(client):
        devices, events = client.snapshot()
        try:
            doors = client.list_doors()
        except SessionExpired:
            raise
        except BioStarError:
            doors = None
        return client, devices, events, doors, datetime.now(timezone.utc)

    def reload(self):
        if self.client and not self.job:
            client = self.client
            self.start_job(lambda: self.read_snapshot(client), "Atjauno datus…")

    def open_doors(self):
        if self.client is None or self.job is not None:
            return
        self.timer.stop()
        self.guard_timer.stop()
        dialog = DoorDialog(self.client, self.pool, self)
        dialog.exec()
        expired = dialog.expired
        dialog.deleteLater()
        if expired:
            self.on_error("Sesija beigusies. Pieslēdzies vēlreiz.", True)
        else:
            self.timer.start()
            self.reload()

    def start_job(self, action, message):
        self.status.setText(message)
        self.job = Job(action)
        self.job.signals.done.connect(self.on_snapshot)
        self.job.signals.failed.connect(self.on_error)
        self.set_busy(True)
        self.pool.start(self.job)

    def update_test_mode(self, enabled):
        title = "BioStar 2 Monitor"
        if enabled:
            title += " · Tests bez sertifikāta pārbaudes"
        self.setWindowTitle(title)
        self.set_busy(self.job is not None)

    def set_busy(self, busy):
        can_connect = not busy and self.client is None
        for widget in (self.address, self.username, self.password,
                       self.connect_button, self.demo, self.test_mode):
            widget.setEnabled(can_connect)
        self.cert_button.setEnabled(can_connect and not self.test_mode.isChecked())
        self.refresh.setEnabled(not busy and self.client is not None)
        self.doors_button.setEnabled(not busy and self.client is not None)
        self.guard_select.setEnabled(not busy and self.client is not None)
        self.guard_history_button.setEnabled(self.client is not None)
        self.disconnect.setEnabled(not busy and self.client is not None)
        self.progress.setVisible(busy)
        self.update_guard_reset()

    def reset(self):
        self.client = None
        self.guard_history.clear_session()
        self.timer.stop()
        self.guard_timer.stop()
        self.events.setRowCount(0)
        self.devices.setRowCount(0)
        self.guard_selection = None
        self.guard_catalog.clear()
        self.guard_settings.clear()
        self.guard_reset_status.clear()
        self.guard_sound.setChecked(True)
        self.dismiss_guard_notice()
        self.guard_states.clear()
        self.guard_updated = None
        self.guard_stale = False
        self.render_guard()
        for metric in (self.device_count, self.online_count, self.event_count):
            metric.setText("—")
        self.status.setText("Atvienots.")
        self.set_busy(False)

    def on_error(self, message, expired):
        self.job = None
        if expired:
            self.reset()
        elif self.client:
            message += " Tablās redzami iepriekš ielādētie dati."
            self.guard_stale = True
            self.render_guard()
        self.status.setText(message)
        self.set_busy(False)

    def selected_guard_door(self):
        rows = self.guard.selectionModel().selectedRows()
        return self.guard.item(rows[0].row(), 0).text() if rows else None

    def update_guard_reset(self):
        door_id = self.selected_guard_door()
        available = (
            self.client is not None and self.job is None
            and door_id is not None and door_id.isascii() and door_id.isdecimal()
        )
        self.guard_reset.setEnabled(available)
        demo = isinstance(self.client, DemoClient)
        self.guard_demo_controls.setVisible(demo)
        self.guard_demo_controls.setEnabled(available)
        if demo:
            door = self.client.doors.get(door_id)
            if door:
                self.guard_demo_siren.setText("Sirēna skan" if door["siren_on"] else "Sirēna klusa")
            else:
                self.guard_demo_siren.clear()

    def simulate_guard_sensor(self, event):
        client = self.client
        door_id = self.selected_guard_door()
        if not isinstance(client, DemoClient) or door_id not in client.doors or self.job is not None:
            return

        def simulate():
            client.set_door_sensor(door_id, event)
            return self.read_snapshot(client)

        self.start_job(simulate, "Atjauno demonstrācijas sensoru…")

    def reset_guard_alarm(self):
        door_id = self.selected_guard_door()
        client = self.client
        if not self.guard_reset.isEnabled() or door_id is None:
            return
        answer = QMessageBox.question(
            self.guard_window, "Atiestatīt trauksmi",
            f"Nosūtīt trauksmes atiestatīšanu durvīm ID {door_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes or self.client is not client or self.job is not None:
            return

        def clear_alarm():
            client.door_command(door_id, "clear_alarm")
            return door_id

        self.guard_reset_status.setText(f"Durvis {door_id} · nosūta atiestatīšanu…")
        self.job = Job(clear_alarm)
        self.job.signals.done.connect(self.guard_reset_done)
        self.job.signals.failed.connect(self.guard_reset_failed)
        self.set_busy(True)
        self.pool.start(self.job)

    def guard_reset_done(self, door_id):
        self.job = None
        previous = self.guard_alarms()
        if door_id in self.guard_states:
            self.guard_states[door_id].clear_alarms()
        self.update_guard_notices(previous)
        self.render_guard()
        self.guard_reset_status.setText("BioStar pieņēma komandu.")
        self.reload()

    def guard_reset_failed(self, message, expired):
        self.job = None
        if expired:
            self.on_error(message, True)
        self.guard_reset_status.setText(f"Atiestatīšana neizdevās. {message}")
        self.set_busy(False)

    def auto_reset_door_ids(self):
        return {
            door_id for door_id, settings in self.guard_settings.items()
            if settings.reset_on_close and door_id.isascii() and door_id.isdecimal()
            and (self.guard_selection is None or door_id in self.guard_selection)
        }

    def reset_closed_guard_alarms(self):
        door_ids = [
            door_id for door_id, state in self.guard_states.items()
            if state.sensor == "closed" and state.reset_attempts_left
        ]
        if not door_ids:
            return
        client = self.client
        for door_id in door_ids:
            self.guard_states[door_id].reset_attempts_left -= 1

        def clear():
            cleared, failures = [], {}
            for door_id in door_ids:
                try:
                    client.door_command(door_id, "clear_alarm")
                except SessionExpired:
                    raise
                except BioStarError as exc:
                    failures[door_id] = str(exc)
                else:
                    cleared.append(door_id)
            return cleared, failures

        self.guard_reset_status.setText("Nosūta aizvērto durvju trauksmju atiestatīšanu…")
        self.job = Job(clear)
        self.job.signals.done.connect(self.auto_guard_reset_done)
        self.job.signals.failed.connect(self.guard_reset_failed)
        self.set_busy(True)
        self.pool.start(self.job)

    def auto_guard_reset_done(self, result):
        self.job = None
        cleared, failures = result
        lines = []
        if cleared:
            for door_id in cleared:
                self.guard_states[door_id].clear_alarms()
            lines.append(f"BioStar pieņēma automātisko atiestatīšanu durvīm ID {', '.join(cleared)}.")
        for door_id, message in failures.items():
            lines.append(f"Durvis ID {door_id} · automātiskā atiestatīšana neizdevās. {message}")
        self.guard_reset_status.setText("\n".join(lines))
        self.set_busy(False)

    def show_guard_window(self):
        self.guard_window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.guard_window.showNormal()
        self.guard_window.raise_()
        self.guard_window.activateWindow()

    def open_guard_history(self):
        if self.client is not None:
            self.guard_history.show_history(self.client, self.guard_names())

    def dismiss_guard_notice(self):
        self.guard_notices.clear()
        self.guard_notice_text.clear()
        self.guard_notice.hide()

    def open_guard_selection(self):
        if self.client is None or self.job is not None:
            return
        self.job = Job(self.client.list_doors)
        self.job.signals.done.connect(self.choose_guard_doors)
        self.job.signals.failed.connect(self.guard_catalog_error)
        self.set_busy(True)
        self.pool.start(self.job)

    def guard_catalog_error(self, message, expired):
        if expired:
            self.on_error(message, expired)
            return
        self.status.setText(f"Neizdevās ielādēt durvju sarakstu. {message}")
        self.choose_guard_doors(None)

    def choose_guard_doors(self, doors):
        self.job = None
        self.set_busy(False)
        client = self.client
        if doors is not None:
            self.update_guard_catalog(doors)
        names = self.guard_names()
        self.render_guard()
        if not names:
            return
        dialog = GuardSelection(names, self.guard_selection, self.guard_settings, self.guard_window)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if accepted and self.client is client:
            selection = dialog.selection()
            self.guard_selection = None if selection == names.keys() else selection
            self.guard_settings.update(dialog.settings)
            for door_id in self.guard_states.keys() - self.auto_reset_door_ids():
                self.guard_states[door_id].reset_attempts_left = 0
            self.update_guard_notices(self.guard_alarms())
            self.render_guard()
            self.tick_guard()
        dialog.deleteLater()

    def update_guard_catalog(self, doors):
        indexed = {
            str(row["id"]): row for row in doors
            if type(row.get("id")) in (str, int) and str(row["id"]).strip()
        }
        self.guard_catalog = {
            door_id: str(row.get("name") or f"Durvis {door_id}") for door_id, row in indexed.items()
        }
        return indexed

    def guard_names(self):
        names = dict(self.guard_catalog)
        for door_id, state in self.guard_states.items():
            names.setdefault(door_id, str(state.name or f"Durvis {door_id}"))
        return names

    def guard_alarms(self):
        return {
            (door_id, kind): started
            for door_id, state in self.guard_states.items()
            if self.guard_selection is None or door_id in self.guard_selection
            for kind, started in state.alarms.items()
        }

    def update_guard(self, events, doors, observed_at):
        previous = self.guard_alarms()
        indexed = self.update_guard_catalog(doors) if doors is not None else {}
        update_door_states(self.guard_states, events, indexed, observed_at, self.auto_reset_door_ids())
        self.guard_updated = observed_at.astimezone()
        self.guard_stale = False
        self.expire_guard_timers(observed_at)
        self.render_guard()
        self.update_guard_notices(previous)

    def expire_guard_timers(self, now):
        changed = False
        if self.guard_stale:
            return changed
        for door_id, state in self.guard_states.items():
            if self.guard_selection is not None and door_id not in self.guard_selection:
                continue
            deadline = state.held_deadline(self.guard_settings.get(door_id, GuardDoorSettings()))
            if deadline is not None and deadline <= now:
                state.start_alarm(HELD, deadline)
                changed = True
        return changed

    def tick_guard(self):
        now = datetime.now(timezone.utc)
        previous = self.guard_alarms()
        if self.expire_guard_timers(now):
            self.render_guard()
            self.update_guard_notices(previous)
        else:
            for row in range(self.guard.rowCount()):
                door_id = self.guard.item(row, 0).text()
                timer = self.guard.item(row, 6)
                text = self.guard_timer_text(door_id, now)
                if timer.text() != text:
                    timer.setText(text)

    def update_guard_notices(self, previous):
        active = self.guard_alarms()
        self.guard_notices = [
            (key, started, message) for key, started, message in self.guard_notices
            if active.get(key) == started
        ]
        notices = []
        names = self.guard_names()
        for key, started in active.items():
            door_id, kind = key
            settings = self.guard_settings.get(door_id, GuardDoorSettings())
            if kind not in settings.notifications or previous.get(key) == started:
                continue
            label = names[door_id]
            if settings.location:
                label += f" · {settings.location}"
            if settings.siren_output:
                label += f" · Sirēnas izeja {settings.siren_output}"
            when = started.astimezone().strftime("%H:%M:%S")
            notices.append((key, started, f"{when} · {ALARM_LABELS[kind]} · {label} (ID {door_id})"))
        self.guard_notices = sorted(self.guard_notices + notices, key=lambda notice: notice[1])[-3:]
        self.guard_notice_text.setText("\n".join(message for _, _, message in self.guard_notices))
        self.guard_notice.setVisible(bool(self.guard_notices))
        if notices:
            if not self.guard_window.isVisible() or self.guard_window.isMinimized():
                self.guard_window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                self.guard_window.showNormal()
            QApplication.alert(self.guard_window, 5000)
            if self.guard_sound.isChecked():
                QApplication.beep()
            self.guard_pulse.stop()
            self.guard_pulse.start()

    def guard_timer_text(self, door_id, now):
        state = self.guard_states.get(door_id)
        settings = self.guard_settings.get(door_id, GuardDoorSettings())
        deadline = state.held_deadline(settings) if state and not self.guard_stale else None
        if deadline is None:
            return f"{settings.held_seconds} s"
        remaining = max(0, min(settings.held_seconds, ceil((deadline - now).total_seconds())))
        return f"{remaining} / {settings.held_seconds} s"

    def render_guard(self):
        names = self.guard_names()
        if self.guard_selection is not None:
            names = {door_id: names.get(door_id, f"Durvis {door_id}") for door_id in self.guard_selection}
        rows = []
        open_count = alarm_count = 0
        now = datetime.now(timezone.utc)
        for door_id, name in names.items():
            state = self.guard_states.get(door_id)
            sensor = SENSOR_LABELS.get(state.sensor, "Nav datu") if state else "Nav datu"
            alarms = state.alarms if state else {}
            timestamp = state.last_event if state else None
            open_count += bool(state and state.sensor == "open")
            alarm_count += len(alarms)
            settings = self.guard_settings.get(door_id, GuardDoorSettings())
            if settings.location:
                name += f" · {settings.location}"
            rows.append((door_id, name, sensor, ", ".join(ALARM_LABELS[kind] for kind in alarms) or "—",
                         timestamp.astimezone().strftime("%d.%m.%Y %H:%M:%S") if timestamp else "—",
                         settings.siren_output or "—", self.guard_timer_text(door_id, now)))
        rows.sort(key=lambda row: (row[3] == "—", row[1].casefold(), row[0]))
        selected = self.selected_guard_door()
        self.guard.clearSelection()
        self.populate(self.guard, rows)
        for index, row in enumerate(rows):
            if row[0] == selected:
                self.guard.selectRow(index)
        for index, row in enumerate(rows):
            sensor_color = {"Atvērtas": "#f5c27b", "Aizvērtas": "#7cead5"}.get(row[2], "#a7b9d1")
            self.guard.item(index, 2).setForeground(QColor(sensor_color))
            self.guard.item(index, 5).setToolTip(row[5])
            if row[3] != "—":
                for column in range(self.guard.columnCount()):
                    self.guard.item(index, column).setBackground(QColor("#342331"))
                self.guard.item(index, 3).setForeground(QColor("#ff9a91"))
                self.guard.item(index, 3).setToolTip(row[3])
        for metric, value in ((self.guard_door_count, len(rows)), (self.guard_open_count, open_count),
                              (self.guard_alarm_count, alarm_count)):
            metric.setText(str(value) if self.client else "—")
        if not alarm_count:
            self.guard_pulse.stop()
        self.guard_alarm_count.setStyleSheet("color: #ff7f77;" if alarm_count else "")
        title = "BioStar 2 Monitor · Apsardze"
        self.guard_window.setWindowTitle(f"{title} ({alarm_count})" if alarm_count else title)
        if self.client is None:
            self.guard_status.setText("Nav savienojuma.")
        elif self.guard_stale:
            self.guard_status.setText("Atjaunošana neizdevās. Redzami iepriekš ielādētie dati.")
        elif self.guard_selection == set():
            self.guard_status.setText("Nav izvēlētas durvis. Uzraudzības skaņa ir izslēgta.")
        elif self.guard_updated:
            mode = "Visas durvis" if self.guard_selection is None else "Tikai izvēlētās durvis"
            self.guard_status.setText(f"{mode} · atjaunots {self.guard_updated:%H:%M:%S}")

    def on_snapshot(self, result):
        self.job = None
        self.client, devices, events, doors, observed_at = result
        self.populate(self.devices, [
            (display_ref(row.get("name")), display_ref(row.get("id")),
             DEVICE_STATUS.get(str(row.get("status")), display_ref(row.get("status"))))
            for row in devices
        ])
        self.populate(self.events, [
            (local_time(row.get("datetime")), display_ref(row.get("user_id"), "name", "user_id", "id"),
             event_card_id(row),
             display_ref(row.get("device_id"), "name", "id"), display_ref(row.get("door_id"), "name", "id"),
             display_ref(row.get("event_type_id"), "code", "id"))
            for row in events
        ])
        self.device_count.setText(str(len(devices)))
        self.online_count.setText(str(sum(str(row.get("status")) == "1" for row in devices)))
        self.event_count.setText(str(len(events)))
        self.update_guard(events, doors, observed_at)
        mode = "Demonstrācija" if isinstance(self.client, DemoClient) else "Savienots"
        self.status.setText(f"{mode} · atjaunots {datetime.now():%H:%M:%S}")
        self.timer.start()
        if not self.guard_timer.isActive():
            self.guard_timer.start()
        self.set_busy(False)
        self.fade.stop()
        self.fade.setStartValue(0.55)
        self.fade.setEndValue(1.0)
        self.fade.start()
        self.reset_closed_guard_alarms()

    def closeEvent(self, event):
        if self.job:
            self.status.setText("Pagaidi, līdz beidzas servera pieprasījums.")
            event.ignore()
            return
        super().closeEvent(event)

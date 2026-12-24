from datetime import datetime, timezone
from math import ceil
from pathlib import Path

from PySide6.QtCore import QThreadPool, QTimer, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QSizePolicy,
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
from .module_tree import ModuleTree
from .overview import DEVICE_STATUS, display_ref, event_row
from .ports import Port, PortCatalog
from .siren_check import SirenCheck
from .sdk_sirens import Sirens
from .snapshot import read_snapshot
from .widgets import COLORS, CountdownDelegate, StatusDelegate, button, icon, heading, metric, search_box


class MonitorWindow(QMainWindow):
    def __init__(self, *, test_mode=False):
        super().__init__()
        self.client = None
        self.job = None
        self.ca_file = None
        self.door_dialog = None
        self.guard_selection = set()
        self.guard_settings = {}
        self.port_catalog = PortCatalog()
        self.checked_ports = None
        self.guard_dialog = None
        self.siren_check = None
        self.guard_notices = []
        self.guard_catalog = {}
        self.guard_states = {}
        self.guard_updated = None
        self.guard_stale = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.type_names = {}
        self.doors_missing = False
        self.more_events = False
        self.guard_has_data = False
        self.setMinimumHeight(580)
        self.resize(1220, 760)
        self.setWindowIcon(icon("shield", COLORS["ok"], 40))

        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(12)
        self.login = self.connection_panel()
        layout.addWidget(self.login, 1, Qt.AlignmentFlag.AlignCenter)

        self.dashboard = QWidget()
        layout.addWidget(self.dashboard, 1)
        overview = QVBoxLayout(self.dashboard)
        overview.setContentsMargins(0, 0, 0, 0)
        overview.setSpacing(16)
        header = QHBoxLayout()
        heading(header, "Piekļuves pārskats")
        self.session = self.label("", "session")
        header.addWidget(self.session, 0, Qt.AlignmentFlag.AlignVCenter)
        self.refresh = button("Atjaunot", "refresh", self.reload)
        self.disconnect = button("Atvienot", "exit", self.reset)
        self.doors_button = button("Durvis…", "door", self.open_doors)
        self.guard_button = button("Apsardze…", "shield", self.show_guard_window, primary=True)
        for action in (self.refresh, self.doors_button, self.guard_button, self.disconnect):
            header.addWidget(action)
        overview.addLayout(header)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.device_count = metric(cards, "Reģistrētās ierīces", "devices", "info",
                                   lambda: self.overview_view(1))
        self.online_count = metric(cards, "Tiešsaistē", "online", "ok",
                                   lambda: self.overview_view(1, "ok"))
        self.event_count = metric(cards, "Notikumi · 24 h", "log", "violet",
                                   lambda: self.overview_view(0))
        self.alarm_count = metric(cards, "Trauksmes / incidenti", "alarm", "danger",
                                   lambda: self.guard_view("attention"))
        overview.addLayout(cards)

        self.tabs = QTabWidget()
        self.events = self.table(["Vietējais laiks", "Lietotājs", "Kartes ID", "Ierīce", "Durvis", "Kods", "Notikums"])
        self.events.horizontalHeaderItem(2).setToolTip(
            "Kartes ID no konkrētā BioStar notikuma. — nozīmē, ka kartes ID nav pieejams."
        )
        header = self.events.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.moveSection(6, 1)
        for index, width in enumerate((157, 145, 98, 188, 138, 72, 235)):
            self.events.setColumnWidth(index, width)
        header.setStretchLastSection(True)
        self.devices = self.table(["Ierīce", "ID", "Statuss", "Modelis un pieslēgums"])
        device_header = self.devices.horizontalHeader()
        device_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate((320, 130, 162)):
            self.devices.setColumnWidth(column, width)
        device_header.setStretchLastSection(True)
        self.events.setItemDelegateForColumn(6, StatusDelegate(self.events))
        self.devices.setItemDelegateForColumn(2, StatusDelegate(self.devices))
        self.tabs.addTab(self.events, icon("log"), "Notikumu žurnāls")
        self.tabs.addTab(self.devices, icon("devices"), "Ierīces")
        self.modules = ModuleTree()
        self.tabs.addTab(self.modules, icon("settings"), "Kontrolieri un moduļi")
        self.search = search_box("Meklē žurnālā…")
        self.search.setMinimumWidth(190)
        self.search.textChanged.connect(self.filter_overview)
        self.category = QComboBox()
        self.category.setAccessibleName("Notikumu veids")
        for label, key in (("Visi notikumi", ""), ("Durvis", "doors"), ("Autentifikācija", "auth"),
                           ("Durvju trauksmes", "alarms"), ("Citi", "other")):
            self.category.addItem(label, key)
        self.category.currentIndexChanged.connect(self.filter_overview)
        filters = QWidget()
        tools = QHBoxLayout(filters)
        tools.setContentsMargins(0, 0, 0, 3)
        self.readers_only = QCheckBox("Tikai Wiegand")
        self.readers_only.setToolTip("Rādīt tikai Wiegand lasītājus un to vietu ierīču kokā")
        self.readers_only.setVisible(False)
        self.readers_only.toggled.connect(self.filter_overview)
        self.device_filter = QComboBox()
        self.device_filter.setAccessibleName("Ierīču savienojums")
        for label, tone in (("Visi statusi", ""), ("Tiešsaistē", "ok"), ("Atvienotas", "warning"),
                            ("Sinhr. kļūda", "danger"), ("Bez datiem", "muted")):
            self.device_filter.addItem(label, tone)
        self.device_filter.setFixedWidth(164)
        self.device_filter.view().setMinimumWidth(210)
        self.device_filter.hide()
        self.device_filter.currentIndexChanged.connect(self.filter_overview)
        tools.addWidget(self.device_filter)
        tools.addWidget(self.readers_only)
        tools.addWidget(self.category)
        tools.addWidget(self.search)
        self.tabs.setCornerWidget(filters)
        self.no_matches = {
            table: self.empty_filter(table, lambda: self.overview_view(self.tabs.currentIndex()))
            for table in (self.events, self.devices, self.modules)
        }
        self.tabs.currentChanged.connect(self.filter_overview)
        overview.addWidget(self.tabs, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(2)
        policy = self.progress.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.progress.setSizePolicy(policy)
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        self.status = self.label("Ievadi servera adresi vai atver demonstrāciju.", "muted")
        self.status.setWordWrap(True)
        self.result_count = self.label("", "muted")
        footer.addWidget(self.status, 1)
        footer.addWidget(self.result_count)
        layout.addLayout(footer)
        self.guard_window = QDialog(self)
        self.guard_window.setWindowTitle("BioStar 2 Monitor · Apsardze")
        self.guard_window.resize(1210, 710)
        self.guard_window.setWindowIcon(icon("shield", COLORS["ok"], 40))
        self.guard_history = GuardHistory(self.guard_window)
        guard_layout = QVBoxLayout(self.guard_window)
        guard_layout.setContentsMargins(20, 18, 20, 16)
        guard_layout.setSpacing(13)
        guard_header = QHBoxLayout()
        heading(guard_header, "Durvju uzraudzība", subtitle="BIOSTAR 2   /   APSARDZE")
        self.guard_select = button("Izvēlēties durvis…", "settings", self.open_guard_selection, primary=True)
        self.guard_history_button = button("Neatļautas atvēršanas vēsture…", "history", self.open_guard_history)
        self.guard_sound = QCheckBox("Trauksmes skaņa")
        self.guard_sound.setChecked(True)
        guard_header.addWidget(self.guard_sound)
        guard_header.addSpacing(8)
        guard_header.addWidget(self.guard_history_button)
        guard_header.addWidget(self.guard_select)
        guard_layout.addLayout(guard_header)
        summary = QHBoxLayout()
        summary.setSpacing(12)
        self.guard_door_count = metric(summary, "Uzraudzītās durvis", "door", "info",
                                   lambda: self.guard_view(""))
        self.guard_open_count = metric(summary, "Atvērtas durvis", "open", "warning",
                                   lambda: self.guard_view("open"))
        self.guard_alarm_count = metric(summary, "Aktīvās trauksmes", "alarm", "danger",
                                   lambda: self.guard_view("alarm"))
        self.review_count = metric(summary, "Jāapstiprina", "history", "warning",
                                   lambda: self.guard_view("review"))
        guard_layout.addLayout(summary)
        self.guard_status = self.label("Nav savienojuma.", "muted")
        self.guard_status.setWordWrap(True)
        self.guard_notice = QFrame(objectName="guardNotice")
        notice_layout = QHBoxLayout(self.guard_notice)
        notice_icon = QLabel()
        notice_icon.setPixmap(icon("alarm", COLORS["danger"], 26).pixmap(26, 26))
        notice_layout.addWidget(notice_icon)
        notice_layout.setSpacing(14)
        self.guard_notice_text = self.label("", "guardNoticeText")
        self.guard_notice_text.setWordWrap(True)
        self.guard_notice_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        notice_layout.addWidget(self.guard_notice_text, 1)
        dismiss = QPushButton("Paslēpt")
        dismiss.setToolTip("Paslēpt paziņojumu joslu. Incidenti paliek tabulā.")
        dismiss.clicked.connect(self.dismiss_guard_notice)
        notice_layout.addWidget(dismiss)
        self.guard_notice.hide()
        guard_layout.addWidget(self.guard_notice)
        guard_tools = QHBoxLayout()
        guard_tools.addWidget(self.guard_status, 1)
        self.guard_filter = QComboBox()
        self.guard_filter.setAccessibleName("Durvju stāvoklis")
        for label, key in (("Visi stāvokļi", ""), ("Trauksmes un incidenti", "attention"),
                           ("Aktīvās trauksmes", "alarm"), ("Piespiedu atvēršana", "forced"),
                           ("Jāapstiprina", "review"), ("Pārāk ilgi atvērtas", "held"), ("Atvērtas", "open"),
                           ("Aizvērtas", "closed"), ("Bez datiem", "unknown")):
            self.guard_filter.addItem(label, key)
        self.guard_search = search_box("Durvis, vieta vai ID…")
        self.guard_search.setFixedWidth(238)
        self.guard_search.textChanged.connect(self.filter_guard)
        self.guard_filter.currentIndexChanged.connect(self.filter_guard)
        guard_tools.addWidget(self.guard_filter)
        guard_tools.addWidget(self.guard_search)
        guard_layout.addLayout(guard_tools)
        self.guard = self.table(["ID", "Durvis un vieta", "Sensors", "Pārāk ilgi atvērtas",
                                 "Pēdējais notikums", "Sirēnas atzīme", "Taimeris", "Piespiedu atvēršana"])
        self.no_matches[self.guard] = self.empty_filter(self.guard, lambda: self.guard_view(""))
        self.choose_first = QPushButton("Izvēlēties uzraugāmās durvis…", objectName="primary")
        self.choose_first.clicked.connect(self.open_guard_selection)
        self.guard.viewport().layout().addWidget(self.choose_first, 0, Qt.AlignmentFlag.AlignCenter)
        self.guard.setItemDelegateForColumn(2, StatusDelegate(self.guard))
        self.guard.setItemDelegateForColumn(6, CountdownDelegate(self.guard))
        self.guard.verticalHeader().setDefaultSectionSize(54)
        self.guard.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.guard.horizontalHeaderItem(2).setToolTip("Pēdējais zināmais durvju sensora stāvoklis.")
        self.guard.horizontalHeaderItem(3).setToolTip("Brīdinājums pazūd, kad durvis aizveras.")
        self.guard.horizontalHeaderItem(7).setToolTip("Pēc trauksmes beigām incidents jāapstiprina apsargam.")
        self.guard.horizontalHeaderItem(5).setToolTip("Fiziskai vadībai atsevišķi jāieslēdz «SDK sirēna…».")
        self.guard.horizontalHeaderItem(6).setToolTip(
            "Atlikušās sekundes / iestatītā aizture līdz Monitor trauksmei."
        )
        header = self.guard.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.moveSection(7, 3)
        self.guard.setColumnWidth(1, 161)
        header.setStretchLastSection(True)
        for column, width in ((0, 62), (2, 130), (3, 186), (4, 156), (5, 148), (7, 190), (6, 106)):
            self.guard.setColumnWidth(column, width)
        guard_layout.addWidget(self.guard, 1)
        self.guard_reset = QPushButton("Atiestatīt trauksmi…", objectName="resetAlarm")
        self.guard_reset.clicked.connect(self.reset_guard_alarm)
        self.guard.itemSelectionChanged.connect(self.update_guard_reset)
        guard_actions = QHBoxLayout()
        self.guard_demo_controls = QWidget()
        demo_actions = QHBoxLayout(self.guard_demo_controls)
        demo_actions.setContentsMargins(0, 0, 0, 0)
        demo_actions.addWidget(QLabel("Demonstrācija"))
        for code, label in ((OPENED, "Atvērt"), (FORCED, "Atvērt piespiedu kārtā"), (CLOSED, "Aizvērt")):
            demo_button = QPushButton(label)
            demo_button.clicked.connect(lambda checked=False, event=code: self.simulate_guard_sensor(event))
            demo_actions.addWidget(demo_button)
        self.guard_demo_siren = QLabel()
        demo_actions.addWidget(self.guard_demo_siren)
        self.guard_demo_controls.hide()
        guard_layout.addWidget(self.guard_demo_controls)
        demo_actions.addStretch()
        self.selected_label = self.label("Izvēlies durvis tabulā", "selection")
        self.selected_label.setMinimumWidth(120)
        self.selected_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        guard_actions.addWidget(self.selected_label, 1)
        self.review_button = QPushButton("Apstiprināt incidentu", objectName="primary")
        self.review_button.setToolTip("Pēc piespiedu atvēršanas trauksmes beigām apstiprini incidentu tikai Monitor. "
                                      "Šī darbība nesūta komandu sirēnai.")
        self.review_button.clicked.connect(self.review_incident)
        guard_actions.addWidget(self.review_button)
        self.sdk_button = QPushButton("SDK sirēna…")
        self.sdk_button.setEnabled(False)
        guard_actions.addWidget(self.sdk_button)
        sdk_status = self.label("", "muted")
        sdk_status.setWordWrap(True)
        sdk_status.hide()
        self.sirens = Sirens(self, self.sdk_button, sdk_status)
        self.siren_check_button = button("Sirēnas diagnostika…", "alarm", self.open_siren_check)
        self.siren_check_button.setToolTip("Nolasīt izvēlēto durvju datus, neieslēdzot sirēnu.")
        guard_actions.addWidget(self.siren_check_button)
        guard_actions.addWidget(self.guard_reset)
        guard_layout.addLayout(guard_actions)
        guard_layout.addWidget(sdk_status)
        self.guard_reset_status = self.label("", "muted")
        self.guard_reset_status.setWordWrap(True)
        guard_layout.addWidget(self.guard_reset_status)

        for window, search in ((self, self.search), (self.guard_window, self.guard_search)):
            shortcut = QShortcut(QKeySequence.StandardKey.Find, window)
            shortcut.activated.connect(search.setFocus)
            shortcut.activated.connect(search.selectAll)
            search.setToolTip("Meklēt · Ctrl+F")
        self.timer = QTimer(self)
        self.poll_job = None
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(1_000)
        self.timer.timeout.connect(self.poll)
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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "cover"):
            self.cover.setVisible(event.size().width() >= 940)

    def connection_panel(self):
        panel = QFrame(objectName="connection")
        split = QHBoxLayout(panel)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)
        self.cover = QFrame(objectName="cover")
        self.cover.setFixedWidth(370)
        artwork = QVBoxLayout(self.cover)
        artwork.setContentsMargins(22, 24, 22, 18)
        artwork.addWidget(self.label("BIOSTAR 2   /   MONITOR", "brand"))
        artwork.addWidget(self.label("Piekļuves uzraudzība", "title"))
        drawing = QSvgWidget(str(Path(__file__).with_name("icons") / "entry.svg"))
        drawing.setFixedSize(324, 297)
        artwork.addWidget(drawing, 1, Qt.AlignmentFlag.AlignCenter)
        caption = self.label("Durvju stāvoklis, ierīces un trauksmes vienuviet.", "muted")
        caption.setWordWrap(True)
        artwork.addWidget(caption)
        split.addWidget(self.cover)
        form = QWidget()
        form.setFixedWidth(500)
        split.addWidget(form)
        grid = QGridLayout(form)
        grid.setContentsMargins(32, 30, 32, 30)
        grid.setVerticalSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        heading(head, "Pieslēgšanās", subtitle="BIOSTAR 2   /   SERVERIS")
        grid.addLayout(head, 0, 0, 1, 2)
        grid.setRowMinimumHeight(1, 12)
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
        self.demo = button("Demonstrācija", "play", self.start_demo)
        for row, title, field in ((2, "BioStar serveris", self.address), (4, "Lietotājvārds", self.username),
                                  (6, "Parole", self.password)):
            field.setAccessibleName(title)
            grid.addWidget(self.label(title, "muted"), row, 0, 1, 2)
            grid.addWidget(field, row + 1, 0, 1, 2)
        grid.addWidget(self.cert_button, 8, 0)
        grid.addWidget(self.test_mode, 8, 1)
        grid.setRowMinimumHeight(9, 8)
        grid.addWidget(self.demo, 10, 0)
        grid.addWidget(self.connect_button, 10, 1)
        return panel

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
        table.verticalHeader().setDefaultSectionSize(46)
        table.setWordWrap(False)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        table.horizontalHeader().setMinimumSectionSize(62)
        return table

    @staticmethod
    def populate(table, rows):
        table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, value in enumerate(row):
                item = table.item(index, column)
                if item is None:
                    item = QTableWidgetItem()
                    table.setItem(index, column, item)
                if item.text() != value:
                    item.setText(value)
                    item.setToolTip(value)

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
            return read_snapshot(client, load_types=True)

        self.start_job(connect, "Pieslēdzas BioStar serverim…")

    def start_demo(self):
        if self.job or self.client:
            return
        client = DemoClient()
        self.start_job(lambda: read_snapshot(client, load_types=True), "Ielādē demonstrāciju…")

    def poll(self):
        client = self.client
        if client is None or self.job or self.poll_job:
            return
        if self.door_dialog and self.door_dialog.job:
            return
        self.poll_job = Job(lambda: read_snapshot(client))
        self.poll_job.signals.done.connect(self.poll_done)
        self.poll_job.signals.failed.connect(self.poll_failed)
        self.pool.start(self.poll_job)

    def poll_done(self, result):
        if self.poll_job and self.sender() is self.poll_job.signals:
            self.poll_job = None
            self.on_snapshot(result)

    def poll_failed(self, message, expired):
        if self.poll_job and self.sender() is self.poll_job.signals:
            self.poll_job = None
            self.on_error(message, expired)

    def reload(self):
        if self.client and not self.job:
            # Door commands and monitoring reads share one authenticated client.
            if self.door_dialog and self.door_dialog.job:
                return
            client = self.client
            self.start_job(lambda: read_snapshot(client), "Atjauno datus…")

    def open_doors(self):
        if self.client is None or self.job is not None:
            return
        dialog = DoorDialog(self.client, self.pool, self)
        self.door_dialog = dialog
        dialog.exec()
        self.door_dialog = None
        dialog.deleteLater()
        if dialog.expired:
            self.on_error("Sesija beigusies. Pieslēdzies vēlreiz.", True)
        elif self.client:
            self.reload()

    def start_job(self, action, message):
        if not self.client:
            self.status.setStyleSheet("")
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
        # Foreground work runs on the same single worker. Ignore older reads.
        if busy:
            self.poll_job = None
        if self.door_dialog is not None:
            self.door_dialog.set_monitor_busy(busy)
        self.login.setVisible(self.client is None)
        self.dashboard.setVisible(self.client is not None)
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
        self.progress.setVisible(busy and self.client is None)
        self.update_guard_reset()

    def reset(self):
        self.client = None
        self.sirens.reset()
        if self.door_dialog is not None:
            self.door_dialog.end_session()
        self.guard_history.clear_session()
        if self.siren_check:
            self.siren_check.close()
        self.poll_job = None
        self.timer.stop()
        self.guard_timer.stop()
        self.events.setRowCount(0)
        self.devices.setRowCount(0)
        self.type_names.clear()
        self.doors_missing = self.more_events = self.guard_has_data = False
        self.search.clear()
        self.category.setCurrentIndex(0)
        self.readers_only.setChecked(False)
        self.device_filter.setCurrentIndex(0)
        self.modules.reset_data()
        self.tabs.setCurrentIndex(0)
        self.guard_search.clear()
        self.guard_filter.setCurrentIndex(0)
        self.guard_window.hide()
        self.result_count.clear()
        self.guard_selection = set()
        self.guard_catalog.clear()
        self.guard_settings.clear()
        self.port_catalog = PortCatalog()
        self.checked_ports = None
        if self.guard_dialog:
            self.guard_dialog.reject()
        self.guard_reset_status.clear()
        self.guard_sound.setChecked(True)
        self.dismiss_guard_notice()
        self.guard_states.clear()
        self.guard_updated = None
        self.guard_stale = False
        self.render_guard()
        for counter in (self.device_count, self.online_count, self.event_count):
            counter.setText("—")
        self.status.setStyleSheet("")
        self.status.setToolTip("")
        self.status.setText("Atvienots.")
        self.set_busy(False)

    def on_error(self, message, expired):
        self.job = None
        if expired:
            self.reset()
        elif self.client:
            message += " Redzami iepriekš ielādētie dati."
            self.set_session("Dati novecojuši", warning=True)
            self.port_catalog.error = "Nav aktuālu BioStar datu"
            self.filter_overview()
            self.guard_stale = True
            self.render_guard()
        self.status.setStyleSheet(f"color: {COLORS['warning']};")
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
        state = self.guard_states.get(door_id)
        self.review_button.setEnabled(bool(self.client and self.job is None and state and state.needs_review))
        self.siren_check_button.setEnabled(available)
        name = self.guard.item(self.guard.selectionModel().selectedRows()[0].row(), 1) if door_id else None
        detail = f"ID {door_id}   ·   {name.text()}" if name else "Izvēlies durvis tabulā"
        self.selected_label.setText(self.selected_label.fontMetrics().elidedText(
            detail, Qt.TextElideMode.ElideRight, self.selected_label.width()))
        self.selected_label.setToolTip(detail)
        self.sirens.selection()
        demo = isinstance(self.client, DemoClient)
        self.guard_demo_controls.setVisible(demo)
        self.guard_demo_controls.setEnabled(available)
        if demo:
            door = self.client.doors.get(door_id)
            if door:
                self.guard_demo_siren.setText("Sirēna skan" if door["siren_on"] else "Sirēna klusa")
            else:
                self.guard_demo_siren.clear()

    def open_siren_check(self):
        door_id = self.selected_guard_door()
        if not door_id or not self.siren_check_button.isEnabled():
            return
        if self.siren_check:
            self.siren_check.close()
        self.siren_check = SirenCheck(
            self.guard_window, self.client, door_id, self.guard_names().get(door_id, "Durvis"),
            demo=isinstance(self.client, DemoClient),
        )
        self.siren_check.finished.connect(self.siren_check_closed)
        self.update_siren_check()
        self.siren_check.show()
        self.siren_check.reload()

    def siren_check_closed(self):
        self.siren_check = None

    def update_siren_check(self):
        if self.siren_check:
            door_id = self.siren_check.door_id
            self.siren_check.update_monitor(
                self.guard_settings.get(door_id, GuardDoorSettings()), self.guard_states.get(door_id),
                self.port_catalog, self.guard_stale,
            )

    def simulate_guard_sensor(self, event):
        client = self.client
        door_id = self.selected_guard_door()
        if not isinstance(client, DemoClient) or door_id not in client.doors or self.job is not None:
            return

        def simulate():
            client.set_door_sensor(door_id, event)
            return read_snapshot(client)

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
        previous = self.guard_alerts()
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
            and door_id in self.guard_selection
        }

    def reset_closed_guard_alarms(self):
        door_ids = [
            door_id for door_id, state in self.guard_states.items()
            if state.sensor == "closed" and state.sensor_source != "stale" and state.reset_attempts_left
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
                    failures[door_id] = (str(exc), exc.retryable)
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
        for door_id, (message, retryable) in failures.items():
            if not retryable:
                self.guard_states[door_id].reset_attempts_left = 0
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

    def review_incident(self):
        state = self.guard_states.get(self.selected_guard_door())
        if not self.review_button.isEnabled() or not state or not state.needs_review:
            return
        previous = self.guard_alerts()
        state.pending_forced = None
        self.render_guard()
        self.update_guard_notices(previous)

    def dismiss_guard_notice(self):
        self.guard_notices.clear()
        self.guard_notice_text.clear()
        self.guard_notice.hide()

    def open_guard_selection(self):
        if self.client is None or self.job is not None:
            return
        client = self.client
        names = self.guard_names()
        if not names:
            return
        dialog = GuardSelection(names, self.guard_selection, self.guard_settings, self.guard_window,
                                catalog=self.port_catalog, client=client)
        self.guard_dialog = dialog
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self.guard_dialog = None
        if dialog.expired and self.client is client:
            # A concurrent monitor read handles its own session expiration.
            if self.job is None:
                self.on_error("Sesija beigusies. Pieslēdzies vēlreiz.", True)
        if self.client is client and not dialog.picker.loading:
            self.checked_ports = self.port_catalog = dialog.picker.catalog
            self.show_devices()
        if accepted and self.client is client:
            self.guard_settings.update(dialog.settings)
            self.apply_guard_selection(dialog.selection())
            self.filter_overview()
        elif self.client is client:
            self.render_guard()
            self.update_guard_notices(self.guard_alerts())
            self.filter_overview()
        dialog.deleteLater()

    def track_active_forced(self, door_ids):
        for door_id in door_ids:
            state = self.guard_states.get(door_id)
            if state and FORCED in state.alarms:
                state.pending_forced = state.alarms[FORCED]

    def apply_guard_selection(self, selection):
        previous = self.guard_alerts()
        if selection and not self.guard_selection:
            self.guard_search.clear()
            self.guard_filter.setCurrentIndex(0)
        self.track_active_forced(selection - self.guard_selection)
        self.guard_selection = set(selection)
        for door_id in self.guard_states.keys() - self.auto_reset_door_ids():
            self.guard_states[door_id].reset_attempts_left = 0
        self.expire_guard_timers(datetime.now(timezone.utc))
        self.render_guard()
        self.update_guard_notices(previous)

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

    def guard_alerts(self):
        return {
            (door_id, kind): started
            for door_id, state in self.guard_states.items()
            if door_id in self.guard_selection
            for kind, started in state.alerts.items()
        }

    def update_guard(self, events, doors, observed_at):
        previous = self.guard_alerts()
        indexed = self.update_guard_catalog(doors) if doors is not None else {}
        # A door list can load before the first successful event request.
        # Do not queue reviews or remote resets for already closed history.
        first_read = self.guard_updated is None
        update_door_states(self.guard_states, events, indexed, observed_at,
                           frozenset() if first_read else self.auto_reset_door_ids(),
                           monitored=frozenset() if first_read else self.guard_selection)
        if first_read:
            self.track_active_forced(self.guard_selection)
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
            if door_id not in self.guard_selection:
                continue
            if state.sensor_source == "stale":
                continue
            deadline = state.held_deadline(self.guard_settings.get(door_id, GuardDoorSettings()))
            if deadline is not None and deadline <= now:
                state.start_alarm(HELD, deadline)
                changed = True
        return changed

    def tick_guard(self):
        now = datetime.now(timezone.utc)
        previous = self.guard_alerts()
        if self.expire_guard_timers(now):
            self.render_guard()
            self.update_guard_notices(previous)
        else:
            for row in range(self.guard.rowCount()):
                door_id = self.guard.item(row, 0).text()
                self.update_countdown(row, door_id, now)

    def update_countdown(self, row, door_id, now):
        timer = self.guard.item(row, 6)
        settings = self.guard_settings.get(door_id, GuardDoorSettings())
        state = self.guard_states.get(door_id)
        if self.guard_stale or (state and state.sensor_source == "stale"):
            text, fraction = "—", None
        else:
            deadline = state.held_deadline(settings) if state else None
            if deadline is None:
                text, fraction = f"{settings.held_seconds} s", None
            else:
                remaining = max(0, min(settings.held_seconds, ceil((deadline - now).total_seconds())))
                text = f"{remaining} / {settings.held_seconds} s"
                fraction = remaining / settings.held_seconds
        if timer.text() != text:
            timer.setText(text)
        timer.setData(Qt.ItemDataRole.UserRole, fraction)

    def update_guard_notices(self, previous):
        active = self.guard_alerts()
        pending = {(key, started) for key, started, _ in self.guard_notices}
        notices = []
        new_notice = False
        names = self.guard_names()
        for key, started in active.items():
            door_id, kind = key
            settings = self.guard_settings.get(door_id, GuardDoorSettings())
            is_new = previous.get(key) != started
            if kind not in settings.notifications or (not is_new and (key, started) not in pending):
                continue
            new_notice |= is_new
            label = f"{names[door_id]} (ID {door_id})"
            if settings.location:
                label += f" · {settings.location}"
            if settings.siren_port and not self.port_catalog.reason(settings.siren_port):
                label += f" · Atzīme {settings.siren_port}"
            when = started.astimezone().strftime("%H:%M:%S")
            state = self.guard_states[door_id]
            source = "Jāapstiprina" if kind == FORCED and state.needs_review else state.reports[kind].source
            notices.append((key, started, f"{when} · {ALARM_LABELS[kind]} · {source} · {label}"))
        self.guard_notices = sorted(notices, key=lambda notice: notice[1])[-3:]
        self.guard_notice_text.setText("\n".join(message for _, _, message in self.guard_notices))
        self.guard_notice.setVisible(bool(self.guard_notices))
        if new_notice:
            if not self.guard_window.isVisible() or self.guard_window.isMinimized():
                self.guard_window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                self.guard_window.showNormal()
            QApplication.alert(self.guard_window, 5000)
            if self.guard_sound.isChecked():
                QApplication.beep()

    def filter_guard(self):
        query = self.guard_search.text().strip().casefold()
        key = self.guard_filter.currentData()
        visible = hidden = 0
        for row in range(self.guard.rowCount()):
            door_id = self.guard.item(row, 0).text()
            state = self.guard_states.get(door_id)
            alerts = state.alerts if state else {}
            sensor = state.sensor if state and state.sensor else "unknown"
            if self.guard_stale or (state and state.sensor_source == "stale"):
                sensor = "unknown"
            matches = (not key or key == sensor or (key == "attention" and bool(alerts))
                       or (key == "alarm" and bool(state and state.alarms))
                       or (key == "review" and bool(state and state.needs_review))
                       or (key == "forced" and FORCED in alerts) or (key == "held" and HELD in alerts))
            show = matches and query in f"{door_id} {self.guard.item(row, 1).text()}".casefold()
            if not show and alerts:
                hidden += 1
            if not show and self.guard.item(row, 0).isSelected():
                self.guard.clearSelection()
            self.guard.setRowHidden(row, not show)
            visible += bool(show)
        if self.client is None:
            message = "Nav savienojuma."
        elif self.guard_stale:
            message = "Notikumi nav atjaunoti. Taimeri apturēti."
        elif not self.guard_selection:
            message = "Nav izvēlētas durvis."
        elif self.doors_missing:
            message = "Durvju saraksts nav pieejams. Saņemti tikai notikumi."
        elif self.guard_updated:
            message = f"Rādītas {visible} no {self.guard.rowCount()} durvīm   ·   {self.guard_updated:%H:%M:%S}"
        else:
            message = "Gaida datus…"
        if isinstance(self.client, DemoClient):
            message = "Demonstrācija   ·   " + message
        if self.client and hidden:
            message += f"   ·   Slēptas durvis ar trauksmi vai incidentu — {hidden}"
        self.choose_first.setVisible(bool(self.client and not self.guard_selection and self.guard_names()))
        self.no_matches[self.guard].setVisible(visible == 0 and self.guard.rowCount() > 0)
        self.guard_status.setText(message)
        warning = self.guard_stale or self.doors_missing
        self.guard_status.setStyleSheet(f"color: {COLORS['warning']};" if warning else "")
        self.update_guard_reset()

    def render_guard(self):
        names = self.guard_names()
        names = {door_id: names.get(door_id, f"Durvis {door_id}") for door_id in self.guard_selection}
        rows = []
        open_count = alarm_count = review_count = 0
        now = datetime.now(timezone.utc)
        for door_id, name in names.items():
            state = self.guard_states.get(door_id)
            sensor = SENSOR_LABELS.get(state.sensor, "Nav datu") if state else "Nav datu"
            if state and state.sensor and (self.guard_stale or state.sensor_source == "stale"):
                sensor += " · veci dati"
            elif state and state.sensor_source == "event":
                sensor += " · žurnāls"
            alarms = state.alarms if state else {}
            timestamp = state.last_event if state else None
            open_count += bool(state and state.sensor == "open" and state.sensor_source != "stale")
            alarm_count += len(alarms)
            settings = self.guard_settings.get(door_id, GuardDoorSettings())
            if settings.location:
                name += f" · {settings.location}"
            held = forced = "—"
            if HELD in alarms:
                held = f"Aktīva · {alarms[HELD].astimezone():%H:%M:%S}\n{state.reports[HELD].label}"
            if FORCED in alarms:
                forced = f"Aktīva · {alarms[FORCED].astimezone():%H:%M:%S}\n{state.reports[FORCED].label}"
            elif state and state.needs_review:
                review_count += 1
                forced = f"Jāapstiprina\n{state.pending_forced.astimezone():%d.%m. %H:%M:%S}"
            rows.append((door_id, name, sensor, held,
                         timestamp.astimezone().strftime("%d.%m.%Y %H:%M:%S") if timestamp else "—",
                         str(settings.siren_port) if settings.siren_port else "—", "", forced))
        rows.sort(key=lambda row: (row[3] == "—" and row[7] == "—", row[1].casefold(), row[0]))
        selected = self.selected_guard_door()
        # Keep the current row and scroll position stable across identical polls.
        if selected and not any(row[0] == selected for row in rows):
            self.guard.clearSelection()
        self.populate(self.guard, rows)
        for index, row in enumerate(rows):
            door_id = row[0]
            if door_id == selected and self.selected_guard_door() != selected:
                self.guard.selectRow(index)
            state = self.guard_states.get(door_id)
            stale = self.guard_stale or (state and state.sensor_source == "stale")
            tone = "muted" if stale or not state else {"open": "warning", "closed": "ok"}.get(state.sensor, "muted")
            self.guard.item(index, 2).setForeground(QColor(COLORS[tone]))
            source = {"event": "Pēdējais durvju notikums", "sensor": "BioStar durvju sensors"}
            detail = "Iepriekšējie dati" if stale else source.get(state.sensor_source if state else None, "Nav datu")
            self.guard.item(index, 2).setToolTip(f"{row[2]} · {detail}" if state else detail)
            settings = self.guard_settings.get(door_id, GuardDoorSettings())
            reset_label = "ieslēgta" if settings.reset_on_close else "izslēgta"
            output = self.guard.item(index, 5)
            port = settings.siren_port
            issue = self.port_catalog.reason(port) if port else ""
            if issue:
                output.setText("Aizņemta" if port in self.port_catalog.occupied else "Nav pārbaudīta")
            output.setForeground(QColor(COLORS["warning"] if issue else "#e7eef9"))
            info = f"{row[5]} · {issue}" if issue else row[5]
            output.setToolTip(f"Monitor atzīme · {info}\nAutomātiskā atiestatīšana {reset_label}")
            self.update_countdown(index, door_id, now)
            alarm = bool(state and state.alarms)
            waiting = bool(state and state.needs_review)
            background = QColor("#35232e") if alarm else QColor("#30291e") if waiting else Qt.BrushStyle.NoBrush
            for column in range(self.guard.columnCount()):
                self.guard.item(index, column).setBackground(background)
            for column, kind in ((3, HELD), (7, FORCED)):
                tone = "danger" if state and kind in state.alarms else "muted"
                if kind == FORCED and waiting:
                    tone = "warning"
                self.guard.item(index, column).setForeground(QColor(COLORS[tone]))
                if state and kind in state.alarms:
                    self.guard.item(index, column).setToolTip(state.reports[kind].source)
        self.filter_guard()
        self.guard_door_count.setText(str(len(rows)) if self.client else "—")
        self.guard_open_count.setText(str(open_count) if self.client and not self.guard_stale else "—")
        total = alarm_count + review_count
        for counter, count, color in ((self.guard_alarm_count, alarm_count, "danger"),
                                      (self.review_count, review_count, "warning"),
                                      (self.alarm_count, total, "danger" if alarm_count else "warning")):
            counter.setText(str(count) if self.guard_has_data else "—")
            counter.setStyleSheet(f"color: {COLORS[color]};" if count else "")
        title = "BioStar 2 Monitor · Apsardze"
        self.guard_window.setWindowTitle(f"{title} ({total})" if total else title)
        self.update_siren_check()
        self.sirens.reconcile()

    @staticmethod
    def empty_filter(table, reset):
        layout = QVBoxLayout(table.viewport())
        clear = QPushButton("Nav atbilstošu ierakstu  ·  Notīrīt filtrus")
        clear.setAutoDefault(False)
        clear.clicked.connect(reset)
        clear.hide()
        layout.addWidget(clear, 0, Qt.AlignmentFlag.AlignCenter)
        return clear

    def overview_view(self, tab, tone=""):
        self.search.clear()
        self.category.setCurrentIndex(0)
        self.readers_only.setChecked(False)
        self.device_filter.setCurrentIndex(self.device_filter.findData(tone))
        self.tabs.setCurrentIndex(tab)
        self.tabs.currentWidget().scrollToTop()

    def guard_view(self, state):
        self.guard_search.clear()
        self.guard_filter.setCurrentIndex(self.guard_filter.findData(state))
        self.guard.scrollToTop()
        self.show_guard_window()

    def set_session(self, mode, *, warning=False):
        self.session.setText(mode)
        self.session.setStyleSheet("color: #ffbf69; background: #38291f; border-color: #785638;" if warning else "")

    def filter_overview(self):
        table = self.tabs.currentWidget()
        journal = table is self.events
        self.search.setPlaceholderText("Meklē žurnālā…" if journal else "Ierīce, ID vai statuss…")
        self.category.setVisible(journal)
        self.device_filter.setVisible(table is self.devices)
        readers_only = not journal and self.readers_only.isChecked()
        self.readers_only.setVisible(not journal)
        self.readers_only.setText(f"Tikai Wiegand ({len(self.port_catalog.reader_info)})")
        key = self.category.currentData() if journal else ""
        query = self.search.text().strip().casefold()
        if table is self.modules:
            self.search.setPlaceholderText("Ierīce, ID vai spaile")
            count = table.display(self.port_catalog, self.guard_settings, self.guard_names(), query,
                                  readers_only=readers_only)
            self.no_matches[table].setVisible(count == 0 and bool(self.port_catalog.devices))
            self.result_count.setText(f"Ierīces  {count} / {len(self.port_catalog.devices)}")
            return
        visible = 0
        for row in range(table.rowCount()):
            data = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if data is None:
                continue
            text, group, tone = data
            matches = not key or key == group or (key == "alarms" and group == "doors" and tone == "danger")
            if journal:
                show = matches and query in text
            else:
                status = self.device_filter.currentData()
                show = ((not readers_only or group == "reader") and (not status or tone == status)
                        and all(word in text for word in query.split()))
            table.setRowHidden(row, not show)
            visible += int(show)
        self.no_matches[table].setVisible(visible == 0 and table.rowCount() > 0)
        suffix = "  ·  jaunākie ieraksti" if journal and self.more_events else ""
        self.result_count.setText(f"Rindas  {visible} / {table.rowCount()}{suffix}" if self.client else "")

    def show_devices(self):
        # Both views must include nested and door-only readers, once per ID.
        catalog = self.port_catalog
        rows, tones = [], []
        for key, device in catalog.devices.items():
            status = catalog.statuses.get(key)
            label, tone = DEVICE_STATUS.get(status, (display_ref(status), "muted"))
            info = catalog.reader_info.get(key)
            model = device.model.name if device.model else "Nezināms modelis"
            detail = f"Wiegand · {info.summary}" if info else model
            rows.append((device.display_name, key, label, detail))
            tones.append(tone)
        self.populate(self.devices, rows)
        for index, (cells, tone) in enumerate(zip(rows, tones)):
            key = cells[1]
            info = catalog.reader_info.get(key)
            group = "reader" if info else ""
            text = " ".join(cells).casefold()
            self.devices.item(index, 0).setData(Qt.ItemDataRole.UserRole, (text, group, tone))
            self.devices.item(index, 2).setForeground(QColor(COLORS[tone]))
            detail = self.devices.item(index, 3)
            detail.setForeground(QColor(COLORS["ok" if info else "muted"]))
            device = catalog.devices[key]
            self.devices.item(index, 0).setToolTip(device.name)
            hint = info.description if info else cells[3]
            if device.reported_type:
                hint += f"\nBioStar tips · {device.reported_type}"
            if key in catalog.parents:
                hint += f"\nPieslēgums pie #{catalog.parents[key]}"
            detail.setToolTip(hint)
        self.device_count.setText(str(len(rows)))
        self.online_count.setText(str(tones.count("ok")))

    def show_events(self, events):
        names = self.guard_names()
        rows = [event_row(event, names, self.type_names) for event in events]
        self.populate(self.events, [row[0] for row in rows])
        for index, (_, tone, group, text) in enumerate(rows):
            self.events.item(index, 0).setData(Qt.ItemDataRole.UserRole, (text, group, tone))
            self.events.item(index, 6).setForeground(QColor(COLORS[tone]))
        self.event_count.setText(str(len(rows)))

    def on_snapshot(self, result):
        self.job = None
        self.port_catalog = PortCatalog.from_rows(result.devices, result.doors, checked=self.checked_ports)
        if self.client is None and isinstance(result.client, DemoClient):
            assigned = set()
            for door_id, controller in self.port_catalog.preferred.items():
                port = Port(controller, "OUT", 1)
                if port not in assigned and not self.port_catalog.reason(port):
                    self.guard_settings[door_id] = GuardDoorSettings(siren_port=port)
                    assigned.add(port)
        self.client = result.client
        if result.type_names is not None:
            self.type_names = result.type_names
        if result.devices is not None:
            self.show_devices()
        self.doors_missing = result.doors is None
        if result.events is not None:
            self.guard_has_data = True
            self.more_events = result.more_events
            self.update_guard(result.events, result.doors, result.observed_at)
            self.show_events(result.events)
        else:
            self.guard_stale = True
            if result.doors is not None:
                self.update_guard_catalog(result.doors)
            self.render_guard()
            self.update_guard_notices(self.guard_alerts())
        self.filter_overview()
        demo = isinstance(self.client, DemoClient)
        mode = "Demonstrācija" if demo else "Savienots"
        if self.test_mode.isChecked() and not demo:
            mode = "Bez TLS pārbaudes"
        if result.errors:
            mode = "Daļēji dati" if not demo else "Demo · daļēji dati"
        self.set_session(mode, warning=bool(result.errors) or (self.test_mode.isChecked() and not demo))
        if result.errors:
            affected = ", ".join(result.errors)
            self.status.setText(f"Nav aktuālu datu ({affected}). {next(iter(result.errors.values()))}")
            self.status.setStyleSheet(f"color: {COLORS['warning']};")
        else:
            self.status.setText(f"Atjaunots {result.observed_at.astimezone():%H:%M:%S}   ·   Ik sekundi")
            self.status.setStyleSheet("")
        self.status.setToolTip("\n".join(f"{key} · {value}" for key, value in result.errors.items()))
        if not self.timer.isActive():
            self.timer.start()
        if not self.guard_timer.isActive():
            self.guard_timer.start()
        self.set_busy(False)
        if not self.guard_stale:
            if result.requested_at and 0 <= (datetime.now(timezone.utc) - result.requested_at).total_seconds() <= 3:
                self.sirens.reconcile(fresh=True)
            elif self.sirens.routes:
                self.sirens.show("Datu ielāde aizkavējusies. SDK impulsi izlaisti.")
            self.reset_closed_guard_alarms()

    def closeEvent(self, event):
        if self.job:
            self.status.setText("Pagaidi, līdz beidzas servera pieprasījums.")
            event.ignore()
            return
        self.sirens.reset()
        self.sirens.pool.waitForDone()
        super().closeEvent(event)

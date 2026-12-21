from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .guard import FORCED_EVENT_LABELS, forced_door_events
from .jobs import Job
from .widgets import button, heading, search_box


PAGE_SIZE = 200


class GuardHistory(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Apsardze · Neatļautas atvēršanas vēsture")
        self.resize(900, 520)
        self.client = None
        self.job_client = None
        self.job = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.names = {}
        self.records = {}
        self.last_page = None
        self.start = self.end = None
        self.offset = 0
        self.has_more = False
        self.error = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(12)
        head = QHBoxLayout()
        heading(head, "Neatļautas atvēršanas vēsture", subtitle="BIOSTAR 2   /   APSARDZE", symbol="history")
        layout.addLayout(head)
        filters = QHBoxLayout()
        self.period = QComboBox()
        for label, days in (("Pēdējās 24 stundas", 1), ("Pēdējās 7 dienas", 7), ("Pēdējās 30 dienas", 30)):
            self.period.addItem(label, days)
        self.period.setCurrentIndex(1)
        self.period.setAccessibleName("Vēstures periods")
        self.period.currentIndexChanged.connect(self.reload)
        filters.addWidget(self.period)
        self.search = search_box("Meklē durvis vai ID ielādētajos ierakstos…")
        self.search.textChanged.connect(self.render)
        filters.addWidget(self.search, 1)
        self.refresh = button("Atjaunot", "refresh", self.reload, primary=True)
        filters.addWidget(self.refresh)
        layout.addLayout(filters)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Laiks (lokālais)", "Durvis", "Durvju ID", "Notikums"])
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(43)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 170)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 102)
        layout.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.status = QLabel(objectName="muted")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.more = QPushButton("Ielādēt vēl")
        self.more.clicked.connect(self.load_page)
        self.more.hide()
        footer.addWidget(self.more)
        layout.addLayout(footer)

    def show_history(self, client, names):
        self.client = client
        self.names = names
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.reload()

    def clear_session(self):
        self.client = None
        self.names.clear()
        self.records.clear()
        self.last_page = None
        self.has_more = False
        self.error = ""
        self.search.clear()
        self.render()
        self.hide()

    def reload(self):
        if self.client is None or self.job is not None:
            return
        self.end = datetime.now(timezone.utc)
        self.start = self.end - timedelta(days=self.period.currentData())
        self.records.clear()
        self.last_page = None
        self.offset = 0
        self.has_more = False
        self.render()
        self.load_page()

    def load_page(self):
        if self.client is None or self.job is not None:
            return
        client = self.client
        start, end, offset = self.start, self.end, self.offset
        self.error = ""
        self.job_client = client
        self.job = Job(lambda: client.search_events(
            start, end, limit=PAGE_SIZE, offset=offset, event_codes=FORCED_EVENT_LABELS,
        ))
        self.job.signals.done.connect(self.page_ready)
        self.job.signals.failed.connect(self.page_failed)
        self.render()
        self.pool.start(self.job)

    def finish_job(self):
        same_client = self.job_client is self.client
        self.job = self.job_client = None
        if not same_client and self.client is not None and self.isVisible():
            self.reload()
        return same_client

    def page_ready(self, result):
        if not self.finish_job():
            return
        events, self.has_more = result
        if events and events == self.last_page:
            self.has_more = False
            self.error = "BioStar atkārtoti atgrieza to pašu notikumu lapu."
        else:
            self.records.update(dict.fromkeys(forced_door_events(events)))
            self.offset += len(events)
            self.last_page = events
        self.render()

    def page_failed(self, message, _expired):
        if self.finish_job():
            self.error = f"Vēsturi neizdevās ielādēt. {message}"
            self.render()

    def render(self):
        query = self.search.text().strip().casefold()
        rows = []
        for item in sorted(self.records, key=lambda record: record.timestamp, reverse=True):
            name = item.door_name or self.names.get(item.door_id) or "—"
            if query not in f"{name} {item.door_id}".casefold():
                continue
            rows.append((
                item.timestamp.astimezone().strftime("%d.%m.%Y %H:%M:%S"),
                name, item.door_id or "—", FORCED_EVENT_LABELS[item.code],
            ))
        self.table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(row, column, item)

        self.period.setEnabled(self.job is None)
        self.refresh.setEnabled(self.job is None and self.client is not None)
        self.more.setVisible(self.has_more)
        self.more.setEnabled(self.job is None and self.client is not None)
        if self.job is not None:
            text = "Ielādē vēsturi…"
        elif self.error:
            text = self.error
        elif not self.records and not self.has_more:
            text = "Izvēlētajā periodā nav neatļautas atvēršanas notikumu."
        else:
            text = f"Rādīti {len(rows)} no {len(self.records)} ielādētajiem ierakstiem."
        self.status.setText(text)

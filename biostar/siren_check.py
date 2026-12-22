"""Read-only comparison of one door's BioStar data with the Monitor settings."""
from datetime import datetime

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .api import BioStarError
from .guard import ALARM_LABELS
from .jobs import Job
from .overview import DEVICE_STATUS
from .widgets import COLORS, button, heading


def read_connections(client, door_id, catalog):
    door = client.door(door_id)
    if str(door.get("id")) != door_id:
        raise BioStarError("BioStar neatgrieza izvēlēto durvju konfigurāciju.")
    return catalog.door_connections(door)


def _label(text="", style=""):
    label = QLabel(text, objectName=style)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class SirenCheck(QDialog):
    def __init__(self, parent, client, door_id, name, *, demo):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Apsardze · Sirēnas diagnostika")
        self.resize(680, 620)
        self.client = client
        self.door_id = door_id
        self.job = self.connections = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        head = QHBoxLayout()
        subtitle = "DEMONSTRĀCIJA" if demo else "BIOSTAR 2   /   TIKAI LASĪŠANA"
        heading(head, "Sirēnas diagnostika", subtitle=subtitle, symbol="alarm")
        self.refresh = button("Atjaunot", "refresh", self.reload)
        head.addWidget(self.refresh)
        layout.addLayout(head)
        layout.addWidget(_label(f"{name} · ID {door_id}"))

        def group(title):
            card = QFrame(objectName="card")
            grid = QGridLayout(card)
            grid.setContentsMargins(15, 13, 15, 13)
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(9)
            grid.setColumnMinimumWidth(0, 174)
            grid.setColumnStretch(1, 1)
            grid.addWidget(_label(title, "brand"), 0, 0, 1, 2)
            layout.addWidget(card)
            return grid

        def field(grid, title):
            value = _label()
            row = grid.rowCount()
            grid.setRowMinimumHeight(row, value.fontMetrics().height())
            grid.addWidget(_label(title, "muted"), row, 0)
            grid.addWidget(value, row, 1)
            return value

        activity = group("PĒDĒJIE BRĪDINĀJUMI")
        self.reports = {kind: field(activity, title) for kind, title in ALARM_LABELS.items()}
        links = group("DURVJU IESTATĪJUMI")
        self.mark = field(links, "Monitor atzīme")
        self.timer = field(links, "Aizture")
        self.sensor = field(links, "BioStar sensors")
        self.lock = field(links, "BioStar slēdzene")
        self.outputs = field(links, "BioStar darbību izejas")
        self.finding = _label()
        self.finding.setStyleSheet(f"color: {COLORS['warning']};")
        layout.addWidget(self.finding)
        layout.addWidget(_label(
            "BioStar → Door → Alarm. Pārbaudi Held Open un Forced Open darbības atsevišķi. "
            "SDK režīms ir atsevišķs. Monitor nesaņem releja fiziskā stāvokļa apstiprinājumu.", "muted",
        ))
        layout.addStretch()
        footer = QHBoxLayout()
        self.status = _label("", "muted")
        footer.addWidget(self.status, 1)
        close = QPushButton("Aizvērt")
        close.clicked.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

    def reload(self):
        if self.job is not None:
            return
        self.refresh.setEnabled(False)
        self.status.setText("Nolasa durvju konfigurāciju…")
        self.finding.clear()
        self.connections = None
        self.render_connections()
        client, door_id, catalog = self.client, self.door_id, self.catalog
        self.job = Job(lambda: read_connections(client, door_id, catalog))
        self.job.signals.done.connect(self.loaded)
        self.job.signals.failed.connect(self.failed)
        QThreadPool.globalInstance().start(self.job)

    def loaded(self, connections):
        self.job = None
        self.refresh.setEnabled(True)
        self.connections = connections
        self.status.setText(f"BioStar iestatījumi nolasīti {datetime.now():%H:%M:%S}")
        self.render_connections()

    def failed(self, message, _expired):
        self.job = None
        self.refresh.setEnabled(True)
        self.status.setText("BioStar iestatījumi nav pieejami.")
        self.finding.setText(message)

    def update_monitor(self, settings, state, catalog, stale):
        self.settings, self.catalog = settings, catalog
        for kind, label in self.reports.items():
            report = state.reports.get(kind) if state else None
            text = "Nav saņemts"
            if report:
                status = "aktīvs" if kind in state.alarms else "beidzies"
                text = f"{report.timestamp.astimezone():%d.%m. %H:%M:%S} · {report.source} · {status}"
            label.setText(f"{text} · veci dati" if stale else text)
        port = settings.siren_port
        mark = str(port) if port else "Nav izvēlēta"
        if port:
            status = None if catalog.error else DEVICE_STATUS.get(catalog.statuses.get(port.device_id))
            mark += f" · {status[0]}" if status else " · nav savienojuma datu"
        self.mark.setText(mark)
        self.render_connections()

    def render_connections(self):
        data = self.connections
        timeout = f"{data.timeout} s" if data and data.timeout is not None else "nav datu"
        self.timer.setText(f"Monitor {self.settings.held_seconds} s   ·   BioStar {timeout}")
        self.sensor.setText(str(data.sensor) if data and data.sensor else "Nav datu")
        self.lock.setText(str(data.lock) if data and data.lock else "Nav datu")
        if not data:
            self.outputs.setText("Nav datu")
            return

        ports = ", ".join(sorted(map(str, data.outputs)))
        if ports and not data.actions_reported:
            ports += " · nepilnīgi dati"
        self.outputs.setText(ports or ("Nav atpazītu izeju" if data.actions_reported else "Nav datu"))
        port = self.settings.siren_port
        if port and port == data.lock:
            message = "Izvēlētā spaile vada slēdzeni. Neizmanto to sirēnai."
        elif port and port in data.outputs:
            message = "Spaile ir durvju darbību sarakstā. Pārbaudi, kuram notikumam un signālam tā piesaistīta."
        elif not data.actions_reported:
            message = "Trūkst datu par BioStar darbībām. Piesaisti nevar pārbaudīt."
        elif not port:
            message = "Salīdzini BioStar darbību izejas ar sirēnas fizisko pieslēgumu."
        else:
            message = f"Šo durvju darbībās nav redzama {port}. Pārbaudi ierīces ID un spaili."
        if data.timeout is not None and data.timeout != self.settings.held_seconds:
            message += " Aiztures atšķiras. Pārbaudi Held Open Time."
        self.finding.setText(message)

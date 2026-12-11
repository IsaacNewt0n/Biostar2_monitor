from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QVBoxLayout,
)


class GuardSelection(QDialog):
    def __init__(self, names, selection, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Izvēlies uzraugāmās durvis")
        self.resize(490, 460)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText="Meklē pēc nosaukuma vai durvju ID")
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
        self.count = QLabel()
        layout.addWidget(self.count)
        buttons = QDialogButtonBox()
        buttons.addButton("Lietot", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Atcelt", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.search.textChanged.connect(self.filter_items)
        self.list.itemChanged.connect(self.update_count)
        self.update_count()
        self.search.setFocus()

    def selection(self):
        return {
            self.list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.list.count())
            if self.list.item(index).checkState() == Qt.CheckState.Checked
        }

    def filter_items(self, text):
        query = text.strip().casefold()
        for index in range(self.list.count()):
            item = self.list.item(index)
            item.setHidden(query not in item.text().casefold())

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

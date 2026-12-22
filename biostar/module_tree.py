"""Read-only controller topology from the current Monitor session."""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from .overview import DEVICE_STATUS
from .ports import Port
from .widgets import COLORS


def terminals(device):
    model = device.model
    if model:
        for kind, count in (("IN", model.inputs), ("AUX IN", model.aux)):
            for index in range(count):
                yield Port(device.id, kind, index)
        yield from device.ports()


class ModuleTree(QTreeWidget):
    def __init__(self):
        super().__init__()
        self.setHeaderLabels(["Kontrolieris / modulis / spaile", "Ierīces ID", "Savienojums", "Pieslēgvietas un lietojums"])
        for column, width in enumerate((335, 125, 165)):
            self.setColumnWidth(column, width)
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setIndentation(22)
        self.reset_data()

    def reset_data(self):
        self.clear()
        self.nodes = {}
        self.last = None
        self.query = None

    def display(self, catalog, settings, names, query, *, readers_only=False):
        sirens = {s.siren_port: names.get(key, key) for key, s in settings.items() if s.siren_port}
        signature = (catalog, catalog.error, sirens)
        if signature != self.last:
            self.rebuild(catalog, sirens)
            self.last = signature
        elif (query, readers_only) == self.query:
            return self.visible_count
        self.query = (query, readers_only)

        def match(item, words):
            text = " ".join(item.text(i) for i in range(4)).casefold()
            remaining = [word for word in words if word not in text]
            shown = not remaining and (not readers_only or item.text(1) in catalog.reader_info)
            for index in range(item.childCount()):
                shown |= match(item.child(index), remaining)
            item.setHidden(not shown)
            if (query or readers_only) and shown:
                item.setExpanded(True)
            return shown

        for index in range(self.topLevelItemCount()):
            match(self.topLevelItem(index), query.split())
        self.visible_count = sum(not node.isHidden() for node in self.nodes.values())
        return self.visible_count

    def rebuild(self, catalog, sirens):
        expanded = {key: node.isExpanded() for key, node in self.nodes.items()}
        scroll = self.verticalScrollBar().value()
        self.clear()
        self.nodes = {}
        devices = sorted(catalog.devices.values(), key=lambda d: d.title.casefold())
        for device in devices:
            key, model = device.id, device.model
            status, tone = DEVICE_STATUS.get(catalog.statuses.get(key), ("Nav datu", "muted"))
            summary = "Nezināms modelis"
            if model:
                summary = f"Ieejas {model.inputs}    Izejas {model.outputs}    Releji {model.relays}"
                if model.aux:
                    summary += f"    AUX IN {model.aux}"
            issue = catalog.error or catalog.unavailable.get(key) or catalog.partial.get(key)
            info = catalog.reader_info.get(key)
            if info:
                summary = info.summary
            if issue:
                summary = "Nepilnīgi dati · " + issue + " · " + summary
            title = device.title.removesuffix(f" · #{key}")
            node = QTreeWidgetItem([title, key, status, summary])
            node.setForeground(2, QColor(COLORS[tone]))
            if info:
                node.setForeground(0, QColor(COLORS["ok"]))
            node.setForeground(3, QColor(COLORS["warning" if issue else "info"]))
            self.nodes[key] = node

        for key, node in self.nodes.items():
            parent = catalog.parents.get(key)
            ancestor = parent
            seen = {key}
            while ancestor in self.nodes and ancestor not in seen:
                seen.add(ancestor)
                ancestor = catalog.parents.get(ancestor)
            if parent in self.nodes and ancestor not in seen:
                self.nodes[parent].addChild(node)
            else:
                self.addTopLevelItem(node)
                if parent:
                    node.setText(0, node.text(0) + f" · saite ar #{parent} nav pārbaudīta")

        for device in devices:
            node = self.nodes[device.id]
            for port in sorted(terminals(device), key=lambda p: p not in catalog.occupied and p not in sirens):
                usage = catalog.occupied.get(port)
                tone = "info" if usage else "muted"
                if port in sirens:
                    tone = "warning" if usage else "ok"
                    usage = (f"Konflikts · {usage} / " if usage else "") + f"Sirēna (Monitor) · {sirens[port]}"
                node.addChild(QTreeWidgetItem([port.label, "", "", usage or "Nav zināmas piesaistes"]))
                node.child(node.childCount() - 1).setForeground(3, QColor(COLORS[tone]))
            for column in range(4):
                node.setToolTip(column, node.text(column))
            if device.id in catalog.reader_info:
                node.setToolTip(0, device.name + "\n" + catalog.reader_info[device.id].description)
            if device.reported_type:
                node.setToolTip(0, node.toolTip(0) + f"\nBioStar tips · {device.reported_type}")
            node.setExpanded(expanded.get(device.id, device.id in catalog.parents.values()))
        self.verticalScrollBar().setValue(scroll)

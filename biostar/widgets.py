"""Small reusable Qt components for the monitoring views."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QStyle, QStyleOptionViewItem, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStyledItemDelegate, QVBoxLayout,
)

COLORS = {
    "ok": "#54dfbd", "info": "#82b5ff", "warning": "#ffbf69",
    "danger": "#ff8c91", "muted": "#a2b3c9", "violet": "#b6a3ff",
}
ICONS = {
    "shield": "M12 2 3.5 5.5V11Q4 18 12 22Q20 18 20.5 11V5.5Z M8 12l3 3 5-6",
    "devices": "M3 4H21V16H3Z M12 16V20 M8 20H16 M7 12H8",
    "online": "M2 12H7L10 4 14 20 17 12H22",
    "log": "M5 4H19V21H5Z M9 2V6 M15 2V6 M9 11H15 M9 15H13",
    "door": "M3 21H21 M6 21V4H18V21 M14 13H14.5",
    "open": "M3 21H9 M6 21V4H18V21H16 M6 4L14 2V22L6 20 M11 13H11.5",
    "alarm": "M3 18H21L19 15V10A7 7 0 0 0 5 10V15Z M10 21Q12 23 14 21 M12 2V3",
    "refresh": "M20 5V10H15 M4 19V14H9 M20 10A8.3 8.3 0 0 0 5 7 M4 14A8.3 8.3 0 0 0 19 17",
    "exit": "M10 4H4V20H10 M10 12H21 M17 8L21 12L17 16",
    "history": "M3 4V10H9 M3 10A9 9 0 1 1 5 18 M12 7V12L15 14",
    "settings": "M3 7H6 M10 7H21 M3 17H14 M18 17H21 M6 5H10V9H6Z M14 15H18V19H14Z",
    "search": "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15L21 21",
    "next": "M9 5l7 7-7 7",
    "play": "M7 4L20 12 7 20Z",
}


def icon(name, color="#c5d5e9", size=18):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{ICONS[name]}" stroke="{color}" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>')
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def button(text, symbol, slot, *, primary=False):
    action = QPushButton(text, objectName="primary" if primary else "secondary")
    action.setIcon(icon(symbol, "#082a26" if primary else "#c5d5e9"))
    action.setIconSize(QSize(17, 17))
    action.clicked.connect(slot)
    return action


def search_box(placeholder):
    field = QLineEdit(placeholderText=placeholder)
    field.setAccessibleName(placeholder)
    field.addAction(icon("search", COLORS["muted"]), QLineEdit.ActionPosition.LeadingPosition)
    field.setClearButtonEnabled(True)
    return field


def heading(layout, title, *, subtitle="BIOSTAR 2   /   MONITOR", symbol="shield"):
    logo = QLabel()
    logo.setPixmap(icon(symbol, COLORS["ok"], 38).pixmap(38, 38))
    layout.addWidget(logo)
    text = QVBoxLayout()
    text.setSpacing(1)
    text.addWidget(QLabel(subtitle, objectName="brand"))
    text.addWidget(QLabel(title, objectName="title"))
    layout.addLayout(text, 1)


def metric(layout, title, symbol, tone, activate):
    card = QPushButton(objectName="summary")
    card.setAutoDefault(False)
    card.setAccessibleName(title)
    card.setCursor(Qt.CursorShape.PointingHandCursor)
    card.clicked.connect(activate)
    card.setMinimumWidth(194)
    box = QHBoxLayout(card)
    box.setContentsMargins(13, 10, 10, 10)
    box.setSpacing(10)
    text = QVBoxLayout()
    text.setSpacing(1)
    text.addWidget(QLabel(title, objectName="muted"))
    value = QLabel("—", objectName="metric")
    text.addWidget(value)
    badge = QLabel()
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setPixmap(icon(symbol, COLORS[tone], 23).pixmap(23, 23))
    badge.setFixedSize(40, 40)
    badge.setStyleSheet(f"background: {COLORS[tone].replace('#', '#19')}; border-radius: 12px;")
    box.addWidget(badge)
    box.addLayout(text, 1)
    arrow = QLabel()
    arrow.setPixmap(icon("next", "#8ba6c1", 15).pixmap(15, 15))
    box.addWidget(arrow)
    for child in card.findChildren(QLabel):
        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    layout.addWidget(card, 1)
    return value


class CountdownDelegate(QStyledItemDelegate):
    """Keep accessible text and show remaining time on the same cell."""
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        fraction = index.data(Qt.ItemDataRole.UserRole)
        if fraction is None:
            return
        painter.save()
        bar = QRectF(option.rect.adjusted(10, option.rect.height() - 9, -10, -6))
        painter.fillRect(bar, QColor("#344860"))
        bar.setWidth(bar.width() * fraction)
        painter.fillRect(bar, QColor(COLORS["warning" if fraction > 0.2 else "danger"]))
        painter.restore()

class StatusDelegate(QStyledItemDelegate):
    """Keep the original cell text for search, accessibility and tooltips."""
    def paint(self, painter, option, index):
        text = index.data()
        brush = index.data(Qt.ItemDataRole.ForegroundRole)
        if not brush or not text or text == "—" or " · veci dati" in text:
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = brush.color()
        fill = QColor(tone)
        fill.setAlpha(30)
        font = opt.font
        font.setPixelSize(13)
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        available = max(0, option.rect.width() - 47)
        label = fm.elidedText(text, Qt.TextElideMode.ElideRight, available)
        rect = QRectF(option.rect.left()+9, option.rect.center().y()-13, fm.horizontalAdvance(label)+29, 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 7, 7)
        painter.setBrush(tone)
        painter.drawEllipse(QRectF(rect.x()+8, rect.y()+10, 6, 6))
        painter.setPen(tone.lighter(115) if opt.state & QStyle.StateFlag.State_Selected else tone)
        painter.drawText(rect.adjusted(19, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, label)
        painter.restore()

from pathlib import Path


STYLE = """
QWidget { color: #e7eef9; font-family: "Segoe UI", "Open Sans", sans-serif; font-size: 14px; }
QMainWindow, QDialog, QMenu, QMessageBox, QWidget#root { background: #0c1421; }
QLabel, QCheckBox, QTabWidget, QTabBar { background: transparent; }
QLabel#title { font-size: 24px; font-weight: 700; }
QLabel#brand { font-size: 11px; font-weight: 700; color: #64e3c4; letter-spacing: 1.4px; }
QLabel#muted { color: #abbbd0; font-size: 13px; }
QFrame#card, QFrame#connection { background: #152234; border: 1px solid #29394e; border-radius: 12px; }
QLabel#metric { font-size: 29px; font-weight: 700; }
QLabel#session { color: #64e3c4; background: #12322f; border: 1px solid #23554f;
    font-weight: 600; font-size: 13px; border-radius: 12px; padding: 4px 11px; }
QFrame#guardNotice { background: #38212c; border: 1px solid #934856; border-radius: 9px; }
QLabel#guardNoticeText { color: #ffcbcb; font-weight: 600; }
QLineEdit, QComboBox, QSpinBox, QPushButton { min-height: 32px; padding: 2px 11px; border-radius: 7px; }
QLineEdit, QComboBox, QSpinBox, QListWidget, QComboBox QAbstractItemView {
    background: #101b2b; border: 1px solid #344962; selection-background-color: #235953; }
QListWidget, QComboBox QAbstractItemView { border-radius: 7px; padding: 5px; }
QListWidget::item { padding: 7px; border-radius: 4px; }
QComboBox::drop-down { border: none; width: 23px; }
QComboBox { padding-right: 22px; }
QComboBox::down-arrow, QSpinBox::down-arrow { image: url("@icons/down.svg"); width: 14px; height: 14px; }
QSpinBox::up-arrow { image: url("@icons/up.svg"); width: 14px; height: 14px; }
QSpinBox::up-button, QSpinBox::down-button { border: none; width: 25px; }
QSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button { subcontrol-position: bottom right; }
QCheckBox::indicator, QListWidget::indicator { width: 15px; height: 15px; border: 1px solid #6c849e;
    border-radius: 4px; background: #101b2b; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: #54dfbd;
    border-color: #54dfbd; image: url("@icons/checked.svg"); }
QCheckBox::indicator:focus, QCheckBox::indicator:hover { border-color: #a1ffeb; }
QCheckBox::indicator:disabled { border-color: #344962; background: #29394e; }
QComboBox QAbstractItemView::item { padding: 6px; min-height: 24px; }
QComboBox QAbstractItemView::item:disabled { color: #97a5b8; background: #192536; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QListWidget:focus { border-color: #54dfbd; }
QCheckBox { spacing: 8px; }
QPushButton { background: #1c2d43; border: 1px solid #364b64; font-weight: 600; }
QPushButton:hover { background: #29415b; border-color: #577596; }
QPushButton:focus { border-color: #54dfbd; }
QPushButton:pressed { background: #162538; }
QPushButton#primary { color: #082a26; background: #54dfbd; border-color: #54dfbd; }
QPushButton#primary:hover { background: #8aeed6; }
QPushButton#primary:pressed { background: #47c9a9; }
QPushButton:disabled, QPushButton#primary:disabled { color: #879ab3; background: #172436; border-color: #29394e; }
QTabWidget::pane { border: none; top: 0px; }
QTabBar::tab { border-bottom: 2px solid #29394e; padding: 10px 17px; color: #abbbd0; font-weight: 600; }
QTabBar::tab:selected { border-color: #54dfbd; color: #65e7c7; }
QHeaderView, QHeaderView::section, QTableCornerButton::section { background: #1d2c40; }
QHeaderView::section { padding: 10px 8px; border: none; color: #bccee3; font-weight: 600; font-size: 13px; }
QTreeWidget, QTableWidget { background: #121e2e; alternate-background-color: #152335; border: 1px solid #25364b;
    border-radius: 8px; gridline-color: transparent; }
QTreeWidget::item { height: 33px; padding-left: 6px; }
QTableWidget::item { padding: 4px 9px; }
QTableWidget::item:hover { background: #21374c; }
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected { background: #25504e; color: #ffffff; }
QScrollBar:vertical { width: 10px; background: #121e2e; }
QScrollBar:horizontal { height: 10px; background: #121e2e; }
QScrollBar::handle { background: #425975; border-radius: 4px; min-height: 24px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QProgressBar { background: #182b3c; border: 0; max-height: 2px; }
QProgressBar::chunk { background: #54dfbd; }
QToolTip { color: #e7eef9; background: #1b2c41; border: 1px solid #526980; padding: 4px; }
""".replace("@icons", Path(__file__).with_name("icons").as_posix())

from pathlib import Path


STYLE = """
QWidget { color: #e7eef9; font-family: "Segoe UI", "Open Sans", sans-serif; font-size: 14px; }
QMainWindow, QDialog, QMenu, QMessageBox, QWidget#root { background: #090f1a; }
QLabel, QCheckBox, QTabWidget, QTabBar { background: transparent; }
QLabel#title { font-size: 24px; font-weight: 700; }
QLabel#brand { font-size: 11px; font-weight: 700; color: #56dfc8; letter-spacing: 1.4px; }
QLabel#muted { color: #abbbd0; font-size: 13px; }
QFrame#card, QFrame#connection { background: #131f31; border: 1px solid #24344a; border-radius: 12px; }
QPushButton#summary { min-height: 84px; padding: 0; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #17263b,stop:1 #101b2c);
    border: 1px solid #293d57; border-radius: 13px; }
QPushButton#summary:hover, QPushButton#summary:focus { background: #1b3046; border-color: #54dfbd; }
QPushButton#summary:pressed { background: #204052; }
QPushButton#summary QLabel#muted { font-size: 13px; font-weight: 600; }
QLabel#selection { color: #b6cadd; font-weight: 600; }
QPushButton#resetAlarm { background: #341f2b; color: #ffabb3; border-color: #73404b; }
QPushButton#resetAlarm:hover { background: #552735; }
QPushButton#resetAlarm:disabled { background: #141d2a; color: #879ab3; border-color: #29394e; }
QLabel#metric { font-size: 29px; font-weight: 700; }
QLabel#session { color: #56dfc8; background: #12322f; border: 1px solid #23554f;
    font-weight: 600; font-size: 13px; border-radius: 12px; padding: 4px 11px; }
QFrame#guardNotice { background: #38212c; border: 1px solid #734050; border-left: 4px solid #ff8491; border-radius: 9px; }
QFrame#cover { background: qlineargradient(x1:0, y1:0, x2:0.9, y2:1, stop:0 #142e43, stop:1 #0e1c31);
    border-right: 1px solid #2b4257; border-top-left-radius: 12px; border-bottom-left-radius: 12px; }
QLabel#guardNoticeText { font-size: 13px; color: #ffcbcb; font-weight: 600; }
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
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: #51ddc1;
    border-color: #51ddc1; image: url("@icons/checked.svg"); }
QCheckBox::indicator:focus, QCheckBox::indicator:hover { border-color: #a1ffeb; }
QCheckBox::indicator:disabled { border-color: #344962; background: #24344a; }
QComboBox QAbstractItemView::item { padding: 6px; min-height: 24px; }
QComboBox QAbstractItemView::item:disabled { color: #97a5b8; background: #192536; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QListWidget:focus { border-color: #51ddc1; }
QCheckBox { spacing: 8px; }
QPushButton { background: #19273b; border: 1px solid #304059; font-weight: 600; }
QPushButton:hover { background: #29415b; border-color: #577596; }
QPushButton:focus { border-color: #51ddc1; }
QPushButton:pressed { background: #162538; }
QPushButton#primary { color: #082a26; background: #51ddc1; border-color: #51ddc1; }
QPushButton#primary:hover { background: #8aeed6; }
QPushButton#primary:pressed { background: #47c9a9; }
QPushButton:disabled, QPushButton#primary:disabled { color: #879ab3; background: #172436; border-color: #24344a; }
QTabWidget::pane { border: none; top: 0px; }
QTabBar::tab { border-bottom: 2px solid #24344a; padding: 12px 14px; color: #abbbd0; font-weight: 600; }
QTabBar::tab:hover { color: #ffffff; }
QTabBar::tab:selected { border-color: #51ddc1; color: #65e7c7; }
QHeaderView, QHeaderView::section, QTableCornerButton::section { background: #1a293e; }
QHeaderView::section { padding: 10px 8px; border: none; color: #bccee3; font-weight: 600; font-size: 13px; }
QTreeWidget, QTableWidget { background: #101a29; alternate-background-color: #131e2f; border: 1px solid #25364b;
    border-radius: 8px; gridline-color: transparent; }
QTreeWidget::item { height: 33px; padding-left: 6px; }
QTableWidget::item { padding: 4px 9px; }
QTableWidget::item:hover { background: #21374c; }
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected { background: #24435b; color: #ffffff; }
QScrollBar:vertical { width: 10px; background: #101a29; }
QScrollBar:horizontal { height: 10px; background: #101a29; }
QScrollBar::handle { background: #425975; border-radius: 4px; min-height: 24px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QProgressBar { background: #182b3c; border: 0; max-height: 2px; }
QProgressBar::chunk { background: #51ddc1; }
QToolTip { color: #e7eef9; background: #1b2c41; border: 1px solid #526980; padding: 4px; }
""".replace("@icons", Path(__file__).with_name("icons").as_posix())

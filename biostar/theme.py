STYLE = """
QWidget { background: #101725; color: #e9f1fb; font-family: "Segoe UI"; font-size: 14px; }
QLabel { background: transparent; }
QLabel#title { font-size: 32px; font-weight: 700; }
QLabel#guardTitle { font-size: 22px; font-weight: 700; }
QFrame#guardNotice { background: #422632; border: 1px solid #a25462; border-radius: 8px; }
QLabel#guardNoticeText { color: #ffd8d4; font-weight: 600; }
QPushButton#guardSelect { border-color: #4a817d; color: #b4f4e7; }
QLabel#brand { font-size: 13px; font-weight: 700; color: #7cead5; }
QLabel#muted { color: #a7b9d1; }
QFrame#card, QFrame#connection { background: #192437; border: 1px solid #293a52; border-radius: 12px; }
QLabel#metric { font-size: 30px; font-weight: 700; color: #7cead5; }
QLineEdit, QPushButton { min-height: 34px; padding: 2px 11px; border-radius: 7px; }
QLineEdit { background: #101725; border: 1px solid #435674; selection-background-color: #297663; }
QLineEdit:focus { border-color: #7cead5; }
QPushButton { background: #253751; border: 1px solid #405776; font-weight: 600; }
QPushButton:hover { background: #324967; }
QPushButton:focus { border-color: #7cead5; }
QPushButton#primary { color: #102225; background: #7cead5; border-color: #7cead5; }
QPushButton#primary:hover { background: #a2f6e5; }
QPushButton:disabled, QPushButton#primary:disabled { color: #97a5b8; background: #293448; border-color: #384862; }
QTabWidget::pane { border: 1px solid #293a52; }
QTabBar::tab { background: #192437; padding: 10px 24px; color: #a7b9d1; }
QTabBar::tab:selected { background: #253751; color: #7cead5; }
QHeaderView::section { background: #253751; padding: 10px; border: none; text-align: left; }
QTableWidget { background: #141e2e; alternate-background-color: #192437; border: none; }
QTableWidget::item { padding: 5px 9px; }
QTableWidget::item:selected { background: #29544e; color: #ffffff; }
QProgressBar { background: #253751; border: 0; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: #7cead5; }
"""

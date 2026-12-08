import sys

from PySide6.QtWidgets import QApplication

from biostar.theme import STYLE
from biostar.window import MonitorWindow


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MonitorWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

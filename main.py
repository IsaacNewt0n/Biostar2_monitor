import sys

from PySide6.QtWidgets import QApplication

from biostar.theme import STYLE
from biostar.window import MonitorWindow


def main():
    test_mode = "--test-no-verify" in sys.argv[1:]
    qt_args = [sys.argv[0], *(arg for arg in sys.argv[1:] if arg != "--test-no-verify")]
    app = QApplication(qt_args)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MonitorWindow(test_mode=test_mode)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

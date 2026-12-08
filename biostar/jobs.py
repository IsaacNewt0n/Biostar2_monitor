from PySide6.QtCore import QObject, QRunnable, Signal

from .api import BioStarError, SessionExpired


class JobSignals(QObject):
    done = Signal(object)
    failed = Signal(str, bool)


class Job(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = JobSignals()

    def run(self):
        try:
            result = self.action()
        except BioStarError as exc:
            self.signals.failed.emit(str(exc), isinstance(exc, SessionExpired))
        except Exception:
            self.signals.failed.emit("Radās neparedzēta kļūda, apstrādājot servera atbildi.", False)
        else:
            self.signals.done.emit(result)
        finally:
            self.action = None

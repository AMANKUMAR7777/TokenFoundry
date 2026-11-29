import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from .storage import Store
from .widgets import apply_theme
from .window import MainWindow


def main():
    parser = argparse.ArgumentParser(description="TokenFoundry native desktop workspace")
    parser.add_argument("--data-dir", type=Path, help="Override the local session directory")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("TokenFoundry")
    app.setApplicationName("TokenFoundry")
    app.setApplicationVersion("0.1.2")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.ico"))))
    apply_theme(app)
    directory = args.data_dir or Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        QMessageBox.critical(
            None, "TokenFoundry", f"Could not open the local data directory. {error}"
        )
        return 1
    lock = QLockFile(str(directory / "workspace.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.warning(None, "TokenFoundry", "This workspace is already open or unavailable.")
        return 1
    try:
        window = MainWindow(Store(directory))
        window.show()
        window.composer.setFocus()
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())

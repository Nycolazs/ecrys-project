from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.config import project_root
from app.services.logging_support import configure_logging
from app.ui.main_window import MainWindow


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    window = MainWindow(project_root=project_root())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

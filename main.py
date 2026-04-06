from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.config import PROJECT_DISPLAY_NAME, project_root
from app.services.logging_support import configure_logging
from app.ui.main_window import MainWindow
from app.ui.icons import app_icon


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationDisplayName(PROJECT_DISPLAY_NAME)
    app.setApplicationName(PROJECT_DISPLAY_NAME)
    app.setOrganizationName("Engelinc")
    app.setOrganizationDomain("engelinc.local")
    icon = app_icon(project_root())
    if not icon.isNull():
        app.setWindowIcon(icon)
    window = MainWindow(project_root=project_root())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

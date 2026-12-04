import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .style import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Cortes Verticais")
    apply_theme(app)
    win = MainWindow()
    win.show()
    if len(sys.argv) > 1:
        win.open_video(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

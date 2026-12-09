import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .style import apply_theme
from .sysdeps import FONTS_DIR


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Cortes Verticais")
    # Fontes que acompanham o programa (aparecem na janela de estilo das legendas).
    for font in FONTS_DIR.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    apply_theme(app)
    win = MainWindow()
    win.show()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        win.open_video(Path(args[0]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

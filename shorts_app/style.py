"""Tema escuro simples."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

ACCENT = "#3b82f6"

STYLESHEET = f"""
QWidget {{ font-size: 10pt; }}
QMainWindow, #central {{ background: #16181d; }}
#panel {{ background: #1c1f26; border-top: 1px solid #262a33; }}
QLabel#muted {{ color: #8a8f99; }}
QLabel#time {{ font-family: monospace; font-size: 11pt; color: #e5e7eb; }}
QLabel#fileName {{ color: #c9cdd4; }}
QLabel#fieldLabel {{ color: #8a8f99; }}

QPushButton {{
    background: #262a33; color: #e5e7eb; border: 1px solid #2f3440;
    border-radius: 6px; padding: 6px 12px;
}}
QPushButton:hover {{ background: #2e333e; }}
QPushButton:pressed {{ background: #23272f; }}
QPushButton:disabled {{ color: #5b606b; background: #1f2228; border-color: #262a33; }}
QPushButton:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QPushButton#primary {{
    background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600;
    padding: 8px 18px;
}}
QPushButton#primary:hover {{ background: #4b8ff7; }}
QPushButton#primary:disabled {{ background: #26364f; border-color: #26364f; color: #7d8aa0; }}
QPushButton#play {{ min-width: 34px; max-width: 34px; padding: 6px 0; font-size: 11pt; }}
QPushButton#pinIn {{ color: #4ade80; }}
QPushButton#pinOut {{ color: #f87171; }}
QPushButton#segLeft {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
QPushButton#segRight {{ border-top-left-radius: 0; border-bottom-left-radius: 0; margin-left: -1px; }}

QLineEdit, QComboBox {{
    background: #13151a; color: #e5e7eb; border: 1px solid #2f3440;
    border-radius: 6px; padding: 5px 8px;
}}
QLineEdit:disabled, QComboBox:disabled {{ color: #5b606b; background: #181a1f; border-color: #262a33; }}
QLabel:disabled {{ color: #4b505a; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{ background: #1c1f26; color: #e5e7eb; selection-background-color: {ACCENT}; }}

QScrollBar:horizontal {{ background: #1c1f26; height: 12px; border-radius: 6px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: #3a3f4a; border-radius: 5px; min-width: 40px; margin: 1px; }}
QScrollBar::handle:horizontal:hover {{ background: #4b5160; }}
QScrollBar::handle:horizontal:disabled {{ background: transparent; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}

QProgressBar {{
    background: #13151a; border: 1px solid #2f3440; border-radius: 6px;
    text-align: center; color: #e5e7eb; height: 18px;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#16181d"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#e5e7eb"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#13151a"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#1c1f26"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#e5e7eb"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#262a33"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#e5e7eb"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1c1f26"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#e5e7eb"))
    app.setPalette(pal)
    app.setStyleSheet(STYLESHEET)

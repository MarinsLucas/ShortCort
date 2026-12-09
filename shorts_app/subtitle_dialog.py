"""Janela de estilo das legendas com prévia real (renderizada pelo ffmpeg/libass)."""
from __future__ import annotations

import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QFontComboBox, QFormLayout,
    QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from .render import RenderSettings, build_filter
from .subtitles import KARAOKE, PHRASE, SubtitleStyle, preview_ass
from .sysdeps import FFMPEG

LANGUAGES = [("Português", "pt"), ("Inglês", "en"), ("Espanhol", "es"), ("Detectar automaticamente", "")]
MODELS = [
    ("large-v3-turbo  (recomendado)", "large-v3-turbo"),
    ("large-v3  (mais preciso, mais lento)", "large-v3"),
    ("medium", "medium"),
    ("small  (rápido, menos preciso)", "small"),
]
PREVIEW_H = 560


class ColorButton(QPushButton):
    def __init__(self, color: str, on_change):
        super().__init__()
        self.setFixedSize(QSize(44, 26))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._on_change = on_change
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, color: str) -> None:
        self.color = QColor(color).name().upper()
        self.setStyleSheet(f"background: {self.color}; border: 1px solid #555; border-radius: 5px;")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self.color), self, "Escolher cor")
        if c.isValid():
            self.set_color(c.name())
            self._on_change()


class SubtitleDialog(QDialog):
    def __init__(self, style: SubtitleStyle, render: RenderSettings,
                 video: Path | None, position: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Estilo das legendas")
        self._render = render
        self._tmp = Path(tempfile.mkdtemp(prefix="shortcort_prev_"))
        self._frame: Path | None = None
        self._proc: QProcess | None = None
        self._pending = False
        self._timer = QTimer(self, singleShot=True, interval=180, timeout=self._render_preview)
        self._building = True

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(18)

        form_box = QWidget()
        form = QFormLayout(form_box)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setVerticalSpacing(9)
        root.addWidget(form_box)

        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Palavra destacada (shorts)", KARAOKE)
        self.cmb_mode.addItem("Frase simples", PHRASE)
        self.cmb_font = QFontComboBox()
        self.sp_size = self._spin(20, 220)
        self.chk_bold = QCheckBox("Negrito")
        self.chk_upper = QCheckBox("MAIÚSCULAS")
        self.btn_text = ColorButton(style.text_color, self._changed)
        self.btn_hi = ColorButton(style.highlight_color, self._changed)
        self.btn_outline = ColorButton(style.outline_color, self._changed)
        self.sp_outline = self._spin(0, 20)
        self.sp_shadow = self._spin(0, 15)
        self.sp_scale = self._spin(100, 160, " %")
        self.sp_words = self._spin(1, 8)
        self.sl_pos = QSlider(Qt.Orientation.Horizontal)
        self.sl_pos.setRange(5, 95)
        self.lbl_pos = QLabel()
        self.cmb_lang = QComboBox()
        for text, code in LANGUAGES:
            self.cmb_lang.addItem(text, code)
        self.cmb_model = QComboBox()
        for text, name in MODELS:
            self.cmb_model.addItem(text, name)

        def row(*widgets) -> QWidget:
            w = QWidget()
            lay = QHBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            for x in widgets:
                lay.addWidget(x)
            lay.addStretch(1)
            return w

        def section(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet("color: #8a8f99; font-weight: 600; margin-top: 8px;")
            return lbl

        form.addRow(section("APARÊNCIA"))
        form.addRow("Estilo", self.cmb_mode)
        form.addRow("Fonte", self.cmb_font)
        form.addRow("Tamanho", row(self.sp_size, self.chk_bold, self.chk_upper))
        form.addRow("Cor do texto", self.btn_text)
        self.lbl_hi = QLabel("Destaque")
        form.addRow(self.lbl_hi, row(self.btn_hi, QLabel("aumento"), self.sp_scale))
        form.addRow("Contorno", row(self.btn_outline, self.sp_outline, QLabel("sombra"), self.sp_shadow))
        form.addRow("Palavras por vez", self.sp_words)
        form.addRow("Posição vertical", row(self.sl_pos, self.lbl_pos))
        form.addRow(section("TRANSCRIÇÃO"))
        form.addRow("Idioma", self.cmb_lang)
        form.addRow("Modelo", self.cmb_model)

        buttons = QHBoxLayout()
        self.btn_reset = QPushButton("Restaurar padrão")
        btn_cancel = QPushButton("Cancelar")
        btn_ok = QPushButton("Salvar")
        btn_ok.setObjectName("primary")
        btn_ok.setDefault(True)
        buttons.addWidget(self.btn_reset)
        buttons.addStretch(1)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_ok)
        form.addRow(QWidget())
        form.addRow(buttons)

        prev_col = QVBoxLayout()
        self.preview = QLabel("Gerando prévia…")
        pw = round(PREVIEW_H * render.width / render.height)
        self.preview.setFixedSize(pw, PREVIEW_H)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background: #0d0e11; border-radius: 8px; color: #6b7280;")
        hint = QLabel("Prévia real do resultado")
        hint.setObjectName("muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prev_col.addWidget(self.preview)
        prev_col.addWidget(hint)
        prev_col.addStretch(1)
        root.addLayout(prev_col)

        self._set_style(style)
        self._building = False

        self.cmb_mode.currentIndexChanged.connect(self._changed)
        self.cmb_font.currentFontChanged.connect(self._changed)
        for w in (self.sp_size, self.sp_outline, self.sp_shadow, self.sp_scale, self.sp_words):
            w.valueChanged.connect(self._changed)
        self.chk_bold.toggled.connect(self._changed)
        self.chk_upper.toggled.connect(self._changed)
        self.sl_pos.valueChanged.connect(self._changed)
        self.btn_reset.clicked.connect(lambda: (self._set_style(SubtitleStyle()), self._changed()))
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self.accept)

        self._extract_frame(video, position)

    # --------------------------------------------------------------- estilo
    def _spin(self, lo: int, hi: int, suffix: str = "") -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setSuffix(suffix)
        return sp

    def _set_style(self, s: SubtitleStyle) -> None:
        self._building = True
        self.cmb_mode.setCurrentIndex(max(0, self.cmb_mode.findData(s.mode)))
        self.cmb_font.setCurrentFont(QFont(s.font))
        self.sp_size.setValue(s.size)
        self.chk_bold.setChecked(s.bold)
        self.chk_upper.setChecked(s.uppercase)
        self.btn_text.set_color(s.text_color)
        self.btn_hi.set_color(s.highlight_color)
        self.btn_outline.set_color(s.outline_color)
        self.sp_outline.setValue(s.outline)
        self.sp_shadow.setValue(s.shadow)
        self.sp_scale.setValue(s.highlight_scale)
        self.sp_words.setValue(s.words_per_line)
        self.sl_pos.setValue(s.position)
        self.cmb_lang.setCurrentIndex(max(0, self.cmb_lang.findData(s.language)))
        self.cmb_model.setCurrentIndex(max(0, self.cmb_model.findData(s.model)))
        self._building = False
        self._sync_enabled()

    def style(self) -> SubtitleStyle:
        return SubtitleStyle(
            mode=self.cmb_mode.currentData(),
            font=self.cmb_font.currentFont().family(),
            size=self.sp_size.value(),
            bold=self.chk_bold.isChecked(),
            uppercase=self.chk_upper.isChecked(),
            text_color=self.btn_text.color,
            highlight_color=self.btn_hi.color,
            outline_color=self.btn_outline.color,
            outline=self.sp_outline.value(),
            shadow=self.sp_shadow.value(),
            highlight_scale=self.sp_scale.value(),
            words_per_line=self.sp_words.value(),
            position=self.sl_pos.value(),
            language=self.cmb_lang.currentData(),
            model=self.cmb_model.currentData(),
        )

    def _sync_enabled(self) -> None:
        karaoke = self.cmb_mode.currentData() == KARAOKE
        for w in (self.lbl_hi, self.btn_hi, self.sp_scale):
            w.setEnabled(karaoke)
        self.lbl_pos.setText(f"{self.sl_pos.value()} %")

    def _changed(self, *_args) -> None:
        if self._building:
            return
        self._sync_enabled()
        self._timer.start()

    # --------------------------------------------------------------- prévia
    def _extract_frame(self, video: Path | None, position: float) -> None:
        frame = self._tmp / "frame.png"
        if video is None:
            args = ["-f", "lavfi", "-i", "color=c=0x2a2f3a:s=1920x1080"]
        else:
            args = ["-ss", f"{position:.3f}", "-i", str(video)]
        proc = QProcess(self)
        proc.finished.connect(lambda code, _s: self._frame_ready(frame if code == 0 else None))
        proc.start(FFMPEG, ["-v", "error", "-y", "-nostdin", *args, "-frames:v", "1", str(frame)])

    def _frame_ready(self, frame: Path | None) -> None:
        self._frame = frame
        if frame is None:
            self.preview.setText("Não foi possível gerar a prévia")
            return
        self._render_preview()

    def _render_preview(self) -> None:
        if self._frame is None:
            return
        if self._proc is not None:   # aguarda a renderização atual terminar
            self._pending = True
            return
        # Renderiza em meia resolução: tamanhos do estilo escalam com a altura.
        rs = replace(self._render, width=self._render.width // 2, height=self._render.height // 2)
        ass = self._tmp / "preview.ass"
        ass.write_text(preview_ass(self.style(), rs.width, rs.height), encoding="utf-8")
        out = self._tmp / "preview.png"
        proc = QProcess(self)
        proc.finished.connect(lambda code, _s: self._preview_ready(out if code == 0 else None))
        self._proc = proc
        proc.start(FFMPEG, ["-v", "error", "-y", "-nostdin", "-i", str(self._frame),
                              "-filter_complex", build_filter(rs, ass), "-map", "[v]",
                              "-frames:v", "1", str(out)])

    def _preview_ready(self, out: Path | None) -> None:
        self._proc.deleteLater()
        self._proc = None
        if out is not None:
            pix = QPixmap(str(out))
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        if self._pending:
            self._pending = False
            self._render_preview()

    def done(self, result: int) -> None:
        self._timer.stop()
        if self._proc is not None:
            self._proc.kill()
            self._proc.waitForFinished(1000)
        shutil.rmtree(self._tmp, ignore_errors=True)
        super().done(result)

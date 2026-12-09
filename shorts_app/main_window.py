"""Janela principal."""
from __future__ import annotations

import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollBar, QVBoxLayout, QWidget,
)

from .models import IN, OUT, Pin, Transcript, format_time, pair_pins
from .render import (BLACK, BLUR, FILL, FIT, Job, Renderer, RenderSettings,
                     VideoInfo, build_command, probe)
from .subtitle_dialog import SubtitleDialog
from .subtitle_editor import SubtitleEditor
from .subtitles import SubtitleStyle, build_ass, build_events
from .timeline import Timeline
from .transcriber import Transcriber
from .video_view import VideoView
from .waveform import WaveformLoader

VIDEO_FILTER = "Vídeos (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.flv *.ts);;Todos os arquivos (*)"
RESOLUTIONS = [("1080 × 1920", 1080, 1920), ("720 × 1280", 720, 1280)]


def replace_style(style: SubtitleStyle) -> SubtitleStyle:
    return SubtitleStyle.from_json(style.to_json())  # cópia independente


def _button(text: str, name: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if tip:
        b.setToolTip(tip)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return b


def _label(text: str, name: str = "fieldLabel") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(name)
    return lbl


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ShortCort")
        self.resize(1200, 820)
        self.setAcceptDrops(True)
        self.settings = QSettings("shortcort", "shortcort")
        self._migrate_old_settings()
        self.info: VideoInfo | None = None

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.renderer = Renderer(self)
        self.waveform = WaveformLoader(self)
        self.transcriber = Transcriber(self)
        self.sub_style = SubtitleStyle()
        self._tmp_dir: Path | None = None
        self._pending: tuple | None = None          # renderização aguardando a transcrição
        self._edit_target: tuple[Pin, Pin] | None = None  # transcrição pedida pelo editor
        self._editor: SubtitleEditor | None = None

        self._build_ui()
        self._build_shortcuts()
        self._connect()
        self._load_settings()
        self._update_state()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        central.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra superior
        top = QHBoxLayout()
        top.setContentsMargins(14, 10, 14, 10)
        self.btn_open = _button("Abrir vídeo", tip="Ctrl+O")
        self.lbl_file = _label("Nenhum vídeo aberto", "fileName")
        top.addWidget(self.btn_open)
        top.addSpacing(8)
        top.addWidget(self.lbl_file, 1)
        root.addLayout(top)

        # Preview
        self.video = VideoView()
        self.player.setVideoOutput(self.video.video_item)
        root.addWidget(self.video, 1)

        # Controles + timeline
        controls = QHBoxLayout()
        controls.setContentsMargins(14, 10, 14, 4)
        self.btn_play = _button("▶", "play", "Play / pausa (Espaço)")
        self.lbl_time = _label("00:00.0 / 00:00.0", "time")
        self.btn_in = _button("[  Início", "pinIn", "Pin de início na posição atual (I)")
        self.btn_out = _button("Fim  ]", "pinOut", "Pin de fim na posição atual (O)")
        self.btn_del = _button("Remover pin", tip="Remove o pin selecionado (Delete) · "
                                                  "Backspace remove o último pin criado")
        self.lbl_segments = _label("", "muted")
        controls.addWidget(self.btn_play)
        controls.addSpacing(8)
        controls.addWidget(self.lbl_time)
        controls.addStretch(1)
        controls.addWidget(self.btn_in)
        controls.addWidget(self.btn_out)
        controls.addWidget(self.btn_del)
        controls.addSpacing(12)
        controls.addWidget(self.lbl_segments)
        root.addLayout(controls)

        self.timeline = Timeline()
        root.addWidget(self.timeline)
        self.scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll_row = QHBoxLayout()
        scroll_row.setContentsMargins(14, 0, 14, 8)
        scroll_row.addWidget(self.scroll)
        root.addLayout(scroll_row)

        # Painel de saída
        panel = QWidget()
        panel.setObjectName("panel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 12, 14, 12)
        pl.setSpacing(10)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.btn_fit = _button("Encaixar", "segLeft", "Novos cortes: vídeo inteiro, menor, sem cortes.\n"
                               "Para trocar um corte existente: botão direito nele na timeline.")
        self.btn_fill = _button("Preencher", "segRight", "Novos cortes: zoom no centro ocupando a tela toda.\n"
                                "Para trocar um corte existente: botão direito nele na timeline.")
        self.mode_group = QButtonGroup(self)
        for b in (self.btn_fit, self.btn_fill):
            b.setCheckable(True)
            self.mode_group.addButton(b)
        seg = QHBoxLayout()
        seg.setSpacing(0)
        seg.addWidget(self.btn_fit)
        seg.addWidget(self.btn_fill)

        self.cmb_bg = QComboBox()
        self.cmb_bg.setToolTip("Fundo dos cortes no formato Encaixar")
        self.cmb_bg.addItem("Desfocado", BLUR)
        self.cmb_bg.addItem("Preto", BLACK)
        self.cmb_res = QComboBox()
        for text, w, h in RESOLUTIONS:
            self.cmb_res.addItem(text, (w, h))
        for c in (self.cmb_bg, self.cmb_res):
            c.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.lbl_bg = _label("Fundo")
        row1.addWidget(_label("Novos cortes"))
        row1.addLayout(seg)
        row1.addSpacing(16)
        row1.addWidget(self.lbl_bg)
        row1.addWidget(self.cmb_bg)
        row1.addSpacing(16)
        row1.addWidget(_label("Resolução"))
        row1.addWidget(self.cmb_res)
        row1.addSpacing(16)
        self.chk_subs = QCheckBox("Legendas automáticas")
        self.chk_subs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_style = _button("Estilo…", tip="Aparência das legendas, idioma e modelo")
        row1.addWidget(self.chk_subs)
        row1.addWidget(self.btn_style)
        row1.addStretch(1)
        pl.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.ed_dir = QLineEdit()
        self.ed_dir.setPlaceholderText("Pasta onde a pasta de cortes será criada")
        self.btn_dir = _button("…", tip="Escolher pasta")
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("nome_da_pasta")
        self.btn_render = _button("Renderizar", "primary")
        row2.addWidget(_label("Salvar em"))
        row2.addWidget(self.ed_dir, 3)
        row2.addWidget(self.btn_dir)
        row2.addSpacing(16)
        row2.addWidget(_label("Nome da pasta"))
        row2.addWidget(self.ed_name, 2)
        row2.addSpacing(16)
        row2.addWidget(self.btn_render)
        pl.addLayout(row2)

        row3 = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.lbl_status = _label("", "muted")
        self.btn_cancel = _button("Cancelar")
        row3.addWidget(self.lbl_status)
        row3.addWidget(self.progress, 1)
        row3.addWidget(self.btn_cancel)
        self.progress_row = QWidget()
        self.progress_row.setLayout(row3)
        row3.setContentsMargins(0, 0, 0, 0)
        self.progress_row.hide()
        pl.addWidget(self.progress_row)

        self.output_widgets = [self.btn_fit, self.btn_fill, self.cmb_bg, self.cmb_res,
                               self.ed_dir, self.btn_dir, self.ed_name, self.btn_render,
                               self.btn_open, self.btn_in, self.btn_out, self.btn_del,
                               self.chk_subs, self.btn_style]
        root.addWidget(panel)

    def _build_shortcuts(self) -> None:
        def sc(keys: str, fn) -> None:
            QShortcut(QKeySequence(keys), self, activated=fn)

        sc("Space", self.toggle_play)
        sc("I", lambda: self._add_pin(IN))
        sc("O", lambda: self._add_pin(OUT))
        sc("Delete", self._remove_pin)
        sc("Backspace", self._remove_last_pin)
        sc("Left", lambda: self.step(-1.0))
        sc("Right", lambda: self.step(1.0))
        sc("Shift+Left", lambda: self.step(-5.0))
        sc("Shift+Right", lambda: self.step(5.0))
        sc(",", lambda: self.step_frame(-1))
        sc(".", lambda: self.step_frame(1))
        sc("Ctrl+O", self.open_dialog)

    def _connect(self) -> None:
        self.btn_open.clicked.connect(self.open_dialog)
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_in.clicked.connect(lambda: self._add_pin(IN))
        self.btn_out.clicked.connect(lambda: self._add_pin(OUT))
        self.btn_del.clicked.connect(self._remove_pin)
        self.btn_dir.clicked.connect(self._choose_dir)
        self.btn_render.clicked.connect(self.render)
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_style.clicked.connect(self._edit_style)
        self.chk_subs.toggled.connect(lambda _c: self._on_output_changed())
        self.transcriber.status.connect(self.lbl_status.setText)
        self.transcriber.progress.connect(lambda f: self.progress.setValue(int(f * 1000)))
        self.transcriber.finished.connect(self._on_transcribed)
        self.mode_group.buttonClicked.connect(lambda _b: self._on_output_changed())
        self.cmb_bg.currentIndexChanged.connect(lambda _i: self._on_output_changed())
        self.cmb_res.currentIndexChanged.connect(lambda _i: self._on_output_changed())

        self.player.positionChanged.connect(self._on_position)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.errorOccurred.connect(self._on_player_error)
        self.timeline.seekRequested.connect(self.seek)
        self.timeline.pinsChanged.connect(self._update_state)
        self.timeline.pinsChanged.connect(self._update_preview_mode)
        self.timeline.pinsChanged.connect(self._check_editor_segment)
        self.timeline.editSubtitlesRequested.connect(self._edit_subtitles)
        self.timeline.viewChanged.connect(self._sync_scrollbar)
        self.scroll.valueChanged.connect(lambda v: self.timeline.set_view_start(v / 1000))
        self.waveform.ready.connect(self.timeline.set_waveform)

        self.renderer.progress.connect(self._on_render_progress)
        self.renderer.finished.connect(self._on_render_finished)

    # ------------------------------------------------------------- settings
    def _load_settings(self) -> None:
        s = self.settings
        (self.btn_fill if s.value("mode", FIT) == FILL else self.btn_fit).setChecked(True)
        self.cmb_bg.setCurrentIndex(max(0, self.cmb_bg.findData(s.value("background", BLUR))))
        self.cmb_res.setCurrentIndex(min(int(s.value("resolution", 0)), self.cmb_res.count() - 1))
        videos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        self.ed_dir.setText(s.value("output_dir", videos or str(Path.home())))
        self.chk_subs.setChecked(s.value("subtitles", False, type=bool))
        self.sub_style = SubtitleStyle.from_json(s.value("subtitle_style"))
        self._on_output_changed()

    def _migrate_old_settings(self) -> None:
        """Copia as configurações do nome antigo do programa (Cortes Verticais), uma vez."""
        if self.settings.allKeys():
            return
        old = QSettings("cortes-verticais", "cortes-verticais")
        for key in old.allKeys():
            self.settings.setValue(key, old.value(key))

    def _save_settings(self) -> None:
        s = self.settings
        st = self.render_settings()
        s.setValue("mode", st.mode)
        s.setValue("background", st.background)
        s.setValue("resolution", self.cmb_res.currentIndex())
        s.setValue("output_dir", self.ed_dir.text())
        s.setValue("subtitles", self.chk_subs.isChecked())
        s.setValue("subtitle_style", self.sub_style.to_json())

    def closeEvent(self, event) -> None:
        if self.busy:
            answer = QMessageBox.question(self, "Processando",
                                          "Uma renderização está em andamento. Cancelar e sair?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._cancel()
        self.waveform.cancel()
        self._save_settings()
        super().closeEvent(event)

    # ---------------------------------------------------------------- vídeo
    def open_dialog(self) -> None:
        if self.busy:
            return
        start = self.settings.value("open_dir", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(self, "Abrir vídeo", start, VIDEO_FILTER)
        if path:
            self.open_video(Path(path))

    def open_video(self, path: Path) -> None:
        if self.timeline.pins and self.info is not None:
            answer = QMessageBox.question(self, "Abrir outro vídeo",
                                          "Os pins do vídeo atual serão descartados. Continuar?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            info = probe(path)
        except Exception as exc:  # ffprobe ausente, arquivo inválido…
            QMessageBox.warning(self, "Não foi possível abrir", f"{path.name}\n\n{exc}")
            return
        self.info = info
        self.settings.setValue("open_dir", str(path.parent))
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.video.has_video = True
        self.video.viewport().update()
        self.timeline.set_duration(info.duration)
        self.waveform.load(path)
        self.lbl_file.setText(f"{path.name}    ·    {info.width}×{info.height}  ·  "
                              f"{info.fps:.2f} fps  ·  {format_time(info.duration, 0)}")
        self.ed_name.setText(f"{path.stem}_cortes")
        if not self.ed_dir.text().strip():
            self.ed_dir.setText(str(path.parent))
        self.player.pause()  # mostra o primeiro quadro
        self._update_time_label(0.0)
        self._update_state()

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        urls = [u for u in e.mimeData().urls() if u.isLocalFile()]
        if urls and not self.busy:
            self.open_video(Path(urls[0].toLocalFile()))

    def toggle_play(self) -> None:
        if self.info is None:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def seek(self, t: float) -> None:
        if self.info is None:
            return
        t = min(max(t, 0.0), self.info.duration)
        self.player.setPosition(int(t * 1000))
        self.timeline.set_position(t, follow=False)
        self._update_time_label(t)
        self._update_preview_mode()

    def step(self, seconds: float) -> None:
        self.seek(self.timeline.position + seconds)

    def step_frame(self, n: int) -> None:
        if self.info is None:
            return
        self.player.pause()
        self.seek(self.timeline.position + n / self.info.fps)

    def _on_position(self, ms: int) -> None:
        t = ms / 1000
        self.timeline.set_position(t)
        self._update_time_label(t)
        self._update_preview_mode()

    def _update_time_label(self, t: float) -> None:
        total = self.info.duration if self.info else 0.0
        self.lbl_time.setText(f"{format_time(t)} / {format_time(total)}")

    def _on_playback_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setText("❚❚" if playing else "▶")

    def _on_player_error(self, _error, message: str) -> None:
        if message:
            self.lbl_segments.setText(f"Preview: {message}")

    # ----------------------------------------------------------------- pins
    def _add_pin(self, kind: str) -> None:
        if not self.busy:
            self.timeline.add_pin(kind)

    def _remove_pin(self) -> None:
        if not self.busy:
            self.timeline.remove_selected()

    def _remove_last_pin(self) -> None:
        if not self.busy:
            self.timeline.remove_last()

    def _sync_scrollbar(self) -> None:
        tl = self.timeline
        span_ms = int(tl.view_span * 1000)
        self.scroll.blockSignals(True)
        self.scroll.setRange(0, max(0, int(tl.duration * 1000) - span_ms))
        self.scroll.setPageStep(max(1, span_ms))
        self.scroll.setSingleStep(max(1, span_ms // 20))
        self.scroll.setValue(int(tl.view_start * 1000))
        self.scroll.blockSignals(False)

    # ---------------------------------------------------------------- saída
    @property
    def busy(self) -> bool:
        return self.renderer.running or self.transcriber.running

    def _cancel(self) -> None:
        self.transcriber.cancel()
        self.renderer.cancel()

    def _edit_style(self) -> None:
        video = self.info.path if self.info else None
        self.player.pause()
        dlg = SubtitleDialog(self.sub_style, self.render_settings(), video,
                             self.timeline.position, self)
        if dlg.exec():
            self.sub_style = dlg.style()
            self._save_settings()

    # ------------------------------------------------------ editor de legenda
    def _edit_subtitles(self, a: Pin, b: Pin) -> None:
        if self.info is None:
            return
        if self._editor is not None:
            if self._editor.pin_in is a:
                self._editor.raise_()
                self._editor.activateWindow()
                return
            self._editor.close()
            if self._editor is not None:   # usuário cancelou o fechamento
                return
        number = next((n for n, seg in enumerate(self.timeline.segments(), 1) if seg[0] is a), 0)
        editor = SubtitleEditor(a, b, number, self)
        editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        editor.seekRequested.connect(self.seek)
        editor.playToggled.connect(self.toggle_play)
        editor.retranscribeRequested.connect(lambda: self._transcribe_for_editor(force=True))
        editor.saved.connect(self._on_subtitles_saved)
        editor.finished.connect(self._on_editor_closed)
        self._editor = editor
        editor.show()
        self.seek(a.time)
        if not (a.transcript and a.transcript.covers(a.time, b.time)):
            if a.transcript and a.transcript.edited:
                answer = QMessageBox.question(
                    editor, "Trecho alterado",
                    "O corte mudou de tamanho depois da edição da legenda.\n"
                    "Transcrever de novo (descarta as edições)?")
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self._transcribe_for_editor()

    def _transcribe_for_editor(self, force: bool = False) -> None:
        editor = self._editor
        if editor is None:
            return
        if self.busy:
            editor.set_busy(False, "Aguarde a renderização/transcrição atual terminar.")
            return
        self._edit_target = (editor.pin_in, editor.pin_out)
        editor.set_busy(True, "Transcrevendo este trecho…")
        self.transcriber.start(self.info.path, [(editor.start, editor.end)],
                               self.sub_style.model, self.sub_style.language)
        self._set_busy(True)

    def _on_transcribed_for_editor(self, ok: bool, message: str, results: dict) -> None:
        a, b = self._edit_target
        self._edit_target = None
        self._set_busy(False)
        if ok:
            a.transcript = Transcript(a.time, b.time,
                                      [(s + a.time, e + a.time, t) for s, e, t in results.get(0, [])])
        if self._editor is not None and self._editor.pin_in is a:
            self._editor.set_busy(False)
            if ok:
                self._editor.load()
            else:
                self._editor.lbl_info.setText("A transcrição falhou.")
        if not ok and message and message != "Transcrição cancelada.":
            QMessageBox.warning(self, "Erro na transcrição", message)

    def _on_subtitles_saved(self) -> None:
        if not self.chk_subs.isChecked():
            self.chk_subs.setChecked(True)   # editou a legenda: quer que ela saia no vídeo
        self.timeline.update()

    def _on_editor_closed(self, _result: int) -> None:
        self._editor = None
        self.video.set_caption("")

    def _check_editor_segment(self) -> None:
        """Fecha o editor se o corte dele deixou de existir."""
        ed = self._editor
        if ed is not None and not any(a is ed.pin_in and b is ed.pin_out
                                      for a, b in self.timeline.segments()):
            ed.close()

    def render_settings(self) -> RenderSettings:
        w, h = self.cmb_res.currentData()
        return RenderSettings(
            width=w, height=h,
            mode=FILL if self.btn_fill.isChecked() else FIT,
            background=self.cmb_bg.currentData(),
        )

    def _on_output_changed(self) -> None:
        st = self.render_settings()
        self.timeline.default_mode = st.mode
        self.cmb_bg.setEnabled(not self.busy)
        self.btn_style.setEnabled(self.chk_subs.isChecked() and not self.busy)
        self._preview_key = None
        self._update_preview_mode()

    def _update_preview_mode(self) -> None:
        """Máscara do preview: formato do corte sob o cursor, senão o dos novos cortes."""
        if self._editor is not None:
            t = self.timeline.position
            self._editor.highlight(t)
            self.video.set_caption(self._editor.text_at(t))
        st = self.render_settings()
        seg = self.timeline.segment_at(self.timeline.position)
        mode = seg[0].mode if seg else st.mode
        key = (mode, st.width, st.height)
        if key != getattr(self, "_preview_key", None):
            self._preview_key = key
            self.video.set_mode(mode, st.width, st.height)

    def _choose_dir(self) -> None:
        start = self.ed_dir.text() or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Salvar em", start)
        if path:
            self.ed_dir.setText(path)

    def _update_state(self) -> None:
        segments, orphans = pair_pins(self.timeline.pins)
        n = len(segments)
        has_video = self.info is not None
        if not has_video:
            text = ""
        else:
            text = f"{n} corte" + ("s" if n != 1 else "")
            if n:
                total = sum(b.time - a.time for a, b in segments)
                text += f"  ·  {format_time(total, 0)}"
            if orphans:
                text += f"  ·  {len(orphans)} pin(s) sem par"
        self.lbl_segments.setText(text)
        self.btn_render.setText(f"Renderizar {n} corte" + ("s" if n != 1 else "") if n else "Renderizar")
        busy = self.busy
        self.btn_render.setEnabled(has_video and n > 0 and not busy)
        for b in (self.btn_in, self.btn_out, self.btn_del, self.btn_play):
            b.setEnabled(has_video and not busy)

    def render(self) -> None:
        if self.info is None or self.busy:
            return
        segments = self.timeline.segments()
        if not segments:
            return
        name = self.ed_name.text().strip()
        base = self.ed_dir.text().strip()
        if not name or "/" in name or name in (".", ".."):
            QMessageBox.warning(self, "Nome inválido", "Defina um nome de pasta válido (sem “/”).")
            return
        if not base:
            QMessageBox.warning(self, "Pasta", "Escolha onde salvar.")
            return
        out_dir = Path(base).expanduser() / name
        outputs = [out_dir / f"{name}_{i:02d}.mp4" for i in range(1, len(segments) + 1)]
        existing = [p for p in outputs if p.exists()]
        if existing:
            answer = QMessageBox.question(
                self, "Substituir arquivos",
                f"{len(existing)} arquivo(s) já existe(m) em\n{out_dir}\n\nSubstituir?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Erro ao criar pasta", str(exc))
            return

        base_st = self.render_settings()
        spans = [(a.time, b.time) for a, b in segments]
        settings = [replace(base_st, mode=a.mode) for a, _b in segments]  # formato de cada corte
        self._out_dir = out_dir
        self._save_settings()
        self.player.pause()
        if self.chk_subs.isChecked():
            # Só transcreve os cortes que ainda não têm legenda (ou cujo trecho cresceu).
            need = [i for i, (a, b) in enumerate(segments)
                    if not (a.transcript and a.transcript.covers(a.time, b.time))]
            self._pending = (segments, spans, outputs, settings, replace_style(self.sub_style), need)
            if need:
                self.transcriber.start(self.info.path, [spans[i] for i in need],
                                       self.sub_style.model, self.sub_style.language)
                self.lbl_status.setText("Preparando transcrição…")
            else:
                self._set_busy(True)
                self._on_transcribed(True, "", {})
                return
        else:
            self._start_render(spans, outputs, settings)
        self._set_busy(True)

    def _start_render(self, spans, outputs, settings: list[RenderSettings], ass_files=None) -> None:
        ass_files = ass_files or [None] * len(spans)
        jobs = [Job(build_command(self.info.path, st, a, b, out, ass), b - a, out)
                for (a, b), out, st, ass in zip(spans, outputs, settings, ass_files)]
        self.renderer.start(jobs)

    def _on_transcribed(self, ok: bool, message: str, results: dict) -> None:
        if self._edit_target is not None:
            self._on_transcribed_for_editor(ok, message, results)
            return
        pending, self._pending = self._pending, None
        if not ok or pending is None:
            self._set_busy(False)
            if message and message != "Transcrição cancelada.":
                QMessageBox.warning(self, "Erro na transcrição", message)
            return
        segments, spans, outputs, settings, style, need = pending
        for k, i in enumerate(need):   # guarda no corte para reaproveitar/editar depois
            a = segments[i][0]
            start, end = spans[i]
            a.transcript = Transcript(start, end, [(s + start, e + start, t) for s, e, t in results.get(k, [])])
        self._tmp_dir = Path(tempfile.mkdtemp(prefix="shortcort_"))
        ass_files = []
        for i, ((a, b), st) in enumerate(zip(spans, settings)):
            tr = segments[i][0].transcript
            words = tr.words_for(a, b) if tr else []
            duration = b - a
            ass = self._tmp_dir / f"{i + 1:02d}.ass"
            events = build_events(words, style, duration)
            ass.write_text(build_ass(events, style, st.width, st.height), encoding="utf-8")
            ass_files.append(ass)
        self._start_render(spans, outputs, settings, ass_files)
        self._update_state()

    def _set_busy(self, busy: bool) -> None:
        for w in self.output_widgets:
            w.setEnabled(not busy)
        self.progress_row.setVisible(busy)
        self.progress.setValue(0)
        self._on_output_changed()
        self._update_state()

    def _on_render_progress(self, frac: float, message: str) -> None:
        self.progress.setValue(int(frac * 1000))
        self.lbl_status.setText(f"{message}  {frac * 100:.0f}%")

    def _on_render_finished(self, ok: bool, message: str) -> None:
        if self._tmp_dir is not None:
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
            self._tmp_dir = None
        self._set_busy(False)
        if ok:
            box = QMessageBox(self)
            box.setWindowTitle("Pronto")
            box.setText(f"{message}\n\n{self._out_dir}")
            open_btn = box.addButton("Abrir pasta", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Fechar", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is open_btn:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._out_dir)))
        elif message != "Renderização cancelada.":
            QMessageBox.warning(self, "Erro na renderização", message)

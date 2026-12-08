"""Janela (não modal) para revisar e editar o texto da legenda de um corte."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .models import Pin, Transcript, Word, format_time
from .subtitles import chunk_words, retime

ROW_WORDS = 12        # palavras máximas por linha no editor
C_CURRENT = QColor(59, 130, 246, 60)


class SubtitleEditor(QDialog):
    seekRequested = Signal(float)      # tempo do vídeo
    playToggled = Signal()
    retranscribeRequested = Signal()
    saved = Signal()

    def __init__(self, pin_in: Pin, pin_out: Pin, number: int, parent=None):
        super().__init__(parent)
        self.pin_in, self.pin_out = pin_in, pin_out
        self.setWindowTitle(f"Legenda do corte {number}")
        self.setModal(False)
        self.resize(620, 520)
        self._rows: list[tuple[float, float, list[Word]]] = []
        self._current = -1
        self._dirty = False
        self._filling = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)
        hint = QLabel("Dê dois cliques numa linha (ou comece a digitar) para editar. "
                      "Clicar numa linha leva o vídeo até ela.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Tempo", "Texto"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.AnyKeyPressed
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.setWordWrap(True)
        self.table.setStyleSheet("QTableWidget { background: #13151a; color: #e5e7eb; "
                                 "gridline-color: #262a33; border: 1px solid #2f3440; border-radius: 6px; }"
                                 "QHeaderView::section { background: #1c1f26; color: #8a8f99; "
                                 "border: none; padding: 5px; }")
        lay.addWidget(self.table, 1)

        tools = QHBoxLayout()
        self.btn_play = QPushButton("▶  Tocar / pausar")
        self.btn_add = QPushButton("+ Linha na posição atual")
        self.btn_del = QPushButton("Remover linha")
        self.btn_redo = QPushButton("Transcrever de novo")
        for b in (self.btn_play, self.btn_add, self.btn_del):
            tools.addWidget(b)
        tools.addStretch(1)
        tools.addWidget(self.btn_redo)
        lay.addLayout(tools)

        bottom = QHBoxLayout()
        self.lbl_info = QLabel()
        self.lbl_info.setObjectName("muted")
        btn_cancel = QPushButton("Cancelar")
        self.btn_save = QPushButton("Salvar")
        self.btn_save.setObjectName("primary")
        bottom.addWidget(self.lbl_info, 1)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(self.btn_save)
        lay.addLayout(bottom)

        self.table.currentCellChanged.connect(self._on_current_changed)
        self.table.itemChanged.connect(self._on_item_changed)
        self.btn_play.clicked.connect(self.playToggled)
        self.btn_add.clicked.connect(self._add_row)
        self.btn_del.clicked.connect(self._delete_row)
        self.btn_redo.clicked.connect(self._retranscribe)
        btn_cancel.clicked.connect(self.close)
        self.btn_save.clicked.connect(self._save)

        self.load()

    # ---------------------------------------------------------------- dados
    @property
    def start(self) -> float:
        return self.pin_in.time

    @property
    def end(self) -> float:
        return self.pin_out.time

    def load(self) -> None:
        """(Re)carrega as linhas a partir da transcrição guardada no corte."""
        tr = self.pin_in.transcript
        words = [w for w in (tr.words if tr else []) if self.start - 0.05 <= w[0] < self.end]
        self._rows = [(c[0][0], c[-1][1], c) for c in chunk_words(words, ROW_WORDS, max_gap=0.8)]
        self._fill()
        self._set_dirty(False)

    def _fill(self) -> None:
        self._filling = True
        self.table.setRowCount(len(self._rows))
        for i, (s, e, words) in enumerate(self._rows):
            t = QTableWidgetItem(f"{format_time(s - self.start)} – {format_time(e - self.start)}")
            t.setFlags(t.flags() & ~Qt.ItemFlag.ItemIsEditable)
            t.setForeground(QColor("#8a8f99"))
            self.table.setItem(i, 0, t)
            self.table.setItem(i, 1, QTableWidgetItem(" ".join(w[2] for w in words)))
        self.table.resizeRowsToContents()
        self._filling = False
        self._current = -1
        n = sum(len(r[2]) for r in self._rows)
        self.lbl_info.setText("Nenhuma fala encontrada neste trecho." if not self._rows
                              else f"{len(self._rows)} linhas · {n} palavras")

    def _row_text(self, i: int) -> str:
        item = self.table.item(i, 1)
        return item.text() if item else ""

    def edited_words(self) -> list[Word]:
        out: list[Word] = []
        for i, (s, e, words) in enumerate(self._rows):
            out.extend(retime(words, self._row_text(i), s, e))
        return out

    def text_at(self, t: float) -> str:
        """Texto (como está no editor) da linha que cobre o tempo t."""
        for i, (s, e, _w) in enumerate(self._rows):
            if s <= t <= e + 0.3:
                return self._row_text(i)
        return ""

    def highlight(self, t: float) -> None:
        idx = next((i for i, (s, e, _w) in enumerate(self._rows) if s <= t <= e + 0.3), -1)
        if idx == self._current:
            return
        self._filling = True
        for i in (self._current, idx):
            if 0 <= i < self.table.rowCount():
                color = C_CURRENT if i == idx else QColor(0, 0, 0, 0)
                for col in (0, 1):
                    item = self.table.item(i, col)
                    if item:
                        item.setBackground(color)
        self._filling = False
        self._current = idx

    # --------------------------------------------------------------- ações
    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.btn_save.setEnabled(dirty)

    def _on_item_changed(self, _item) -> None:
        if not self._filling:
            self._set_dirty(True)
            self.table.resizeRowsToContents()

    def _on_current_changed(self, row: int, _col: int, prev_row: int, _pc: int) -> None:
        if row != prev_row and 0 <= row < len(self._rows):
            self.seekRequested.emit(self._rows[row][0])

    def _add_row(self) -> None:
        parent = self.parent()
        t = parent.timeline.position if parent is not None else self.start
        t = min(max(t, self.start), self.end - 0.2)
        nxt = min((s for s, _e, _w in self._rows if s > t), default=self.end)
        end = min(t + 2.0, nxt, self.end)
        if end - t < 0.2:
            QMessageBox.information(self, "Sem espaço", "Não há espaço livre nessa posição. "
                                    "Mova o cursor do vídeo para um ponto sem fala.")
            return
        texts = [self._row_text(i) for i in range(len(self._rows))]
        self._rows.append((t, end, []))
        texts.append("")
        order = sorted(range(len(self._rows)), key=lambda i: self._rows[i][0])
        self._rows = [self._rows[i] for i in order]
        texts = [texts[i] for i in order]
        self._fill()
        self._filling = True
        for i, txt in enumerate(texts):
            self.table.item(i, 1).setText(txt)
        self._filling = False
        row = order.index(len(order) - 1)
        self.table.setCurrentCell(row, 1)
        self.table.editItem(self.table.item(row, 1))
        self._set_dirty(True)

    def _delete_row(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            texts = [self._row_text(i) for i in range(len(self._rows))]
            del self._rows[row], texts[row]
            self._fill()
            self._filling = True
            for i, txt in enumerate(texts):
                self.table.item(i, 1).setText(txt)
            self._filling = False
            self._set_dirty(True)

    def _retranscribe(self) -> None:
        if self._dirty or (self.pin_in.transcript and self.pin_in.transcript.edited):
            answer = QMessageBox.question(self, "Transcrever de novo",
                                          "As edições deste corte serão descartadas. Continuar?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.retranscribeRequested.emit()

    def _commit(self) -> None:
        if self.table.state() == QAbstractItemView.State.EditingState:
            self.table.setFocus()   # confirma a célula em edição
        self.pin_in.transcript = Transcript(self.start, self.end, self.edited_words(), edited=True)
        self._set_dirty(False)
        self.saved.emit()

    def _save(self) -> None:
        self._commit()
        self.close()

    def set_busy(self, busy: bool, message: str = "") -> None:
        for w in (self.table, self.btn_add, self.btn_del, self.btn_redo):
            w.setEnabled(not busy)
        if message:
            self.lbl_info.setText(message)

    def closeEvent(self, event) -> None:
        if self._dirty:
            box = QMessageBox(QMessageBox.Icon.Question, "Alterações não salvas",
                              "Salvar as alterações da legenda?", parent=self)
            save = box.addButton("Salvar", QMessageBox.ButtonRole.AcceptRole)
            discard = box.addButton("Descartar", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is save:
                self._commit()
            elif box.clickedButton() is discard:
                self._dirty = False
            else:
                event.ignore()
                return
        super().closeEvent(event)

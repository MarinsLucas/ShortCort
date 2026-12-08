"""Widget da timeline: régua, trechos, pins, cursor e zoom."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget

from .models import FILL, FIT, IN, MODE_NAMES, Pin, format_time, pair_pins

C_BG = QColor("#16181d")
C_TRACK = QColor("#20232a")
C_RULER_TEXT = QColor("#8a8f99")
C_TICK = QColor("#3a3f4a")
# Cor de cada formato: (preenchimento, borda, texto)
C_MODE = {
    FIT: (QColor(59, 130, 246, 70), QColor(59, 130, 246, 170), QColor("#dbe7ff")),
    FILL: (QColor(245, 158, 11, 70), QColor(245, 158, 11, 180), QColor("#ffedd5")),
}
C_IN = QColor("#22c55e")
C_OUT = QColor("#ef4444")
C_PLAYHEAD = QColor("#f5f5f5")
C_WAVE = QColor(150, 158, 172, 110)

MARGIN = 14
RULER_H = 22
HIT_PX = 7
TICK_STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]


class Timeline(QWidget):
    seekRequested = Signal(float)
    pinsChanged = Signal()
    viewChanged = Signal()
    editSubtitlesRequested = Signal(object, object)  # pin de início, pin de fim

    def __init__(self, parent=None):
        super().__init__(parent)
        self.duration = 0.0
        self.position = 0.0
        self.pins: list[Pin] = []
        self.selected: Pin | None = None
        self.view_start = 0.0
        self.view_span = 1.0
        self._drag: str | None = None
        self._drag_pin: Pin | None = None
        self._pin_moved = False
        self._pan_origin: tuple[float, float] | None = None
        self._added: list[Pin] = []          # ordem em que os pins foram criados
        self.peaks: np.ndarray | None = None
        self.peaks_rate = 100.0
        self._wave_cache: tuple | None = None
        self.default_mode = FIT              # formato dos novos cortes
        self.setMinimumHeight(110)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    # ---------------------------------------------------------------- API
    def set_duration(self, duration: float) -> None:
        self.duration = max(0.0, duration)
        self.view_start = 0.0
        self.view_span = self.duration or 1.0
        self.pins.clear()
        self._added.clear()
        self.selected = None
        self.position = 0.0
        self.peaks = None
        self._wave_cache = None
        self.update()
        self.viewChanged.emit()

    def set_waveform(self, peaks: np.ndarray, rate: float) -> None:
        self.peaks, self.peaks_rate = peaks, rate
        self._wave_cache = None
        self.update()

    def set_view_start(self, start: float) -> None:
        self._set_view(start, self.view_span)

    def set_position(self, t: float, follow: bool = True) -> None:
        self.position = t
        if follow and self.duration and not self._drag:
            end = self.view_start + self.view_span
            if t < self.view_start or t > end:
                self._set_view(t - self.view_span * 0.1, self.view_span)
        self.update()

    def add_pin(self, kind: str) -> None:
        if not self.duration:
            return
        t = self.position
        for p in self.pins:
            if p.kind == kind and abs(p.time - t) < 1e-3:
                self.selected = p
                self.update()
                return
        pin = Pin(t, kind, self.default_mode)
        self.pins.append(pin)
        self._added.append(pin)
        self.selected = pin
        self.update()
        self.pinsChanged.emit()

    def remove_selected(self) -> None:
        if self.selected in self.pins:
            self._remove(self.selected)

    def remove_last(self) -> None:
        """Remove o pin criado mais recentemente que ainda existe."""
        while self._added:
            pin = self._added.pop()
            if pin in self.pins:
                self._remove(pin)
                return

    def _remove(self, pin: Pin) -> None:
        self.pins.remove(pin)
        if pin in self._added:
            self._added.remove(pin)
        if self.selected is pin:
            self.selected = None
        self.update()
        self.pinsChanged.emit()

    def segments(self):
        return pair_pins(self.pins)[0]

    def segment_at(self, t: float) -> tuple[Pin, Pin] | None:
        for a, b in self.segments():
            if a.time <= t <= b.time:
                return a, b
        return None

    def toggle_mode(self, segment: tuple[Pin, Pin]) -> None:
        a, _b = segment
        a.mode = FILL if a.mode == FIT else FIT
        self.update()
        self.pinsChanged.emit()

    # ----------------------------------------------------------- geometria
    def _track_rect(self) -> QRectF:
        return QRectF(MARGIN, RULER_H, self.width() - 2 * MARGIN,
                      self.height() - RULER_H - 4)

    def _x(self, t: float) -> float:
        w = self.width() - 2 * MARGIN
        return MARGIN + (t - self.view_start) / self.view_span * w

    def _t(self, x: float) -> float:
        w = max(1, self.width() - 2 * MARGIN)
        t = self.view_start + (x - MARGIN) / w * self.view_span
        return min(max(t, 0.0), self.duration)

    def _set_view(self, start: float, span: float) -> None:
        span = min(max(span, min(1.0, self.duration or 1.0)), self.duration or 1.0)
        start = min(max(start, 0.0), max(0.0, self.duration - span))
        if (start, span) != (self.view_start, self.view_span):
            self.view_start, self.view_span = start, span
            self.update()
            self.viewChanged.emit()

    def _pin_at(self, x: float) -> Pin | None:
        best, best_d = None, HIT_PX + 1
        for p in self.pins:
            d = abs(self._x(p.time) - x)
            # Em caso de empate prefere o selecionado.
            if d < best_d or (d == best_d and p is self.selected):
                best, best_d = p, d
        return best if best_d <= HIT_PX else None

    # -------------------------------------------------------------- pintura
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), C_BG)
        track = self._track_rect()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(C_TRACK)
        p.drawRoundedRect(track, 6, 6)
        if not self.duration:
            p.setPen(C_RULER_TEXT)
            p.drawText(track, Qt.AlignmentFlag.AlignCenter, "Abra um vídeo para começar")
            return

        p.save()
        p.setClipRect(QRectF(MARGIN - 8, 0, self.width() - 2 * MARGIN + 16, self.height()))
        self._paint_ruler(p, track)
        self._paint_waveform(p, track)
        self._paint_segments(p, track)
        self._paint_pins(p, track)
        self._paint_playhead(p, track)
        p.restore()

    def _paint_ruler(self, p: QPainter, track: QRectF) -> None:
        w = track.width()
        step = next((s for s in TICK_STEPS if s / self.view_span * w >= 80), TICK_STEPS[-1])
        minor = step / 5
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        p.setFont(font)
        decimals = 1 if step < 1 else 0
        t = int(self.view_start / minor) * minor
        end = self.view_start + self.view_span
        i = int(round(t / minor))
        while t <= end + minor:
            x = self._x(t)
            major = i % 5 == 0
            p.setPen(QPen(C_TICK, 1))
            p.drawLine(QPointF(x, RULER_H - (9 if major else 4)), QPointF(x, RULER_H - 1))
            if major:
                p.setPen(C_RULER_TEXT)
                p.drawText(QPointF(x + 3, RULER_H - 9), format_time(t, decimals))
            i += 1
            t = i * minor

    def _paint_waveform(self, p: QPainter, track: QRectF) -> None:
        if self.peaks is None or not len(self.peaks):
            return
        key = (self.view_start, self.view_span, track.width(), track.height())
        if self._wave_cache is None or self._wave_cache[0] != key:
            cols = max(1, int(track.width()))
            n = len(self.peaks)
            # Faixa [início, fim) de picos coberta por cada coluna de pixel.
            edges = (self.view_start + np.arange(cols + 1) / cols * self.view_span) * self.peaks_rate
            edges = np.clip(edges.astype(np.int64), 0, n)
            starts = np.minimum(edges[:-1], n - 1)
            ends = np.maximum(edges[1:], starts + 1)
            # reduceat com índices intercalados [s0, e0, s1, e1, …]: os pares pares dão max(s_i:e_i).
            padded = np.append(self.peaks, np.float32(0))
            col_max = np.maximum.reduceat(padded, np.ravel(np.column_stack((starts, ends))))[::2]
            col_max[edges[:-1] >= n] = 0.0   # depois do fim do áudio
            top = track.top() + 14
            mid = (top + track.bottom()) / 2
            half = (track.bottom() - top) / 2 - 2
            path = QPainterPath()
            x0 = track.left() + 0.5
            for i, v in enumerate(col_max.tolist()):
                h = v * half
                path.moveTo(x0 + i, mid - h)
                path.lineTo(x0 + i, mid + h + 0.5)
            self._wave_cache = (key, path)
        p.setPen(QPen(C_WAVE, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(self._wave_cache[1])

    def _paint_segments(self, p: QPainter, track: QRectF) -> None:
        segments, _ = pair_pins(self.pins)
        font = QFont(self.font())
        font.setBold(True)
        p.setFont(font)
        for n, (a, b) in enumerate(segments, 1):
            fill, edge, text = C_MODE.get(a.mode, C_MODE[FIT])
            r = QRectF(QPointF(self._x(a.time), track.top() + 14),
                       QPointF(self._x(b.time), track.bottom() - 4))
            p.setPen(QPen(edge, 1))
            p.setBrush(fill)
            p.drawRoundedRect(r, 3, 3)
            label = f"{n}  {MODE_NAMES[a.mode]}"
            if r.width() < p.fontMetrics().horizontalAdvance(label) + 14:
                label = str(n)
            if r.width() > 22:
                p.setPen(text)
                p.drawText(r.adjusted(7, 4, 0, 0), Qt.AlignmentFlag.AlignLeft, label)

    def _paint_pins(self, p: QPainter, track: QRectF) -> None:
        _, orphans = pair_pins(self.pins)
        orphan_ids = {id(o) for o in orphans}
        for pin in self.pins:
            x = self._x(pin.time)
            color = QColor(C_IN if pin.kind == IN else C_OUT)
            if id(pin) in orphan_ids:
                color.setAlpha(110)
            selected = pin is self.selected
            p.setPen(QPen(color, 2.5 if selected else 1.5))
            p.drawLine(QPointF(x, track.top() + 2), QPointF(x, track.bottom() - 2))
            # Bandeira: início aponta para a direita, fim para a esquerda.
            size = 11 if selected else 9
            top = track.top() + 2
            d = size if pin.kind == IN else -size
            flag = QPainterPath(QPointF(x, top))
            flag.lineTo(x + d, top + size * 0.55)
            flag.lineTo(x, top + size * 1.1)
            flag.closeSubpath()
            p.setPen(QPen(QColor("#ffffff"), 1) if selected else Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawPath(flag)

    def _paint_playhead(self, p: QPainter, track: QRectF) -> None:
        x = self._x(self.position)
        p.setPen(QPen(C_PLAYHEAD, 1.5))
        p.drawLine(QPointF(x, 6), QPointF(x, track.bottom()))
        head = QPainterPath(QPointF(x - 5, 2))
        head.lineTo(x + 5, 2)
        head.lineTo(x, 9)
        head.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(C_PLAYHEAD)
        p.drawPath(head)

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, e) -> None:
        if not self.duration:
            return
        x = e.position().x()
        if e.button() == Qt.MouseButton.MiddleButton:
            self._pan_origin = (x, self.view_start)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        pin = self._pin_at(x)
        if e.button() == Qt.MouseButton.RightButton:
            self._context_menu(e, pin)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if pin is not None:
            self.selected = pin
            self._drag, self._drag_pin, self._pin_moved = "pin", pin, False
            self.seekRequested.emit(pin.time)
        else:
            self.selected = None
            self._drag = "seek"
            self.seekRequested.emit(self._t(x))
        self.update()

    def _context_menu(self, e, pin: Pin | None) -> None:
        segment = self.segment_at(pin.time if pin is not None else self._t(e.position().x()))
        if segment is None and pin is None:
            return
        if pin is not None:
            self.selected = pin
            self.update()
        menu = QMenu(self)
        if segment is not None:
            other = FILL if segment[0].mode == FIT else FIT
            menu.addAction(f"Trocar para {MODE_NAMES[other]}", lambda: self.toggle_mode(segment))
            menu.addAction("Editar legenda…", lambda: self.editSubtitlesRequested.emit(*segment))
        if pin is not None:
            menu.addAction("Remover pin", lambda: self._remove(pin))
        menu.exec(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e) -> None:
        x = e.position().x()
        if self._pan_origin is not None:
            x0, start0 = self._pan_origin
            w = max(1, self.width() - 2 * MARGIN)
            self._set_view(start0 - (x - x0) / w * self.view_span, self.view_span)
            return
        if self._drag == "pin" and self._drag_pin is not None:
            self._drag_pin.time = self._t(x)
            self._pin_moved = True
            self.seekRequested.emit(self._drag_pin.time)
            self.update()
        elif self._drag == "seek":
            self.seekRequested.emit(self._t(x))
        elif self.duration:
            hover = self._pin_at(x) is not None
            self.setCursor(Qt.CursorShape.SizeHorCursor if hover else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, _e) -> None:
        if self._pan_origin is not None:
            self._pan_origin = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        if self._drag == "pin" and self._pin_moved:
            self.pinsChanged.emit()
        self._drag, self._drag_pin = None, None
        self.update()

    def wheelEvent(self, e) -> None:
        if not self.duration:
            return
        delta = e.angleDelta()
        horizontal = delta.x() if delta.x() else (delta.y() if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0)
        if horizontal:
            self._set_view(self.view_start - horizontal / 120 * self.view_span * 0.1, self.view_span)
        elif delta.y():
            x = e.position().x()
            anchor = self._t(x)
            span = self.view_span * (0.8 ** (delta.y() / 120))
            span = min(max(span, min(1.0, self.duration)), self.duration)
            frac = (x - MARGIN) / max(1, self.width() - 2 * MARGIN)
            self._set_view(anchor - frac * span, span)
        e.accept()

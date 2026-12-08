"""Preview do vídeo com máscara mostrando o que será cortado no modo Preencher."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView

from .render import FILL, FIT


class VideoView(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.video_item = QGraphicsVideoItem()
        self.scene().addItem(self.video_item)
        self.video_item.nativeSizeChanged.connect(lambda _s: self._fit())
        self.has_video = False
        self.mode = FIT
        self.aspect = 9 / 16
        self._video_rect = QRectF()
        self.caption = ""   # legenda exibida sobre o preview (editor de legenda aberto)

        self.setBackgroundBrush(QColor("#0d0e11"))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumHeight(240)

    def set_mode(self, mode: str, out_w: int, out_h: int) -> None:
        self.mode = mode
        self.aspect = out_w / out_h
        self.viewport().update()

    def set_caption(self, text: str) -> None:
        if text != self.caption:
            self.caption = text
            self.viewport().update()

    def _fit(self) -> None:
        size = self.video_item.nativeSize()
        if size.isEmpty():
            return
        self.video_item.setSize(QSizeF(size))
        self._video_rect = QRectF(0, 0, size.width(), size.height())
        self.scene().setSceneRect(self._video_rect)
        self.fitInView(self._video_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def drawForeground(self, p: QPainter, _rect: QRectF) -> None:
        p.save()
        p.resetTransform()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setOpacity(1.0)
        if not self.has_video:
            p.setPen(QColor("#6b7280"))
            font = p.font()
            font.setPointSizeF(font.pointSizeF() + 2)
            p.setFont(font)
            p.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter,
                       "Arraste um vídeo aqui\nou clique em “Abrir vídeo”")
        elif self.mode == FILL and not self._video_rect.isEmpty():
            r = self.mapFromScene(self._video_rect).boundingRect()
            r = QRectF(r)
            crop_w = min(r.width(), r.height() * self.aspect)
            left = r.left() + (r.width() - crop_w) / 2
            shade = QColor(0, 0, 0, 170)
            p.fillRect(QRectF(r.left(), r.top(), left - r.left(), r.height()), shade)
            p.fillRect(QRectF(left + crop_w, r.top(), r.right() - left - crop_w, r.height()), shade)
            p.setPen(QPen(QColor(255, 255, 255, 150), 1))
            p.drawRect(QRectF(left, r.top(), crop_w, r.height() - 1))
        if self.has_video and self.caption and not self._video_rect.isEmpty():
            self._draw_caption(p)
        p.restore()

    def _draw_caption(self, p: QPainter) -> None:
        r = QRectF(self.mapFromScene(self._video_rect).boundingRect())
        font = p.font()
        font.setPixelSize(max(12, int(r.height() * 0.045)))
        font.setBold(True)
        p.setFont(font)
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        area = QRectF(r.left() + r.width() * 0.1, r.top(), r.width() * 0.8, r.height())
        text_rect = p.fontMetrics().boundingRect(area.toRect(), int(flags), self.caption)
        box = QRectF(text_rect).adjusted(-10, -5, 10, 5)
        box.moveBottom(r.bottom() - r.height() * 0.06)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(box, 6, 6)
        p.setPen(QColor("white"))
        p.drawText(box, flags, self.caption)

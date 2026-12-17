"""Zone d'aperçu vidéo : affiche l'image du montage calculée par le controller."""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from view.theme import GREEN, INK, WHITE

DEFAULT_ASPECT = 16 / 9
CORNER_RADIUS = 10
SELECTION_MARGIN = 4
DRAG_THRESHOLD = 3  # en pixels : un simple clic ne déplace rien
HANDLE_SIZE = 9
HANDLE_REACH = 11  # on attrape un coin sans devoir viser au pixel près


class VideoView(QWidget):
    """Le cadre de sélection se manie à la souris : on le tire pour déplacer, par un coin pour changer la taille.
    La vue ne modifie rien elle-même : le controller applique le changement et renvoie le nouveau cadre."""

    clicked = pyqtSignal(float, float)  # en fractions de l'image
    box_grabbed = pyqtSignal()
    box_dragged = pyqtSignal(float, float, float)  # centre du cadre (en fractions), taille (1 = celle du départ)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320, 180)
        self.aspect = DEFAULT_ASPECT
        # None : l'image s'ajuste à la zone ; sinon zoom par rapport à la taille réelle du projet
        self.zoom = None
        self.frame_size = (1920, 1080)
        self.rounded = True
        self._image: QImage | None = None
        # en fractions de l'image (0 à 1)
        self._selection: QRectF | None = None
        self._drag = None
        self.setMouseTracking(True)

    def set_aspect(self, aspect: float):
        self.aspect = aspect
        self.update()

    def set_zoom(self, zoom: float | None):
        self.zoom = zoom
        self.update()

    def show_image(self, image: QImage | None):
        self._image = image
        self.update()

    def set_selection(self, box: QRectF | None):
        if box == self._selection:
            return
        self._selection = box
        self.update()

    def frame_rect(self) -> QRectF:
        """Rectangle au format du projet le plus grand possible (ou à la taille du zoom), centré."""
        w, h = self.width(), self.height()
        if self.zoom is not None:
            # plus grand que la zone : on voit le centre de l'image
            fw, fh = self.frame_size[0] * self.zoom, self.frame_size[1] * self.zoom
            return QRectF((w - fw) / 2, (h - fh) / 2, fw, fh)
        if w / h > self.aspect:
            fw, fh = h * self.aspect, h
        else:
            fw, fh = w, w / self.aspect
        return QRectF((w - fw) / 2, (h - fh) / 2, fw, fh)

    def selection_rect(self) -> QRectF | None:
        """Le cadre de sélection en pixels."""
        if self._selection is None:
            return None
        frame = self.frame_rect()
        return QRectF(
            frame.left() + self._selection.x() * frame.width(),
            frame.top() + self._selection.y() * frame.height(),
            self._selection.width() * frame.width(),
            self._selection.height() * frame.height(),
        ).adjusted(-SELECTION_MARGIN, -SELECTION_MARGIN, SELECTION_MARGIN, SELECTION_MARGIN)

    def _corner_at(self, pos: QPointF) -> str | None:
        rect = self.selection_rect()
        if rect is None:
            return None
        # sur un petit cadre, les coins laissent de la place au milieu pour pouvoir le déplacer
        reach = min(HANDLE_REACH, max(4, min(rect.width(), rect.height()) / 3))
        for corner, diagonal in (
            (rect.topLeft(), "\\"),
            (rect.bottomRight(), "\\"),
            (rect.topRight(), "/"),
            (rect.bottomLeft(), "/"),
        ):
            if abs(pos.x() - corner.x()) <= reach and abs(pos.y() - corner.y()) <= reach:
                return diagonal
        return None

    def _is_on_selection(self, pos: QPointF) -> bool:
        rect = self.selection_rect()
        return rect is not None and (rect.contains(pos) or self._corner_at(pos) is not None)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        if not self._is_on_selection(pos):
            frame = self.frame_rect()
            self.clicked.emit((pos.x() - frame.left()) / frame.width(), (pos.y() - frame.top()) / frame.height())
        # le clic a pu sélectionner un autre clip : on peut le tirer dans le même geste
        if self._is_on_selection(pos):
            self._drag = {
                "from": pos,
                "center": self._selection.center(),
                "resize": self._corner_at(pos) is not None,
                "moved": False,
            }
            self.box_grabbed.emit()
        self._update_cursor(pos)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._drag is None:
            self._update_cursor(pos)
            return
        start, center, frame = self._drag["from"], self._drag["center"], self.frame_rect()
        move = pos - start
        if not self._drag["moved"] and move.manhattanLength() < DRAG_THRESHOLD:
            return
        self._drag["moved"] = True
        if self._drag["resize"]:
            middle = QPointF(frame.left() + center.x() * frame.width(), frame.top() + center.y() * frame.height())
            before, after = start - middle, pos - middle
            ratio = math.hypot(after.x(), after.y()) / max(1, math.hypot(before.x(), before.y()))
            self.box_dragged.emit(center.x(), center.y(), ratio)
        else:
            self.box_dragged.emit(center.x() + move.x() / frame.width(), center.y() + move.y() / frame.height(), 1.0)

    def mouseReleaseEvent(self, event):
        self._drag = None
        self._update_cursor(event.position())

    def _update_cursor(self, pos: QPointF):
        corner = self._corner_at(pos)
        if corner is not None:
            shape = Qt.CursorShape.SizeFDiagCursor if corner == "\\" else Qt.CursorShape.SizeBDiagCursor
            self.setCursor(shape)
        elif self._is_on_selection(pos):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.unsetCursor()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame = self.frame_rect()
        radius = CORNER_RADIUS if self.rounded else 0

        if self._image is None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(INK))
            painter.drawRoundedRect(frame, radius, radius)
        else:
            path = QPainterPath()
            path.addRoundedRect(frame, radius, radius)
            painter.save()
            painter.setClipPath(path)
            painter.drawImage(frame, self._image)
            painter.restore()

        rect = self.selection_rect()
        if rect is not None:
            painter.setPen(QPen(QColor(GREEN), 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
            painter.setPen(QPen(QColor(GREEN), 1.5))
            painter.setBrush(QColor(WHITE))
            for corner in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
                half = HANDLE_SIZE / 2
                painter.drawRect(QRectF(corner.x() - half, corner.y() - half, HANDLE_SIZE, HANDLE_SIZE))

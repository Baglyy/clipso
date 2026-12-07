"""Timeline : règle des temps, pistes, clips et tête de lecture."""

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget

from view.editor.media.media_tile import EFFECT_MIME_TYPE, MEDIA_MIME_TYPE
from view.format import mm_ss, seconds_text
from view.painting import device_ratio, draw_waveform
from view.theme import CLIP_COLORS, GREEN, INK, KIND_ICONS, MUTED, ROW, WHITE, icon, mix

RULER_HEIGHT = 28
TRACK_GAP = 7
TRACK_HEIGHTS = {"effect": 42, "text": 42, "overlay": 42, "video": 62, "audio": 42}
LEFT_MARGIN = 4
SIDE_MARGINS = 12
# intervalles possibles entre deux graduations de la règle, en secondes
RULER_STEPS = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600)
MIN_LABEL_SPACING = 48
MIN_TICK_SPACING = 8
# en dessous de cette largeur, un clip n'affiche pas sa durée
MIN_WIDTH_FOR_DURATION = 90
EDGE_WIDTH = 6
DRAG_THRESHOLD = 4
MIN_TRIM = 0.1
SNAP_DISTANCE = 8  # en pixels, pour le magnétisme
GREEN_GHOST = "#55468A57"  # vert transparent : la place du média qu'on dépose
SCENE_MARK_SIZE = 13
KEYFRAME_TICK = 8


def media_mime(mime) -> tuple[int, float]:
    """(index du média, durée en secondes) d'un média glissé depuis la bibliothèque."""
    index, _, duration = bytes(mime.data(MEDIA_MIME_TYPE)).decode().partition(":")
    return int(index), float(duration or 5)


class TimelineView(QWidget):
    position_changed = pyqtSignal(float)
    clip_selected = pyqtSignal(dict, dict)
    content_width_changed = pyqtSignal(int)
    media_dropped = pyqtSignal(int, int, float)  # média, piste, secondes
    effect_dropped = pyqtSignal(str, float)  # effet, secondes (la piste est choisie par le projet)
    clip_moved = pyqtSignal(dict, int, float)  # clip, piste, secondes
    clip_trimmed = pyqtSignal(dict, str, float)  # clip, "start" ou "end", secondes

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(RULER_HEIGHT + 3 * 42)
        self.setMouseTracking(True)
        self.tracks: list[dict] = []
        self.duration = 0.0
        self.position = 0.0
        # magnétisme : les bords du clip déplacé collent aux autres clips et à la tête de lecture
        self.snapping = False
        self.selected = None
        self.zoom = 1.0
        self.offset = 0
        self._dragging_playhead = False
        self._drop_track = None
        # (piste, début, durée) du média glissé depuis la bibliothèque, dessiné en vert
        self._drop_ghost = None
        self._drag = None
        self.show_keyframes = True
        self.setAcceptDrops(True)

    def set_tracks(self, tracks: list[dict], duration: float):
        self.tracks, self.duration = tracks, duration
        self._drag = None
        height = RULER_HEIGHT + sum(TRACK_GAP + TRACK_HEIGHTS[track["kind"]] for track in tracks)
        self.setMinimumHeight(height)
        self.content_width_changed.emit(self.content_width())
        self.update()

    def set_position(self, seconds: float):
        self.position = max(0.0, min(seconds, self.duration))
        self.update()

    def set_zoom(self, zoom: float):
        self.zoom = zoom
        self.content_width_changed.emit(self.content_width())
        self.update()

    def set_offset(self, offset: int):
        self.offset = offset
        self.update()

    def select(self, track: dict, clip: dict):
        self.selected = clip
        self.update()
        self.clip_selected.emit(track, clip)

    def clear_selection(self):
        self.selected = None
        self.update()

    def clips_at(self, seconds: float) -> list[tuple[dict, dict]]:
        return [
            (track, clip)
            for track in self.tracks
            for clip in track["clips"]
            if clip["start"] <= seconds < clip["start"] + clip["duration"]
        ]

    def pixels_per_second(self) -> float:
        """Au zoom 1, tout le projet tient dans la largeur visible."""
        return (self.width() - SIDE_MARGINS) / max(self.duration, 1) * self.zoom

    def content_width(self) -> int:
        return int(self.duration * self.pixels_per_second()) + SIDE_MARGINS

    def x_for(self, seconds: float) -> float:
        return LEFT_MARGIN + seconds * self.pixels_per_second() - self.offset

    def seconds_for(self, x: float) -> float:
        return (x - LEFT_MARGIN + self.offset) / self.pixels_per_second()

    def _ruler_step(self, min_spacing: float) -> int:
        """Plus petit intervalle de RULER_STEPS espacé d'au moins min_spacing pixels."""
        pps = self.pixels_per_second()
        return next((step for step in RULER_STEPS if step * pps >= min_spacing), RULER_STEPS[-1])

    def track_rects(self):
        y = RULER_HEIGHT + TRACK_GAP
        for track in self.tracks:
            height = TRACK_HEIGHTS[track["kind"]]
            yield track, QRectF(0, y, self.width(), height)
            y += height + TRACK_GAP

    def set_show_keyframes(self, shown: bool):
        self.show_keyframes = shown
        self.update()

    def scene_at(self, pos: QPointF) -> float | None:
        """Temps du changement de plan (◆) sous la souris, s'il y en a un."""
        if not self.show_keyframes:
            return None
        for track, row in self.track_rects():
            for clip in track["clips"]:
                rect = self.clip_rect(clip, row)
                for mark in clip.get("scenes", []):
                    if self._scene_mark_rect(rect, mark).adjusted(-3, -3, 3, 3).contains(pos):
                        return clip["start"] + mark
        return None

    def _scene_mark_rect(self, clip_rect: QRectF, mark: float) -> QRectF:
        x = clip_rect.left() + mark * self.pixels_per_second()
        return QRectF(x - SCENE_MARK_SIZE / 2, clip_rect.top() + 22, SCENE_MARK_SIZE, SCENE_MARK_SIZE)

    def clip_rect(self, clip: dict, row: QRectF) -> QRectF:
        left = self.x_for(clip["start"])
        right = self.x_for(clip["start"] + clip["duration"])
        return QRectF(left + 1, row.top() + 1, right - left - 3, row.height() - 2)

    def mousePressEvent(self, event):
        pos = event.position()
        if pos.y() < RULER_HEIGHT:
            self._dragging_playhead = True
            self._move_playhead(pos.x())
            return
        scene = self.scene_at(pos)
        if scene is not None:
            self._move_playhead(self.x_for(scene))
            return
        index, clip, edge = self._clip_under(pos)
        if clip is None:
            self._dragging_playhead = True
            self._move_playhead(pos.x())
            return
        track = self.tracks[index]
        self.select(track, clip)
        if event.button() == Qt.MouseButton.LeftButton and not track.get("locked"):
            self._drag = {"clip": clip, "track": index, "edge": edge, "from": pos.x(), "shift": 0.0, "moved": False}

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._dragging_playhead:
            self._move_playhead(pos.x())
        elif self._drag is not None:
            self._move_drag(pos)
        else:
            _, _, edge = self._clip_under(pos)
            if self.scene_at(pos) is not None:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        self._dragging_playhead = False
        drag, dragged = self._drag, self.dragged_clip()
        self._drag = None
        self.update()
        if dragged is None:
            return
        if drag["edge"] == "start":
            self.clip_trimmed.emit(drag["clip"], "start", dragged["start"])
        elif drag["edge"] == "end":
            self.clip_trimmed.emit(drag["clip"], "end", dragged["start"] + dragged["duration"])
        else:
            self.clip_moved.emit(drag["clip"], drag["track"], dragged["start"])

    def dragged_clip(self) -> dict | None:
        """Copie du clip en cours de glissement, à sa nouvelle place."""
        if self._drag is None or not self._drag["moved"]:
            return None
        clip = dict(self._drag["clip"])
        shift = self._snapped_shift(clip, self._drag["shift"], self._drag["edge"])
        end = clip["start"] + clip["duration"]
        if self._drag["edge"] == "start":
            clip["start"] = max(0.0, min(clip["start"] + shift, end - MIN_TRIM))
            clip["duration"] = end - clip["start"]
        elif self._drag["edge"] == "end":
            clip["duration"] = max(MIN_TRIM, clip["duration"] + shift)
        else:
            clip["start"] = max(0.0, clip["start"] + shift)
        return clip

    def _snapped_shift(self, clip: dict, shift: float, edge: str | None) -> float:
        edges = []
        if edge != "end":
            edges.append(clip["start"] + shift)
        if edge != "start":
            edges.append(clip["start"] + clip["duration"] + shift)
        return shift + self._snap(edges, clip)

    def _snap(self, edges: list[float], ignored: dict | None = None) -> float:
        """Décalage à ajouter pour que l'un des bords colle à un autre clip ou à la tête de lecture."""
        if not self.snapping:
            return 0.0
        points = [0.0, self.position]
        for track in self.tracks:
            for other in track["clips"]:
                if other is not ignored:
                    points += [other["start"], other["start"] + other["duration"]]
        best = min((point - edge for edge in edges for point in points), key=abs, default=0.0)
        return best if abs(best) * self.pixels_per_second() <= SNAP_DISTANCE else 0.0

    def drop_start(self, track_index: int, seconds: float, duration: float) -> float:
        """Où va un média lâché à seconds : à la suite du dernier clip (avec le magnétisme), collé
        à un bord proche, et décalé si la place est prise (comme Track.free_start dans le modèle)."""
        clips = sorted(self.tracks[track_index]["clips"], key=lambda clip: clip["start"])
        end = max((clip["start"] + clip["duration"] for clip in clips), default=0.0)
        if self.snapping and seconds >= end:
            start = end
        else:
            start = max(0.0, seconds + self._snap([seconds, seconds + duration]))
        for clip in clips:
            if clip["start"] + clip["duration"] <= start:
                continue
            if clip["start"] >= start + duration:
                break
            start = clip["start"] + clip["duration"]
        return start

    def _move_drag(self, pos: QPointF):
        distance = pos.x() - self._drag["from"]
        index = self._track_index_at(pos.y())
        if self._drag["edge"] is None and index is not None and index != self._drag["track"]:
            self._drag["track"] = index
            self._drag["moved"] = True
        if abs(distance) >= DRAG_THRESHOLD:
            self._drag["moved"] = True
        self._drag["shift"] = distance / self.pixels_per_second()
        self.update()

    def _clip_under(self, pos: QPointF) -> tuple:
        """(piste, clip, bord) sous la souris."""
        for index, (track, row) in enumerate(self.track_rects()):
            for clip in track["clips"]:
                rect = self.clip_rect(clip, row)
                if not rect.contains(pos):
                    continue
                edge = None
                if rect.width() > 4 * EDGE_WIDTH and not track.get("locked"):
                    if pos.x() < rect.left() + EDGE_WIDTH:
                        edge = "start"
                    elif pos.x() > rect.right() - EDGE_WIDTH:
                        edge = "end"
                return index, clip, edge
        return None, None, None

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MEDIA_MIME_TYPE) or event.mimeData().hasFormat(EFFECT_MIME_TYPE):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        index = self._track_index_at(event.position().y())
        mime = event.mimeData()
        # un effet va toujours sur une piste Effets : on ne surligne pas la piste survolée
        self._drop_track = None if mime.hasFormat(EFFECT_MIME_TYPE) else index
        self._drop_ghost = None
        if index is not None and mime.hasFormat(MEDIA_MIME_TYPE):
            _, duration = media_mime(mime)
            start = self.drop_start(index, max(0.0, self.seconds_for(event.position().x())), duration)
            self._drop_ghost = (index, start, duration)
        self.update()
        if index is None:
            event.ignore()
        else:
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._drop_track = self._drop_ghost = None
        self.update()

    def dropEvent(self, event):
        self._drop_track = self._drop_ghost = None
        self.update()
        index = self._track_index_at(event.position().y())
        if index is None:
            return
        seconds = max(0.0, self.seconds_for(event.position().x()))
        event.acceptProposedAction()
        mime = event.mimeData()
        if mime.hasFormat(EFFECT_MIME_TYPE):
            self.effect_dropped.emit(bytes(mime.data(EFFECT_MIME_TYPE)).decode(), seconds)
        else:
            media, duration = media_mime(mime)
            self.media_dropped.emit(media, index, self.drop_start(index, seconds, duration))

    def _track_index_at(self, y: float) -> int | None:
        for index, (_, row) in enumerate(self.track_rects()):
            if row.top() <= y <= row.bottom():
                return index
        return None

    def resizeEvent(self, event):
        self.content_width_changed.emit(self.content_width())

    def _move_playhead(self, x: float):
        self.set_position(self.seconds_for(x))
        self.position_changed.emit(self.position)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_ruler(painter)
        dragged = self.dragged_clip()
        for index, (track, row) in enumerate(self.track_rects()):
            painter.setPen(QPen(QColor(GREEN), 2) if index == self._drop_track else Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ROW))
            painter.drawRoundedRect(row, 10, 10)
            painter.save()
            painter.setClipRect(row)
            for clip in track["clips"]:
                if dragged is None or clip is not self._drag["clip"]:
                    self._paint_clip(painter, clip, self.clip_rect(clip, row), clip is self.selected)
            if dragged is not None and index == self._drag["track"]:
                self._paint_clip(painter, dragged, self.clip_rect(dragged, row), True)
            if self._drop_ghost is not None and self._drop_ghost[0] == index:
                _, start, duration = self._drop_ghost
                ghost = self.clip_rect({"start": start, "duration": duration}, row)
                painter.setPen(QPen(QColor(GREEN), 2))
                painter.setBrush(QColor(GREEN_GHOST))
                painter.drawRoundedRect(ghost, 8, 8)
            painter.restore()
        self._paint_playhead(painter)

    def _paint_ruler(self, painter: QPainter):
        font = QFont("JetBrains Mono", 7)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        end = int(self.duration) + 1

        painter.setPen(QPen(QColor("#D2CEC5"), 1))
        for second in range(0, end, self._ruler_step(MIN_TICK_SPACING)):
            x = self.x_for(second)
            painter.drawLine(QPointF(x, RULER_HEIGHT - 5), QPointF(x, RULER_HEIGHT - 1))

        for second in range(0, end, self._ruler_step(MIN_LABEL_SPACING)):
            x = self.x_for(second)
            if not -40 < x < self.width() + 40:
                continue
            painter.setPen(QPen(QColor("#B9B4AA"), 1))
            painter.drawLine(QPointF(x, RULER_HEIGHT - 10), QPointF(x, RULER_HEIGHT - 1))
            painter.setPen(QColor(MUTED))
            painter.drawText(QPointF(x + 1, 11), mm_ss(second))

    def _paint_clip(self, painter: QPainter, clip: dict, rect: QRectF, selected: bool):
        kind = clip["kind"]
        if kind == "video":
            background = mix(clip["color"], WHITE, 0.78)
            border = mix(clip["color"], WHITE, 0.6)
        else:
            background, border, _ = (QColor(c) for c in CLIP_COLORS[kind])

        painter.setPen(QPen(QColor(GREEN) if selected else border, 2 if selected else 1))
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 8, 8)

        self._paint_clip_header(painter, clip, rect)
        self._paint_clip_body(painter, clip, rect)

    def _paint_clip_header(self, painter: QPainter, clip: dict, rect: QRectF):
        """Icône, nom et durée (si le clip est assez large)."""
        kind = clip["kind"]
        header = QRectF(rect.left() + 8, rect.top() + 3, rect.width() - 16, 16)
        painter.drawPixmap(
            QRectF(header.left(), header.top() + 2, 12, 12).toRect(), icon(KIND_ICONS[kind]).pixmap(24, 24)
        )
        name_font = QFont("Nunito", 8)
        name_font.setWeight(QFont.Weight.ExtraBold)
        painter.setFont(name_font)
        painter.setPen(QColor(INK))
        duration_text = seconds_text(clip["duration"])
        mono = QFont("JetBrains Mono", 7)
        show_duration = rect.width() > MIN_WIDTH_FOR_DURATION
        duration_width = QFontMetrics(mono).horizontalAdvance(duration_text) + 12 if show_duration else 0
        name_rect = header.adjusted(17, 0, -duration_width, 0)
        name_width = int(max(0, name_rect.width()))
        name = painter.fontMetrics().elidedText(clip["name"], Qt.TextElideMode.ElideRight, name_width)
        painter.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        if show_duration:
            painter.setFont(mono)
            painter.setPen(QColor(MUTED))
            painter.drawText(header, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, duration_text)

    def _paint_clip_body(self, painter: QPainter, clip: dict, rect: QRectF):
        """Images (vidéo), forme d'onde (audio), texte ou résumé de l'effet, selon le type de clip."""
        kind = clip["kind"]
        body = QRectF(rect.left() + 4, rect.top() + 21, rect.width() - 8, rect.height() - 25)
        if kind == "video":
            self._paint_frames(painter, body, QColor(clip["color"]), clip.get("thumbnail"))
            if self.show_keyframes:
                self._paint_keyframes(painter, clip, rect, body)
        elif kind == "audio":
            bars = max(8, int(body.width() / 5))
            accent = QColor(CLIP_COLORS["audio"][2])
            peaks = clip.get("peaks")
            draw_waveform(painter, body.adjusted(4, 2, -4, -2), accent, bars, len(clip["name"]), peaks)
        elif kind == "text":
            italic = QFont("Nunito", 8)
            italic.setItalic(True)
            painter.setFont(italic)
            painter.setPen(QColor(CLIP_COLORS["text"][2]))
            painter.drawText(
                body.adjusted(4, 0, 0, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                f"« {clip.get('text', '')} »",
            )
        elif kind == "effect":
            painter.setFont(QFont("Nunito", 8))
            painter.setPen(QColor(CLIP_COLORS["effect"][2]))
            summary = painter.fontMetrics().elidedText(
                clip.get("text", ""), Qt.TextElideMode.ElideRight, int(body.width()) - 4
            )
            painter.drawText(
                body.adjusted(4, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, summary
            )

    def _paint_frames(self, painter: QPainter, body: QRectF, color: QColor, thumbnail: QImage | None = None):
        path = QPainterPath()
        path.addRoundedRect(body, 5, 5)
        painter.save()
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
        painter.fillRect(body, color)
        if thumbnail is not None and body.height() > 0:
            # réduite aux pixels réels de l'écran, pour rester nette en haute densité
            ratio = device_ratio(painter)
            frame = thumbnail.scaledToHeight(round(body.height() * ratio), Qt.TransformationMode.SmoothTransformation)
            frame.setDevicePixelRatio(ratio)
            step = max(frame.width() / ratio, 1)
            x = body.left()
            while x < body.right():
                painter.drawImage(QPointF(x, body.top()), frame)
                x += step
            painter.restore()
            return
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1.5))
        x = body.left() + 44
        while x < body.right():
            painter.drawLine(QPointF(x, body.top()), QPointF(x, body.bottom()))
            x += 44
        painter.restore()

    def _paint_keyframes(self, painter: QPainter, clip: dict, rect: QRectF, body: QRectF):
        """Traits gris : images clés du codec. Losanges verts : changements de plan."""
        painter.save()
        painter.setClipRect(body)
        pps = self.pixels_per_second()
        # bordé de noir pour rester visible sur n'importe quelle image
        for color, width in ((QColor(0, 0, 0, 150), 3.5), (QColor(WHITE), 1.5)):
            painter.setPen(QPen(color, width))
            for mark in clip.get("keyframes", []):
                x = rect.left() + mark * pps
                painter.drawLine(QPointF(x, body.bottom() - KEYFRAME_TICK), QPointF(x, body.bottom()))
        for mark in clip.get("scenes", []):
            box = self._scene_mark_rect(rect, mark)
            center = box.center()
            painter.setPen(QPen(QColor(GREEN), 2))
            painter.drawLine(QPointF(center.x(), body.top()), QPointF(center.x(), body.bottom()))
            half = box.width() / 2
            diamond = QPolygonF(
                [
                    QPointF(center.x(), center.y() - half),
                    QPointF(center.x() + half, center.y()),
                    QPointF(center.x(), center.y() + half),
                    QPointF(center.x() - half, center.y()),
                ]
            )
            painter.setPen(QPen(QColor(INK), 2))
            painter.setBrush(QColor(GREEN))
            painter.drawPolygon(diamond)
        painter.restore()

    def _paint_playhead(self, painter: QPainter):
        x = self.x_for(self.position)
        if not -10 < x < self.width() + 10:
            return
        painter.setPen(QPen(QColor(GREEN), 2))
        painter.drawLine(QPointF(x, 6), QPointF(x, self.height()))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(GREEN))
        painter.drawRoundedRect(QRectF(x - 6, 2, 12, 20), 6, 6)

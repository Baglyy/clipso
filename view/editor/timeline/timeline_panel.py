"""Panneau Timeline : barre d'outils, en-têtes de pistes et timeline."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QMenu, QToolButton, QWidget

from view.editor.timeline.timeline_view import RULER_HEIGHT, TRACK_GAP, TRACK_HEIGHTS
from view.editor.timeline.track_header import TrackHeader
from view.theme import INK, WHITE, icon
from view.ui_helpers import clickable, setup_button

ZOOM_STEP = 50


class TimelinePanel(QWidget):
    track_hidden_toggled = pyqtSignal(int, bool)
    track_locked_toggled = pyqtSignal(int, bool)
    add_track_requested = pyqtSignal(str)  # "overlay", "audio" ou "effect"
    track_delete_requested = pyqtSignal(int)
    track_selected = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "timeline_panel.ui", self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.headers: list[TrackHeader] = []

        setup_button(self.timelineUndoButton, "arrow-counter-clockwise")
        setup_button(self.timelineRedoButton, "arrow-clockwise")
        setup_button(self.addTextButton, "text-t")
        setup_button(self.cutButton, "scissors")
        setup_button(self.deleteButton, "trash")
        setup_button(self.zoomOutButton, "magnifying-glass-minus")
        setup_button(self.zoomInButton, "magnifying-glass-plus")
        setup_button(self.fitTimelineButton, "arrows-out-line-horizontal")
        setup_button(self.addTrackButton, "plus", size=14)
        track_menu = QMenu(self)
        for label, kind in (("Piste vidéo", "overlay"), ("Piste audio", "audio"), ("Piste d'effets", "effect")):
            track_menu.addAction(label, lambda kind=kind: self.add_track_requested.emit(kind))
        self.addTrackButton.setMenu(track_menu)
        self.addTrackButton.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.selectionIcon.setPixmap(icon("cursor").pixmap(16, 16))

        self.magnetButton.setIconSize(QSize(18, 18))
        clickable(self.magnetButton)
        self.magnetButton.toggled.connect(self._update_magnet_icon)
        self._update_magnet_icon(self.magnetButton.isChecked())

        self.keyframesButton.setIconSize(QSize(18, 18))
        clickable(self.keyframesButton)
        self.keyframesButton.toggled.connect(self._update_keyframes_icon)
        self.keyframesButton.toggled.connect(self.timelineView.set_show_keyframes)
        self._update_keyframes_icon(self.keyframesButton.isChecked())

        self.zoomSlider.valueChanged.connect(lambda v: self.timelineView.set_zoom(v / 100))
        self.zoomInButton.clicked.connect(lambda: self.zoomSlider.setValue(self.zoomSlider.value() + ZOOM_STEP))
        self.zoomOutButton.clicked.connect(lambda: self.zoomSlider.setValue(self.zoomSlider.value() - ZOOM_STEP))
        self.fitTimelineButton.clicked.connect(lambda: self.zoomSlider.setValue(100))
        self.timelineView.content_width_changed.connect(self._update_scrollbar)
        self.timelineScrollBar.valueChanged.connect(self.timelineView.set_offset)
        self.timelineView.clip_selected.connect(lambda track, clip: self.timelineSelectionLabel.setText(clip["name"]))

    def _update_magnet_icon(self, checked: bool):
        self.magnetButton.setIcon(icon("magnet", WHITE if checked else INK))
        self.timelineView.snapping = checked

    def _update_keyframes_icon(self, checked: bool):
        self.keyframesButton.setIcon(icon("diamond", WHITE if checked else INK))

    def _update_scrollbar(self, content_width: int):
        overflow = max(0, content_width - self.timelineView.width())
        self.timelineScrollBar.setRange(0, overflow)
        self.timelineScrollBar.setPageStep(self.timelineView.width())
        self.timelineScrollBar.setEnabled(overflow > 0)

    def select_track(self, index: int | None):
        """Met en valeur l'en-tête de la piste sélectionnée (None : aucune)."""
        for position, header in enumerate(self.headers):
            header.set_selected(position == index)

    def set_tracks(self, tracks: list[dict], duration: float):
        layout = self.trackHeadersLayout
        self.addTrackButton.setFixedHeight(RULER_HEIGHT)
        layout.setSpacing(TRACK_GAP)
        # vide les en-têtes du projet précédent, en gardant le bouton « Ajouter une piste » en tête
        while layout.count() > 1:
            item = layout.takeAt(1)
            if item.widget():
                # cachée tout de suite : deleteLater seul la laisserait affichée par-dessus les nouvelles
                item.widget().hide()
                item.widget().deleteLater()
        self.headers = []
        for index, track in enumerate(tracks):
            header = TrackHeader(track, TRACK_HEIGHTS[track["kind"]])
            header.visibility_button.toggled.connect(lambda hidden, i=index: self.track_hidden_toggled.emit(i, hidden))
            header.lock_button.toggled.connect(lambda locked, i=index: self.track_locked_toggled.emit(i, locked))
            header.delete_requested.connect(lambda i=index: self.track_delete_requested.emit(i))
            header.clicked.connect(lambda i=index: self.track_selected.emit(i))
            layout.addWidget(header)
            self.headers.append(header)
        layout.addStretch()
        self.timelineView.set_tracks(tracks, duration)

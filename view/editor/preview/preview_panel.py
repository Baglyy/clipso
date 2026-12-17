"""Panneau Aperçu : image courante et contrôles de lecture."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QMenu, QWidget

from view.editor.preview.fullscreen_view import FullscreenView
from view.format import timecode
from view.theme import WHITE, icon
from view.ui_helpers import clickable, setup_button

FPS = 30  # avant le chargement d'un projet
ZOOMS = {"Ajuster": None, "50 %": 0.5, "100 %": 1.0, "200 %": 2.0}


class PreviewPanel(QWidget):
    play_toggled = pyqtSignal(bool)
    step_requested = pyqtSignal(float)
    jump_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "preview_panel.ui", self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.playing = False
        self.fps = FPS
        self.fullscreen = None

        setup_button(self.skipStartButton, "skip-back-fill", size=20)
        setup_button(self.previousFrameButton, "caret-left-bold", size=20)
        setup_button(self.nextFrameButton, "caret-right-bold", size=20)
        setup_button(self.skipEndButton, "skip-forward-fill", size=20)
        setup_button(self.volumeButton, "speaker-high", size=20)
        setup_button(self.fullscreenButton, "corners-out", size=20)
        self.playButton.setIconSize(QSize(22, 22))
        clickable(self.playButton)
        self._update_play_icon()

        setup_button(self.fitPreviewButton, "caret-down-bold", size=12)
        fit_menu = QMenu(self)
        for label in ZOOMS:
            fit_menu.addAction(label, lambda text=label: self.set_zoom(text))
        self.fitPreviewButton.setMenu(fit_menu)

        self.volumeButton.setCheckable(True)
        self.volumeButton.toggled.connect(
            lambda muted: self.volumeButton.setIcon(icon("speaker-x" if muted else "speaker-high"))
        )
        # bouger le curseur remet le son
        self.volumeSlider.valueChanged.connect(lambda: self.volumeButton.setChecked(False))

        self.playButton.clicked.connect(self.toggle_play)
        self.previousFrameButton.clicked.connect(lambda: self.step_requested.emit(-1 / self.fps))
        self.nextFrameButton.clicked.connect(lambda: self.step_requested.emit(1 / self.fps))
        self.fullscreenButton.clicked.connect(self.open_fullscreen)
        self.skipStartButton.clicked.connect(lambda: self.jump_requested.emit("start"))
        self.skipEndButton.clicked.connect(lambda: self.jump_requested.emit("end"))

    def toggle_play(self):
        self.set_playing(not self.playing)
        self.play_toggled.emit(self.playing)

    def set_playing(self, playing: bool):
        self.playing = playing
        self._update_play_icon()

    def _update_play_icon(self):
        self.playButton.setIcon(icon("pause-fill" if self.playing else "play-fill", WHITE))
        self.playButton.setToolTip("Pause (Espace)" if self.playing else "Lecture (Espace)")

    def set_format(self, aspect: str, resolution: int, fps: int):
        """aspect au format « 16:9 »."""
        self.previewInfoLabel.setText(f"{aspect} · {resolution}p · {fps} ips")
        width, height = (int(part) for part in aspect.split(":"))
        self.fps = fps
        self.videoView.set_aspect(width / height)
        # taille réelle de l'image du projet, pour le zoom 100 %
        short = min(width, height)
        self.videoView.frame_size = (resolution * width / short, resolution * height / short)

    def set_zoom(self, label: str):
        self.fitPreviewButton.setText(label)
        self.videoView.set_zoom(ZOOMS[label])

    def set_time(self, position: float, duration: float):
        # les heures seulement pour un montage d'au moins une heure : sinon le texte est coupé sur un petit écran
        hours = duration >= 3600
        self.timecodeLabel.setText(f"{timecode(position, self.fps, hours)} / {timecode(duration, self.fps, hours)}")
        # jamais écrasé : c'est la barre de volume qui rétrécit quand la place manque
        self.timecodeLabel.setMinimumWidth(self.timecodeLabel.sizeHint().width())

    def show_image(self, image):
        self.videoView.show_image(image)
        if self.fullscreen is not None:
            self.fullscreen.videoView.show_image(image)

    def open_fullscreen(self):
        if self.fullscreen is not None:
            return
        self.fullscreen = FullscreenView(self.videoView.aspect, self)
        self.fullscreen.videoView.show_image(self.videoView._image)
        self.fullscreen.play_toggled.connect(self.toggle_play)
        self.fullscreen.closed.connect(self._fullscreen_closed)
        self.fullscreen.showFullScreen()

    def _fullscreen_closed(self):
        self.fullscreen = None

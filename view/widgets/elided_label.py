"""Texte sur une ligne, raccourci avec « … » quand la place manque."""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QLabel, QSizePolicy


class ElidedLabel(QLabel):
    """Un QLabel normal s'élargit pour tout afficher, et pousse ses voisins hors du panneau.
    Celui-ci se raccourcit à la place (par défaut au milieu, pour garder la fin, comme l'extension d'un fichier)."""

    def __init__(self, text: str, mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle):
        super().__init__(text)
        self.full_text = text
        self.mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full_text, self.mode, self.width()))

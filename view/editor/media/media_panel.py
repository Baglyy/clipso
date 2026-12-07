"""Panneau Médias : import et bibliothèque du projet."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QLabel, QWidget

from view.editor.media.media_tile import EffectTile, MediaTile
from view.theme import WHITE, icon
from view.ui_helpers import clickable

COLUMNS = 2
EMPTY_TEXTS = {
    None: "Aucun média pour l'instant.\nImportez des vidéos, des sons ou des images.",
    "video": "Aucune vidéo importée.",
    "audio": "Aucun son importé.",
    "image": "Aucune image importée.",
    "effect": "",
}


class MediaPanel(QWidget):
    media_activated = pyqtSignal(int)
    effect_activated = pyqtSignal(str)
    files_dropped = pyqtSignal(list)  # chemins des fichiers glissés depuis l'explorateur de fichiers

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "media_panel.ui", self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.tiles: list[MediaTile] = []
        self.effect_tiles: list[EffectTile] = []
        self._stretch_row = 0
        # colonnes de même largeur, quel que soit le contenu des vignettes
        for column in range(COLUMNS):
            self.mediaGrid.setColumnStretch(column, 1)
        self.emptyLabel = QLabel()
        self.emptyLabel.setObjectName("mediaEmptyLabel")
        self.emptyLabel.setProperty("role", "hint")
        self.emptyLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.emptyLabel.setWordWrap(True)
        self.mediaGrid.addWidget(self.emptyLabel, 0, 0, 1, COLUMNS, Qt.AlignmentFlag.AlignTop)

        self.importButton.setIcon(icon("plus-bold", WHITE))
        clickable(self.importButton)
        # on peut déposer des fichiers n'importe où sur le panneau, pas seulement sur le cadre
        self.setAcceptDrops(True)

        self._filters = {
            self.filterAllButton: None,
            self.filterVideoButton: "video",
            self.filterAudioButton: "audio",
            self.filterImageButton: "image",
            self.filterEffectButton: "effect",
        }
        for button in self._filters:
            clickable(button)
            button.toggled.connect(self._refresh_grid)
        self._refresh_grid()

    def set_media(self, media: list[dict]):
        for tile in self.tiles:
            self.mediaGrid.removeWidget(tile)
            tile.deleteLater()
        self.tiles = [MediaTile(item) for item in media]
        for tile in self.tiles:
            tile.activated.connect(self.media_activated)
        self.mediaCountLabel.setText(count_text(len(media)))
        self._refresh_grid()

    def set_effects(self, effects: list[dict]):
        self.effect_tiles = [EffectTile(effect) for effect in effects]
        for tile in self.effect_tiles:
            tile.effect_activated.connect(self.effect_activated)
        self._refresh_grid()

    def show_effects(self):
        self.filterEffectButton.setChecked(True)

    def set_importing(self, done: int, total: int):
        importing = done < total
        self.importButton.setEnabled(not importing)
        if importing:
            self.mediaCountLabel.setText(f"Import… {done}/{total}")
        else:
            self.mediaCountLabel.setText(count_text(len(self.tiles)))

    def dragEnterEvent(self, event):
        # pendant un import, le bouton est désactivé : un second import en même temps n'est pas géré
        if self.importButton.isEnabled() and _local_files(event.mimeData()):
            event.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, event):
        self._set_dragging(False)

    def dropEvent(self, event):
        self._set_dragging(False)
        paths = _local_files(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.files_dropped.emit(paths)

    def _set_dragging(self, dragging: bool):
        self.dropZone.setProperty("dragging", dragging)
        # force Qt à réappliquer le QSS, qui dépend de la propriété « dragging »
        self.dropZone.style().unpolish(self.dropZone)
        self.dropZone.style().polish(self.dropZone)

    def _refresh_grid(self):
        kind = next((kind for button, kind in self._filters.items() if button.isChecked()), None)
        grid = self.mediaGrid
        for tile in self.tiles + self.effect_tiles:
            grid.removeWidget(tile)
            tile.hide()
        if kind == "effect":
            visible = self.effect_tiles
        else:
            visible = [tile for tile in self.tiles if kind is None or tile.media["kind"] == kind]
        for index, tile in enumerate(visible):
            grid.addWidget(tile, index // COLUMNS, index % COLUMNS, Qt.AlignmentFlag.AlignTop)
            tile.show()
        self.emptyLabel.setText(EMPTY_TEXTS[kind])
        self.emptyLabel.setVisible(not visible)
        # la ligne vide sous les vignettes absorbe l'espace restant
        grid.setRowStretch(self._stretch_row, 0)
        self._stretch_row = len(visible) // COLUMNS + 1
        grid.setRowStretch(self._stretch_row, 1)


def _local_files(mime) -> list[str]:
    """Fichiers du disque glissés (pas les liens web, ni les vignettes glissées depuis ce panneau)."""
    if not mime.hasUrls():
        return []
    return [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]


def count_text(count: int) -> str:
    # en français, 0 et 1 restent au singulier
    return f"{count} fichier" if count < 2 else f"{count} fichiers"

"""Page d'accueil : nouveau projet + projets récents."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QLabel, QLineEdit, QMenu, QToolButton, QVBoxLayout, QWidget

from view.dialogs.help_dialog import show_help
from view.home.recent_project_item import RecentProjectItem
from view.theme import ASSETS, INK, MUTED, WHITE, icon
from view.ui_helpers import clickable, setup_button


class HomePage(QWidget):
    recent_opened = pyqtSignal(str)  # chemin du projet
    recent_removed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        uic.loadUi(Path(__file__).parent / "home_page.ui", self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._setup_images()
        self._setup_icons()
        self._setup_format_buttons()

        self.recent_items = []  # (texte cherché, ligne)
        self.recentEmptyLabel = QLabel()
        self.recentEmptyLabel.setObjectName("recentProjectsEmptyLabel")
        self.recentEmptyLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recentEmptyLabel.setWordWrap(True)
        self.recentProjectsLayout.insertWidget(0, self.recentEmptyLabel)
        self.searchProjectEdit.textChanged.connect(self._filter_recent)
        self._filter_recent()

    def _setup_images(self):
        logo = QPixmap(str(ASSETS / "images" / "logo.png"))
        self.logoLabel.setPixmap(
            logo.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )
        mascot = QPixmap(str(ASSETS / "images" / "mascot.png"))
        self.mascotLabel.setPixmap(
            mascot.scaled(
                self.mascotLabel.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )

    def _setup_icons(self):
        setup_button(self.helpButton, "question", size=22)
        self.helpButton.clicked.connect(lambda: show_help(self))
        setup_button(self.settingsButton, "gear-six", size=22)
        # pas encore de réglages à proposer : le bouton reste caché
        self.settingsButton.hide()
        self.newProjectIconLabel.setPixmap(icon("plus-bold", WHITE).pixmap(22, 22))

        setup_button(self.createProjectButton, "caret-double-right-bold", color=WHITE)
        # icône à droite du texte
        self.createProjectButton.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        self.openProjectButton.setIcon(icon("folder-open"))
        self.importMediaButton.setIcon(icon("upload-simple"))
        clickable(self.openProjectButton, self.importMediaButton)

        self.searchProjectEdit.addAction(icon("magnifying-glass", MUTED), QLineEdit.ActionPosition.LeadingPosition)

    def _setup_format_buttons(self):
        formats = (
            (self.formatLandscapeButton, (70, 38), "Paysage", "16:9 · YouTube"),
            (self.formatVerticalButton, (32, 56), "Vertical", "9:16 · Réseaux"),
            (self.formatSquareButton, (46, 46), "Carré", "1:1 · Publication"),
        )
        for button, shape, title, subtitle in formats:
            self._decorate_format_button(button, shape, title, subtitle)

    def _decorate_format_button(self, button: QToolButton, shape, title: str, subtitle: str):
        """Place une icône et deux lignes de texte (styles différents) dans le bouton."""
        clickable(button)
        layout = QVBoxLayout(button)
        layout.setContentsMargins(8, 16, 8, 12)
        layout.setSpacing(2)

        shape_label = QLabel()
        shape_label.setPixmap(_format_pixmap(*shape))
        shape_label.setObjectName("formatShape")
        title_label = QLabel(title)
        title_label.setObjectName("formatTitle")
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("formatSubtitle")

        for label in (shape_label, title_label, subtitle_label):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        layout.addWidget(shape_label, stretch=1)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)

    def add_recent_project(
        self, title: str, meta: str, duration: str, color: str, image: QImage | None = None
    ) -> RecentProjectItem:
        """Ajoute une ligne à la liste."""
        item = RecentProjectItem(title, meta, duration, color, image)
        layout = self.recentProjectsLayout
        layout.insertWidget(layout.count() - 1, item)
        return item

    def set_recent_projects(self, projects: list[dict]):
        """Remplace la liste. Chaque projet : path, title, meta, duration, color, et image (QImage ou None)."""
        for _, item in self.recent_items:
            # retirée tout de suite : deleteLater seul la laisserait affichée jusqu'au prochain tour de Qt
            self.recentProjectsLayout.removeWidget(item)
            item.hide()
            item.deleteLater()
        self.recent_items = []
        for project in projects:
            item = self.add_recent_project(
                project["title"], project["meta"], project["duration"], project["color"], project.get("image")
            )
            path = project["path"]
            item.open_requested.connect(lambda path=path: self.recent_opened.emit(path))
            item.more_menu = QMenu(item)
            item.more_menu.addAction("Retirer de la liste", lambda path=path: self.recent_removed.emit(path))
            item.more_requested.connect(lambda menu=item.more_menu: menu.popup(QCursor.pos()))
            self.recent_items.append((project["title"].casefold(), item))
        self._filter_recent()

    def _filter_recent(self):
        search = self.searchProjectEdit.text().strip().casefold()
        shown = 0
        for title, item in self.recent_items:
            visible = search in title
            item.setVisible(visible)
            shown += visible
        if not self.recent_items:
            self.recentEmptyLabel.setText("Aucun projet récent : vos projets enregistrés apparaîtront ici.")
        else:
            self.recentEmptyLabel.setText(f"Aucun projet ne correspond à « {self.searchProjectEdit.text().strip()} ».")
        self.recentEmptyLabel.setVisible(shown == 0)


def _format_pixmap(width: int, height: int) -> QPixmap:
    """Dessine un rectangle arrondi qui représente le format (16:9, 9:16, 1:1)."""
    size = QSize(76, 60)
    pixmap = QPixmap(size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(INK), 3))
    rect = QRectF((size.width() - width) / 2, (size.height() - height) / 2, width, height)
    painter.drawRoundedRect(rect, 7, 7)
    painter.end()
    return pixmap

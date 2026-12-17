"""En-tête d'une piste de la timeline (nom, visibilité, verrou, suppression)."""

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QToolButton

from view.theme import INK, KIND_ICONS, MUTED, icon
from view.widgets.elided_label import ElidedLabel

DELETE_SIZE = 22  # la corbeille et l'icône du type de piste occupent la même place


class TrackHeader(QFrame):
    delete_requested = pyqtSignal()
    clicked = pyqtSignal()

    def __init__(self, track: dict, height: int):
        """track["delete_problem"] : pourquoi la piste ne peut pas être supprimée, ou None si elle peut l'être."""
        super().__init__()
        self.delete_problem = track.get("delete_problem")
        self.setObjectName("trackHeader")
        self.setFixedHeight(height)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 6, 0)
        layout.setSpacing(4)

        self.kind_icon = QLabel()
        self.kind_icon.setFixedSize(DELETE_SIZE, DELETE_SIZE)
        self.kind_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.kind_icon.setPixmap(icon(track.get("icon") or KIND_ICONS[track["kind"]]).pixmap(18, 18))
        layout.addWidget(self.kind_icon)
        # au survol, la corbeille prend la place de l'icône : le nom garde toute sa largeur
        self.delete_button = QToolButton()
        self.delete_button.setObjectName("trackButton")
        self.delete_button.setToolTip("Supprimer la piste")
        self.delete_button.setFixedSize(DELETE_SIZE, DELETE_SIZE)
        self.delete_button.setIconSize(QSize(16, 16))
        self.delete_button.setIcon(icon("trash", MUTED))
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.clicked.connect(self.delete_requested)
        self.delete_button.hide()
        layout.addWidget(self.delete_button)
        # raccourci avec « … » si le nom est trop long, au lieu de pousser les boutons hors de l'en-tête
        name = ElidedLabel(track["name"], Qt.TextElideMode.ElideRight)
        name.setObjectName("trackName")
        name.setToolTip(track["name"])
        layout.addWidget(name, stretch=1)

        is_audio = track["kind"] == "audio"
        self.visibility_button = self._make_button(
            "speaker-high" if is_audio else "eye",
            "speaker-x" if is_audio else "eye-slash",
            "Couper la piste" if is_audio else "Masquer la piste",
        )
        self.lock_button = self._make_button("lock-simple-open", "lock-simple", "Verrouiller la piste")
        self.visibility_button.setChecked(track.get("hidden", False))
        self.lock_button.setChecked(track.get("locked", False))
        layout.addWidget(self.visibility_button)
        layout.addWidget(self.lock_button)
        self.setToolTip("Clic pour sélectionner la piste (Suppr pour la supprimer), clic droit pour plus d'actions")
        self.set_selected(False)

    def set_selected(self, selected: bool):
        self.setProperty("selected", selected)
        # force Qt à réappliquer le QSS, qui dépend de la propriété « selected »
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        # les boutons (œil, cadenas, corbeille) gardent leurs propres clics
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self._show_delete(self.delete_problem is None)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._show_delete(False)
        super().leaveEvent(event)

    def _show_delete(self, shown: bool):
        self.delete_button.setVisible(shown)
        self.kind_icon.setVisible(not shown)

    def context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        action = menu.addAction(icon("trash"), "Supprimer la piste", self.delete_requested.emit)
        if self.delete_problem:
            # grisée plutôt que cachée : on comprend pourquoi on ne peut pas
            action.setEnabled(False)
            action.setToolTip(self.delete_problem)
            menu.addAction(self.delete_problem).setEnabled(False)
        return menu

    def set_delete_problem(self, problem: str | None):
        """Quand la piste est verrouillée ou déverrouillée, sans reconstruire l'en-tête."""
        self.delete_problem = problem
        if problem is not None:
            self._show_delete(False)

    def contextMenuEvent(self, event):
        self.context_menu().exec(event.globalPos())

    def _make_button(self, icon_on: str, icon_off: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName("trackButton")
        button.setCheckable(True)
        button.setToolTip(tooltip)
        button.setFixedSize(24, 24)
        button.setIconSize(QSize(16, 16))
        button.setIcon(icon(icon_on, MUTED))
        button.toggled.connect(
            lambda checked: button.setIcon(icon(icon_off if checked else icon_on, INK if checked else MUTED))
        )
        return button

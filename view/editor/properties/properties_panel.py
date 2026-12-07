"""Panneau Propriétés : en-tête du clip sélectionné et onglets de réglages.

Chaque onglet est une page à part (text_page, image_page, filters_page, blur_page, audio_page, effect_page).
"""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget

from view.format import mm_ss, seconds_text
from view.theme import CLIP_COLORS, FAINT, INK, KIND_ICONS, icon, mix
from view.ui_helpers import clickable

TABS = ("text", "image", "filters", "blur", "audio", "effect")
TAB_ICONS = {
    "text": "text-t",
    "image": "image",
    "filters": "sliders-horizontal",
    "blur": "drop",
    "audio": "waveform",
    "effect": "sparkle",
}
EMPTY_PAGE = len(TABS)

AVAILABLE_TABS = {
    "text": {"text"},
    "image": {"image", "filters", "blur"},
    "video": {"filters", "blur", "audio"},
    "audio": {"audio"},
    "effect": {"effect", "filters", "blur"},
}
DEFAULT_TAB = {"text": "text", "image": "image", "video": "filters", "audio": "audio", "effect": "effect"}

# onglet indisponible pour le clip : (icône, titre, explication, bouton d'action éventuel)
EMPTY_STATES = {
    "text": (
        "text-t",
        "Pas de texte sur ce clip",
        "Ajoutez un titre pour écrire par-dessus la vidéo.",
        "Ajouter un texte",
    ),
    "image": (
        "image",
        "Pas d'image sur ce clip",
        "Les réglages d'image s'appliquent aux images ajoutées en superposition.",
        None,
    ),
    "filters": (
        "sliders-horizontal",
        "Filtres indisponibles",
        "Les filtres couleur s'appliquent aux vidéos, aux images et aux effets.",
        None,
    ),
    "blur": ("drop", "Flou indisponible", "Le flou s'applique aux vidéos, aux images et aux effets.", None),
    "audio": (
        "waveform",
        "Pas de son sur ce clip",
        "Les réglages audio s'appliquent aux vidéos et aux pistes audio.",
        None,
    ),
    "effect": (
        "sparkle",
        "Pas d'effet sur ce clip",
        "Ajoutez un effet pour faire un fondu au noir, une vignette ou un tremblement sur tout le montage.",
        "Ajouter un effet",
    ),
}


class PropertiesPanel(QWidget):
    settings_changed = pyqtSignal(str, dict)  # onglet, valeurs
    add_requested = pyqtSignal(str)  # « text » ou « effect », bouton de l'onglet vide

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "properties_panel.ui", self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        # TODO: type de clip « image » par défaut ; selectionNameLabel et selectionMetaLabel sont figés dans le .ui
        self.clip_kind = "image"
        self.emptyActionButton.setIcon(icon("plus-bold"))
        self.empty_tab = None
        self.emptyActionButton.clicked.connect(lambda: self.add_requested.emit(self.empty_tab))

        self.tab_buttons = {
            "text": self.textTabButton,
            "image": self.imageTabButton,
            "filters": self.filtersTabButton,
            "blur": self.blurTabButton,
            "audio": self.audioTabButton,
            "effect": self.effectTabButton,
        }
        for tab, button in self.tab_buttons.items():
            button.setIconSize(QSize(18, 18))
            clickable(button)
            button.toggled.connect(lambda checked, t=tab: self._on_tab_toggled(t, checked))

        self.pages = {
            "text": self.textPage,
            "image": self.imagePage,
            "filters": self.filtersPage,
            "blur": self.blurPage,
            "audio": self.audioPage,
            "effect": self.effectPage,
        }
        for tab, page in self.pages.items():
            page.changed.connect(lambda t=tab: self.settings_changed.emit(t, self.pages[t].values()))

    def set_values(self, values: dict):
        for tab, tab_values in values.items():
            self.pages[tab].set_values(tab_values)

    def _on_tab_toggled(self, tab: str, checked: bool):
        if checked:
            self._show_tab(tab)

    def _available_tabs(self) -> set[str]:
        return AVAILABLE_TABS[self.clip_kind] if self.clip_kind else set()

    def _show_tab(self, tab: str):
        if tab in self._available_tabs():
            self.propertyStack.setCurrentIndex(TABS.index(tab))
            return
        self.empty_tab = tab
        icon_name, title, text, action = EMPTY_STATES[tab]
        self.emptyIconLabel.setPixmap(icon(icon_name).pixmap(28, 28))
        self.emptyTitleLabel.setText(title)
        self.emptyTextLabel.setText(text)
        self.emptyActionButton.setVisible(action is not None)
        if action:
            self.emptyActionButton.setText(action)
        self.propertyStack.setCurrentIndex(EMPTY_PAGE)

    def show_clip(self, track: dict, clip: dict, tab: str | None = None):
        """Met à jour l'en-tête et les onglets pour le clip sélectionné."""
        kind = clip["kind"]
        self.clip_kind = kind

        if kind == "video":
            background = mix(clip["color"], "#FFFFFF", 0.78).name()
        else:
            background = CLIP_COLORS[kind][0]
        self.selectionIconLabel.setStyleSheet(f"background: {background}; border-radius: 10px;")
        self.selectionIconLabel.setPixmap(icon(KIND_ICONS[kind]).pixmap(20, 20))
        self.selectionNameLabel.setText(clip["name"])
        start, end = clip["start"], clip["start"] + clip["duration"]
        self.selectionMetaLabel.setText(
            f"{track['name']} · {mm_ss(start)} → {mm_ss(end)} · {seconds_text(clip['duration'])}"
        )

        self._update_tab_buttons()
        tab = tab or DEFAULT_TAB[kind]
        if self.tab_buttons[tab].isChecked():
            self._show_tab(tab)
        else:
            self.tab_buttons[tab].setChecked(True)

    def show_nothing(self):
        self.clip_kind = None
        self.selectionIconLabel.clear()
        self.selectionNameLabel.setText("Aucun clip sélectionné")
        self.selectionMetaLabel.clear()
        self._update_tab_buttons()
        for tab, button in self.tab_buttons.items():
            if button.isChecked():
                self._show_tab(tab)

    def _update_tab_buttons(self):
        for name, button in self.tab_buttons.items():
            available = name in self._available_tabs()
            button.setIcon(icon(TAB_ICONS[name], INK if available else FAINT))
            button.setProperty("unavailable", not available)
            # force Qt à réappliquer le QSS, qui dépend de la propriété « unavailable »
            button.style().unpolish(button)
            button.style().polish(button)

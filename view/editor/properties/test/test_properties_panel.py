import pytest
from PyQt6.QtCore import Qt

from view.editor.properties.properties_panel import AVAILABLE_TABS, EMPTY_PAGE, TABS, PropertiesPanel
from view.theme import CLIP_COLORS, mix

TRACK = {"name": "Vidéo 1"}


def clip(kind, name="clip", start=31, duration=10, color="#AE7657"):
    return {"kind": kind, "name": name, "start": start, "duration": duration, "color": color}


@pytest.fixture
def panel(qtbot):
    widget = PropertiesPanel()
    qtbot.addWidget(widget)
    return widget


def test_tab_buttons_have_hand_cursor(panel):
    for button in panel.tab_buttons.values():
        assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor, button.objectName()


def test_show_clip_header(panel):
    panel.show_clip(TRACK, clip("image", name="logo.png", start=31, duration=10))
    assert panel.selectionNameLabel.text() == "logo.png"
    assert panel.selectionMetaLabel.text() == "Vidéo 1 · 00:31 → 00:41 · 10,0 s"
    assert not panel.selectionIconLabel.pixmap().isNull()
    assert CLIP_COLORS["image"][0] in panel.selectionIconLabel.styleSheet()


def test_video_header_uses_clip_color(panel):
    panel.show_clip(TRACK, clip("video", color="#468A57"))
    expected = mix("#468A57", "#FFFFFF", 0.78).name()
    assert expected in panel.selectionIconLabel.styleSheet()


@pytest.mark.parametrize(
    ("kind", "default_tab"),
    [("text", "text"), ("image", "image"), ("video", "filters"), ("audio", "audio"), ("effect", "effect")],
)
def test_show_clip_opens_default_tab(panel, kind, default_tab):
    panel.show_clip(TRACK, clip(kind))
    assert panel.tab_buttons[default_tab].isChecked()
    assert panel.propertyStack.currentIndex() == TABS.index(default_tab)


@pytest.mark.parametrize("kind", ["text", "image", "video", "audio", "effect"])
def test_unavailable_tabs_marked(panel, kind):
    panel.show_clip(TRACK, clip(kind))
    for name, button in panel.tab_buttons.items():
        assert button.property("unavailable") == (name not in AVAILABLE_TABS[kind]), name


def test_show_clip_with_requested_tab(panel):
    panel.show_clip(TRACK, clip("video"), tab="blur")
    assert panel.blurTabButton.isChecked()
    assert panel.propertyStack.currentIndex() == TABS.index("blur")


def test_click_on_available_tab(qtbot, panel):
    panel.show_clip(TRACK, clip("video"))
    qtbot.mouseClick(panel.audioTabButton, Qt.MouseButton.LeftButton)
    assert panel.propertyStack.currentIndex() == TABS.index("audio")


def test_click_on_unavailable_tab_shows_empty_page(qtbot, panel):
    panel.show_clip(TRACK, clip("text"))
    qtbot.mouseClick(panel.imageTabButton, Qt.MouseButton.LeftButton)
    assert panel.propertyStack.currentIndex() == EMPTY_PAGE
    assert panel.emptyTitleLabel.text() == "Pas d'image sur ce clip"
    assert not panel.emptyIconLabel.pixmap().isNull()
    assert panel.emptyActionButton.isHidden()


def test_empty_text_tab_has_action_button(qtbot, panel):
    panel.show_clip(TRACK, clip("audio"))
    qtbot.mouseClick(panel.textTabButton, Qt.MouseButton.LeftButton)
    assert panel.propertyStack.currentIndex() == EMPTY_PAGE
    assert panel.emptyTitleLabel.text() == "Pas de texte sur ce clip"
    assert not panel.emptyActionButton.isHidden()
    assert panel.emptyActionButton.text() == "Ajouter un texte"


def test_same_tab_refreshed_when_clip_changes(panel):
    # l'onglet Audio est déjà coché : il faut quand même passer sur la page vide pour un clip texte
    panel.show_clip(TRACK, clip("audio"))
    panel.show_clip(TRACK, clip("text"), tab="audio")
    assert panel.audioTabButton.isChecked()
    assert panel.propertyStack.currentIndex() == EMPTY_PAGE
    assert panel.emptyTitleLabel.text() == "Pas de son sur ce clip"


def test_settings_changed_gives_tab_and_values(panel, qtbot):
    with qtbot.waitSignal(panel.settings_changed) as blocker:
        panel.audioPage.audioVolumeSlider.setValue(30)
    tab, values = blocker.args
    assert tab == "audio"
    assert values["volume"] == 30


def test_set_values_fills_pages(panel):
    panel.set_values({"blur": {"kind": "radial", "intensity": 12, "feather": 5, "background": False}})
    assert panel.blurPage.values()["kind"] == "radial"
    assert panel.blurPage.blurIntensitySlider.value() == 12


def test_show_nothing(panel):
    panel.show_clip(TRACK, clip("video"), tab="blur")
    panel.show_nothing()
    assert panel.selectionNameLabel.text() == "Aucun clip sélectionné"
    assert panel.selectionMetaLabel.text() == ""
    assert panel.selectionIconLabel.pixmap().isNull()
    assert panel.blurTabButton.isChecked()
    assert panel.propertyStack.currentIndex() == EMPTY_PAGE
    for button in panel.tab_buttons.values():
        assert button.property("unavailable")


def test_show_clip_after_nothing(panel):
    panel.show_nothing()
    panel.show_clip(TRACK, clip("audio"))
    assert panel.propertyStack.currentIndex() == TABS.index("audio")


def test_effect_clip_only_has_effect_tab(qtbot, panel):
    panel.show_clip(TRACK, clip("effect"))
    qtbot.mouseClick(panel.filtersTabButton, Qt.MouseButton.LeftButton)
    assert panel.propertyStack.currentIndex() == EMPTY_PAGE


@pytest.mark.parametrize(("tab", "kind"), [("text", "audio"), ("effect", "video")])
def test_empty_tab_button_asks_to_add(qtbot, panel, tab, kind):
    panel.show_clip(TRACK, clip(kind))
    qtbot.mouseClick(panel.tab_buttons[tab], Qt.MouseButton.LeftButton)
    with qtbot.waitSignal(panel.add_requested) as blocker:
        panel.emptyActionButton.click()
    assert blocker.args == [tab]


def test_empty_effect_tab_points_to_library(qtbot, panel):
    panel.show_clip(TRACK, clip("video"))
    qtbot.mouseClick(panel.effectTabButton, Qt.MouseButton.LeftButton)
    assert panel.emptyActionButton.text() == "Voir les effets"


def test_tab_labels_fit_in_smallest_window(qtbot):
    """Dans la plus petite fenêtre de Clipso, le panneau Propriétés fait environ 260 px :
    les six onglets doivent garder leur texte entier (pas « Fi…es »)."""
    from PyQt6.QtWidgets import QApplication

    from main import load_style

    previous = QApplication.instance().styleSheet()
    load_style(QApplication.instance())
    try:
        panel = PropertiesPanel()
        qtbot.addWidget(panel)
        panel.resize(panel.minimumWidth(), 600)
        panel.show()
        qtbot.wait(20)
        for button in panel.tab_buttons.values():
            # 1 px de marge de chaque côté (clipso.qss) : avec moins de place, Qt raccourcit le texte
            needed = button.fontMetrics().horizontalAdvance(button.text()) + 2
            assert button.width() >= needed, (button.text(), button.width(), needed)
    finally:
        QApplication.instance().setStyleSheet(previous)

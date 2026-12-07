import pytest
from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PyQt6.QtWidgets import QApplication

# Adapter l'import selon l'arborescence de votre projet
from view.editor.media.media_panel import COLUMNS, MediaPanel, count_text
from view.editor.media.media_tile import MediaTile

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_media():
    """Jeu de données de test contenant plusieurs types de médias."""
    return [
        {"name": "clip_1.mp4", "kind": "video", "color": "#3498DB", "duration": "00:10"},
        {"name": "voiceover.wav", "kind": "audio", "duration": "01:20"},
        {"name": "photo_1.png", "kind": "image", "color": "#E74C3C"},
        {"name": "clip_2.mov", "kind": "video", "color": "#2ECC71", "duration": "00:45"},
    ]


@pytest.fixture
def panel(qtbot):
    """Fixture créant une instance de MediaPanel gérée par qtbot."""
    widget = MediaPanel()
    qtbot.addWidget(widget)
    return widget


# ---------------------------------------------------------------------------
# Tests : Initialisation
# ---------------------------------------------------------------------------


def test_initial_state(panel):
    """Vérifie l'état initial du panneau (liste vide, dictionnaire de filtres)."""
    assert panel.tiles == []
    # l'espace vide est sous le message « Aucun média » (ligne 0)
    assert panel._stretch_row == 1
    # Correction : testAttribute au lieu de attribute
    assert panel.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)

    # Vérification que tous les boutons de filtres sont mappés
    expected_filters = {
        panel.filterAllButton: None,
        panel.filterVideoButton: "video",
        panel.filterAudioButton: "audio",
        panel.filterImageButton: "image",
        panel.filterEffectButton: "effect",
    }
    assert panel._filters == expected_filters


# ---------------------------------------------------------------------------
# Tests : Alimentation des médias (set_media)
# ---------------------------------------------------------------------------


def test_set_media_populates_tiles_and_label(panel, sample_media):
    """Vérifie l'ajout de médias : création des tiles, label de compteur et disposition."""
    panel.set_media(sample_media)

    assert len(panel.tiles) == len(sample_media)
    assert panel.mediaCountLabel.text() == f"{len(sample_media)} fichiers"
    assert all(isinstance(tile, MediaTile) for tile in panel.tiles)

    # Correction : not isHidden() au lieu de isVisible() (car le panel n'est pas encore show())
    visible_tiles = [tile for tile in panel.tiles if not tile.isHidden()]
    assert len(visible_tiles) == len(sample_media)

    # Vérifie le placement dans la grille (index // COLUMNS, index % COLUMNS)
    grid = panel.mediaGrid
    for index, tile in enumerate(visible_tiles):
        row, col, _, _ = grid.getItemPosition(grid.indexOf(tile))
        assert row == index // COLUMNS
        assert col == index % COLUMNS


def test_set_media_replaces_existing_tiles(panel, sample_media):
    """Vérifie qu'un nouvel appel à set_media remplace correctement les anciennes vignettes."""
    panel.set_media(sample_media)
    old_tiles = list(panel.tiles)

    new_media = [{"name": "nouveau.mp4", "kind": "video", "color": "#9B59B6"}]
    panel.set_media(new_media)

    assert len(panel.tiles) == 1
    assert panel.tiles[0] not in old_tiles
    assert panel.mediaCountLabel.text() == "1 fichier"


# ---------------------------------------------------------------------------
# Tests : Filtrage
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filter_button_attr", "expected_kind", "expected_count"),
    [
        ("filterVideoButton", "video", 2),
        ("filterAudioButton", "audio", 1),
        ("filterImageButton", "image", 1),
    ],
)
def test_filtering_by_type(panel, sample_media, filter_button_attr, expected_kind, expected_count):
    """Vérifie que l'activation d'un filtre n'affiche que les médias correspondants."""
    panel.set_media(sample_media)

    button = getattr(panel, filter_button_attr)
    button.setChecked(True)

    visible_tiles = [tile for tile in panel.tiles if not tile.isHidden()]
    hidden_tiles = [tile for tile in panel.tiles if tile.isHidden()]

    assert len(visible_tiles) == expected_count
    assert all(tile.media["kind"] == expected_kind for tile in visible_tiles)
    assert len(hidden_tiles) == len(sample_media) - expected_count


def test_filter_all_restores_all_tiles(panel, sample_media):
    """Vérifie que la sélection du filtre 'Tous' réaffiche l'intégralité des éléments."""
    panel.set_media(sample_media)

    # Active d'abord le filtre vidéo
    panel.filterVideoButton.setChecked(True)
    assert len([tile for tile in panel.tiles if not tile.isHidden()]) == 2

    # Réactive le filtre global
    panel.filterAllButton.setChecked(True)
    visible_tiles = [tile for tile in panel.tiles if not tile.isHidden()]
    assert len(visible_tiles) == len(sample_media)


def test_stretch_row_updated_on_filter(panel, sample_media):
    """Vérifie que la ligne de stretch absorbant l'espace restant est mise à jour."""
    panel.set_media(sample_media)  # 4 éléments -> 4 // 2 + 1 = 3
    assert panel._stretch_row == (len(sample_media) // COLUMNS) + 1

    # Filtre audio : 1 élément -> 1 // 2 + 1 = 1
    panel.filterAudioButton.setChecked(True)
    assert panel._stretch_row == 1


# ---------------------------------------------------------------------------
# Tests : Affichage & Rendu
# ---------------------------------------------------------------------------


def test_paint_event_does_not_crash(panel, sample_media, qtbot):
    """Vérifie que le panneau et ses composants graphiques se rendent sans exception."""
    panel.set_media(sample_media)
    panel.show()
    qtbot.waitExposed(panel)

    panel.repaint()


def test_set_importing(panel, sample_media):
    panel.set_media(sample_media)
    panel.set_importing(1, 3)
    assert panel.mediaCountLabel.text() == "Import… 1/3"
    assert not panel.importButton.isEnabled()
    panel.set_importing(3, 3)
    assert panel.mediaCountLabel.text() == "4 fichiers"
    assert panel.importButton.isEnabled()


def test_tile_double_click_is_forwarded(panel, sample_media, qtbot):
    for index, media in enumerate(sample_media):
        media["index"] = index
    panel.set_media(sample_media)
    with qtbot.waitSignal(panel.media_activated) as blocker:
        panel.tiles[2].activated.emit(2)
    assert blocker.args == [2]


EFFECTS = [
    {"key": "zoom", "name": "Zoom avant", "kind": "effect", "thumbnail": None},
    {"key": "glitch", "name": "Glitch", "kind": "effect", "thumbnail": None},
]


def test_effects_only_in_effect_filter(panel, sample_media):
    panel.set_media(sample_media)
    panel.set_effects([dict(effect) for effect in EFFECTS])
    assert all(tile.isHidden() for tile in panel.effect_tiles)
    panel.show_effects()
    assert panel.filterEffectButton.isChecked()
    assert [tile.media["name"] for tile in panel.effect_tiles if not tile.isHidden()] == ["Zoom avant", "Glitch"]
    assert all(tile.isHidden() for tile in panel.tiles)


def test_effect_double_click_is_forwarded(panel, qtbot):
    panel.set_effects([dict(effect) for effect in EFFECTS])
    with qtbot.waitSignal(panel.effect_activated) as blocker:
        qtbot.mouseDClick(panel.effect_tiles[1], Qt.MouseButton.LeftButton)
    assert blocker.args == ["glitch"]


def test_effect_tile_drag_data(panel):
    from view.editor.media.media_tile import EFFECT_MIME_TYPE

    panel.set_effects([dict(effect) for effect in EFFECTS])
    mime = panel.effect_tiles[0].mime_data()
    assert bytes(mime.data(EFFECT_MIME_TYPE)).decode() == "zoom"


def test_long_names_stay_inside_narrow_panel(panel, qtbot):
    """Un nom de fichier long ne doit pas pousser la deuxième colonne hors du panneau."""
    long_name = "Vacances à Biarritz - la plage au coucher du soleil.mp4"
    media = [{"index": i, "name": long_name, "kind": "video", "color": "#3498DB"} for i in range(5)]
    panel.resize(220, 700)
    panel.show()
    panel.set_media(media)
    qtbot.waitExposed(panel)
    qtbot.wait(20)  # laisse Qt calculer la mise en page
    viewport = panel.mediaScroll.viewport().width()
    assert panel.mediaGridContainer.width() <= viewport
    for tile in panel.tiles:
        assert tile.geometry().right() < viewport
    first, second = panel.tiles[0], panel.tiles[1]
    assert first.width() == second.width()


def mime_with(*urls):
    mime = QMimeData()
    mime.setUrls([QUrl(url) for url in urls])
    return mime


def drag_enter(panel, mime):
    event = QDragEnterEvent(
        QPoint(50, 300), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    panel.dragEnterEvent(event)
    return event


def drop(panel, mime):
    event = QDropEvent(
        QPointF(50, 300), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    panel.dropEvent(event)
    return event


def test_panel_accepts_files_from_file_manager(panel, qtbot):
    assert panel.acceptDrops()
    mime = mime_with("file:///home/moi/plage.mp4", "file:///home/moi/son.wav", "https://exemple.fr/video.mp4")
    assert drag_enter(panel, mime).isAccepted()
    assert panel.dropZone.property("dragging") is True

    with qtbot.waitSignal(panel.files_dropped) as dropped:
        drop(panel, mime)
    assert dropped.args == [["/home/moi/plage.mp4", "/home/moi/son.wav"]]
    assert panel.dropZone.property("dragging") is False


def test_leaving_removes_highlight(panel):
    drag_enter(panel, mime_with("file:///home/moi/plage.mp4"))
    panel.dragLeaveEvent(QDragLeaveEvent())
    assert panel.dropZone.property("dragging") is False


@pytest.mark.parametrize("mime", [QMimeData(), "web"])
def test_panel_refuses_non_files(panel, qtbot, mime):
    if mime == "web":
        mime = mime_with("https://exemple.fr/video.mp4")
    assert not drag_enter(panel, mime).isAccepted()
    with qtbot.assertNotEmitted(panel.files_dropped):
        drop(panel, mime)


def test_no_drop_during_import(panel):
    panel.set_importing(1, 3)
    assert not drag_enter(panel, mime_with("file:///home/moi/plage.mp4")).isAccepted()


@pytest.mark.parametrize(("count", "text"), [(0, "0 fichier"), (1, "1 fichier"), (2, "2 fichiers")])
def test_count_text(count, text):
    assert count_text(count) == text


def test_empty_messages(panel, sample_media):
    assert panel.mediaCountLabel.text() == "0 fichier"
    assert not panel.emptyLabel.isHidden()
    assert "Aucun média" in panel.emptyLabel.text()

    panel.set_media([sample_media[0]])
    assert panel.emptyLabel.isHidden()
    panel.filterAudioButton.setChecked(True)
    assert not panel.emptyLabel.isHidden()
    assert panel.emptyLabel.text() == "Aucun son importé."
    panel.filterVideoButton.setChecked(True)
    assert panel.emptyLabel.isHidden()


def test_filters_and_hint_fit_at_minimum_width(panel, qtbot):
    from main import load_style

    # le style donne la taille du texte et la marge intérieure des boutons
    previous_style = QApplication.instance().styleSheet()
    load_style(QApplication.instance())
    try:
        panel.resize(panel.minimumWidth(), 600)
        panel.show()
        qtbot.waitExposed(panel)
        qtbot.wait(20)
        for button in panel._filters:
            # 1 px de marge de chaque côté (#mediaFilters dans clipso.qss) : avec moins de place, Qt raccourcit le texte
            needed = button.fontMetrics().horizontalAdvance(button.text()) + 2 * 1
            assert button.width() >= needed, button.text()
    finally:
        QApplication.instance().setStyleSheet(previous_style)
    assert panel.dropHintLabel.wordWrap()

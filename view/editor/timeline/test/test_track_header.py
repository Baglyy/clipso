import pytest
from PyQt6.QtCore import QEvent, QPointF, QSize, Qt
from PyQt6.QtGui import QEnterEvent
from PyQt6.QtWidgets import QLabel

# Adapter l'import selon l'arborescence de votre projet
from view.editor.timeline.track_header import TrackHeader

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def video_track_data():
    """Données d'une piste vidéo standard."""
    return {"name": "Piste Vidéo 1", "kind": "video"}


@pytest.fixture
def audio_track_data():
    """Données d'une piste audio standard."""
    return {"name": "Piste Audio 1", "kind": "audio"}


@pytest.fixture
def custom_icon_track_data():
    """Données d'une piste avec une icône explicite."""
    return {"name": "Sous-titres", "kind": "video", "icon": "text-align-left"}


@pytest.fixture
def video_header(qtbot, video_track_data):
    """Fixture créant un TrackHeader vidéo géré par qtbot."""
    header = TrackHeader(video_track_data, height=48)
    qtbot.addWidget(header)
    return header


@pytest.fixture
def audio_header(qtbot, audio_track_data):
    """Fixture créant un TrackHeader audio géré par qtbot."""
    header = TrackHeader(audio_track_data, height=36)
    qtbot.addWidget(header)
    return header


# ---------------------------------------------------------------------------
# Tests : Initialisation et Propriétés
# ---------------------------------------------------------------------------


def test_initial_properties(video_header, video_track_data):
    """Vérifie l'initialisation générale du widget (hauteur, objectName, layout, nom)."""
    assert video_header.objectName() == "trackHeader"
    assert video_header.height() == 48

    # Vérification des marges et espacements du layout
    layout = video_header.layout()
    assert layout is not None
    assert layout.contentsMargins().left() == 10
    assert layout.contentsMargins().right() == 6
    # 4 px : assez de place pour « Vidéo 2 » quand la corbeille remplace l'icône
    assert layout.spacing() == 4

    # Vérification du label affichant le nom de la piste
    name_label = video_header.findChild(QLabel, "trackName")
    assert name_label is not None
    assert name_label.text() == video_track_data["name"]


def test_custom_icon_used_when_provided(qtbot, custom_icon_track_data):
    """Vérifie que la création réussit sans erreur avec une icône personnalisée."""
    header = TrackHeader(custom_icon_track_data, height=40)
    qtbot.addWidget(header)
    assert header.findChild(QLabel, "trackName").text() == "Sous-titres"


# ---------------------------------------------------------------------------
# Tests : Boutons (Visibilité / Mute et Verrou)
# ---------------------------------------------------------------------------


def test_video_track_buttons_config(video_header):
    """Vérifie la configuration des boutons pour une piste vidéo."""
    vis_button = video_header.visibility_button
    lock_button = video_header.lock_button

    # Bouton de visibilité vidéo
    assert vis_button.objectName() == "trackButton"
    assert vis_button.isCheckable()
    assert not vis_button.isChecked()
    assert vis_button.toolTip() == "Masquer la piste"
    assert vis_button.size() == QSize(24, 24)
    assert vis_button.iconSize() == QSize(16, 16)
    assert not vis_button.icon().isNull()

    # Bouton de verrouillage
    assert lock_button.objectName() == "trackButton"
    assert lock_button.isCheckable()
    assert not lock_button.isChecked()
    assert lock_button.toolTip() == "Verrouiller la piste"
    assert lock_button.size() == QSize(24, 24)
    assert lock_button.iconSize() == QSize(16, 16)
    assert not lock_button.icon().isNull()


def test_audio_track_buttons_config(audio_header):
    """Vérifie que la piste audio adapte le tooltip du bouton de coupure du son."""
    vis_button = audio_header.visibility_button
    assert vis_button.toolTip() == "Couper la piste"


# ---------------------------------------------------------------------------
# Tests : Interactions et Changement d'icônes au clic
# ---------------------------------------------------------------------------


def test_visibility_button_toggle(video_header, qtbot):
    """Vérifie que le clic sur le bouton de visibilité bascule son état sans erreur."""
    button = video_header.visibility_button

    with qtbot.waitSignal(button.toggled, timeout=1000) as blocker:
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)

    assert button.isChecked()
    assert blocker.args == [True]
    assert not button.icon().isNull()

    # Second clic : rétablissement de l'état initial
    with qtbot.waitSignal(button.toggled, timeout=1000) as blocker:
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)

    assert not button.isChecked()
    assert blocker.args == [False]
    assert not button.icon().isNull()


def test_lock_button_toggle(video_header, qtbot):
    """Vérifie que le clic sur le bouton de verrouillage bascule son état sans erreur."""
    button = video_header.lock_button

    with qtbot.waitSignal(button.toggled, timeout=1000) as blocker:
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)

    assert button.isChecked()
    assert blocker.args == [True]
    assert not button.icon().isNull()

    # Déverrouillage
    with qtbot.waitSignal(button.toggled, timeout=1000) as blocker:
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)

    assert not button.isChecked()
    assert blocker.args == [False]
    assert not button.icon().isNull()


# ---------------------------------------------------------------------------
# Tests : Affichage & Rendu
# ---------------------------------------------------------------------------


def test_paint_event_does_not_crash(video_header, qtbot):
    """Vérifie que le header s'affiche et se repeint sans exception."""
    video_header.show()
    qtbot.waitExposed(video_header)
    video_header.repaint()


def hover(header, inside: bool):
    if inside:
        header.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    else:
        header.leaveEvent(QEvent(QEvent.Type.Leave))


def test_trash_appears_on_hover(qtbot, video_track_data):
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    header.show()
    assert header.delete_button.isHidden()
    hover(header, True)
    assert not header.delete_button.isHidden()
    assert header.kind_icon.isHidden()
    with qtbot.waitSignal(header.delete_requested):
        header.delete_button.click()
    hover(header, False)
    assert header.delete_button.isHidden()
    assert not header.kind_icon.isHidden()


def test_kept_track_has_no_trash_and_explains_why(qtbot, video_track_data, qapp):
    video_track_data["delete_problem"] = "Clipso a besoin d'au moins une piste vidéo."
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    hover(header, True)
    assert header.delete_button.isHidden()
    delete, reason = header.context_menu().actions()
    assert not delete.isEnabled()
    assert reason.text() == "Clipso a besoin d'au moins une piste vidéo."


def test_context_menu_deletes(qtbot, video_track_data):
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    (delete,) = header.context_menu().actions()
    assert delete.text() == "Supprimer la piste" and delete.isEnabled()
    with qtbot.waitSignal(header.delete_requested):
        delete.trigger()


def test_locking_hides_the_trash(qtbot, video_track_data):
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    header.show()
    hover(header, True)
    header.set_delete_problem("La piste est verrouillée.")
    assert header.delete_button.isHidden()
    hover(header, True)
    assert header.delete_button.isHidden()
    header.set_delete_problem(None)
    hover(header, True)
    assert not header.delete_button.isHidden()


def test_long_name_leaves_room_for_buttons(qtbot, video_track_data):
    video_track_data["name"] = "Vidéo 2"
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    header.setFixedWidth(150)
    header.show()
    hover(header, True)
    qtbot.wait(10)
    for button in (header.visibility_button, header.lock_button, header.delete_button):
        assert button.geometry().right() <= header.width(), button.toolTip()
    # la corbeille remplace l'icône du type : un nom habituel reste entier au survol
    assert header.kind_icon.isHidden()
    assert header.findChild(QLabel, "trackName").text() == "Vidéo 2"


def test_very_long_name_is_shortened(qtbot, video_track_data):
    video_track_data["name"] = "Une piste au nom vraiment très long"
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    header.setFixedWidth(150)
    header.show()
    qtbot.wait(10)
    name = header.findChild(QLabel, "trackName")
    # raccourci proprement plutôt que coupé net ; le nom complet reste au survol
    assert name.text().startswith("Une") and name.text().endswith("…")
    assert name.toolTip() == "Une piste au nom vraiment très long"


def test_click_selects(qtbot, video_track_data):
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    assert header.property("selected") is False
    with qtbot.waitSignal(header.clicked):
        qtbot.mouseClick(header, Qt.MouseButton.LeftButton, pos=QPointF(60, 25).toPoint())
    header.set_selected(True)
    assert header.property("selected") is True


def test_buttons_do_not_select(qtbot, video_track_data):
    header = TrackHeader(video_track_data, 50)
    qtbot.addWidget(header)
    header.show()
    with qtbot.assertNotEmitted(header.clicked):
        qtbot.mouseClick(header.lock_button, Qt.MouseButton.LeftButton)

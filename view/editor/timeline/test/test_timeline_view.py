import pytest
from PyQt6.QtCore import QPoint, Qt

from view.editor.timeline.timeline_view import RULER_HEIGHT, TimelineView

# Adapter l'import selon l'arborescence de votre projet
from view.theme import GREEN

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_tracks():
    """Jeu de données représentatif de pistes (vidéo, audio, texte/overlay)."""
    return [
        {
            "name": "Piste Vidéo",
            "kind": "video",
            "clips": [
                {"name": "intro.mp4", "kind": "video", "start": 0.0, "duration": 5.0, "color": "#3498DB"},
                {"name": "outro.mp4", "kind": "video", "start": 6.0, "duration": 4.0, "color": "#2ECC71"},
            ],
        },
        {
            "name": "Piste Audio",
            "kind": "audio",
            "clips": [
                {"name": "musique.mp3", "kind": "audio", "start": 0.0, "duration": 10.0},
            ],
        },
        {
            "name": "Sous-titres",
            "kind": "overlay",
            "clips": [
                {"name": "Titre", "kind": "text", "start": 1.0, "duration": 3.0, "text": "Bienvenue"},
            ],
        },
    ]


@pytest.fixture
def timeline(qtbot, sample_tracks):
    """Fixture créant une TimelineView initialisée et dimensionnée."""
    widget = TimelineView()
    qtbot.addWidget(widget)
    widget.resize(800, 300)
    widget.set_tracks(sample_tracks, duration=10.0)
    return widget


# ---------------------------------------------------------------------------
# Tests : État initial et Configuration
# ---------------------------------------------------------------------------


def test_initial_state(qtbot):
    """Vérifie les valeurs par défaut d'une timeline vide."""
    view = TimelineView()
    qtbot.addWidget(view)

    assert view.tracks == []
    assert view.duration == 0.0
    assert view.position == 0.0
    assert view.selected is None
    assert view.zoom == 1.0
    assert view.offset == 0
    assert not view._dragging_playhead
    assert view.minimumHeight() >= RULER_HEIGHT + 3 * 42


def test_set_tracks_emits_content_width_changed(qtbot, sample_tracks):
    """Vérifie que set_tracks met à jour les données et émet le signal content_width_changed."""
    view = TimelineView()
    qtbot.addWidget(view)
    view.resize(800, 300)

    with qtbot.waitSignal(view.content_width_changed, timeout=1000) as blocker:
        view.set_tracks(sample_tracks, duration=15.0)

    assert view.tracks == sample_tracks
    assert view.duration == 15.0
    assert blocker.args[0] == view.content_width()


# ---------------------------------------------------------------------------
# Tests : Tête de lecture et Bornes de Position
# ---------------------------------------------------------------------------


def test_set_position_clamps_within_bounds(timeline):
    """Vérifie que la position reste obligatoirement comprise entre 0 et duration."""
    timeline.set_position(5.0)
    assert timeline.position == 5.0

    # Dépassement vers le bas
    timeline.set_position(-3.0)
    assert timeline.position == 0.0

    # Dépassement vers le haut
    timeline.set_position(25.0)
    assert timeline.position == 10.0


# ---------------------------------------------------------------------------
# Tests : Conversions Coordonnées <-> Temps
# ---------------------------------------------------------------------------


def test_time_and_pixel_conversions(timeline):
    """Vérifie la réciprocité des méthodes x_for et seconds_for."""
    for sec in (0.0, 2.5, 7.0, 10.0):
        x = timeline.x_for(sec)
        calculated_sec = timeline.seconds_for(x)
        assert calculated_sec == pytest.approx(sec, rel=1e-5)


def test_zoom_and_offset_impact(timeline, qtbot):
    """Vérifie l'impact du zoom et de l'offset sur les positions et la largeur totale."""
    initial_x = timeline.x_for(5.0)

    # Déplacement via offset
    timeline.set_offset(50)
    assert timeline.offset == 50
    assert timeline.x_for(5.0) == initial_x - 50

    # Zoom
    with qtbot.waitSignal(timeline.content_width_changed, timeout=1000):
        timeline.set_zoom(2.0)
    assert timeline.zoom == 2.0


# ---------------------------------------------------------------------------
# Tests : Recherche et Sélection de Clips
# ---------------------------------------------------------------------------


def test_clips_at_timestamp(timeline):
    """Vérifie la recherche des clips actifs à un instant T."""
    # À 2.0s : intro.mp4 (vidéo), musique.mp3 (audio) et Titre (overlay) sont actifs
    clips_at_2 = timeline.clips_at(2.0)
    clip_names = [clip["name"] for _, clip in clips_at_2]
    assert len(clips_at_2) == 3
    assert set(clip_names) == {"intro.mp4", "musique.mp3", "Titre"}

    # À 5.5s : seul musique.mp3 est actif (entre intro et outro)
    clips_at_5_5 = timeline.clips_at(5.5)
    assert len(clips_at_5_5) == 1
    assert clips_at_5_5[0][1]["name"] == "musique.mp3"

    # En dehors de la timeline
    assert timeline.clips_at(15.0) == []


def test_select_clip_emits_signal(timeline, sample_tracks, qtbot):
    """Vérifie que la méthode select met à jour l'élément sélectionné et émet le signal."""
    target_track = sample_tracks[0]
    target_clip = target_track["clips"][0]

    with qtbot.waitSignal(timeline.clip_selected, timeout=1000) as blocker:
        timeline.select(target_track, target_clip)

    assert timeline.selected is target_clip
    assert blocker.args == [target_track, target_clip]


# ---------------------------------------------------------------------------
# Tests : Interactions Souris
# ---------------------------------------------------------------------------


def test_click_on_ruler_moves_playhead(timeline, qtbot):
    """Vérifie qu'un clic dans la règle déplace la tête de lecture et émet position_changed."""
    # Hauteur de la règle < RULER_HEIGHT (28px)
    target_x = 200
    expected_seconds = timeline.seconds_for(target_x)

    with qtbot.waitSignal(timeline.position_changed, timeout=1000) as blocker:
        qtbot.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=QPoint(target_x, 10))

    assert timeline.position == pytest.approx(expected_seconds, rel=1e-3)
    assert blocker.args[0] == pytest.approx(expected_seconds, rel=1e-3)


def test_click_on_clip_selects_it(timeline, sample_tracks, qtbot):
    """Vérifie qu'un clic sur un clip sélectionne le clip et émet clip_selected."""
    target_track, row = next(timeline.track_rects())
    target_clip = target_track["clips"][0]
    clip_rect = timeline.clip_rect(target_clip, row)

    # Clic au centre du clip
    click_pos = clip_rect.center().toPoint()
    with qtbot.waitSignal(timeline.clip_selected, timeout=1000) as blocker:
        qtbot.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=click_pos)

    assert timeline.selected is target_clip
    assert blocker.args == [target_track, target_clip]


def test_drag_playhead(timeline, qtbot):
    """Vérifie le suivi du curseur lors du glissement de la tête de lecture."""
    # Démarre le drag dans la règle
    qtbot.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(100, 10))
    assert timeline._dragging_playhead

    # Mouvement vers 250px
    qtbot.mouseMove(timeline, pos=QPoint(250, 10))
    expected_seconds = timeline.seconds_for(250)
    assert timeline.position == pytest.approx(expected_seconds, rel=1e-3)

    # Relâchement
    qtbot.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(250, 10))
    assert not timeline._dragging_playhead


# ---------------------------------------------------------------------------
# Tests : Rendu Graphique (paintEvent)
# ---------------------------------------------------------------------------


def test_paint_event_does_not_crash(timeline, sample_tracks, qtbot):
    """Vérifie que la timeline et tous ses types de clips (vidéo, audio, texte) se dessinent sans plantage."""
    timeline.show()
    qtbot.waitExposed(timeline)

    # Rendu initial
    timeline.repaint()

    # Rendu avec clip sélectionné (déclenche le contour vert de sélection)
    timeline.select(sample_tracks[0], sample_tracks[0]["clips"][0])
    timeline.repaint()

    # Rendu avec tête de lecture au milieu
    timeline.set_position(4.0)
    timeline.repaint()


def test_paint_effect_track(timeline, qtbot):
    effect = {"name": "Effet", "kind": "effect", "start": 1.0, "duration": 3.0, "text": "N&B · Fondu au noir"}
    timeline.set_tracks([{"name": "Effets", "kind": "effect", "clips": [effect]}], 10.0)
    timeline.show()
    qtbot.waitExposed(timeline)
    timeline.select(timeline.tracks[0], effect)
    timeline.repaint()


def drop(timeline, x, y, media_index=1, duration=0.5, kind="video"):
    from PyQt6.QtCore import QMimeData, QPointF
    from PyQt6.QtGui import QDropEvent

    from view.editor.media.media_tile import MEDIA_MIME_TYPE

    mime = QMimeData()
    mime.setData(MEDIA_MIME_TYPE, f"{media_index}:{duration}:{kind}".encode())
    event = QDropEvent(
        QPointF(x, y), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    timeline.dropEvent(event)


def test_drop_media_on_track(timeline, qtbot):
    rows = [row for _, row in timeline.track_rects()]
    # entre les deux clips de la piste vidéo (0-5 s et 6-10 s), il y a la place
    x = timeline.x_for(5.2)
    with qtbot.waitSignal(timeline.media_dropped) as blocker:
        drop(timeline, x, rows[0].center().y(), media_index=4)
    media_index, track_index, seconds = blocker.args
    assert (media_index, track_index) == (4, 0)
    assert seconds == pytest.approx(5.2, abs=0.1)


def test_drop_on_taken_place_goes_after(timeline, qtbot):
    rows = [row for _, row in timeline.track_rects()]
    with qtbot.waitSignal(timeline.media_dropped) as blocker:
        drop(timeline, timeline.x_for(3.0), rows[1].center().y(), duration=5)
    assert blocker.args[2] == pytest.approx(10.0)


def test_drop_after_last_clip_of_main_track_follows_it(timeline, qtbot):
    timeline.set_tracks(timeline.tracks, 30)
    rows = [row for _, row in timeline.track_rects()]
    with qtbot.waitSignal(timeline.media_dropped) as blocker:
        drop(timeline, timeline.x_for(20.0), rows[0].center().y(), duration=3)
    assert blocker.args[2] == pytest.approx(10.0)


def test_drag_shows_where_media_will_land(timeline):
    from PyQt6.QtCore import QMimeData, QPoint
    from PyQt6.QtGui import QDragMoveEvent

    from view.editor.media.media_tile import MEDIA_MIME_TYPE

    mime = QMimeData()
    mime.setData(MEDIA_MIME_TYPE, b"0:2:audio")
    row = list(timeline.track_rects())[1][1]
    event = QDragMoveEvent(
        QPoint(round(timeline.x_for(3.0)), round(row.center().y())),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    timeline.dragMoveEvent(event)
    assert timeline._drop_ghost == (1, 10.0, 2.0)
    timeline.dragLeaveEvent(None)
    assert timeline._drop_ghost is None


def test_drop_effect(timeline, qtbot):
    from PyQt6.QtCore import QMimeData, QPointF
    from PyQt6.QtGui import QDropEvent

    from view.editor.media.media_tile import EFFECT_MIME_TYPE

    mime = QMimeData()
    mime.setData(EFFECT_MIME_TYPE, b"vignette")
    row = list(timeline.track_rects())[2][1]
    event = QDropEvent(
        QPointF(timeline.x_for(2.0), row.center().y()),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    with qtbot.assertNotEmitted(timeline.media_dropped), qtbot.waitSignal(timeline.effect_dropped) as blocker:
        timeline.dropEvent(event)
    assert blocker.args[0] == "vignette"
    assert blocker.args[1] == pytest.approx(2.0, abs=0.1)


@pytest.mark.parametrize(("mime_type", "highlighted"), [("media", 1), ("effect", None)])
def test_drag_over_track_highlights_only_media(timeline, mime_type, highlighted):
    from PyQt6.QtCore import QMimeData, QPointF
    from PyQt6.QtGui import QDragMoveEvent

    from view.editor.media.media_tile import EFFECT_MIME_TYPE, MEDIA_MIME_TYPE

    mime = QMimeData()
    mime.setData(EFFECT_MIME_TYPE if mime_type == "effect" else MEDIA_MIME_TYPE, b"1:5:video")
    row = list(timeline.track_rects())[1][1]
    event = QDragMoveEvent(
        QPointF(50, row.center().y()).toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    timeline.dragMoveEvent(event)
    assert timeline._drop_track == highlighted
    assert event.isAccepted()


def test_drop_outside_tracks_is_ignored(timeline, qtbot):
    with qtbot.assertNotEmitted(timeline.media_dropped):
        drop(timeline, 50, 2)


def test_paint_thumbnails_and_peaks(timeline):
    from PyQt6.QtGui import QImage

    for track in timeline.tracks:
        for clip in track["clips"]:
            clip["thumbnail"] = QImage(16, 9, QImage.Format.Format_RGB888)
            clip["peaks"] = [0.5, 1.0, 0.2]
    timeline.repaint()
    timeline.grab()


def test_all_tracks_fit_in_height(timeline):
    tracks = [{"name": kind, "kind": kind, "clips": []} for kind in ("text", "overlay", "video", "audio")]
    timeline.set_tracks(tracks, 10)
    rows = [row for _, row in timeline.track_rects()]
    assert timeline.minimumHeight() >= rows[-1].bottom()


def clip_rects(timeline, track_index):
    track, row = list(timeline.track_rects())[track_index]
    return [timeline.clip_rect(clip, row) for clip in track["clips"]]


def drag(qtbot, timeline, start, end):
    qtbot.mousePress(timeline, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(timeline, pos=end)
    qtbot.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=end)


def test_drag_moves_clip(timeline, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    shift = round(2 * timeline.pixels_per_second())
    with qtbot.waitSignal(timeline.clip_moved) as blocker:
        drag(qtbot, timeline, center, center + QPoint(shift, 0))
    clip, track_index, start = blocker.args
    assert clip is timeline.tracks[0]["clips"][0]
    assert track_index == 0
    assert start == pytest.approx(2, abs=0.05)
    assert clip["start"] == 0.0


def test_drag_to_other_track(timeline, qtbot):
    center = clip_rects(timeline, 0)[1].center().toPoint()
    target = QPoint(center.x(), int(clip_rects(timeline, 2)[0].center().y()))
    with qtbot.waitSignal(timeline.clip_moved) as blocker:
        drag(qtbot, timeline, center, target)
    assert blocker.args[1] == 2
    assert blocker.args[2] == pytest.approx(6)


def test_drag_outside_tracks_keeps_track(timeline, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    with qtbot.waitSignal(timeline.clip_moved) as blocker:
        drag(qtbot, timeline, center, QPoint(center.x() + 100, 2))
    assert blocker.args[1] == 0


def test_drag_never_before_zero(timeline, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    with qtbot.waitSignal(timeline.clip_moved) as blocker:
        drag(qtbot, timeline, center, center - QPoint(150, 0))
    assert blocker.args[2] == 0


def test_click_does_not_move_clip(timeline, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    with qtbot.assertNotEmitted(timeline.clip_moved):
        drag(qtbot, timeline, center, center + QPoint(2, 0))


def test_drag_edges_trims_clip(timeline, qtbot):
    rect = clip_rects(timeline, 0)[1]
    y = int(rect.center().y())
    left, right = QPoint(int(rect.left()) + 2, y), QPoint(int(rect.right()) - 2, y)
    with qtbot.waitSignal(timeline.clip_trimmed) as blocker:
        drag(qtbot, timeline, left, left + QPoint(80, 0))
    clip, edge, seconds = blocker.args
    assert clip is timeline.tracks[0]["clips"][1]
    assert edge == "start"
    assert seconds == pytest.approx(6 + 80 / timeline.pixels_per_second())

    with qtbot.waitSignal(timeline.clip_trimmed) as blocker:
        drag(qtbot, timeline, right, right - QPoint(80, 0))
    assert blocker.args[1] == "end"
    assert blocker.args[2] == pytest.approx(10 - 80 / timeline.pixels_per_second())


def test_small_clip_can_still_be_moved(timeline, qtbot):
    timeline.tracks[0]["clips"][0]["duration"] = 0.2
    rect = clip_rects(timeline, 0)[0]
    center = rect.center().toPoint()
    with qtbot.waitSignal(timeline.clip_moved):
        drag(qtbot, timeline, center, center + QPoint(60, 0))


def test_locked_track_is_not_dragged(timeline, qtbot):
    timeline.tracks[0]["locked"] = True
    center = clip_rects(timeline, 0)[0].center().toPoint()
    with qtbot.assertNotEmitted(timeline.clip_moved):
        drag(qtbot, timeline, center, center + QPoint(80, 0))
    assert timeline.selected is timeline.tracks[0]["clips"][0]


def test_dragged_clip_follows_mouse(timeline, qtbot):
    track, row = next(timeline.track_rects())
    clip = track["clips"][0]
    before = timeline.clip_rect(clip, row)
    center = before.center().toPoint()
    qtbot.mousePress(timeline, Qt.MouseButton.LeftButton, pos=center)
    qtbot.mouseMove(timeline, pos=center + QPoint(50, 0))
    timeline.grab()
    moved = timeline.clip_rect(timeline.dragged_clip(), row)
    assert moved.left() == pytest.approx(before.left() + 50)
    assert moved.width() == pytest.approx(before.width())
    qtbot.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=center)
    assert timeline.dragged_clip() is None


def test_trimmed_clip_follows_mouse(timeline, qtbot):
    track, row = next(timeline.track_rects())
    rect = timeline.clip_rect(track["clips"][0], row)
    edge = QPoint(int(rect.right()) - 2, int(rect.center().y()))
    qtbot.mousePress(timeline, Qt.MouseButton.LeftButton, pos=edge)
    qtbot.mouseMove(timeline, pos=edge - QPoint(50, 0))
    timeline.grab()
    trimmed = timeline.clip_rect(timeline.dragged_clip(), row)
    assert trimmed.left() == pytest.approx(rect.left())
    assert trimmed.right() == pytest.approx(rect.right() - 50)


def test_new_tracks_cancel_drag(timeline, sample_tracks, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    qtbot.mousePress(timeline, Qt.MouseButton.LeftButton, pos=center)
    timeline.set_tracks(sample_tracks, 10)
    with qtbot.assertNotEmitted(timeline.clip_moved):
        qtbot.mouseMove(timeline, pos=center + QPoint(80, 0))
        qtbot.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=center + QPoint(80, 0))


def test_right_click_does_not_drag(timeline, qtbot):
    center = clip_rects(timeline, 0)[0].center().toPoint()
    qtbot.mousePress(timeline, Qt.MouseButton.RightButton, pos=center)
    assert timeline.selected is timeline.tracks[0]["clips"][0]
    with qtbot.assertNotEmitted(timeline.clip_moved):
        qtbot.mouseMove(timeline, pos=center + QPoint(80, 0))
        qtbot.mouseRelease(timeline, Qt.MouseButton.RightButton, pos=center + QPoint(80, 0))


def test_cursor_shows_edges(timeline, qtbot):
    with qtbot.waitExposed(timeline):
        timeline.show()
    rect = clip_rects(timeline, 0)[0]
    y = int(rect.center().y())
    qtbot.mouseMove(timeline, pos=QPoint(int(rect.right()) - 2, y))
    assert timeline.cursor().shape() == Qt.CursorShape.SizeHorCursor
    qtbot.mouseMove(timeline, pos=rect.center().toPoint())
    assert timeline.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_clear_selection(timeline, sample_tracks):
    timeline.select(sample_tracks[0], sample_tracks[0]["clips"][0])
    timeline.clear_selection()
    assert timeline.selected is None


@pytest.fixture
def marked(timeline, sample_tracks):
    # intro.mp4 commence à 0 s : changement de plan 2 s après son début, images clés toutes les secondes
    intro = sample_tracks[0]["clips"][0]
    intro["scenes"] = [2.0]
    intro["keyframes"] = [1.0, 2.0, 3.0, 4.0]
    timeline.set_tracks(sample_tracks, duration=10.0)
    return timeline


def scene_point(timeline, seconds):
    track, row = list(timeline.track_rects())[0]
    rect = timeline.clip_rect(track["clips"][0], row)
    return timeline._scene_mark_rect(rect, seconds).center()


def test_scene_mark_under_mouse(marked):
    assert marked.scene_at(scene_point(marked, 2.0)) == pytest.approx(2.0)
    assert marked.scene_at(scene_point(marked, 3.5)) is None


def test_click_on_scene_mark_moves_playhead(marked, qtbot):
    with qtbot.waitSignal(marked.position_changed) as blocker:
        qtbot.mouseClick(marked, Qt.MouseButton.LeftButton, pos=scene_point(marked, 2.0).toPoint())
    assert blocker.args[0] == pytest.approx(2.0, abs=0.05)
    assert marked.selected is None


def test_hidden_keyframes_cannot_be_clicked(marked):
    marked.set_show_keyframes(False)
    assert marked.scene_at(scene_point(marked, 2.0)) is None


def test_paint_keyframes(marked):
    # le losange vert est dessiné à l'endroit du changement de plan
    point = scene_point(marked, 2.0).toPoint()
    assert marked.grab().toImage().pixelColor(point).name() == GREEN.lower()
    marked.set_show_keyframes(False)
    assert marked.grab().toImage().pixelColor(point).name() != GREEN.lower()


@pytest.fixture
def layers(timeline):
    """Vidéo 2 vide au-dessus de Vidéo 1, occupée de 0 à 10 s."""
    video = {"name": "a.mp4", "kind": "video", "start": 0.0, "duration": 10.0, "color": "#3498DB"}
    timeline.set_tracks(
        [{"name": "Vidéo 2", "kind": "overlay", "clips": []}, {"name": "Vidéo 1", "kind": "video", "clips": [video]}],
        20,
    )
    return [row.center().y() for _, row in timeline.track_rects()]


@pytest.mark.parametrize("row", [0, 1])
def test_image_lands_above_video_under_the_mouse(timeline, qtbot, layers, row):
    with qtbot.waitSignal(timeline.media_dropped) as blocker:
        drop(timeline, timeline.x_for(4.0), layers[row], duration=3, kind="image")
    assert blocker.args[1] == 0
    assert blocker.args[2] == pytest.approx(4.0, abs=0.1)


def test_video_on_main_track_still_follows(timeline, qtbot, layers):
    with qtbot.waitSignal(timeline.media_dropped) as blocker:
        drop(timeline, timeline.x_for(4.0), layers[1], duration=3)
    assert blocker.args[1:] == [1, 10.0]

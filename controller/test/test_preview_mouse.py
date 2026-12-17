"""Déplacer et agrandir une image ou un texte à la souris dans l'aperçu."""

import pytest
from PyQt6.QtCore import QPoint, Qt

from controller.test.conftest import import_files

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def view(window):
    video_view = window.editor_page.previewPanel.videoView
    video_view.resize(640, 360)
    return video_view


@pytest.fixture
def image(controller, media_files, qtbot, view):
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)
    clip = controller.project.tracks[0].clips[0]
    # 40 × 20 pixels au départ : on l'agrandit pour avoir la place de l'attraper
    clip.image.scale = 100
    clip.media.width, clip.media.height = 960, 540
    return clip


def drag(qtbot, view, start, end):
    qtbot.mousePress(view, LEFT, pos=start)
    middle = QPoint((start.x() + end.x()) // 2, (start.y() + end.y()) // 2)
    for pos in (middle, end):
        qtbot.mouseMove(view, pos=pos)
    qtbot.mouseRelease(view, LEFT, pos=end)


def center_of(view):
    return view.selection_rect().center().toPoint()


def test_click_selects_then_drag_moves_image(controller, window, view, image, qtbot):
    assert controller.selected_clip is None
    middle = view.frame_rect().center().toPoint()
    drag(qtbot, view, middle, middle + QPoint(round(view.frame_rect().width() / 10), 0))
    assert controller.selected_clip is image
    assert image.image.x == pytest.approx(60, abs=0.5)
    assert image.image.y == pytest.approx(50, abs=0.5)
    # l'onglet Image suit
    assert window.editor_page.propertiesPanel.imagePage.imageXFieldSpin.value() == image.image.x


def test_corner_resizes_image(controller, view, image, qtbot):
    qtbot.mouseClick(view, LEFT, pos=view.frame_rect().center().toPoint())
    rect = view.selection_rect()
    corner, half = rect.bottomRight().toPoint(), QPoint(round(rect.width() / 2), round(rect.height() / 2))
    drag(qtbot, view, corner, corner - half / 2)
    assert image.image.scale == pytest.approx(50, abs=3)
    assert (image.image.x, image.image.y) == (50, 50)


def test_whole_drag_is_one_undo(controller, view, image, qtbot):
    middle = view.frame_rect().center().toPoint()
    before = len(controller.undo_stack)
    qtbot.mouseClick(view, LEFT, pos=middle)
    assert len(controller.undo_stack) == before
    drag(qtbot, view, middle, middle + QPoint(60, 30))
    assert len(controller.undo_stack) == before + 1
    controller.undo()
    assert controller.project.tracks[0].clips[0].image.x == 50


def test_image_stays_reachable(controller, view, image, qtbot):
    middle = view.frame_rect().center().toPoint()
    drag(qtbot, view, middle, middle + QPoint(5000, 5000))
    assert (image.image.x, image.image.y) == (100, 100)


def test_locked_track_does_not_move(controller, view, image, qtbot):
    middle = view.frame_rect().center().toPoint()
    qtbot.mouseClick(view, LEFT, pos=middle)
    controller.set_track_locked(0, True)
    drag(qtbot, view, middle, middle + QPoint(60, 0))
    assert image.image.x == 50


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_text_moves_and_grows_around_its_center(controller, window, view, qtbot, align):
    controller.new_project()
    controller.add_text()
    clip = controller.selected_clip
    clip.text_style.align = align
    controller.update_selection_box()
    start = center_of(view)
    target = start + QPoint(20, -100)
    drag(qtbot, view, start, target)
    assert (center_of(view) - target).manhattanLength() <= 3

    size = clip.text_style.size
    corner = view.selection_rect().topRight().toPoint()
    drag(qtbot, view, corner, corner + (corner - center_of(view)) / 2)
    assert clip.text_style.size > size * 1.3
    assert (center_of(view) - target).manhattanLength() <= 4
    assert window.editor_page.propertiesPanel.textPage.textSizeSlider.value() == clip.text_style.size


def test_fullscreen_closes_on_double_click(window, image, qtbot):
    panel = window.editor_page.previewPanel
    panel.open_fullscreen()
    fullscreen = panel.fullscreen
    target = fullscreen.childAt(fullscreen.rect().center()) or fullscreen
    qtbot.mouseDClick(target, LEFT)
    assert panel.fullscreen is None


def test_new_text_is_visible(controller, window, view):
    controller.new_project()
    controller.add_text()
    assert window.editor_page.timeline.position == 0.5
    assert view.selection_rect() is not None

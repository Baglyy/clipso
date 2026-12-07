import pytest
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QLabel, QToolButton

from view.home.recent_project_item import RecentProjectItem


@pytest.fixture
def item(qtbot):
    widget = RecentProjectItem("Vacances", "Modifié hier", "02:15", "#468A57")
    qtbot.addWidget(widget)
    return widget


def test_texts(item):
    assert item.findChild(QLabel, "projectTitle").text() == "Vacances"
    assert item.findChild(QLabel, "projectMeta").text() == "Modifié hier"
    assert item.findChild(QLabel, "projectDuration").text() == "02:15"


def test_thumbnail_uses_project_color(item):
    assert "#468A57" in item.findChild(QLabel, "projectThumbnail").styleSheet()


def test_hand_cursor_and_fixed_height(item):
    assert item.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert item.height() == 92


@pytest.mark.parametrize(
    ("name", "tooltip"),
    [("projectMoreButton", "Plus d'actions"), ("projectOpenButton", "Ouvrir")],
)
def test_buttons(item, name, tooltip):
    button = item.findChild(QToolButton, name)
    assert not button.icon().isNull()
    assert button.toolTip() == tooltip


def test_open_button_emits_open(qtbot, item):
    with qtbot.waitSignal(item.open_requested), qtbot.assertNotEmitted(item.more_requested):
        qtbot.mouseClick(item.findChild(QToolButton, "projectOpenButton"), Qt.MouseButton.LeftButton)


def test_more_button_emits_more_only(qtbot, item):
    # le clic sur « … » ne doit pas aussi ouvrir le projet
    with qtbot.waitSignal(item.more_requested), qtbot.assertNotEmitted(item.open_requested):
        qtbot.mouseClick(item.findChild(QToolButton, "projectMoreButton"), Qt.MouseButton.LeftButton)


def test_click_on_row_opens_project(qtbot, item):
    with qtbot.waitSignal(item.open_requested):
        qtbot.mouseClick(item, Qt.MouseButton.LeftButton)


def test_right_click_does_not_open(qtbot, item):
    with qtbot.assertNotEmitted(item.open_requested):
        qtbot.mouseClick(item, Qt.MouseButton.RightButton)


def test_without_image_keeps_color(item):
    assert item.findChild(QLabel, "projectThumbnail").pixmap().isNull()


def test_image_fills_rounded_thumbnail(qtbot):
    image = QImage(160, 90, QImage.Format.Format_RGB888)
    image.fill(QColor("red"))
    widget = RecentProjectItem("Vacances", "Modifié hier", "02:15", "#468A57", image)
    qtbot.addWidget(widget)
    pixmap = widget.findChild(QLabel, "projectThumbnail").pixmap()
    assert pixmap.deviceIndependentSize().toSize() == QSize(132, 74)
    thumbnail = pixmap.toImage()
    assert thumbnail.pixelColor(thumbnail.width() // 2, thumbnail.height() // 2).red() == 255
    # coin arrondi : transparent
    assert thumbnail.pixelColor(0, 0).alpha() == 0
    # la durée reste affichée par-dessus
    assert widget.findChild(QLabel, "projectDuration").text() == "02:15"


def test_null_image_is_ignored(qtbot):
    widget = RecentProjectItem("Vacances", "Modifié hier", "02:15", "#468A57", QImage())
    qtbot.addWidget(widget)
    assert widget.findChild(QLabel, "projectThumbnail").pixmap().isNull()

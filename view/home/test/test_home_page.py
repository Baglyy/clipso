import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QLabel

from view.home.home_page import HomePage, _format_pixmap
from view.home.recent_project_item import RecentProjectItem


@pytest.fixture
def page(qtbot):
    widget = HomePage()
    qtbot.addWidget(widget)
    return widget


def test_images_loaded(page):
    assert not page.logoLabel.pixmap().isNull()
    assert not page.mascotLabel.pixmap().isNull()
    assert not page.newProjectIconLabel.pixmap().isNull()


def test_buttons_have_icon_and_hand_cursor(page):
    buttons = (
        page.helpButton,
        page.settingsButton,
        page.createProjectButton,
        page.openProjectButton,
        page.importMediaButton,
    )
    for button in buttons:
        assert not button.icon().isNull(), button.objectName()
        assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor, button.objectName()


def test_create_button_icon_on_the_right(page):
    assert page.createProjectButton.layoutDirection() == Qt.LayoutDirection.RightToLeft


def test_search_has_magnifying_glass(page):
    assert len(page.searchProjectEdit.actions()) == 1


@pytest.mark.parametrize(
    ("button_name", "title", "subtitle"),
    [
        ("formatLandscapeButton", "Paysage", "16:9 · YouTube"),
        ("formatVerticalButton", "Vertical", "9:16 · Réseaux"),
        ("formatSquareButton", "Carré", "1:1 · Publication"),
    ],
)
def test_format_button_content(page, button_name, title, subtitle):
    button = getattr(page, button_name)
    shape = button.findChild(QLabel, "formatShape")
    assert not shape.pixmap().isNull()
    assert button.findChild(QLabel, "formatTitle").text() == title
    assert button.findChild(QLabel, "formatSubtitle").text() == subtitle
    assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor


def test_format_labels_let_clicks_through(page):
    # sinon un clic sur le texte ne cocherait pas le bouton
    for label in page.formatSquareButton.findChildren(QLabel):
        assert label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_only_one_format_checked(qtbot, page):
    assert page.formatLandscapeButton.isChecked()
    qtbot.mouseClick(page.formatVerticalButton, Qt.MouseButton.LeftButton)
    assert page.formatVerticalButton.isChecked()
    assert not page.formatLandscapeButton.isChecked()
    assert not page.formatSquareButton.isChecked()


@pytest.mark.parametrize(("width", "height"), [(70, 38), (32, 56), (46, 46)])
def test_format_pixmap(width, height):
    image = _format_pixmap(width, height).toImage()
    left = (76 - width) // 2
    assert (image.width(), image.height()) == (76, 60)
    assert image.pixelColor(left, 30).alpha() > 0  # bord gauche du rectangle
    assert image.pixelColor(38, 30).alpha() == 0  # intérieur vide
    assert image.pixelColor(0, 0).alpha() == 0


def test_add_recent_project_keeps_spacer_last(page):
    layout = page.recentProjectsLayout
    first = page.add_recent_project("Vacances", "Modifié hier", "02:15", "#468A57")
    second = page.add_recent_project("Anniversaire", "Modifié il y a 3 jours", "00:58", "#9A5C7A")

    # le message « Aucun projet récent » reste au-dessus des lignes
    assert layout.indexOf(page.recentEmptyLabel) == 0
    assert layout.indexOf(second) == layout.indexOf(first) + 1
    assert layout.itemAt(layout.count() - 1).spacerItem() is not None


def recent(title, path):
    return {"path": path, "title": title, "meta": "16:9 · modifié hier", "duration": "00:12", "color": "#468A57"}


def test_recent_projects_empty_state(page):
    assert page.recentEmptyLabel.isVisibleTo(page)
    assert "Aucun projet récent" in page.recentEmptyLabel.text()


def test_set_recent_projects_replaces_list(page):
    page.set_recent_projects([recent("Vacances", "/a.json"), recent("Mariage", "/b.json")])
    page.set_recent_projects([recent("Anniversaire", "/c.json")])
    # les anciennes lignes disparaissent tout de suite, sans attendre que Qt les supprime
    shown = page.recentProjectsContainer.findChildren(RecentProjectItem)
    assert [item for item in shown if item.isVisibleTo(page)] == [page.recent_items[0][1]]
    assert page.recentProjectsLayout.count() == 3  # message vide, ligne, espace du bas
    titles = [item.findChild(QLabel, "projectTitle").text() for _, item in page.recent_items]
    assert titles == ["Anniversaire"]
    assert not page.recentEmptyLabel.isVisibleTo(page)


def test_recent_project_signals(page, qtbot):
    page.set_recent_projects([recent("Vacances", "/a.json")])
    item = page.recent_items[0][1]
    with qtbot.waitSignal(page.recent_opened) as opened:
        qtbot.mouseClick(item, Qt.MouseButton.LeftButton)
    assert opened.args == ["/a.json"]
    with qtbot.waitSignal(page.recent_removed) as removed:
        item.more_menu.actions()[0].trigger()
    assert removed.args == ["/a.json"]


def test_search_filters_recent_projects(page):
    page.set_recent_projects([recent("Vacances à Biarritz", "/a.json"), recent("Mariage", "/b.json")])
    page.searchProjectEdit.setText("BIARR")
    assert [item.isVisibleTo(page) for _, item in page.recent_items] == [True, False]
    page.searchProjectEdit.setText("zzz")
    assert page.recentEmptyLabel.isVisibleTo(page)
    assert "zzz" in page.recentEmptyLabel.text()
    page.searchProjectEdit.clear()
    assert all(item.isVisibleTo(page) for _, item in page.recent_items)


def test_recent_project_image_is_shown(page):
    image = QImage(16, 9, QImage.Format.Format_RGB888)
    page.set_recent_projects([recent("Vacances", "/a.json") | {"image": image}])
    assert not page.recent_items[0][1].findChild(QLabel, "projectThumbnail").pixmap().isNull()

import pytest
from PyQt6.QtCore import Qt

from view.editor.properties.text_page import FONTS, TextPage


@pytest.fixture
def page(qtbot):
    widget = TextPage()
    qtbot.addWidget(widget)
    return widget


def test_size_label_follows_slider(page):
    page.textSizeSlider.setValue(120)
    assert page.textSizeValue.text() == "120 px"


def test_fonts(page):
    assert [page.fontCombo.itemText(i) for i in range(page.fontCombo.count())] == FONTS


@pytest.mark.parametrize(
    ("button_name", "color"),
    [
        ("colorWhiteButton", "#FFFFFF"),
        ("colorBlackButton", "#2B2A28"),
        ("colorYellowButton", "#F2C24B"),
        ("colorOrangeButton", "#EC8866"),
        ("colorBlueButton", "#7DB2E0"),
        ("colorGreenButton", "#94CF8E"),
    ],
)
def test_swatch_painted(page, button_name, color):
    button = getattr(page, button_name)
    assert f"background: {color}" in button.styleSheet()
    assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor


def test_white_swatch_has_visible_border(page):
    # une bordure blanche sur fond clair ne se verrait pas
    assert "border: 2px solid #D6D2C9" in page.colorWhiteButton.styleSheet()


def test_align_buttons_have_icon_and_hand_cursor(page):
    for button in (page.alignLeftButton, page.alignCenterButton, page.alignRightButton):
        assert not button.icon().isNull(), button.objectName()
        assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor, button.objectName()


TEXT_VALUES = {
    "text": "Bonjour",
    "font": "Nunito",
    "size": 120,
    "color": "#F2C24B",
    "align": "left",
    "animation": "zoom",
    "shift_x": 12.5,
    "shift_y": -30.0,
}


def test_set_values_then_values(page):
    page.set_values(TEXT_VALUES)
    assert page.values() == TEXT_VALUES


def test_set_values_does_not_emit_changed(page, qtbot):
    with qtbot.assertNotEmitted(page.changed):
        page.set_values(TEXT_VALUES)


def test_user_changes_emit_changed(page, qtbot):
    with qtbot.waitSignal(page.changed):
        page.textSizeSlider.setValue(30)
    with qtbot.waitSignal(page.changed):
        qtbot.mouseClick(page.alignRightButton, Qt.MouseButton.LeftButton)
    with qtbot.waitSignal(page.changed):
        qtbot.keyClicks(page.textContentEdit, "a")
    assert page.values()["align"] == "right"


def test_align_button_puts_text_back_in_place(page, qtbot):
    page.set_values(TEXT_VALUES)
    with qtbot.waitSignal(page.changed):
        page.alignRightButton.click()
    assert (page.values()["align"], page.values()["shift_x"], page.values()["shift_y"]) == ("right", 0, -30)

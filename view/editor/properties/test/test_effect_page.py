import pytest

from view.editor.properties.effect_page import EffectPage


@pytest.fixture
def page(qtbot):
    widget = EffectPage()
    qtbot.addWidget(widget)
    return widget


def test_labels_follow_sliders(page):
    page.fadeInSlider.setValue(25)
    page.vignetteSlider.setValue(40)
    assert page.fadeInValue.text() == "2,5 s"
    assert page.vignetteValue.text() == "40 %"


EFFECT_VALUES = {"fade_in": 1.5, "fade_out": 0.3, "vignette": 60, "shake": 20}


def test_set_values_then_values(page, qtbot):
    with qtbot.assertNotEmitted(page.changed):
        page.set_values(EFFECT_VALUES)
    assert page.values() == EFFECT_VALUES


@pytest.mark.parametrize("slider", ["fadeInSlider", "fadeOutSlider", "vignetteSlider", "shakeSlider"])
def test_user_changes_emit_changed(page, qtbot, slider):
    with qtbot.waitSignal(page.changed):
        getattr(page, slider).setValue(10)

import pytest

from view.editor.properties.effect_page import EffectPage


@pytest.fixture
def page(qtbot):
    widget = EffectPage()
    qtbot.addWidget(widget)
    return widget


def test_labels_follow_sliders(page):
    page.fadeInSlider.setValue(25)
    page.intensitySlider.setValue(40)
    assert page.fadeInValue.text() == "2,5 s"
    assert page.intensityValue.text() == "40 %"


VIGNETTE = {"kind": "vignette", "intensity": 60, "fade_in": 1.0, "fade_out": 1.0}
FADE = {"kind": "fade", "intensity": 100, "fade_in": 1.5, "fade_out": 0.3}


@pytest.mark.parametrize("values", [VIGNETTE, FADE])
def test_set_values_then_values(page, qtbot, values):
    with qtbot.assertNotEmitted(page.changed):
        page.set_values(values)
    assert page.values() == values


def test_fade_shows_durations_others_show_intensity(page):
    page.set_values(FADE)
    assert not page.fadeCard.isHidden() and page.intensityCard.isHidden()
    page.set_values(VIGNETTE)
    assert page.fadeCard.isHidden() and not page.intensityCard.isHidden()


@pytest.mark.parametrize("slider", ["fadeInSlider", "fadeOutSlider", "intensitySlider"])
def test_user_changes_emit_changed(page, qtbot, slider):
    with qtbot.waitSignal(page.changed):
        getattr(page, slider).setValue(10)


def test_flash_labels(page):
    page.set_values({"kind": "flash", "intensity": 100, "fade_in": 0.5, "fade_out": 0.5})
    assert (page.fadeSection.text(), page.fadeInLabel.text(), page.fadeOutLabel.text()) == (
        "Flash blanc",
        "Montée",
        "Descente",
    )
    page.set_values(FADE)
    assert page.fadeInLabel.text() == "Entrée"

"""Onglet Effet (clips de la piste Effets) : fondu au noir, vignette, tremblement."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from view.format import percent, seconds_text
from view.ui_helpers import bind_value_label


class EffectPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "effect_page.ui", self)

        # les curseurs de fondu comptent en dixièmes de seconde
        bind_value_label(self.fadeInSlider, self.fadeInValue, lambda v: seconds_text(v / 10))
        bind_value_label(self.fadeOutSlider, self.fadeOutValue, lambda v: seconds_text(v / 10))
        bind_value_label(self.vignetteSlider, self.vignetteValue, percent)
        bind_value_label(self.shakeSlider, self.shakeValue, percent)

        for slider in (self.fadeInSlider, self.fadeOutSlider, self.vignetteSlider, self.shakeSlider):
            slider.valueChanged.connect(self.changed)

    def values(self) -> dict:
        return {
            "fade_in": self.fadeInSlider.value() / 10,
            "fade_out": self.fadeOutSlider.value() / 10,
            "vignette": self.vignetteSlider.value(),
            "shake": self.shakeSlider.value(),
        }

    def set_values(self, values: dict):
        self.blockSignals(True)
        self.fadeInSlider.setValue(round(values["fade_in"] * 10))
        self.fadeOutSlider.setValue(round(values["fade_out"] * 10))
        self.vignetteSlider.setValue(values["vignette"])
        self.shakeSlider.setValue(values["shake"])
        self.blockSignals(False)

"""Onglet Effet (clips de la piste Effets) : intensité, ou durées pour le fondu et le flash."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from view.format import percent, seconds_text
from view.ui_helpers import bind_value_label

# effets réglés par des durées : (titre, jauge du début, jauge de la fin)
TIMED_LABELS = {"fade": ("Fondu au noir", "Entrée", "Sortie"), "flash": ("Flash blanc", "Montée", "Descente")}


class EffectPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "effect_page.ui", self)
        self.kind = "vignette"

        # les curseurs de fondu comptent en dixièmes de seconde
        bind_value_label(self.fadeInSlider, self.fadeInValue, lambda v: seconds_text(v / 10))
        bind_value_label(self.fadeOutSlider, self.fadeOutValue, lambda v: seconds_text(v / 10))
        bind_value_label(self.intensitySlider, self.intensityValue, percent)

        for slider in (self.fadeInSlider, self.fadeOutSlider, self.intensitySlider):
            slider.valueChanged.connect(self.changed)
        self._show_card()

    def values(self) -> dict:
        return {
            "kind": self.kind,
            "intensity": self.intensitySlider.value(),
            "fade_in": self.fadeInSlider.value() / 10,
            "fade_out": self.fadeOutSlider.value() / 10,
        }

    def set_values(self, values: dict):
        self.blockSignals(True)
        self.kind = values["kind"]
        self.intensitySlider.setValue(values["intensity"])
        self.fadeInSlider.setValue(round(values["fade_in"] * 10))
        self.fadeOutSlider.setValue(round(values["fade_out"] * 10))
        self._show_card()
        self.blockSignals(False)

    def _show_card(self):
        timed = self.kind in TIMED_LABELS
        self.fadeCard.setVisible(timed)
        self.intensityCard.setVisible(not timed)
        if timed:
            title, start, end = TIMED_LABELS[self.kind]
            self.fadeSection.setText(title)
            self.fadeInLabel.setText(start)
            self.fadeOutLabel.setText(end)

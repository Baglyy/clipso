"""Onglet Filtres : préréglages, réglages couleur et fondu enchaîné."""

from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QLabel, QToolButton, QVBoxLayout, QWidget

from view.format import seconds_text, signed
from view.theme import GREEN, mix
from view.ui_helpers import bind_value_label, check_value, checked_value, clickable, setup_button


class FiltersPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(Path(__file__).parent / "filters_page.ui", self)

        self.sliders = {
            self.brightnessSlider: self.brightnessValue,
            self.contrastSlider: self.contrastValue,
            self.saturationSlider: self.saturationValue,
            self.temperatureSlider: self.temperatureValue,
        }
        for slider, label in self.sliders.items():
            bind_value_label(slider, label, signed)
        # en dixièmes de seconde
        bind_value_label(self.clipFadeInSlider, self.clipFadeInValue, lambda v: seconds_text(v / 10))
        bind_value_label(self.clipFadeOutSlider, self.clipFadeOutValue, lambda v: seconds_text(v / 10))

        presets = {
            self.presetOriginalButton: ("Original", "#BCC7D5"),
            self.presetWarmButton: ("Chaud", "#E8C9A6"),
            self.presetCoolButton: ("Froid", "#B9CEDD"),
            self.presetMonoButton: ("N&B", "#B8B6B1"),
            self.presetVintageButton: ("Vintage", "#D9C7A8"),
            self.presetPastelButton: ("Pastel", "#E6D2DF"),
        }
        for button, (title, color) in presets.items():
            self._decorate_preset(button, title, color)
        self.presets = {
            self.presetOriginalButton: "original",
            self.presetWarmButton: "warm",
            self.presetCoolButton: "cool",
            self.presetMonoButton: "mono",
            self.presetVintageButton: "vintage",
            self.presetPastelButton: "pastel",
        }

        setup_button(self.resetFiltersButton, "arrow-counter-clockwise-bold", size=14)
        self.resetFiltersButton.clicked.connect(self.reset)

        for slider in [*self.sliders, self.clipFadeInSlider, self.clipFadeOutSlider]:
            slider.valueChanged.connect(self.changed)
        for button in self.presets:
            button.clicked.connect(self.changed)

    def reset(self):
        self.blockSignals(True)
        for slider in self.sliders:
            slider.setValue(0)
        self.presetOriginalButton.setChecked(True)
        self.blockSignals(False)
        self.changed.emit()

    def values(self) -> dict:
        return {
            "preset": checked_value(self.presets),
            "brightness": self.brightnessSlider.value(),
            "contrast": self.contrastSlider.value(),
            "saturation": self.saturationSlider.value(),
            "temperature": self.temperatureSlider.value(),
            "fade_in": self.clipFadeInSlider.value() / 10,
            "fade_out": self.clipFadeOutSlider.value() / 10,
        }

    def set_values(self, values: dict):
        self.blockSignals(True)
        check_value(self.presets, values["preset"])
        self.brightnessSlider.setValue(values["brightness"])
        self.contrastSlider.setValue(values["contrast"])
        self.saturationSlider.setValue(values["saturation"])
        self.temperatureSlider.setValue(values["temperature"])
        self.clipFadeInSlider.setValue(round(values["fade_in"] * 10))
        self.clipFadeOutSlider.setValue(round(values["fade_out"] * 10))
        self.blockSignals(False)

    @staticmethod
    def _decorate_preset(button: QToolButton, title: str, color: str):
        """Pastille de couleur + nom, dessinés à l'intérieur du bouton."""
        clickable(button)
        layout = QVBoxLayout(button)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        swatch = QLabel()
        swatch.setFixedHeight(46)
        name = QLabel(title)
        name.setObjectName("presetName")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label in (swatch, name):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(swatch)
        layout.addWidget(name)

        def refresh(checked: bool):
            border = GREEN if checked else mix(color, "#000000", 0.08).name()
            swatch.setStyleSheet(f"border: 2px solid {border}; border-radius: 10px; background: {color};")

        button.toggled.connect(refresh)
        refresh(button.isChecked())

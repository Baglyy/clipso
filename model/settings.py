"""Réglages d'un clip : un dataclass par onglet du panneau Propriétés."""

from dataclasses import dataclass, replace


@dataclass
class TextStyle:
    font: str = "Nunito Black"
    size: int = 84  # en pixels pour une image de 1080 de haut
    color: str = "#FFFFFF"
    align: str = "center"
    animation: str = "fade"
    # décalage par rapport à la place donnée par align, en % de la largeur et de la hauteur
    shift_x: float = 0.0
    shift_y: float = 0.0


@dataclass
class ImageSettings:
    # position du centre de l'image, en % de la largeur et de la hauteur
    x: float = 50.0
    y: float = 50.0
    scale: int = 100
    opacity: int = 100
    rotation: int = 0
    blend: str = "normal"


@dataclass
class Filters:
    preset: str = "original"
    brightness: int = 0
    contrast: int = 0
    saturation: int = 0
    temperature: int = 0
    # fondu enchaîné avec la piste du dessous, en secondes
    fade_in: float = 0.0
    fade_out: float = 0.0

    @property
    def is_neutral(self) -> bool:
        """Aucun changement de couleur (les fondus ne comptent pas)."""
        return replace(self, fade_in=0.0, fade_out=0.0) == Filters()


@dataclass
class Blur:
    kind: str = "gaussian"
    intensity: int = 0
    feather: int = 30
    background: bool = False


@dataclass
class AudioSettings:
    volume: int = 100
    fade_in: float = 0.0  # en secondes
    fade_out: float = 0.0
    muted: bool = False
    normalize: bool = False
    effect: str = "none"  # une des clés de AUDIO_EFFECTS (model/audio_effects.py)


@dataclass
class Effect:
    kind: str = "mono"  # une des clés de EFFECTS (model/effects.py)
    intensity: int = 100
    # seulement pour le fondu au noir, en secondes
    fade_in: float = 1.0
    fade_out: float = 1.0

"""Effets appliqués à chaque image (tableau NumPy RGB) à l'export."""

from functools import lru_cache
from types import SimpleNamespace

import cv2
import numpy as np
from moviepy import vfx

from model.settings import Blur, Effect, Filters

PRESETS = {
    "original": Filters(),
    "warm": Filters(brightness=3, saturation=10, temperature=40),
    "cool": Filters(saturation=-5, temperature=-40),
    "mono": Filters(contrast=10, saturation=-100),
    "vintage": Filters(brightness=8, contrast=-20, saturation=-40, temperature=35),
    "pastel": Filters(brightness=20, contrast=-25, saturation=-30),
}
# effets de la bibliothèque, dans l'ordre d'affichage
EFFECTS = {
    "fade": "Fondu au noir",
    "flash": "Flash blanc",
    "vignette": "Vignette",
    "shake": "Tremblement",
    "zoom": "Zoom avant",
    "film": "Vieux film",
    "glitch": "Glitch",
}
# effets réglés par une durée d'apparition et de disparition, les autres par une intensité
TIMED_EFFECTS = ("fade", "flash")
TEMPERATURE_STRENGTH = 0.4
MAX_BLUR = 0.03
MAX_MOTION = 0.12
MAX_ZOOM = 0.25
RADIAL_STEPS = 12
ANIMATION_DURATION = 0.5
MAX_SHAKE = 0.03
MAX_VIGNETTE = 0.85
MAX_ZOOM_IN = 0.3
MAX_GLITCH = 0.025
FILM_GRAIN = 14
SEPIA = np.array([[0.393, 0.769, 0.189], [0.349, 0.686, 0.168], [0.272, 0.534, 0.131]])


def apply_filters(frame: np.ndarray, filters: Filters) -> np.ndarray:
    frame = _adjust(frame.astype(np.uint8), PRESETS[filters.preset])
    return _adjust(frame, filters)


def _adjust(frame: np.ndarray, filters: Filters) -> np.ndarray:
    if filters.brightness or filters.contrast or filters.temperature:
        values = np.arange(256)
        values = (values - 128) * (1 + filters.contrast / 100) + 128 + filters.brightness
        shift = filters.temperature * TEMPERATURE_STRENGTH
        table = np.stack([values + shift, values, values - shift], axis=1)
        table = np.clip(table, 0, 255).astype(np.uint8)
        frame = cv2.LUT(frame, table.reshape(1, 256, 3))
    if filters.saturation:
        gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        gray = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        amount = 1 + filters.saturation / 100
        frame = cv2.addWeighted(frame, amount, gray, 1 - amount, 0)
    return frame


def apply_blur(frame: np.ndarray, blur: Blur) -> np.ndarray:
    if blur.intensity == 0:
        return frame
    frame = frame.astype(np.uint8)
    strength = blur.intensity / 100
    if blur.kind == "motion":
        blurred = _motion_blur(frame, strength)
    elif blur.kind == "radial":
        blurred = _radial_blur(frame, strength)
    else:
        blurred = _gaussian_blur(frame, strength)
    if not blur.background:
        return blurred
    mask = _background_mask(frame.shape[0], frame.shape[1], blur.feather)
    return cv2.blendLinear(frame, blurred, 1 - mask, mask)


def _gaussian_blur(frame: np.ndarray, strength: float) -> np.ndarray:
    sigma = max(0.1, min(frame.shape[:2]) * MAX_BLUR * strength)
    if sigma < 8:
        return cv2.GaussianBlur(frame, (0, 0), sigma)
    # plus rapide sur une petite image
    height, width = frame.shape[:2]
    small = cv2.resize(frame, (width // 4, height // 4), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), sigma / 4)
    return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)


def _motion_blur(frame: np.ndarray, strength: float) -> np.ndarray:
    length = max(2, round(min(frame.shape[:2]) * MAX_MOTION * strength))
    return cv2.blur(frame, (length, 1))


def _radial_blur(frame: np.ndarray, strength: float) -> np.ndarray:
    height, width = frame.shape[:2]
    total = np.zeros(frame.shape, np.float32)
    for i in range(RADIAL_STEPS):
        zoom = 1 + MAX_ZOOM * strength * i / (RADIAL_STEPS - 1)
        matrix = cv2.getRotationMatrix2D((width / 2, height / 2), 0, zoom)
        total += cv2.warpAffine(frame, matrix, (width, height), borderMode=cv2.BORDER_REPLICATE)
    return np.clip(total / RADIAL_STEPS, 0, 255).astype(np.uint8)


def _background_mask(height: int, width: int, feather: int) -> np.ndarray:
    # 0 = net, 1 = flou
    y, x = np.ogrid[:height, :width]
    distance = np.sqrt(((x - width / 2) / (width * 0.3)) ** 2 + ((y - height / 2) / (height * 0.4)) ** 2)
    transition = max(feather / 100, 0.01)
    return np.clip((distance - 1) / transition, 0, 1).astype(np.float32)


def animate_text(layer, animation: str):
    duration = min(ANIMATION_DURATION, layer.duration)
    x, y = layer.pos(0)
    width, height = layer.size

    if animation == "fade":
        return layer.with_effects([vfx.CrossFadeIn(duration)])

    if animation == "slide":

        def position(t):
            progress = min(t / duration, 1)
            return -width + (x + width) * progress, y

        return layer.with_position(position)

    if animation == "zoom":

        def scale(t):
            return 0.1 + 0.9 * min(t / duration, 1)

        def centered(t):
            return x + width * (1 - scale(t)) / 2, y + height * (1 - scale(t)) / 2

        return layer.resized(scale).with_position(centered)

    return layer


def apply_effect(frame: np.ndarray, clip, time: float) -> np.ndarray:
    """Clip de la piste Effets, appliqué à toute l'image. time part du début du clip."""
    effect = clip.effect
    frame = frame.astype(np.uint8)
    if effect.kind in TIMED_EFFECTS:
        level = fade_level(effect, time, clip.duration)
        if effect.kind == "fade":
            return frame if level == 1 else (frame * level).astype(np.uint8)
        # flash : blanc au milieu du clip, image normale aux bords
        return frame if level == 0 else cv2.addWeighted(frame, 1 - level, np.full_like(frame, 255), level, 0)
    if effect.intensity == 0:
        return frame
    strength = effect.intensity / 100
    if effect.kind == "vignette":
        return (frame * _vignette_mask(frame.shape[0], frame.shape[1], effect.intensity)).astype(np.uint8)
    if effect.kind == "shake":
        return shake(frame, effect.intensity, time)
    if effect.kind == "zoom":
        return _zoom(frame, 1 + MAX_ZOOM_IN * strength * time / clip.duration)
    if effect.kind == "film":
        return old_film(frame, strength, time)
    return glitch(frame, strength, time)


def fade_level(effect, time: float, duration: float) -> float:
    """1 = image normale, 0 = noir."""
    level = 1.0
    if effect.fade_in:
        level = min(level, time / effect.fade_in)
    if effect.fade_out:
        level = min(level, (duration - time) / effect.fade_out)
    return max(0.0, min(level, 1.0))


def shake(frame: np.ndarray, amount: int, time: float) -> np.ndarray:
    height, width = frame.shape[:2]
    strength = amount / 100 * MAX_SHAKE
    # des sinus de fréquences différentes donnent un mouvement qui a l'air au hasard, mais pareil à chaque lecture
    dx = width * strength * (np.sin(time * 23) + np.sin(time * 37.7)) / 2
    dy = height * strength * (np.sin(time * 29.3) + np.sin(time * 17.1)) / 2
    # on zoome un peu pour ne pas voir les bords
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), 0, 1 + 2 * strength)
    matrix[0, 2] += dx
    matrix[1, 2] += dy
    return cv2.warpAffine(frame, matrix, (width, height), borderMode=cv2.BORDER_REPLICATE)


def _zoom(frame: np.ndarray, scale: float) -> np.ndarray:
    height, width = frame.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), 0, scale)
    return cv2.warpAffine(frame, matrix, (width, height), borderMode=cv2.BORDER_REPLICATE)


def old_film(frame: np.ndarray, strength: float, time: float) -> np.ndarray:
    """Couleurs sépia, grain et lumière qui vacille, différents à chaque image."""
    rng = np.random.default_rng(int(time * 1000))
    sepia = np.clip(cv2.transform(frame, SEPIA), 0, 255).astype(np.uint8)
    flicker = 1 + 0.08 * strength * np.sin(time * 40)
    grain = rng.normal(0, FILM_GRAIN * strength, frame.shape[:2])[:, :, np.newaxis]
    result = cv2.addWeighted(sepia, strength, frame, 1 - strength, 0) * flicker + grain
    return np.clip(result, 0, 255).astype(np.uint8)


def glitch(frame: np.ndarray, strength: float, time: float) -> np.ndarray:
    """Rouge et bleu décalés, et quelques bandes qui glissent sur le côté."""
    rng = np.random.default_rng(int(time * 10))  # change 10 fois par seconde
    width = frame.shape[1]
    offset = max(1, round(width * MAX_GLITCH * strength * (0.5 + rng.random())))
    result = frame.copy()
    result[:, :, 0] = np.roll(frame[:, :, 0], offset, axis=1)
    result[:, :, 2] = np.roll(frame[:, :, 2], -offset, axis=1)
    height = frame.shape[0]
    for _ in range(round(4 * strength)):
        top = rng.integers(0, height)
        bottom = min(height, top + rng.integers(2, max(3, height // 12)))
        result[top:bottom] = np.roll(result[top:bottom], rng.integers(-offset * 3, offset * 3 + 1), axis=1)
    return result


@lru_cache(maxsize=8)
def _vignette_mask(height: int, width: int, amount: int) -> np.ndarray:
    # 1 au centre, plus sombre dans les coins
    y, x = np.ogrid[:height, :width]
    distance = np.sqrt(((x - width / 2) / (width / 2)) ** 2 + ((y - height / 2) / (height / 2)) ** 2) / np.sqrt(2)
    darkness = np.clip((distance - 0.35) / 0.65, 0, 1) ** 2 * MAX_VIGNETTE * amount / 100
    return (1 - darkness).astype(np.float32)[:, :, np.newaxis]


def effect_thumbnail(kind: str, width: int = 160, height: int = 90) -> np.ndarray:
    """Vignette de la bibliothèque : l'effet appliqué sur un petit paysage."""
    image = _landscape(width, height)
    if kind in TIMED_EFFECTS:
        # de l'image vers le noir (ou le blanc), de gauche à droite
        ramp = np.linspace(0, 1, width)[np.newaxis, :, np.newaxis]
        target = 0 if kind == "fade" else 255
        return (image * (1 - ramp) + target * ramp).astype(np.uint8)
    clip = SimpleNamespace(effect=Effect(kind), duration=1.0)
    if kind == "shake":
        # plusieurs instants superposés : on voit l'image bouger
        frames = [apply_effect(image, clip, time).astype(np.float32) for time in np.linspace(0, 0.2, 5)]
        return (sum(frames) / len(frames)).astype(np.uint8)
    return apply_effect(image, clip, 1.0 if kind == "zoom" else 0.15)


def _landscape(width: int, height: int) -> np.ndarray:
    y = np.linspace(0, 1, height)[:, np.newaxis, np.newaxis]
    image = (1 - y) * np.array([70, 140, 220]) + y * np.array([250, 190, 120])  # ciel bleu vers orange
    image = np.repeat(image, width, axis=1).astype(np.uint8)
    cv2.circle(image, (width * 7 // 10, height * 2 // 5), height // 6, (255, 225, 90), -1)
    x = np.arange(width)
    for top, color in ((0.62, (90, 150, 80)), (0.75, (50, 110, 60))):
        hill = (height * (top + 0.06 * np.sin(x / width * 6 + top * 10))).astype(int)
        for column, start in enumerate(hill):
            image[start:, column] = color
    return image


def blend(below: np.ndarray, top: np.ndarray, mode: str) -> np.ndarray:
    """Modes de fusion classiques : produit (assombrit), écran (éclaircit), incrustation (contraste)."""
    a, b = below.astype(np.float32) / 255, top.astype(np.float32) / 255
    if mode == "multiply":
        result = a * b
    elif mode == "screen":
        result = 1 - (1 - a) * (1 - b)
    elif mode == "overlay":
        result = np.where(a < 0.5, 2 * a * b, 1 - 2 * (1 - a) * (1 - b))
    else:
        result = b
    return result * 255

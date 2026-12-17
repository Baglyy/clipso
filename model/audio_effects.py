"""Effets de voix appliqués au son d'un clip, avec Audiomentations (et NumPy pour l'écho)."""

import numpy as np
from audiomentations import Aliasing, BandPassFilter, BitCrush, Compose, LowPassFilter, PitchShift, TanhDistortion

AUDIO_EFFECTS = {
    "none": "Aucun",
    "high": "Voix aiguë",
    "low": "Voix grave",
    "radio": "Radio",
    "robot": "Robot",
    "muffled": "Étouffé",
    "echo": "Écho",
}
PITCH_STEP = 5  # en demi-tons
ECHO_DELAY = 0.25  # en secondes
ECHO_REPEATS = 4
ECHO_DECAY = 0.5


def _transform(effect: str):
    # p=1 et des bornes égales : le même effet à chaque fois, sinon Audiomentations tire les valeurs au hasard
    if effect == "high":
        return PitchShift(min_semitones=PITCH_STEP, max_semitones=PITCH_STEP, p=1.0)
    if effect == "low":
        return PitchShift(min_semitones=-PITCH_STEP, max_semitones=-PITCH_STEP, p=1.0)
    if effect == "radio":
        return Compose(
            [
                BandPassFilter(1500, 1500, min_bandwidth_fraction=1.2, max_bandwidth_fraction=1.2, p=1.0),
                TanhDistortion(min_distortion=0.3, max_distortion=0.3, p=1.0),
            ]
        )
    if effect == "robot":
        return Compose(
            [
                BitCrush(min_bit_depth=6, max_bit_depth=6, p=1.0),
                Aliasing(min_sample_rate=6000, max_sample_rate=6000, p=1.0),
            ]
        )
    return LowPassFilter(min_cutoff_freq=600, max_cutoff_freq=600, p=1.0)


def apply_audio_effect(samples: np.ndarray, sample_rate: int, effect: str) -> np.ndarray:
    """samples : tableau (échantillons, canaux) de moviepy. Renvoie un tableau de même forme."""
    if effect == "none":
        return samples
    if effect == "echo":
        return _echo(samples, sample_rate)
    # Audiomentations veut (canaux, échantillons) en float32
    result = _transform(effect)(samples=np.ascontiguousarray(samples.T, dtype=np.float32), sample_rate=sample_rate).T
    # les filtres retirent des fréquences : on remet le son aussi fort qu'avant
    before, after = np.abs(samples).max(), np.abs(result).max()
    if effect in ("radio", "muffled") and after > 0:
        result = result * (before / after)
    return np.clip(result, -1, 1)


def _echo(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    # le son répété plusieurs fois, de plus en plus faible ; la fin du clip coupe les derniers échos
    result = samples.astype(np.float32).copy()
    delay = round(ECHO_DELAY * sample_rate)
    for repeat in range(1, ECHO_REPEATS + 1):
        shift = delay * repeat
        if shift >= len(samples):
            break
        result[shift:] += samples[:-shift] * ECHO_DECAY**repeat
    return np.clip(result, -1, 1)

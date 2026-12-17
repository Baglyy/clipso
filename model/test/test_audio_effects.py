import numpy as np
import pytest

from model.audio_effects import AUDIO_EFFECTS, ECHO_DELAY, apply_audio_effect
from model.export import build_sound, close_sources
from model.media import Media
from model.project import Project

RATE = 44100


def tone(frequency=440, seconds=1.0, channels=2):
    wave = 0.3 * np.sin(2 * np.pi * frequency * np.arange(int(RATE * seconds)) / RATE)
    return np.repeat(wave[:, np.newaxis], channels, axis=1)


def main_frequency(samples):
    spectrum = np.abs(np.fft.rfft(samples[:, 0]))
    return np.argmax(spectrum) * RATE / len(samples)


def test_no_effect_returns_same_sound():
    sound = tone()
    assert apply_audio_effect(sound, RATE, "none") is sound


@pytest.mark.parametrize("effect", [key for key in AUDIO_EFFECTS if key != "none"])
def test_every_effect_keeps_shape_and_changes_sound(effect):
    sound = tone()
    result = apply_audio_effect(sound, RATE, effect)
    assert result.shape == sound.shape
    assert np.abs(result).max() <= 1
    assert not np.allclose(result, sound)


@pytest.mark.parametrize(("effect", "expected"), [("high", 587), ("low", 330)])
def test_pitch_shift_of_five_semitones(effect, expected):
    assert main_frequency(apply_audio_effect(tone(), RATE, effect)) == pytest.approx(expected, abs=5)


@pytest.mark.parametrize("effect", ["radio", "muffled"])
def test_filters_keep_loudness(effect):
    sound = tone(1000)
    assert np.abs(apply_audio_effect(sound, RATE, effect)).max() == pytest.approx(np.abs(sound).max(), rel=0.01)


def test_echo_repeats_the_sound():
    click = np.zeros((RATE, 1))
    click[0] = 0.8
    result = apply_audio_effect(click, RATE, "echo")
    delay = round(ECHO_DELAY * RATE)
    assert result[delay, 0] == pytest.approx(0.4)
    assert result[2 * delay, 0] == pytest.approx(0.2)


def test_mono_sound_is_accepted():
    assert apply_audio_effect(tone(channels=1), RATE, "high").shape == (RATE, 1)


def test_voice_effect_in_project_sound(media_files):
    project = Project()
    media = Media.from_file(media_files["audio"])
    project.add_media(media)
    clip = project.place(media)
    clip.audio.effect = "low"
    sources = []
    sound = build_sound(clip, sources)
    samples = sound.to_soundarray(fps=RATE)
    close_sources(sources)
    # le son de test est à 660 Hz : 5 demi-tons plus bas, environ 494 Hz
    assert main_frequency(samples) == pytest.approx(494, abs=10)
    assert sound.start == clip.start

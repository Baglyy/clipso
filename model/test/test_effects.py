import cv2
import numpy as np
import pytest
from moviepy import ColorClip

from model.effects import (
    EFFECTS,
    MAX_BLUR,
    PRESETS,
    animate_text,
    apply_blur,
    apply_effect,
    apply_filters,
    blend,
    effect_thumbnail,
    fade_level,
    shake,
)
from model.project import Clip
from model.settings import Blur, Effect, Filters


@pytest.fixture
def frame():
    rng = np.random.default_rng(1)
    return rng.integers(60, 190, (90, 160, 3), dtype=np.uint8)


@pytest.fixture
def square():
    image = np.zeros((90, 160, 3), dtype=np.uint8)
    image[30:60, 60:100] = 255
    return image


def test_neutral_filters_change_nothing(frame):
    assert np.array_equal(apply_filters(frame, Filters()), frame)


@pytest.mark.parametrize("filters", [Filters(brightness=40), Filters(preset="pastel")])
def test_filters_do_not_modify_source(frame, filters):
    before = frame.copy()
    result = apply_filters(frame, filters)
    assert np.array_equal(frame, before)
    assert result.shape == frame.shape
    assert result.dtype == np.uint8


def test_brightness(frame):
    assert apply_filters(frame, Filters(brightness=40)).mean() == pytest.approx(frame.mean() + 40, abs=1)
    assert apply_filters(frame, Filters(brightness=-40)).mean() == pytest.approx(frame.mean() - 40, abs=1)


def test_contrast(frame):
    assert apply_filters(frame, Filters(contrast=40)).std() > frame.std()
    assert apply_filters(frame, Filters(contrast=-40)).std() < frame.std()
    assert apply_filters(frame, Filters(contrast=-100)).std() == 0


def test_saturation(frame):
    gray = apply_filters(frame, Filters(saturation=-100))
    assert np.array_equal(gray[:, :, 0], gray[:, :, 1])
    assert np.array_equal(gray[:, :, 1], gray[:, :, 2])
    vivid = apply_filters(frame, Filters(saturation=50))
    assert (vivid.max(axis=2) - vivid.min(axis=2)).mean() > (frame.max(axis=2) - frame.min(axis=2)).mean()


def test_temperature(frame):
    warm = apply_filters(frame, Filters(temperature=50))
    cool = apply_filters(frame, Filters(temperature=-50))
    assert warm[:, :, 0].mean() > frame[:, :, 0].mean()
    assert warm[:, :, 2].mean() < frame[:, :, 2].mean()
    assert cool[:, :, 0].mean() < frame[:, :, 0].mean()
    assert cool[:, :, 2].mean() > frame[:, :, 2].mean()


def test_values_stay_between_0_and_255():
    white = np.full((4, 4, 3), 250, dtype=np.uint8)
    black = np.full((4, 4, 3), 5, dtype=np.uint8)
    assert apply_filters(white, Filters(brightness=100)).min() == 255
    assert apply_filters(black, Filters(brightness=-100)).max() == 0


def test_presets_are_all_different(frame):
    results = [apply_filters(frame, Filters(preset=preset)) for preset in PRESETS]
    for i in range(len(results)):
        for j in range(i):
            assert not np.array_equal(results[i], results[j])


def test_sliders_are_added_to_preset(frame):
    mono = apply_filters(frame, Filters(preset="mono"))
    brighter = apply_filters(frame, Filters(preset="mono", brightness=30))
    assert brighter.mean() > mono.mean()


def test_float_frames_are_accepted(frame):
    result = apply_filters(frame.astype(float), Filters(preset="mono"))
    assert result.dtype == np.uint8
    assert apply_blur(frame.astype(float), Blur(intensity=50)).dtype == np.uint8


def test_no_blur(frame):
    assert np.array_equal(apply_blur(frame, Blur(intensity=0)), frame)


@pytest.mark.parametrize("kind", ["gaussian", "motion", "radial"])
@pytest.mark.parametrize("background", [False, True])
def test_blur(frame, kind, background):
    before = frame.copy()
    for intensity in (1, 50, 100):
        result = apply_blur(frame, Blur(kind=kind, intensity=intensity, background=background))
        assert result.shape == frame.shape
        assert result.dtype == np.uint8
    assert result.std() < frame.std()
    assert np.array_equal(frame, before)


@pytest.mark.parametrize("kind", ["gaussian", "motion", "radial"])
def test_more_intensity_is_blurrier(frame, kind):
    low = apply_blur(frame, Blur(kind=kind, intensity=20))
    high = apply_blur(frame, Blur(kind=kind, intensity=100))
    assert high.std() < low.std()


def test_motion_blur_is_horizontal(square):
    result = apply_blur(square, Blur(kind="motion", intensity=100))
    assert 0 < result[45, 58, 0] < 255
    assert result[28, 80, 0] == 0


def test_background_blur_keeps_center(frame):
    result = apply_blur(frame, Blur(intensity=100, background=True))
    assert np.array_equal(result[40:50, 70:90], frame[40:50, 70:90])
    assert not np.array_equal(result[:10, :10], frame[:10, :10])


def test_feather_makes_transition_wider(frame):
    hard = apply_blur(frame, Blur(intensity=100, background=True, feather=0))
    soft = apply_blur(frame, Blur(intensity=100, background=True, feather=100))
    full = apply_blur(frame, Blur(intensity=100))
    assert (hard == full).mean() > (soft == full).mean()


@pytest.fixture
def layer():
    return ColorClip((40, 20), color=(255, 0, 0), duration=2).with_position((60, 30))


def test_no_animation(layer):
    assert animate_text(layer, "none") is layer


def test_fade(layer):
    animated = animate_text(layer, "fade")
    assert animated.mask.get_frame(0).max() == 0
    assert 0 < animated.mask.get_frame(0.25).max() < 1
    assert animated.mask.get_frame(1).min() == 1


def test_slide(layer):
    animated = animate_text(layer, "slide")
    assert animated.pos(0) == (-40, 30)
    assert animated.pos(0)[0] < animated.pos(0.25)[0] < 60
    assert animated.pos(1) == (60, 30)


def test_zoom(layer):
    animated = animate_text(layer, "zoom")
    assert animated.get_frame(0).shape == (2, 4, 3)
    assert animated.get_frame(1).shape == (20, 40, 3)
    x, y = animated.pos(0)
    assert (x + 2, y + 1) == pytest.approx((80, 40))
    assert animated.pos(1) == (60, 30)


def test_animation_shorter_than_short_clip(layer):
    animated = animate_text(layer.with_duration(0.2), "slide")
    assert animated.pos(0.2) == (60, 30)


def test_big_blur_is_close_to_real_gaussian():
    rng = np.random.default_rng(1)
    big = cv2.resize(rng.integers(0, 255, (9, 16, 3), dtype=np.uint8), (1280, 720))
    result = apply_blur(big, Blur(intensity=100))
    expected = cv2.GaussianBlur(big, (0, 0), 720 * MAX_BLUR)
    assert result.shape == big.shape
    assert np.abs(result.astype(int) - expected).mean() < 1


def effect_clip(kind, **settings) -> Clip:
    return Clip(0, 4, effect=Effect(kind, **settings))


def test_library_lists_every_effect():
    assert list(EFFECTS) == ["fade", "flash", "vignette", "shake", "zoom", "film", "glitch"]


@pytest.mark.parametrize("kind", ["vignette", "shake", "zoom", "film", "glitch"])
def test_every_effect_changes_image(frame, kind):
    result = apply_effect(frame, effect_clip(kind), 2)
    assert result.shape == frame.shape
    assert result.dtype == np.uint8
    assert not np.array_equal(result, frame)


@pytest.mark.parametrize("kind", ["vignette", "shake", "zoom", "film", "glitch"])
def test_zero_intensity_changes_nothing(frame, kind):
    assert np.array_equal(apply_effect(frame, effect_clip(kind, intensity=0), 2), frame)


def test_zoom_grows_during_clip(square):
    clip = effect_clip("zoom")
    assert np.array_equal(apply_effect(square, clip, 0), square)
    # le carré blanc du centre prend de plus en plus de place
    assert (apply_effect(square, clip, 2) == 255).sum() < (apply_effect(square, clip, 4) == 255).sum()


def test_film_and_glitch_change_over_time(frame):
    for kind in ("film", "glitch"):
        clip = effect_clip(kind)
        assert not np.array_equal(apply_effect(frame, clip, 0), apply_effect(frame, clip, 0.5))
        assert np.array_equal(apply_effect(frame, clip, 0.5), apply_effect(frame, clip, 0.5))


def test_flash_goes_white_in_the_middle(frame):
    clip = effect_clip("flash", fade_in=2, fade_out=2)
    assert np.array_equal(apply_effect(frame, clip, 0), frame)
    assert apply_effect(frame, clip, 2).min() == 255
    assert frame.mean() < apply_effect(frame, clip, 1).mean() < 255


@pytest.mark.parametrize("kind", ["fade", "flash", "vignette", "shake", "zoom", "film", "glitch"])
def test_every_effect_has_thumbnail(kind):
    thumbnail = effect_thumbnail(kind)
    assert thumbnail.shape == (90, 160, 3)
    assert thumbnail.dtype == np.uint8


@pytest.mark.parametrize(("time", "level"), [(0, 0), (0.5, 0.5), (1, 1), (2, 1), (3, 1), (3.5, 0.5), (4, 0)])
def test_fade_level(time, level):
    assert fade_level(Effect("fade", fade_in=1, fade_out=1), time, 4) == pytest.approx(level)


def test_fade_longer_than_clip_stays_between_0_and_1():
    assert 0 <= fade_level(Effect("fade", fade_in=10, fade_out=10), 2, 4) <= 1


def test_fade_without_durations_changes_nothing(frame):
    assert np.array_equal(apply_effect(frame, effect_clip("fade", fade_in=0, fade_out=0), 0), frame)


def test_fade_to_black(frame):
    clip = effect_clip("fade", fade_in=0, fade_out=2)
    assert apply_effect(frame, clip, 4).max() == 0
    assert apply_effect(frame, clip, 3).mean() == pytest.approx(frame.mean() / 2, abs=1)
    assert np.array_equal(apply_effect(frame, clip, 1), frame)


def test_vignette_darkens_corners_only(frame):
    result = apply_effect(frame, effect_clip("vignette"), 0)
    assert np.array_equal(result[45, 80], frame[45, 80])
    assert result[0, 0].sum() < frame[0, 0].sum() / 3


def test_shake_moves_image_over_time(square):
    first = shake(square, 100, 0.1)
    assert not np.array_equal(first, square)
    assert not np.array_equal(first, shake(square, 100, 0.3))
    assert np.array_equal(first, shake(square, 100, 0.1))


def test_blend_formulas():
    below = np.full((1, 1, 3), 128, np.uint8)
    top = np.full((1, 1, 3), 64, np.uint8)
    assert blend(below, top, "multiply")[0, 0, 0] == pytest.approx(128 * 64 / 255, abs=0.5)
    assert blend(below, top, "screen")[0, 0, 0] == pytest.approx(255 - 127 * 191 / 255, abs=0.5)
    assert blend(np.zeros_like(below), top, "overlay")[0, 0, 0] == 0
    assert blend(below, top, "normal")[0, 0, 0] == 64

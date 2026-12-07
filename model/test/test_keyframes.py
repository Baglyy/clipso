import subprocess

import imageio_ffmpeg
import pytest

from model.keyframes import codec_keyframes, pick_changes, scene_changes
from model.media import Media


@pytest.fixture(scope="module")
def three_shots(tmp_path_factory):
    """Mire 2 s, puis écran rouge 1,5 s, puis une autre mire 2 s : deux changements de plan."""
    path = tmp_path_factory.mktemp("keyframes") / "plans.mp4"
    size = "size=160x120:rate=10"
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc={size}:duration=2"]
    command += [
        "-f",
        "lavfi",
        "-i",
        f"color=red:{size}:duration=1.5",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2={size}:duration=2",
    ]
    command += ["-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-g", "10", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, check=True)
    return path


def test_scene_changes_at_cuts(three_shots):
    assert scene_changes(three_shots) == [2.0, 3.5]


def test_moving_picture_is_not_a_scene_change(media_files):
    # la mire de test bouge et son compteur change, mais c'est un seul plan
    assert scene_changes(media_files["video"]) == []


def test_codec_keyframes(three_shots):
    keyframes = codec_keyframes(three_shots)
    # une image complète par seconde (-g 10 à 10 images/s), et l'encodeur en ajoute aux coupes
    assert keyframes[:3] == [0.0, 1.0, 2.0]
    assert 3.5 in keyframes
    assert keyframes == sorted(keyframes)


def test_unreadable_file_has_no_keyframes(tmp_path):
    broken = tmp_path / "abime.mp4"
    broken.write_bytes(b"pas une video")
    assert codec_keyframes(broken) == []
    assert scene_changes(broken) == []


def test_imported_video_knows_its_keyframes(three_shots, media_files):
    media = Media.from_file(three_shots)
    assert media.scenes == [2.0, 3.5]
    assert media.keyframes[0] == 0.0
    assert Media.from_file(media_files["image"]).keyframes == []


def test_slow_transition_gives_one_change_at_its_peak():
    scores = [0.01] * 10 + [0.2, 0.5, 0.3] + [0.01] * 10
    assert pick_changes(scores, 10) == [1.2]


def test_changes_are_at_least_one_second_apart():
    scores = [0.01] * 5 + [0.5] + [0.01] * 3 + [0.6] + [0.01] * 20 + [0.4] + [0.01] * 5
    assert pick_changes(scores, 10) == [0.6, 3.1]


def test_shaky_video_needs_a_bigger_change():
    # caméra qui bouge tout le temps : 0,15 est habituel, seul le vrai changement compte
    scores = [0.15, 0.14] * 10 + [0.6] + [0.15, 0.14] * 10
    assert pick_changes(scores, 10) == [2.1]

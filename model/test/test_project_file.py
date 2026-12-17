import json
import shutil
from pathlib import Path

import pytest

from model.media import Media
from model.project import Clip, Project
from model.project_file import ProjectFileError, build_project, project_data, read, save
from model.test.conftest import project_with_overlay


@pytest.fixture
def project(media_files):
    project = project_with_overlay(aspect="9:16", resolution=720, fps=25)
    for path in media_files.values():
        media = Media.from_file(path)
        project.add_media(media)
        project.place(media)
    video = project.tracks[1].clips[0]
    video.in_point = 0.25
    video.duration = 0.5
    video.filters.brightness = 30
    video.audio.fade_in = 0.2
    logo = project.tracks[0].clips[0]
    logo.image.rotation = 45
    project.add_text(1.0, "Bonjour")
    project.tracks[1].hidden = True
    project.tracks[2].locked = True
    return project


def reopen(path):
    """Ouvre comme le controller : chaque média est relu depuis le disque."""
    project_file = read(path)
    media = [Media.from_file(media_path) if media_path.exists() else None for media_path in project_file.media_paths]
    return build_project(project_file, media)


def test_round_trip_keeps_everything(project, tmp_path):
    project.add_effect("vignette", 0).effect.intensity = 40
    project.add_effect("fade", 0.2).effect.fade_out = 2.5
    path = tmp_path / "Vacances.json"
    save(project, path)
    assert project.name == "Vacances"

    reopened, removed = reopen(path)
    assert removed == []
    assert reopened.name == "Vacances"
    assert project_data(reopened) == project_data(project)
    assert [track.name for track in reopened.tracks] == ["Effets 2", "Effets", "Texte", "Vidéo 2", "Vidéo 1", "Audio 1"]
    assert (reopened.tracks[0].clips[0].effect.kind, reopened.tracks[0].clips[0].effect.fade_out) == ("fade", 2.5)
    assert reopened.tracks[1].clips[0].effect.intensity == 40
    # les clips pointent sur les médias du projet, pas sur des copies
    assert reopened.tracks[4].clips[0].media is reopened.media[0]
    assert reopened.media[0].thumbnail is not None


def test_saved_file_is_readable_json(project, tmp_path):
    path = tmp_path / "projet.json"
    save(project, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == "clipso"
    first = data["media"][0]
    assert (tmp_path / first["relative"]).resolve() == Path(first["path"])
    assert not (tmp_path / "projet.json.tmp").exists()


def test_media_found_next_to_moved_project(tmp_path):
    folder = tmp_path / "ancien"
    folder.mkdir()
    image = folder / "logo.png"
    from PIL import Image

    Image.new("RGB", (8, 8), "blue").save(image)
    project = Project()
    media = Media.from_file(image)
    project.add_media(media)
    project.place(media)
    save(project, folder / "projet.json")

    moved = tmp_path / "nouveau"
    shutil.move(folder, moved)
    assert read(moved / "projet.json").media_paths == [moved / "logo.png"]


def test_missing_media_clips_are_removed(project, tmp_path):
    path = tmp_path / "projet.json"
    save(project, path)
    project_file = read(path)
    media = [Media.from_file(p) for p in project_file.media_paths]
    media[0] = None

    reopened, removed = build_project(project_file, media)
    assert removed == ["clip.mp4"]
    # la piste reste verrouillée même si ses clips ont été retirés
    assert reopened.tracks[2].locked and reopened.tracks[2].clips == []
    assert [m.name for m in reopened.media] == ["son.wav", "logo.png"]
    assert len(reopened.tracks[3].clips) == 1


def test_same_media_used_twice(media_files, tmp_path):
    project = Project()
    media = Media.from_file(media_files["image"])
    project.add_media(media)
    project.place(media)
    project.place(media)
    save(project, tmp_path / "p.json")
    reopened, _ = reopen(tmp_path / "p.json")
    first, second = reopened.tracks[0].clips
    assert first.media is second.media is reopened.media[0]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("pas du json", "Impossible de lire"),
        ('{"format": "autre"}', "n'est pas un projet Clipso"),
        ("[1, 2]", "n'est pas un projet Clipso"),
        ('{"format": "clipso", "version": 99}', "version plus récente"),
        ('{"format": "clipso", "version": 1}', "abîmé"),
    ],
)
def test_invalid_files_are_refused(tmp_path, content, message):
    path = tmp_path / "projet.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ProjectFileError, match=message):
        read(path)


def test_missing_file_is_refused(tmp_path):
    with pytest.raises(ProjectFileError, match="Impossible de lire"):
        read(tmp_path / "absent.json")


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.update(aspect="4:3"),
        lambda data: data.update(fps=0),
        lambda data: data["tracks"][0].update(kind="inconnu"),
        lambda data: data["tracks"][1]["clips"][0].update(media=12),
        lambda data: data["tracks"][1]["clips"][0].update(start="début"),
        lambda data: data["tracks"][1]["clips"][0].pop("duration"),
        lambda data: data["tracks"][1]["clips"][0].update(text=5),
    ],
)
def test_damaged_files_are_refused(project, tmp_path, change):
    path = tmp_path / "projet.json"
    save(project, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectFileError, match="abîmé"):
        read(path)


def test_unknown_or_missing_settings_are_tolerated(tmp_path):
    project = Project()
    project.tracks[0].clips.append(Clip(0, 2, text="Salut"))
    path = tmp_path / "projet.json"
    save(project, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    clip = data["tracks"][0]["clips"][0]
    clip["text_style"] = {"size": 40, "couleur_inventée": "rose", "color": 12}
    clip["audio"] = {"fade_in": 1}
    del clip["blur"]
    path.write_text(json.dumps(data), encoding="utf-8")

    reopened, _ = reopen(path)
    clip = reopened.tracks[0].clips[0]
    assert clip.text_style.size == 40
    assert clip.text_style.color == "#FFFFFF"
    assert clip.audio.fade_in == 1.0
    assert clip.blur.intensity == 0


def test_lost_media_keeps_its_original_path(tmp_path):
    path = tmp_path / "projet.json"
    path.write_text(
        json.dumps(
            {"format": "clipso", "version": 1, "aspect": "16:9", "resolution": 1080, "fps": 30, "tracks": []}
            | {"media": [{"path": "/disparu/clip.mp4", "relative": "clip.mp4"}]}
        ),
        encoding="utf-8",
    )
    assert read(path).media_paths == [Path("/disparu/clip.mp4")]


def test_media_on_another_drive(project, tmp_path, monkeypatch):
    # sous Windows, relpath échoue si le média et le projet sont sur deux disques différents
    def other_drive(*args):
        raise ValueError("path is on mount 'D:', start on mount 'C:'")

    monkeypatch.setattr("model.project_file.os.path.relpath", other_drive)
    save(project, tmp_path / "projet.json")
    data = json.loads((tmp_path / "projet.json").read_text(encoding="utf-8"))
    assert data["media"][0]["relative"] is None


def test_file_listed_twice_gives_one_media(project, tmp_path):
    path = tmp_path / "projet.json"
    save(project, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["media"].append(dict(data["media"][2]))
    data["tracks"][1]["clips"][0]["media"] = 3
    path.write_text(json.dumps(data), encoding="utf-8")
    project_file = read(path)
    logo = Media.from_file(project_file.media_paths[2])
    media = [Media.from_file(project_file.media_paths[0]), Media.from_file(project_file.media_paths[1]), logo, logo]

    reopened, removed = build_project(project_file, media)
    assert removed == []
    assert len(reopened.media) == 3 and reopened.media[2] is logo
    assert reopened.tracks[1].clips[0].media is logo


def test_unknown_effect_is_skipped(tmp_path):
    project = Project()
    project.add_effect("glitch", 0)
    project.add_effect("zoom", 0)
    path = tmp_path / "projet.json"
    save(project, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["tracks"][0]["clips"][0]["effect"]["kind"] = "effet_du_futur"
    path.write_text(json.dumps(data), encoding="utf-8")

    reopened, _ = reopen(path)
    assert reopened.tracks[0].clips == []
    assert reopened.tracks[1].clips[0].effect.kind == "glitch"

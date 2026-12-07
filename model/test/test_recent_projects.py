import numpy as np
from PIL import Image

from model.recent_projects import MAX_PROJECTS, RecentProject, RecentProjects


def recent(path, name="Vacances"):
    return RecentProject(str(path), name, "16:9", 12.5, "2026-12-07T14:32:00")


def test_empty_at_first(tmp_path):
    assert RecentProjects(tmp_path / "recents.json").projects == []


def test_last_saved_comes_first_and_is_kept(tmp_path):
    file = tmp_path / "config" / "recents.json"
    projects = RecentProjects(file)
    projects.add(recent(tmp_path / "a.json", "A"))
    projects.add(recent(tmp_path / "b.json", "B"))
    projects.add(recent(tmp_path / "a.json", "A renommé"))
    assert [project.name for project in projects.projects] == ["A renommé", "B"]

    reloaded = RecentProjects(file)
    assert reloaded.projects == projects.projects
    assert reloaded.projects[0].saved_date.hour == 14


def test_same_file_written_differently(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    projects.add(recent(tmp_path / "a.json"))
    projects.add(recent(tmp_path / "dossier" / ".." / "a.json"))
    assert len(projects.projects) == 1


def test_remove(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    projects.add(recent(tmp_path / "a.json"))
    assert projects.contains(str(tmp_path / "a.json"))
    assert not projects.contains(str(tmp_path / "b.json"))
    projects.remove(str(tmp_path / "a.json"))
    assert RecentProjects(tmp_path / "recents.json").projects == []


def test_list_is_limited(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    for index in range(MAX_PROJECTS + 5):
        projects.add(recent(tmp_path / f"{index}.json", str(index)))
    assert len(projects.projects) == MAX_PROJECTS
    assert projects.projects[0].name == str(MAX_PROJECTS + 4)


def test_damaged_list_is_ignored(tmp_path):
    for content in (
        "pas du json",
        '[{"path": "a"}]',
        '[{"path": "a", "name": "A", "aspect": "16:9", "duration": 1, "saved_at": "hier"}]',
    ):
        (tmp_path / "recents.json").write_text(content, encoding="utf-8")
        assert RecentProjects(tmp_path / "recents.json").projects == []


def test_unwritable_list_does_not_crash(tmp_path):
    # le « dossier » de la liste est un fichier : impossible d'écrire dedans
    (tmp_path / "bloque").write_text("")
    projects = RecentProjects(tmp_path / "bloque" / "recents.json")
    projects.add(recent(tmp_path / "a.json"))
    assert len(projects.projects) == 1


def frame(color):
    image = np.zeros((9, 16, 3), dtype=np.uint8)
    image[:, :] = color
    return image


def test_thumbnail_saved_and_found(tmp_path):
    projects = RecentProjects(tmp_path / "config" / "recents.json")
    path = str(tmp_path / "a.json")
    assert projects.thumbnail(path) is None
    projects.save_thumbnail(path, frame((255, 0, 0)))
    thumbnail = projects.thumbnail(path)
    assert thumbnail.parent == tmp_path / "config" / "miniatures"
    assert Image.open(thumbnail).getpixel((0, 0)) == (255, 0, 0)
    # même fichier écrit autrement : même miniature
    assert projects.thumbnail(str(tmp_path / "x" / ".." / "a.json")) == thumbnail
    assert projects.thumbnail(str(tmp_path / "b.json")) is None


def test_thumbnail_deleted_with_project(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    projects.add(recent(tmp_path / "a.json"))
    projects.save_thumbnail(str(tmp_path / "a.json"), frame((0, 0, 255)))
    projects.remove(str(tmp_path / "a.json"))
    assert projects.thumbnail(str(tmp_path / "a.json")) is None


def test_thumbnail_removed_when_project_has_no_image(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    projects.save_thumbnail(str(tmp_path / "a.json"), frame((0, 0, 255)))
    projects.save_thumbnail(str(tmp_path / "a.json"), None)
    assert projects.thumbnail(str(tmp_path / "a.json")) is None
    projects.save_thumbnail(str(tmp_path / "a.json"), None)


def test_thumbnail_deleted_when_project_falls_off_list(tmp_path):
    projects = RecentProjects(tmp_path / "recents.json")
    oldest = str(tmp_path / "0.json")
    projects.add(recent(oldest))
    projects.save_thumbnail(oldest, frame((0, 255, 0)))
    for index in range(1, MAX_PROJECTS + 1):
        projects.add(recent(tmp_path / f"{index}.json"))
    assert projects.thumbnail(oldest) is None


def test_unwritable_thumbnail_does_not_crash(tmp_path):
    (tmp_path / "miniatures").write_text("un fichier, pas un dossier")
    projects = RecentProjects(tmp_path / "recents.json")
    projects.save_thumbnail(str(tmp_path / "a.json"), frame((0, 0, 0)))
    assert projects.thumbnail(str(tmp_path / "a.json")) is None

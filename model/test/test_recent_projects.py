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

"""Enregistrer, ouvrir, projets récents et modifications non enregistrées."""

import json
import shutil

import pytest
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QFileDialog, QLabel, QMessageBox

from controller import app_controller
from controller.test.conftest import add_overlay_track, import_files
from model.media import Media
from model.project_file import read, save
from model.recent_projects import RecentProject
from model.test.conftest import project_with_overlay

Button = QMessageBox.StandardButton
projects_folder = app_controller.projects_folder
recent_projects_file = app_controller.recent_projects_file


class Queued(list):
    asked: list


@pytest.fixture
def answers(monkeypatch):
    """Réponses données à l'avance aux fenêtres de question, dans l'ordre. Garde aussi les questions posées."""
    queued, asked = Queued(), []

    def question(parent, title, text, *args):
        asked.append(text)
        return queued.pop(0)

    monkeypatch.setattr(QMessageBox, "question", question)
    queued.asked = asked
    return queued


@pytest.fixture
def save_path(monkeypatch, tmp_path):
    """Chemin choisi dans la fenêtre « Enregistrer »."""
    chosen = {"path": str(tmp_path / "Vacances")}
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (chosen["path"], ""))
    return chosen


def place_video(controller, media_files, qtbot):
    import_files(controller, qtbot, [media_files["video"]])
    controller.place_media(0)


def test_save_as_names_project_and_lists_it(controller, window, media_files, qtbot, save_path, tmp_path):
    controller.new_project()
    add_overlay_track(controller)
    place_video(controller, media_files, qtbot)
    editor = window.editor_page
    assert editor.projectSavedLabel.text() == "· non enregistré"

    editor.save_requested.emit()

    path = tmp_path / "Vacances.json"
    assert read(path).data["tracks"][1]["clips"][0]["duration"] == pytest.approx(1.0, abs=0.1)
    assert controller.project_path == path
    assert controller.project.name == "Vacances"
    assert editor.projectNameLabel.text() == "Vacances"
    assert editor.projectSavedLabel.text().startswith("· enregistré aujourd'hui à ")
    assert not controller.is_modified()
    assert [title for title, _ in window.home_page.recent_items] == ["vacances"]


def test_save_again_does_not_ask(controller, window, media_files, qtbot, save_path, tmp_path, monkeypatch):
    controller.new_project()
    add_overlay_track(controller)
    place_video(controller, media_files, qtbot)
    controller.save()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: pytest.fail("ne doit pas redemander"))

    controller.place_media(0)
    assert window.editor_page.projectSavedLabel.text() == "· modifications non enregistrées"
    assert controller.save()
    assert len(read(tmp_path / "Vacances.json").data["tracks"][1]["clips"]) == 2


def test_save_as_cancelled(controller, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: ("", ""))
    assert not controller.save()
    assert controller.project_path is None


def test_save_failure_is_reported(controller, save_path, tmp_path, messages):
    save_path["path"] = str(tmp_path / "dossier-absent" / "projet.json")
    assert not controller.save()
    assert controller.project_path is None
    assert "Impossible d'enregistrer projet.json" in messages[0][1]


def test_text_change_marks_project_modified(controller, window, save_path, qtbot):
    controller.new_project()
    controller.add_text()
    controller.save()
    qtbot.keyClicks(window.editor_page.propertiesPanel.textPage.textContentEdit, "Fin")
    assert controller.is_modified()
    assert window.editor_page.projectSavedLabel.text() == "· modifications non enregistrées"


def test_lock_marks_project_modified(controller, window, save_path):
    controller.new_project()
    controller.save()
    window.editor_page.timelinePanel.headers[0].lock_button.click()
    assert controller.is_modified()


@pytest.mark.parametrize(
    ("answer", "kept"),
    [(Button.Cancel, True), (Button.Discard, False)],
)
def test_new_project_asks_before_losing_changes(controller, media_files, qtbot, answers, answer, kept):
    controller.new_project()
    place_video(controller, media_files, qtbot)
    answers.append(answer)
    controller.new_project()
    assert (controller.project.duration > 0) == kept


def test_save_from_question_then_continue(controller, media_files, qtbot, answers, save_path, tmp_path):
    controller.new_project()
    place_video(controller, media_files, qtbot)
    answers.append(Button.Save)
    assert controller.new_project()
    assert (tmp_path / "Vacances.json").exists()
    assert controller.project.duration == 0


def test_unmodified_project_closes_without_question(controller, window):
    window.show()
    assert window.close()


def test_closing_window_can_be_cancelled(controller, window, media_files, qtbot, answers):
    controller.new_project()
    place_video(controller, media_files, qtbot)
    window.show()
    answers.append(Button.Cancel)
    assert not window.close()
    assert window.isVisible()
    assert "Projet sans titre" in answers.asked[0]


def test_new_from_menu_goes_home_to_choose_format(controller, window, media_files, qtbot, answers):
    controller.new_project()
    place_video(controller, media_files, qtbot)
    answers.append(Button.Discard)
    window.editor_page.new_requested.emit()
    assert window.pages.currentWidget() is window.home_page
    # la question a déjà été posée : « Créer » ne la repose pas
    window.home_page.createProjectButton.click()
    assert len(answers.asked) == 1
    assert controller.project.duration == 0


def open_file(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))


def saved_project(controller, media_files, qtbot, folder):
    """Projet enregistré dans folder, avec une copie de chaque média de test.
    Écrit sans passer par l'éditeur : l'aperçu ne lit jamais ces fichiers, que les tests peuvent déplacer."""
    folder.mkdir(exist_ok=True)
    project = project_with_overlay()
    for path in media_files.values():
        media = Media.from_file(shutil.copy(path, folder / path.name))
        project.add_media(media)
        project.place(media)
    project.tracks[1].clips[0].filters.brightness = 40
    path = folder / "Montage.json"
    save(project, path)
    controller.recent.add(RecentProject(str(path), "Montage", "16:9", 1.0, "2026-12-07T10:00:00"))
    controller.refresh_home()
    return path


def wait_opened(controller, qtbot):
    qtbot.waitUntil(lambda: controller.open_worker is None, timeout=30_000)


def test_open_project_restores_everything(controller, window, media_files, qtbot, tmp_path, monkeypatch):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    saved = json.loads(path.read_text(encoding="utf-8"))
    controller.new_project()
    window.show_home()

    open_file(monkeypatch, path)
    window.home_page.openProjectButton.click()
    wait_opened(controller, qtbot)

    assert window.pages.currentWidget() is window.editor_page
    assert controller.project.name == "Montage"
    assert controller.project_path == path
    assert controller.project.tracks[1].clips[0].filters.brightness == 40
    assert not controller.is_modified()
    assert window.editor_page.projectSavedLabel.text().startswith("· enregistré aujourd'hui")
    assert [len(track["clips"]) for track in window.editor_page.timeline.tracks] == [1, 1, 1]
    # ouvrir ne réécrit pas le fichier
    assert json.loads(path.read_text(encoding="utf-8")) == saved


def test_open_from_menu_and_recent_list(controller, window, media_files, qtbot, tmp_path, monkeypatch):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    controller.new_project()
    open_file(monkeypatch, path)
    window.editor_page.open_requested.emit()
    wait_opened(controller, qtbot)
    assert controller.project_path == path

    controller.new_project()
    window.home_page.recent_opened.emit(str(path))
    wait_opened(controller, qtbot)
    assert controller.project_path == path


def test_open_dialog_cancelled(controller, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    controller.open_project_dialog()
    assert controller.open_worker is None


def test_open_invalid_file(controller, tmp_path, messages):
    path = tmp_path / "notes.json"
    path.write_text("{}", encoding="utf-8")
    controller.open_project(str(path))
    assert messages == [("warning", "notes.json n'est pas un projet Clipso.")]


def test_missing_recent_project_is_removed(controller, window, media_files, qtbot, tmp_path, messages):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    controller.new_project()
    path.unlink()
    window.home_page.recent_opened.emit(str(path))
    assert "retiré des projets récents" in messages[0][1]
    assert window.home_page.recent_items == []


def test_remove_from_recent_list(controller, window, media_files, qtbot, tmp_path):
    saved_project(controller, media_files, qtbot, tmp_path / "projet")
    window.home_page.recent_items[0][1].more_menu.actions()[0].trigger()
    assert controller.recent.projects == []
    assert window.home_page.recent_items == []


def test_missing_media_not_searched_are_removed(controller, media_files, qtbot, tmp_path, answers, messages):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    controller.new_project()
    (tmp_path / "projet" / "clip.mp4").unlink()

    answers.append(Button.No)
    controller.open_project(str(path))
    wait_opened(controller, qtbot)

    assert "clip.mp4" in answers.asked[0]
    assert [media.name for media in controller.project.media] == ["son.wav", "logo.png"]
    assert controller.project.tracks[1].clips == []
    assert "clip.mp4" in messages[0][1]
    # le projet ne correspond plus au fichier : il faudra l'enregistrer
    assert controller.is_modified()


def test_moved_media_are_found_again(controller, media_files, qtbot, tmp_path, answers, monkeypatch):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    controller.new_project()
    moved = tmp_path / "rangés"
    moved.mkdir()
    for name in ("clip.mp4", "son.wav"):
        shutil.move(tmp_path / "projet" / name, moved / name)

    answers.append(Button.Yes)
    asked_paths = []
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args: asked_paths.append(args[1]) or (str(moved / "clip.mp4"), "")
    )
    controller.open_project(str(path))
    wait_opened(controller, qtbot)

    # son.wav est retrouvé tout seul, dans le même dossier que clip.mp4
    assert len(answers.asked) == 1 and len(asked_paths) == 1
    assert [media.path for media in controller.project.media][:2] == [moved / "clip.mp4", moved / "son.wav"]
    assert [len(track.clips) for track in controller.project.tracks] == [1, 1, 1]
    assert controller.is_modified()


def test_search_cancelled_removes_clips(controller, media_files, qtbot, tmp_path, answers, monkeypatch, messages):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    controller.new_project()
    (tmp_path / "projet" / "logo.png").unlink()
    answers.append(Button.Yes)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    controller.open_project(str(path))
    wait_opened(controller, qtbot)
    assert controller.project.tracks[0].clips == []


def test_open_refused_during_import(controller, media_files, qtbot, tmp_path, messages):
    controller.add_media([str(media_files["video"])])
    controller.open_project(str(tmp_path / "projet.json"))
    assert messages[0] == ("information", "Attendez la fin de l'import en cours.")
    qtbot.waitUntil(lambda: controller.import_worker is None, timeout=30_000)


def test_open_cancelled_by_unsaved_changes(controller, media_files, qtbot, answers, tmp_path):
    controller.new_project()
    place_video(controller, media_files, qtbot)
    answers.extend([Button.Cancel, Button.Cancel])
    controller.open_project_dialog()
    controller.open_project(str(tmp_path / "autre.json"))
    assert len(answers.asked) == 2
    assert controller.open_worker is None
    assert controller.project.duration > 0


def test_same_media_listed_twice_in_file(controller, media_files, qtbot, tmp_path):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["media"].append(dict(data["media"][2]))
    data["tracks"][0]["clips"][0]["media"] = 3
    path.write_text(json.dumps(data), encoding="utf-8")
    controller.new_project()
    controller.open_project(str(path))
    wait_opened(controller, qtbot)
    assert [media.name for media in controller.project.media] == ["clip.mp4", "son.wav", "logo.png"]
    logo_clip = controller.project.tracks[0].clips[0]
    assert logo_clip.media is controller.project.media[2]


def test_default_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(app_controller.QStandardPaths, "writableLocation", lambda location: str(tmp_path))
    assert projects_folder() == tmp_path / "Clipso"
    assert (tmp_path / "Clipso").is_dir()
    assert recent_projects_file() == tmp_path / "projets_recents.json"


def test_projects_folder_not_writable(tmp_path, monkeypatch):
    (tmp_path / "Clipso").write_text("un fichier, pas un dossier")
    monkeypatch.setattr(app_controller.QStandardPaths, "writableLocation", lambda location: str(tmp_path))
    assert projects_folder() == app_controller.Path.home()


def test_file_date_of_missing_file(tmp_path):
    assert app_controller.file_date(tmp_path / "absent.json").date() == app_controller.datetime.now().date()


def test_open_dialog_refused_during_import(controller, media_files, qtbot, messages):
    controller.add_media([str(media_files["video"])])
    controller.open_project_dialog()
    assert messages[0] == ("information", "Attendez la fin de l'import en cours.")
    qtbot.waitUntil(lambda: controller.import_worker is None, timeout=30_000)


def recent_image(window):
    return window.home_page.recent_items[0][1].findChild(QLabel, "projectThumbnail").pixmap()


def test_saving_makes_a_thumbnail(controller, window, media_files, qtbot, save_path):
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)
    controller.save()
    thumbnail = controller.recent.thumbnail(str(controller.project_path))
    assert thumbnail is not None
    image = QImage(str(thumbnail))
    # le logo rouge est au centre de l'image, sur fond noir
    assert image.pixelColor(image.width() // 2, image.height() // 2).red() > 200
    assert not recent_image(window).isNull()

    # projet vidé : plus d'image
    controller.project.tracks[0].clips.clear()
    controller.save()
    assert controller.recent.thumbnail(str(controller.project_path)) is None
    assert recent_image(window).isNull()


def test_unreadable_media_saves_without_thumbnail(controller, media_files, qtbot, save_path, monkeypatch):
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)

    def broken(*args):
        raise OSError("fichier abîmé")

    monkeypatch.setattr("controller.app_controller.preview_frame", broken)
    assert controller.save()
    assert controller.recent.thumbnail(str(controller.project_path)) is None


def test_opening_old_project_makes_its_thumbnail(controller, window, media_files, qtbot, tmp_path):
    path = saved_project(controller, media_files, qtbot, tmp_path / "projet")
    assert controller.recent.thumbnail(str(path)) is None
    controller.open_project(str(path))
    wait_opened(controller, qtbot)
    assert controller.recent.thumbnail(str(path)) is not None
    assert not recent_image(window).isNull()

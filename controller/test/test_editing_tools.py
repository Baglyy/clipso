"""Annuler / Rétablir, renommer le projet, ajouter une piste, remplacer une image."""

from PyQt6.QtWidgets import QFileDialog, QInputDialog

from controller.test.conftest import import_files
from model.project_file import EXTENSION


def clip_count(controller):
    return sum(len(track.clips) for track in controller.project.tracks)


def test_undo_and_redo_placing_a_clip(controller, window, media_files, qtbot):
    controller.new_project()
    editor = window.editor_page
    assert not editor.undoButton.isEnabled() and not editor.redoButton.isEnabled()
    import_files(controller, qtbot, [media_files["video"]])
    controller.place_media(0)
    controller.place_media(0)
    assert clip_count(controller) == 2 and editor.undoButton.isEnabled()

    editor.timelinePanel.timelineUndoButton.click()
    assert clip_count(controller) == 1
    assert editor.redoButton.isEnabled()
    editor.menu_actions["Annuler"].trigger()
    assert clip_count(controller) == 0
    assert not editor.undoButton.isEnabled()
    # le média importé reste dans la bibliothèque
    assert len(controller.project.media) == 1

    editor.redoButton.click()
    editor.redoButton.click()
    assert clip_count(controller) == 2
    assert not editor.redoButton.isEnabled()


def test_new_change_clears_redo(controller, window, media_files, qtbot):
    controller.new_project()
    import_files(controller, qtbot, [media_files["video"]])
    controller.place_media(0)
    controller.undo()
    controller.place_media(0)
    assert not window.editor_page.redoButton.isEnabled()


def test_dragging_a_slider_is_one_undo(controller, media_files, qtbot):
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)
    controller.selected_clip = controller.project.tracks[0].clips[0]
    before = len(controller.undo_stack)
    for value in (10, 20, 30):
        controller.change_settings("blur", {"intensity": value})
    assert len(controller.undo_stack) == before + 1
    controller.undo()
    assert controller.project.tracks[0].clips[0].blur.intensity == 0


def test_refused_change_is_not_in_history(controller, media_files, qtbot, messages):
    controller.new_project()
    import_files(controller, qtbot, [media_files["video"]])
    controller.place_media(0)
    before = len(controller.undo_stack)
    controller.drop_media(0, len(controller.project.tracks) - 1, 0)  # une vidéo sur la piste audio
    assert messages and len(controller.undo_stack) == before


def test_rename_unsaved_project(controller, window, monkeypatch):
    controller.new_project()
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("  Mariage  ", True))
    window.editor_page.renameProjectButton.click()
    assert controller.project.name == "Mariage"
    assert window.editor_page.projectNameLabel.text() == "Mariage"


def test_rename_saved_project_renames_file(controller, tmp_path, monkeypatch):
    controller.new_project()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "Vacances"), ""))
    controller.save()
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Été 2026", True))
    controller.rename_project()
    assert controller.project_path == tmp_path / f"Été 2026{EXTENSION}"
    assert controller.project_path.exists()
    assert not (tmp_path / f"Vacances{EXTENSION}").exists()
    assert [recent.path for recent in controller.recent.projects] == [str(controller.project_path)]


def test_rename_refuses_bad_names(controller, monkeypatch, messages):
    controller.new_project()
    name = controller.project.name
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("a/b", True))
    controller.rename_project()
    assert controller.project.name == name and messages


def test_add_track_menu(controller, window):
    controller.new_project()
    window.editor_page.timelinePanel.add_track_requested.emit("effect")
    assert controller.project.tracks[0].kind == "effect"
    assert window.editor_page.timeline.tracks[0]["kind"] == "effect"
    controller.undo()
    assert all(track.kind != "effect" for track in controller.project.tracks)


def test_replace_image_keeps_settings(controller, window, media_files, qtbot, tmp_path, monkeypatch):
    from PIL import Image

    other = tmp_path / "autre.png"
    Image.new("RGB", (30, 30), "blue").save(other)
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)
    clip = controller.project.tracks[0].clips[0]
    clip.image.opacity = 40
    controller.selected_clip = clip
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(other), ""))
    window.editor_page.propertiesPanel.imagePage.replaceImageButton.click()
    assert clip.media.name == "autre.png"
    assert clip.image.opacity == 40
    assert [media.name for media in controller.project.media] == ["logo.png", "autre.png"]

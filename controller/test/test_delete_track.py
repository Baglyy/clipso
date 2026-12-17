"""Supprimer une piste depuis la timeline."""

from PyQt6.QtWidgets import QMessageBox

from controller.test.conftest import import_files

Button = QMessageBox.StandardButton


def track_names(controller):
    return [track.name for track in controller.project.tracks]


class Questions(list):
    answer: dict


def test_added_empty_track_is_deleted_without_question(controller, window):
    controller.new_project()
    panel = window.editor_page.timelinePanel
    panel.add_track_requested.emit("audio")
    assert track_names(controller)[-1] == "Audio 2"

    panel.headers[-1].delete_button.click()
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]
    assert [track["name"] for track in window.editor_page.timeline.tracks] == ["Vidéo 2", "Vidéo 1", "Audio 1"]
    assert len(panel.headers) == 3

    # Annuler la remet
    controller.undo()
    assert track_names(controller)[-1] == "Audio 2"


def test_track_with_clips_asks_first(controller, window, media_files, qtbot, monkeypatch):
    questions = Questions()

    def question(parent, title, text, *args):
        questions.append(text)
        return answers.pop(0)

    answers = [Button.No, Button.Yes]
    monkeypatch.setattr(QMessageBox, "question", question)
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.add_track("overlay")
    controller.place_media(0)  # sur la nouvelle piste vidéo, au-dessus
    editor = window.editor_page
    editor.select_clip(editor.timeline.tracks[0]["clips"][0])
    assert controller.selected_clip is not None

    editor.timelinePanel.track_delete_requested.emit(0)
    assert "contient 1 clip" in questions[0]
    assert track_names(controller)[0] == "Vidéo 3"

    editor.timelinePanel.track_delete_requested.emit(0)
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]
    assert controller.selected_clip is None
    assert sum(len(track.clips) for track in controller.project.tracks) == 0


def test_last_tracks_cannot_be_deleted(controller, window, messages):
    controller.new_project()
    headers = window.editor_page.timelinePanel.headers
    assert all(header.delete_problem for header in headers)
    window.editor_page.timelinePanel.track_delete_requested.emit(1)
    assert "vidéo principale" in messages[0][1]
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]


def test_lock_updates_the_trash(controller, window, messages):
    controller.new_project()
    controller.add_track("audio")
    panel = window.editor_page.timelinePanel
    header = panel.headers[-1]
    assert header.delete_problem is None

    header.lock_button.click()
    assert "verrouillée" in header.delete_problem
    panel.track_delete_requested.emit(len(panel.headers) - 1)
    assert "verrouillée" in messages[0][1]
    assert track_names(controller)[-1] == "Audio 2"

    header.lock_button.click()
    assert header.delete_problem is None

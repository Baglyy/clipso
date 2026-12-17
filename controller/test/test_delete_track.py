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


def test_only_main_track_is_kept(controller, window, messages):
    controller.new_project()
    headers = window.editor_page.timelinePanel.headers
    assert [header.delete_problem is None for header in headers] == [True, False, True]
    window.editor_page.timelinePanel.track_delete_requested.emit(1)
    assert "piste principale" in messages[0][1]
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]


def test_delete_default_video_track_then_import_image(controller, window, media_files, qtbot):
    """Le cas de la capture : Vidéo 2 sélectionnée, Suppr. L'image importée ensuite va sur Vidéo 1."""
    controller.new_project()
    editor = window.editor_page
    editor.timelinePanel.headers[0].clicked.emit()
    editor.menu_actions["Supprimer"].trigger()
    assert track_names(controller) == ["Vidéo 1", "Audio 1"]

    import_files(controller, qtbot, [media_files["image"], media_files["audio"]])
    controller.place_media(0)
    controller.place_media(1)
    assert [len(track.clips) for track in controller.project.tracks] == [1, 1]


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


def test_delete_key_deletes_selected_track(controller, window):
    controller.new_project()
    controller.add_track("audio")
    editor = window.editor_page
    panel = editor.timelinePanel
    panel.headers[-1].clicked.emit()
    assert controller.selected_track is controller.project.tracks[-1]
    assert panel.headers[-1].property("selected") is True
    assert panel.timelineSelectionLabel.text() == "Piste Audio 2"

    editor.menu_actions["Supprimer"].trigger()  # touche Suppr
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]
    assert controller.selected_track is None
    assert not any(header.property("selected") for header in panel.headers)


def test_toolbar_trash_deletes_selected_track(controller, window):
    controller.new_project()
    controller.add_track("effect")
    window.editor_page.timelinePanel.headers[0].clicked.emit()
    window.editor_page.timelinePanel.deleteButton.click()
    assert track_names(controller) == ["Vidéo 2", "Vidéo 1", "Audio 1"]


def test_track_and_clip_are_never_both_selected(controller, window, media_files, qtbot):
    controller.new_project()
    import_files(controller, qtbot, [media_files["image"]])
    controller.place_media(0)
    editor = window.editor_page
    panel = editor.timelinePanel

    editor.select_clip(editor.timeline.tracks[0]["clips"][0])
    panel.headers[2].clicked.emit()
    assert controller.selected_clip is None and editor.timeline.selected is None
    assert controller.selected_track is controller.project.tracks[2]

    editor.select_clip(editor.timeline.tracks[0]["clips"][0])
    assert controller.selected_track is None
    assert not any(header.property("selected") for header in panel.headers)
    # Suppr supprime alors le clip, pas une piste
    editor.menu_actions["Supprimer"].trigger()
    assert controller.project.tracks[0].clips == []
    assert len(controller.project.tracks) == 3


def test_selection_survives_refresh_and_kept_track_is_explained(controller, window, messages):
    controller.new_project()
    panel = window.editor_page.timelinePanel
    panel.headers[1].clicked.emit()  # Vidéo 1, la piste principale
    controller.refresh()
    assert panel.headers[1].property("selected") is True
    window.editor_page.menu_actions["Supprimer"].trigger()
    assert "piste principale" in messages[0][1]
    assert len(controller.project.tracks) == 3


def test_undo_forgets_a_track_that_no_longer_exists(controller, window):
    controller.new_project()
    controller.add_track("audio")
    window.editor_page.timelinePanel.headers[-1].clicked.emit()
    controller.undo()  # la piste ajoutée disparaît
    assert controller.selected_track is None
    assert not any(header.property("selected") for header in window.editor_page.timelinePanel.headers)


def test_identical_tracks_are_told_apart(controller, window):
    controller.new_project()
    first = controller.add_track("effect") or controller.project.tracks[0]
    controller.project.tracks.insert(0, type(first)(first.name, first.kind))
    controller.refresh()
    window.editor_page.timelinePanel.headers[1].clicked.emit()
    selected = controller.selected_track
    window.editor_page.menu_actions["Supprimer"].trigger()
    assert all(track is not selected for track in controller.project.tracks)
    assert controller.project.tracks[0].kind == "effect"

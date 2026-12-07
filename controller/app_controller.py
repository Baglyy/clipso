"""Controller principal : relie la fenêtre (view) au projet (model)."""

from dataclasses import asdict
from pathlib import Path

from PyQt6.QtCore import QRectF, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog

from controller.audio_player import AudioPlayer
from controller.workers import EstimateWorker, ExportWorker, ImportWorker, PreviewWorker
from model.effects import EFFECTS, TIMED_EFFECTS, effect_thumbnail
from model.export import ExportSettings, image_box, preview_frame
from model.media import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from model.project import Project
from model.settings import AudioSettings, Blur, Effect, Filters, ImageSettings, TextStyle
from view.dialogs.export_dialog import ExportDialog
from view.format import mm_ss, percent, seconds_text
from view.main_window import MainWindow

EXTENSIONS = sorted(VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | IMAGE_EXTENSIONS)
MEDIA_FILTER = "Médias (" + " ".join("*" + extension for extension in EXTENSIONS) + ")"
MEDIA_COLORS = ["#5B7898", "#AE7657", "#4E8885", "#6A8A5A", "#76604F", "#C9A27E", "#D9B8C8"]
SETTINGS_CLASSES = {"image": ImageSettings, "filters": Filters, "blur": Blur, "audio": AudioSettings, "effect": Effect}


class AppController:
    def __init__(self, window: MainWindow):
        self.window = window
        self.editor = window.editor_page
        self.project = Project()
        self.selected_clip = None
        self.selected_view_clip = None
        # pour retrouver le clip du model à partir du dict affiché dans la timeline
        self.view_clips = {}
        self.import_errors = []
        self.import_worker = None
        self.export_worker = None
        self.estimate_worker = None
        self.preview_worker = PreviewWorker()
        self.preview_worker.frame_ready.connect(self.show_preview_frame)
        self.preview_worker.start()
        self.audio_player = AudioPlayer()

        home = window.home_page
        self.aspect_buttons = {
            home.formatLandscapeButton: "16:9",
            home.formatVerticalButton: "9:16",
            home.formatSquareButton: "1:1",
        }
        home.createProjectButton.clicked.connect(self.new_project)
        home.importMediaButton.clicked.connect(self.new_project_from_media)
        # TODO: openProjectButton et projets récents, quand les projets seront enregistrés en .json

        self.editor.mediaPanel.importButton.clicked.connect(self.import_media)
        self.editor.mediaPanel.media_activated.connect(self.place_media)
        self.editor.timeline.media_dropped.connect(self.drop_media)
        self.editor.timeline.clip_selected.connect(self.select_clip)
        self.editor.timeline.clip_moved.connect(self.move_clip)
        self.editor.timeline.clip_trimmed.connect(self.trim_clip)
        self.editor.cut_requested.connect(self.cut_clip)
        self.editor.delete_requested.connect(self.delete_clip)
        self.editor.timelinePanel.addTextButton.clicked.connect(self.add_text)
        self.editor.mediaPanel.effect_activated.connect(
            lambda kind: self.place_effect(kind, self.editor.timeline.position)
        )
        self.editor.timeline.effect_dropped.connect(self.place_effect)
        self.editor.propertiesPanel.add_requested.connect(
            lambda tab: self.editor.mediaPanel.show_effects() if tab == "effect" else self.add_text()
        )
        self.editor.mediaPanel.set_effects(
            [
                {"key": key, "name": name, "kind": "effect", "thumbnail": to_qimage(effect_thumbnail(key))}
                for key, name in EFFECTS.items()
            ]
        )
        self.editor.timelinePanel.track_hidden_toggled.connect(self.set_track_hidden)
        self.editor.timelinePanel.track_locked_toggled.connect(self.set_track_locked)
        self.editor.propertiesPanel.settings_changed.connect(self.change_settings)
        self.editor.export_requested.connect(self.show_export)
        self.editor.position_shown.connect(self.request_preview)
        self.editor.playback_clock = self.audio_player.position
        self.editor.playback_started.connect(self.audio_player.play)
        self.editor.playback_stopped.connect(self.audio_player.pause)
        self.editor.previewPanel.volumeButton.toggled.connect(self.audio_player.set_muted)
        volume_slider = self.editor.previewPanel.volumeSlider
        volume_slider.valueChanged.connect(self.audio_player.set_volume)
        self.audio_player.set_volume(volume_slider.value())

    def close(self):
        self.editor.pause()
        self.audio_player.close()
        self.preview_worker.stop()

    # Projet

    def new_project(self):
        self.editor.pause()
        aspect = "16:9"
        for button, value in self.aspect_buttons.items():
            if button.isChecked():
                aspect = value
        self.project = Project(aspect=aspect)
        self.selected_clip = None
        self.refresh()
        self.window.show_editor()

    def new_project_from_media(self):
        self.new_project()
        self.import_media()

    def refresh(self):
        project = self.project
        thumbnails = {}
        media_list = []
        for index, media in enumerate(project.media):
            thumbnails[id(media)] = to_qimage(media.thumbnail)
            media_list.append(
                {
                    "index": index,
                    "name": media.name,
                    "kind": media.kind,
                    "duration": "" if media.kind == "image" else mm_ss(media.duration),
                    "color": MEDIA_COLORS[index % len(MEDIA_COLORS)],
                    "thumbnail": thumbnails[id(media)],
                    "peaks": media.peaks,
                    "used": project.is_used(media),
                }
            )

        self.view_clips = {}
        selected_view_clip = None
        tracks = []
        for track in project.tracks:
            clips = []
            for clip in track.clips:
                view_clip = {
                    "kind": clip.kind,
                    "name": clip.name,
                    "start": clip.start,
                    "duration": clip.duration,
                    "text": effect_summary(clip) if clip.effect else clip.text,
                }
                if clip.media:
                    view_clip["color"] = MEDIA_COLORS[project.media.index(clip.media) % len(MEDIA_COLORS)]
                    view_clip["thumbnail"] = thumbnails[id(clip.media)]
                    view_clip["peaks"] = clip_peaks(clip)
                clips.append(view_clip)
                self.view_clips[id(view_clip)] = clip
                if clip is self.selected_clip:
                    selected_view_clip = view_clip
            tracks.append(
                {"name": track.name, "kind": track.kind, "hidden": track.hidden, "locked": track.locked, "clips": clips}
            )

        # avant load_project, qui demande l'image courante : sinon elle serait calculée avec l'ancien projet
        self.preview_worker.rebuild(project)
        self.audio_player.set_project(project)
        self.editor.load_project(project.name, media_list, tracks, project.duration, self.editor.timeline.position)
        self.editor.previewPanel.set_format(project.aspect, project.resolution, project.fps)
        if selected_view_clip:
            self.editor.select_clip(selected_view_clip)
        else:
            self.selected_view_clip = None
            self.editor.clear_selection()

    # Import

    def import_media(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window, "Importer des médias", str(Path.home()), MEDIA_FILTER)
        if paths:
            self.add_media(paths)

    def add_media(self, paths: list[str]):
        self.import_errors = []
        new_paths = []
        for path in paths:
            if self.project.has_media(path) or path in new_paths:
                self.import_errors.append(f"{Path(path).name} est déjà importé")
            else:
                new_paths.append(path)
        if not new_paths:
            self.show_import_errors()
            return

        worker = ImportWorker(new_paths, self.window)
        worker.imported.connect(self.media_imported)
        worker.failed.connect(self.import_errors.append)
        worker.progress.connect(self.editor.mediaPanel.set_importing)
        worker.finished.connect(self.import_finished)
        self.import_worker = worker
        self.editor.mediaPanel.set_importing(0, len(new_paths))
        worker.start()

    def media_imported(self, media):
        self.project.add_media(media)
        self.refresh()

    def import_finished(self):
        self.import_worker.deleteLater()
        self.import_worker = None
        self.show_import_errors()

    def show_import_errors(self):
        if self.import_errors:
            message = "Certains fichiers n'ont pas été importés :\n\n" + "\n".join(self.import_errors)
            QMessageBox.warning(self.window, "Import", message)

    # Timeline

    def place_media(self, index: int):
        self.try_place(index, None, None)

    def drop_media(self, index: int, track_index: int, seconds: float):
        self.try_place(index, self.project.tracks[track_index], seconds)

    def try_place(self, index, track, start):
        try:
            self.project.place(self.project.media[index], track, start)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def add_text(self):
        try:
            clip = self.project.add_text(self.editor.timeline.position)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.selected_clip = clip
        self.refresh()
        text_edit = self.editor.propertiesPanel.textPage.textContentEdit
        text_edit.setFocus()
        text_edit.selectAll()

    def place_effect(self, kind: str, start: float):
        self.selected_clip = self.project.add_effect(kind, start)
        self.refresh()

    def set_track_hidden(self, index: int, hidden: bool):
        self.project.tracks[index].hidden = hidden
        self.update_preview()

    def set_track_locked(self, index: int, locked: bool):
        self.project.tracks[index].locked = locked
        self.editor.timeline.tracks[index]["locked"] = locked

    def move_clip(self, view_clip: dict, track_index: int, start: float):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        try:
            self.project.move(clip, self.project.tracks[track_index], start)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def trim_clip(self, view_clip: dict, edge: str, seconds: float):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        try:
            if edge == "start":
                self.project.trim_start(clip, seconds)
            else:
                self.project.trim_end(clip, seconds)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def cut_clip(self):
        if self.selected_clip is None:
            QMessageBox.information(self.window, "Timeline", "Sélectionnez d'abord le clip à couper.")
            return
        try:
            self.selected_clip = self.project.cut(self.selected_clip, self.editor.timeline.position)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def delete_clip(self):
        if self.selected_clip is None:
            return
        try:
            self.project.delete(self.selected_clip)
        except ValueError as error:
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.selected_clip = None
        self.refresh()

    # Propriétés

    def select_clip(self, view_track: dict, view_clip: dict):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        self.selected_clip = clip
        self.selected_view_clip = view_clip
        text_values = asdict(clip.text_style)
        text_values["text"] = clip.text
        panel = self.editor.propertiesPanel
        panel.set_values(
            {
                "text": text_values,
                "image": asdict(clip.image),
                "filters": asdict(clip.filters),
                "blur": asdict(clip.blur),
                "audio": asdict(clip.audio),
                "effect": asdict(clip.effect or Effect()),
            }
        )
        if clip.kind == "image":
            media = clip.media
            info = f"{media.path.suffix[1:].upper()} · {media.width} × {media.height}"
            panel.imagePage.set_image(media.name, info, to_qimage(media.thumbnail))
        self.update_selection_box()

    def change_settings(self, tab: str, values: dict):
        clip = self.selected_clip
        if clip is None:
            return
        if tab == "text":
            clip.text = values.pop("text")
            clip.text_style = TextStyle(**values)
            # on met à jour juste le clip affiché, sinon le curseur de la zone de texte sauterait
            self.selected_view_clip["text"] = clip.text
            self.selected_view_clip["name"] = clip.name
            self.editor.timeline.update()
        else:
            setattr(clip, tab, SETTINGS_CLASSES[tab](**values))
            if clip.effect:
                self.selected_view_clip["text"] = effect_summary(clip)
                self.editor.timeline.update()
        self.update_preview()

    # Aperçu

    def update_preview(self):
        self.preview_worker.rebuild(self.project)
        self.audio_player.set_project(self.project)
        self.request_preview(self.editor.timeline.position)

    def request_preview(self, seconds: float):
        self.preview_worker.request(seconds)
        self.update_selection_box()

    def show_preview_frame(self, frame):
        self.editor.previewPanel.show_image(to_qimage(frame))

    def update_selection_box(self):
        clip = self.selected_clip
        seconds = self.editor.timeline.position
        box = None
        if clip is not None and clip.kind == "image" and clip.start <= seconds < clip.end:
            track = next(track for track in self.project.tracks if any(c is clip for c in track.clips))
            if not track.hidden:
                width, height = size = self.project.frame_size()
                x, y, box_width, box_height = image_box(clip, size, size)
                box = QRectF(x / width, y / height, box_width / width, box_height / height)
        self.editor.previewPanel.videoView.set_selection(box)

    # Export

    def show_export(self):
        self.editor.pause()
        project = self.project
        if project.duration == 0:
            QMessageBox.information(self.window, "Export", "Le projet est vide : importez des médias avant d'exporter.")
            return

        dialog = ExportDialog(self.window)
        dialog.set_project(
            project.name, project.duration, project.aspect, project.resolution, project.fps, str(default_folder())
        )
        dialog.set_thumbnail(to_qimage(preview_frame(project, project.duration / 2)))

        # on attend que l'utilisateur ait fini de bouger le curseur avant de relancer le calcul
        timer = QTimer(dialog)
        timer.setSingleShot(True)
        timer.setInterval(400)
        timer.timeout.connect(lambda: self.start_estimate(dialog))
        dialog.settings_changed.connect(timer.start)
        self.start_estimate(dialog)

        accepted = dialog.exec()
        timer.stop()
        self.stop_estimate()
        if accepted:
            self.start_export(settings_from(dialog))

    def start_estimate(self, dialog: ExportDialog):
        self.stop_estimate()
        dialog.set_estimated_size(None)
        worker = EstimateWorker(self.project, settings_from(dialog), self.window)
        worker.estimated.connect(dialog.set_estimated_size)
        self.estimate_worker = worker
        worker.start()

    def stop_estimate(self):
        if self.estimate_worker is not None:
            self.estimate_worker.cancel()
            # le thread s'arrête à la prochaine image : on l'attend pour ne pas le détruire en marche
            self.estimate_worker.wait()
            self.estimate_worker.deleteLater()
            self.estimate_worker = None

    def start_export(self, settings: ExportSettings):
        if settings.path.exists():
            answer = QMessageBox.question(self.window, "Export", f"{settings.path.name} existe déjà. Le remplacer ?")
            if answer != QMessageBox.StandardButton.Yes:
                return

        progress = QProgressDialog("Export en cours…", "Annuler", 0, 100, self.window)
        progress.setWindowTitle("Export")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setMinimumDuration(0)
        progress.setValue(0)

        worker = ExportWorker(self.project, settings, self.window)
        worker.progress.connect(progress.setValue)
        progress.canceled.connect(worker.cancel)
        worker.succeeded.connect(lambda path: self.export_done(progress, f"Vidéo exportée :\n{path}"))
        worker.failed.connect(lambda error: self.export_done(progress, f"L'export a échoué :\n{error}", True))
        worker.cancelled.connect(lambda: self.export_done(progress, "Export annulé."))
        worker.finished.connect(worker.deleteLater)
        self.export_worker = worker
        worker.start()

    def export_done(self, progress: QProgressDialog, message: str, failed: bool = False):
        progress.close()
        self.export_worker = None
        if failed:
            QMessageBox.warning(self.window, "Export", message)
        else:
            QMessageBox.information(self.window, "Export", message)


def settings_from(dialog: ExportDialog) -> ExportSettings:
    values = dialog.settings()
    values["folder"] = Path(values["folder"]).expanduser()
    return ExportSettings(**values)


def default_folder() -> Path:
    movies = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
    return Path(movies or Path.home()) / "Clipso"


def to_qimage(frame) -> QImage | None:
    if frame is None:
        return None
    height, width, _ = frame.shape
    # copy() : sinon la QImage dépend du tableau NumPy, qui peut être supprimé
    return QImage(frame.data, width, height, 3 * width, QImage.Format.Format_RGB888).copy()


def effect_summary(clip) -> str:
    """Réglage d'un clip d'effet, affiché dans la timeline."""
    effect = clip.effect
    if effect.kind in TIMED_EFFECTS:
        start, end = ("Entrée", "Sortie") if effect.kind == "fade" else ("Montée", "Descente")
        return f"{start} {seconds_text(effect.fade_in)} · {end} {seconds_text(effect.fade_out)}"
    return f"Intensité {percent(effect.intensity)}"


def clip_peaks(clip) -> list[float]:
    """Partie de la forme d'onde du média qui correspond au clip."""
    peaks = clip.media.peaks
    if not peaks or not clip.media.duration:
        return peaks
    start = int(clip.in_point / clip.media.duration * len(peaks))
    end = int((clip.in_point + clip.duration) / clip.media.duration * len(peaks))
    return peaks[start : max(end, start + 1)]

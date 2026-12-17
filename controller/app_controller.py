"""Controller principal : relie la fenêtre (view) au projet (model)."""

import copy
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QRectF, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QProgressDialog

from controller.audio_player import AudioPlayer
from controller.workers import EstimateWorker, ExportWorker, ImportWorker, PreviewWorker
from model.effects import ANIMATION_DURATION, EFFECTS, TIMED_EFFECTS, effect_thumbnail
from model.export import ExportSettings, image_box, preview_frame, text_box
from model.media import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS, Media
from model.preview import PREVIEW_RESOLUTION
from model.project import IMAGE_DURATION, Project
from model.project_file import EXTENSION, ProjectFileError, build_project, project_data, read, save
from model.recent_projects import RecentProject, RecentProjects
from model.settings import AudioSettings, Blur, Effect, Filters, ImageSettings, TextStyle
from view.dialogs.export_dialog import ExportDialog
from view.format import mm_ss, percent, seconds_text, when
from view.main_window import MainWindow

EXTENSIONS = sorted(VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | IMAGE_EXTENSIONS)
MEDIA_FILTER = "Médias (" + " ".join("*" + extension for extension in EXTENSIONS) + ")"
IMAGE_FILTER = "Images (" + " ".join("*" + extension for extension in sorted(IMAGE_EXTENSIONS)) + ")"
MEDIA_COLORS = ["#5B7898", "#AE7657", "#4E8885", "#6A8A5A", "#76604F", "#C9A27E", "#D9B8C8"]
PROJECT_FILTER = f"Projets Clipso (*{EXTENSION})"
HISTORY_SIZE = 50
FORBIDDEN_NAME_CHARACTERS = '/\\:*?"<>|'
GESTURE_PAUSE = 1.0  # en secondes : au-delà, un nouveau réglage compte comme une nouvelle modification
# mêmes limites que les curseurs des onglets Image et Texte
MAX_IMAGE_SCALE = 200
MIN_TEXT_SIZE, MAX_TEXT_SIZE = 12, 200
SETTINGS_CLASSES = {"image": ImageSettings, "filters": Filters, "blur": Blur, "audio": AudioSettings, "effect": Effect}


class AppController:
    def __init__(self, window: MainWindow):
        self.window = window
        self.editor = window.editor_page
        self.project = Project()
        self.project_path = None  # fichier du projet, None tant qu'il n'a pas été enregistré
        self.saved_data = project_data(self.project)  # pour savoir s'il y a des modifications non enregistrées
        self.recent = RecentProjects(recent_projects_file())
        self.open_worker = None
        self.selected_clip = None
        self.selected_view_clip = None
        self.selected_track = None  # piste choisie en cliquant sur son en-tête (jamais en même temps qu'un clip)
        # copies du projet avant chaque modification, pour Annuler et Rétablir
        self.undo_stack = []
        self.redo_stack = []
        self.last_setting = None
        # taille du clip au moment où on attrape son cadre dans l'aperçu
        self.grabbed_size = None
        self.box_remembered = False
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
        home.openProjectButton.clicked.connect(self.open_project_dialog)
        home.recent_opened.connect(self.open_project)
        home.recent_removed.connect(self.remove_recent)
        window.close_guard = self.confirm_discard
        self.refresh_home()

        self.editor.new_requested.connect(self.new_project_from_menu)
        self.editor.open_requested.connect(self.open_project_dialog)
        self.editor.save_requested.connect(self.save)
        self.editor.save_as_requested.connect(self.save_as)
        self.editor.home_requested.connect(self.refresh_home)

        self.editor.mediaPanel.importButton.clicked.connect(self.import_media)
        self.editor.mediaPanel.media_activated.connect(self.place_media)
        self.editor.mediaPanel.files_dropped.connect(self.add_media)
        self.editor.timeline.media_dropped.connect(self.drop_media)
        self.editor.timeline.clip_selected.connect(self.select_clip)
        self.editor.timeline.clip_moved.connect(self.move_clip)
        self.editor.timeline.clip_trimmed.connect(self.trim_clip)
        self.editor.cut_requested.connect(self.cut_clip)
        self.editor.undo_requested.connect(self.undo)
        self.editor.redo_requested.connect(self.redo)
        self.editor.rename_requested.connect(self.rename_project)
        self.editor.timelinePanel.add_track_requested.connect(self.add_track)
        self.editor.timelinePanel.track_delete_requested.connect(self.delete_track)
        self.editor.timelinePanel.track_selected.connect(self.select_track)
        self.editor.propertiesPanel.imagePage.replace_requested.connect(self.replace_image)
        self.editor.delete_requested.connect(self.delete_selection)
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
        video_view = self.editor.previewPanel.videoView
        video_view.clicked.connect(self.pick_clip)
        video_view.box_grabbed.connect(self.grab_box)
        video_view.box_dragged.connect(self.drag_box)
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
        self.window.close_guard = None
        self.editor.pause()
        self.audio_player.close()
        self.preview_worker.stop()

    # Projet

    def new_project(self) -> bool:
        if not self.confirm_discard():
            return False
        aspect = "16:9"
        for button, value in self.aspect_buttons.items():
            if button.isChecked():
                aspect = value
        self.set_project(Project(aspect=aspect), None)
        self.window.show_editor()
        return True

    def new_project_from_media(self):
        if self.new_project():
            self.import_media()

    def new_project_from_menu(self):
        # le format se choisit sur la page d'accueil
        if self.confirm_discard():
            # l'utilisateur a déjà répondu : « Créer » sur l'accueil ne doit pas reposer la question
            self.saved_data = project_data(self.project)
            self.refresh_home()
            self.window.show_home()

    def set_project(self, project: Project, path: Path | None, modified: bool = False):
        self.editor.pause()
        self.project = project
        self.project_path = path
        # modified : le projet ouvert n'est déjà plus celui du fichier (clips retirés, média retrouvé ailleurs)
        self.saved_data = {} if modified else project_data(project)
        self.selected_clip = None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.last_setting = None
        self.update_history()
        self.editor.timeline.set_position(0)
        self.refresh()

    def is_modified(self) -> bool:
        return project_data(self.project) != self.saved_data

    def confirm_discard(self) -> bool:
        """Avant de quitter le projet : propose d'enregistrer les modifications. False si l'utilisateur annule."""
        self.editor.pause()
        if not self.is_modified():
            return True
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self.window,
            "Modifications non enregistrées",
            f"Enregistrer les modifications de « {self.project.name} » ?",
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Save,
        )
        if answer == buttons.Save:
            return self.save()
        return answer == buttons.Discard

    # Enregistrement

    def save(self) -> bool:
        if self.project_path is None:
            return self.save_as()
        return self.write(self.project_path)

    def save_as(self) -> bool:
        folder = self.project_path.parent if self.project_path else projects_folder()
        suggested = folder / f"{self.project.name}{EXTENSION}"
        path, _ = QFileDialog.getSaveFileName(self.window, "Enregistrer le projet", str(suggested), PROJECT_FILTER)
        if not path:
            return False
        path = Path(path)
        if path.suffix.lower() != EXTENSION:
            path = path.with_name(path.name + EXTENSION)
        return self.write(path)

    def write(self, path: Path) -> bool:
        try:
            save(self.project, path)
        except OSError as error:
            QMessageBox.warning(self.window, "Enregistrement", f"Impossible d'enregistrer {path.name} :\n{error}")
            return False
        self.project_path = path
        self.saved_data = project_data(self.project)
        self.editor.projectNameLabel.setText(self.project.name)
        self.save_thumbnail(path)
        self.add_recent(path, datetime.now())
        self.update_save_status()
        return True

    def update_save_status(self):
        if self.project_path is None:
            text = "non enregistré"
        elif self.is_modified():
            text = "modifications non enregistrées"
        else:
            text = "enregistré " + when(file_date(self.project_path), datetime.now())
        self.editor.set_save_status(text)

    def rename_project(self):
        """Le nom du projet est celui de son fichier : un projet enregistré est renommé sur le disque."""
        name, ok = QInputDialog.getText(self.window, "Renommer le projet", "Nom du projet :", text=self.project.name)
        name = name.strip()
        if not ok or not name or name == self.project.name:
            return
        if any(character in FORBIDDEN_NAME_CHARACTERS for character in name):
            QMessageBox.warning(
                self.window,
                "Renommer",
                f"Un nom de projet ne peut pas contenir ces caractères : {FORBIDDEN_NAME_CHARACTERS}",
            )
            return
        old_path = self.project_path
        if old_path is not None:
            new_path = old_path.with_name(name + EXTENSION)
            if new_path.exists():
                QMessageBox.warning(self.window, "Renommer", f"Un projet « {name} » existe déjà dans ce dossier.")
                return
            try:
                old_path.rename(new_path)
            except OSError as error:
                QMessageBox.warning(self.window, "Renommer", f"Impossible de renommer {old_path.name} :\n{error}")
                return
            self.project_path = new_path
        self.project.name = name
        self.editor.projectNameLabel.setText(name)
        if old_path is not None:
            self.recent.remove(str(old_path))
            self.save_thumbnail(self.project_path)
            self.add_recent(self.project_path, file_date(self.project_path))

    # Ouverture

    def busy(self) -> bool:
        """Un import ou une ouverture en cours remplirait le mauvais projet."""
        if self.open_worker is None and self.import_worker is None:
            return False
        QMessageBox.information(self.window, "Ouverture", "Attendez la fin de l'import en cours.")
        return True

    def open_project_dialog(self):
        if self.busy() or not self.confirm_discard():
            return
        folder = self.project_path.parent if self.project_path else projects_folder()
        path, _ = QFileDialog.getOpenFileName(self.window, "Ouvrir un projet", str(folder), PROJECT_FILTER)
        if path:
            self.open_project(path, confirmed=True)

    def open_project(self, path: str, confirmed: bool = False):
        if self.busy():
            return
        if not confirmed and not self.confirm_discard():
            return
        try:
            project_file = read(Path(path))
        except ProjectFileError as error:
            message = str(error)
            if not Path(path).exists() and self.recent.contains(path):
                self.remove_recent(path)
                message += "\n\nIl a été retiré des projets récents."
            QMessageBox.warning(self.window, "Ouverture", message)
            return

        relinked = self.locate_missing_media(project_file)
        paths = [media_path for media_path in project_file.media_paths if media_path.exists()]
        worker = ImportWorker([str(media_path) for media_path in paths], self.window)
        progress = QProgressDialog(f"Ouverture de {project_file.path.stem}…", None, 0, max(1, len(paths)), self.window)
        progress.setWindowTitle("Ouverture")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        # tout de suite, pour qu'on ne modifie pas le projet qui va être remplacé
        progress.setMinimumDuration(0)
        progress.setValue(0)
        loaded = {}
        worker.imported.connect(lambda media: loaded.setdefault(media.path, media))
        worker.progress.connect(lambda done, total: progress.setValue(done))
        worker.finished.connect(lambda: self.project_loaded(project_file, loaded, relinked, progress))
        self.open_worker = worker
        worker.start()

    def locate_missing_media(self, project_file) -> bool:
        """Demande où sont les médias introuvables. Renvoie True si au moins un a été retrouvé."""
        relinked = False
        searched = set()
        for index, media_path in enumerate(project_file.media_paths):
            if media_path.exists():
                continue
            # un dossier déplacé : les autres médias sont sûrement au même endroit que celui qu'on vient de retrouver
            nearby = next(
                (folder / media_path.name for folder in searched if (folder / media_path.name).exists()), None
            )
            if nearby is None:
                nearby = self.ask_media_location(media_path, project_file.path.parent)
            if nearby is not None:
                project_file.media_paths[index] = nearby
                searched.add(nearby.parent)
                relinked = True
        return relinked

    def ask_media_location(self, media_path: Path, folder: Path) -> Path | None:
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self.window,
            "Fichier introuvable",
            f"Le fichier « {media_path.name} » est introuvable :\n{media_path}\n\n"
            "Voulez-vous le rechercher ? Sinon, ses clips seront retirés du projet.",
            buttons.Yes | buttons.No,
            buttons.Yes,
        )
        if answer != buttons.Yes:
            return None
        extension = media_path.suffix.lower()
        file_filter = f"{media_path.name} (*{extension});;{MEDIA_FILTER}"
        path, _ = QFileDialog.getOpenFileName(self.window, f"Où est {media_path.name} ?", str(folder), file_filter)
        return Path(path) if path else None

    def project_loaded(self, project_file, loaded: dict, relinked: bool, progress: QProgressDialog):
        progress.close()
        self.open_worker.deleteLater()
        self.open_worker = None
        media = [loaded.get(media_path) for media_path in project_file.media_paths]
        project, removed = build_project(project_file, media)
        self.set_project(project, project_file.path, modified=bool(removed) or relinked)
        # projet enregistré avant que Clipso garde une miniature
        if self.recent.thumbnail(str(project_file.path)) is None:
            self.save_thumbnail(project_file.path)
        self.add_recent(project_file.path, file_date(project_file.path))
        self.window.show_editor()
        if removed:
            names = "\n".join(removed)
            QMessageBox.warning(
                self.window,
                "Ouverture",
                f"Ces fichiers sont introuvables ou illisibles, leurs clips ont été retirés :\n\n{names}\n\n"
                "Le fichier du projet n'est pas modifié tant que vous n'enregistrez pas.",
            )

    # Projets récents

    def add_recent(self, path: Path, saved_at: datetime):
        project = self.project
        self.recent.add(
            RecentProject(str(path), project.name, project.aspect, project.duration, saved_at.isoformat("T", "seconds"))
        )
        self.refresh_home()

    def save_thumbnail(self, path: Path):
        """L'image du milieu du montage, comme dans la fenêtre d'export."""
        frame = None
        if self.project.duration > 0:
            try:
                frame = preview_frame(self.project, self.project.duration / 2)
            except Exception:
                # média illisible… : la ligne garde sa couleur, ce n'est pas une raison d'empêcher l'enregistrement
                frame = None
        self.recent.save_thumbnail(str(path), frame)

    def remove_recent(self, path: str):
        self.recent.remove(path)
        self.refresh_home()

    def refresh_home(self):
        now = datetime.now()
        projects = []
        for index, project in enumerate(self.recent.projects):
            thumbnail = self.recent.thumbnail(project.path)
            projects.append(
                {
                    "path": project.path,
                    "title": project.name,
                    "meta": f"{project.aspect} · modifié {when(project.saved_date, now)}",
                    "duration": mm_ss(project.duration),
                    "color": MEDIA_COLORS[index % len(MEDIA_COLORS)],
                    "image": QImage(str(thumbnail)) if thumbnail else None,
                }
            )
        self.window.home_page.set_recent_projects(projects)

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
                    "seconds": media.duration or IMAGE_DURATION,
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
                    view_clip["keyframes"] = clip_marks(clip, clip.media.keyframes)
                    view_clip["scenes"] = clip_marks(clip, clip.media.scenes)
                clips.append(view_clip)
                self.view_clips[id(view_clip)] = clip
                if clip is self.selected_clip:
                    selected_view_clip = view_clip
            tracks.append(
                {
                    "name": track.name,
                    "kind": track.kind,
                    "hidden": track.hidden,
                    "locked": track.locked,
                    "clips": clips,
                    "delete_problem": project.delete_track_problem(track),
                }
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
        self.show_selected_track()
        self.update_save_status()

    def show_selected_track(self):
        """Remet en valeur la piste sélectionnée après une mise à jour de la timeline (si elle existe encore)."""
        index = next((i for i, track in enumerate(self.project.tracks) if track is self.selected_track), None)
        if index is None:
            self.selected_track = None
        else:
            self.editor.timelinePanel.timelineSelectionLabel.setText(f"Piste {self.selected_track.name}")
        self.editor.timelinePanel.select_track(index)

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
        self.remember()
        try:
            self.project.place(self.project.media[index], track, start)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def add_text(self):
        self.remember()
        try:
            clip = self.project.add_text(self.editor.timeline.position)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.selected_clip = clip
        self.refresh()
        self.skip_intro(clip)
        text_edit = self.editor.propertiesPanel.textPage.textContentEdit
        text_edit.setFocus()
        text_edit.selectAll()

    def place_effect(self, kind: str, start: float):
        self.remember()
        self.selected_clip = self.project.add_effect(kind, start)
        self.refresh()

    def add_track(self, kind: str):
        self.remember()
        self.project.add_track(kind)
        self.refresh()

    def set_track_hidden(self, index: int, hidden: bool):
        self.remember()
        self.project.tracks[index].hidden = hidden
        self.update_preview()

    def select_track(self, index: int):
        self.selected_track = self.project.tracks[index]
        self.selected_clip = None
        self.selected_view_clip = None
        self.editor.clear_selection()
        self.show_selected_track()
        self.update_selection_box()

    def delete_selection(self):
        """Touche Suppr : la piste sélectionnée, sinon le clip sélectionné."""
        if self.selected_track is not None:
            # « is » : deux pistes vides de même nom sont égales pour une dataclass
            self.delete_track(next(i for i, track in enumerate(self.project.tracks) if track is self.selected_track))
        else:
            self.delete_clip()

    def delete_track(self, index: int):
        track = self.project.tracks[index]
        problem = self.project.delete_track_problem(track)
        if problem:
            QMessageBox.warning(self.window, "Timeline", problem)
            return
        if track.clips:
            count = len(track.clips)
            clips = "1 clip" if count == 1 else f"{count} clips"
            answer = QMessageBox.question(
                self.window,
                "Supprimer la piste",
                f"La piste « {track.name} » contient {clips}. Les supprimer avec la piste ?\n\n"
                "Vous pourrez revenir en arrière avec Annuler (Ctrl+Z).",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.remember()
        self.project.delete_track(track)
        if self.selected_clip is not None and any(clip is self.selected_clip for clip in track.clips):
            self.selected_clip = None
        self.refresh()

    def set_track_locked(self, index: int, locked: bool):
        track = self.project.tracks[index]
        track.locked = locked
        self.editor.timeline.tracks[index]["locked"] = locked
        # la corbeille de l'en-tête suit le verrou, sans reconstruire toute la timeline
        self.editor.timelinePanel.headers[index].set_delete_problem(self.project.delete_track_problem(track))
        self.update_save_status()

    def move_clip(self, view_clip: dict, track_index: int, start: float):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        self.remember()
        try:
            self.project.move(clip, self.project.tracks[track_index], start)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def trim_clip(self, view_clip: dict, edge: str, seconds: float):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        self.remember()
        try:
            if edge == "start":
                self.project.trim_start(clip, seconds)
            else:
                self.project.trim_end(clip, seconds)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def cut_clip(self):
        if self.selected_clip is None:
            QMessageBox.information(self.window, "Timeline", "Sélectionnez d'abord le clip à couper.")
            return
        self.remember()
        try:
            self.selected_clip = self.project.cut(self.selected_clip, self.editor.timeline.position)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.refresh()

    def delete_clip(self):
        if self.selected_clip is None:
            return
        self.remember()
        try:
            self.project.delete(self.selected_clip)
        except ValueError as error:
            self.forget_last()
            QMessageBox.warning(self.window, "Timeline", str(error))
            return
        self.selected_clip = None
        self.refresh()

    def replace_image(self):
        """Autre image pour le clip sélectionné : position, taille et filtres sont gardés."""
        clip = self.selected_clip
        if clip is None or clip.kind != "image":
            return
        path, _ = QFileDialog.getOpenFileName(
            self.window, "Remplacer l'image", str(clip.media.path.parent), IMAGE_FILTER
        )
        if not path:
            return
        media = next((media for media in self.project.media if media.path.resolve() == Path(path).resolve()), None)
        if media is None:
            try:
                media = Media.from_file(path)
            except ValueError as error:
                QMessageBox.warning(self.window, "Remplacer l'image", str(error))
                return
            self.project.add_media(media)
        self.remember()
        clip.media = media
        self.refresh()

    # Annuler / Rétablir

    def remember(self):
        """À appeler juste avant de modifier le projet."""
        self.undo_stack.append(snapshot(self.project))
        del self.undo_stack[:-HISTORY_SIZE]
        self.redo_stack.clear()
        self.last_setting = None
        self.update_history()

    def forget_last(self):
        # le projet a refusé la modification : rien à annuler
        self.undo_stack.pop()
        self.update_history()

    def undo(self):
        self._travel(self.undo_stack, self.redo_stack)

    def redo(self):
        self._travel(self.redo_stack, self.undo_stack)

    def _travel(self, source: list, target: list):
        if not source:
            return
        target.append(snapshot(self.project))
        project = source.pop()
        # la bibliothèque et le nom ne reviennent pas en arrière : un média importé entre-temps reste là
        project.media = self.project.media
        project.name = self.project.name
        self.project = project
        self.selected_clip = None
        self.last_setting = None
        self.refresh()
        self.update_history()

    def update_history(self):
        self.editor.set_history(bool(self.undo_stack), bool(self.redo_stack))

    # Propriétés

    def select_clip(self, view_track: dict, view_clip: dict):
        clip = self.view_clips.get(id(view_clip))
        if clip is None:
            return
        self.selected_track = None
        self.editor.timelinePanel.select_track(None)
        self.selected_clip = clip
        self.selected_view_clip = view_clip
        self.show_settings(clip)
        if clip.kind == "image":
            media = clip.media
            info = f"{media.path.suffix[1:].upper()} · {media.width} × {media.height}"
            page = self.editor.propertiesPanel.imagePage
            page.set_image(media.name, info, to_qimage(media.thumbnail))
        self.update_selection_box()

    def show_settings(self, clip):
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

    def change_settings(self, tab: str, values: dict):
        clip = self.selected_clip
        if clip is None:
            return
        # une jauge qu'on fait glisser ou un texte qu'on tape : un seul retour en arrière pour tout le geste
        gesture = (id(clip), tab)
        now = time.monotonic()
        if self.last_setting is None or self.last_setting[0] != gesture or now - self.last_setting[1] > GESTURE_PAUSE:
            self.remember()
        self.last_setting = (gesture, now)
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
        self.update_save_status()

    def request_preview(self, seconds: float):
        self.preview_worker.request(seconds)
        self.update_selection_box()

    def show_preview_frame(self, frame):
        self.editor.previewPanel.show_image(to_qimage(frame))

    def update_selection_box(self):
        clip = self.selected_clip
        box = None
        if clip is not None and not self.project.track_of(clip).hidden:
            box = self.clip_box(clip)
        self.editor.previewPanel.videoView.set_selection(box)

    def clip_box(self, clip) -> QRectF | None:
        """Cadre d'une image ou d'un texte dans l'aperçu, en fractions. None s'il n'est pas affiché."""
        if not clip.start <= self.editor.timeline.position < clip.end:
            return None
        if clip.kind == "image":
            width, height = size = self.project.frame_size()
            box = image_box(clip, size, size)
        elif clip.kind == "text" and clip.text.strip():
            width, height = size = self.project.frame_size(PREVIEW_RESOLUTION)
            box = text_box(clip, size)
        else:
            return None
        return QRectF(box[0] / width, box[1] / height, box[2] / width, box[3] / height)

    # Souris dans l'aperçu

    def pick_clip(self, x: float, y: float):
        """Sélectionne l'image ou le texte sous la souris. La première piste est au-dessus."""
        for track, view_track in zip(self.project.tracks, self.editor.timeline.tracks, strict=True):
            if track.hidden or track.locked:
                continue
            for clip, view_clip in zip(track.clips, view_track["clips"], strict=True):
                box = self.clip_box(clip)
                if box is not None and box.contains(x, y):
                    self.editor.select_clip(view_clip)
                    return

    def grab_box(self):
        self.editor.pause()
        clip = self.selected_clip
        self.grabbed_size = clip.image.scale if clip.kind == "image" else clip.text_style.size
        # un nouveau geste : un seul retour en arrière, même si on s'arrête en route
        self.box_remembered = False

    def skip_intro(self, clip):
        """Pendant son animation d'entrée, le clip est invisible ou déplacé : on avance juste après."""
        if clip.kind == "text":
            intro = 0 if clip.text_style.animation == "none" else ANIMATION_DURATION
        else:
            intro = clip.filters.fade_in
        visible_at = clip.start + min(intro, clip.duration * 0.9)
        if self.editor.timeline.position < visible_at:
            self.editor.seek(visible_at)

    def drag_box(self, x: float, y: float, ratio: float):
        """x, y : centre voulu (en fractions). ratio : taille par rapport au moment où on a attrapé le cadre."""
        clip = self.selected_clip
        if clip is None or self.project.track_of(clip).locked or self.clip_box(clip) is None:
            return
        if not self.box_remembered:
            self.remember()
            self.box_remembered = True
            self.skip_intro(clip)
        # le centre reste dans l'image, sinon on ne pourrait plus rattraper le clip
        x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
        if clip.kind == "image":
            clip.image.scale = min(max(round(self.grabbed_size * ratio), 1), MAX_IMAGE_SCALE)
            clip.image.x, clip.image.y = round(x * 100, 1), round(y * 100, 1)
        else:
            style = clip.text_style
            style.size = min(max(round(self.grabbed_size * ratio), MIN_TEXT_SIZE), MAX_TEXT_SIZE)
            center = self.clip_box(clip).center()
            style.shift_x = round(style.shift_x + (x - center.x()) * 100, 2)
            style.shift_y = round(style.shift_y + (y - center.y()) * 100, 2)
        self.show_settings(clip)
        self.update_preview()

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


def projects_folder() -> Path:
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    folder = Path(documents or Path.home()) / "Clipso"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return Path.home()
    return folder


def recent_projects_file() -> Path:
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    return Path(data or Path.home() / ".clipso") / "projets_recents.json"


def file_date(path: Path) -> datetime:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return datetime.now()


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


def snapshot(project: Project) -> Project:
    """Copie du projet qui partage les médias : inutile de recopier miniatures et formes d'onde."""
    return copy.deepcopy(project, {id(media): media for media in project.media})


def clip_marks(clip, times: list[float]) -> list[float]:
    """Temps du fichier ramenés au début du clip, en gardant ceux qui tombent dans la partie gardée."""
    return [time - clip.in_point for time in times if clip.in_point < time < clip.in_point + clip.duration]


def clip_peaks(clip) -> list[float]:
    """Partie de la forme d'onde du média qui correspond au clip."""
    peaks = clip.media.peaks
    if not peaks or not clip.media.duration:
        return peaks
    start = int(clip.in_point / clip.media.duration * len(peaks))
    end = int((clip.in_point + clip.duration) / clip.media.duration * len(peaks))
    return peaks[start : max(end, start + 1)]

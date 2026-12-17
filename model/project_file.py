"""Enregistrement d'un projet dans un fichier .json, et relecture.

Les médias ne sont pas copiés dans le fichier : on garde leur chemin. À l'ouverture, le controller
relit chaque média (miniature, forme d'onde) puis appelle build_project().
"""

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from model.effects import EFFECTS
from model.media import Media
from model.project import ASPECTS, Clip, Project, Track
from model.settings import AudioSettings, Blur, Effect, Filters, ImageSettings, TextStyle

EXTENSION = ".json"
FORMAT = "clipso"
VERSION = 1
SETTINGS = {"text_style": TextStyle, "image": ImageSettings, "filters": Filters, "blur": Blur, "audio": AudioSettings}
TRACK_KINDS = ("effect", "text", "overlay", "video", "audio")


class ProjectFileError(ValueError):
    pass


@dataclass
class ProjectFile:
    """Contenu d'un fichier de projet, avant que les médias soient relus."""

    path: Path
    data: dict
    media_paths: list[Path]  # chemin de chaque média, dans l'ordre de data["media"]


def project_data(project: Project) -> dict:
    """Le projet sous forme de dictionnaire. Sert aussi à savoir s'il a changé depuis le dernier enregistrement."""
    return {
        "format": FORMAT,
        "version": VERSION,
        "aspect": project.aspect,
        "resolution": project.resolution,
        "fps": project.fps,
        "media": [{"path": str(media.path.resolve())} for media in project.media],
        "tracks": [
            {
                "name": track.name,
                "kind": track.kind,
                "hidden": track.hidden,
                "locked": track.locked,
                "clips": [_clip_data(clip, project) for clip in track.clips],
            }
            for track in project.tracks
        ],
    }


def _clip_data(clip: Clip, project: Project) -> dict:
    data = {
        "start": clip.start,
        "duration": clip.duration,
        "media": None if clip.media is None else _media_index(clip.media, project),
        "in_point": clip.in_point,
        "text": clip.text,
    }
    for name in SETTINGS:
        data[name] = asdict(getattr(clip, name))
    data["effect"] = asdict(clip.effect) if clip.effect else None
    return data


def _media_index(media: Media, project: Project) -> int:
    # « is » : deux médias identiques restent deux médias différents
    return next(index for index, other in enumerate(project.media) if other is media)


def save(project: Project, path: Path):
    """Le nom du projet devient celui du fichier."""
    path = Path(path)
    data = project_data(project)
    for media in data["media"]:
        # en plus du chemin complet : si on déplace le dossier qui contient le projet et ses médias, on les retrouve
        try:
            media["relative"] = Path(os.path.relpath(media["path"], path.parent.resolve())).as_posix()
        except ValueError:
            # Windows : média sur un autre disque que le projet
            media["relative"] = None
    # on écrit à côté puis on remplace : une coupure pendant l'écriture n'abîme pas l'ancien fichier
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)
    project.name = path.stem


def read(path: Path) -> ProjectFile:
    """Lit et vérifie le fichier. Lève ProjectFileError s'il n'est pas lisible."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProjectFileError(f"Impossible de lire {path.name}.") from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectFileError(f"{path.name} n'est pas un projet Clipso.")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise ProjectFileError(f"{path.name} vient d'une version plus récente de Clipso.")
    try:
        _check(data)
        media_paths = [_media_path(media, path) for media in data["media"]]
    except (KeyError, TypeError, ValueError) as error:
        raise ProjectFileError(f"{path.name} est abîmé.") from error
    return ProjectFile(path, data, media_paths)


def _check(data: dict):
    """Lève une erreur si le fichier n'a pas la forme attendue, pour ne pas planter plus loin."""
    if data["aspect"] not in ASPECTS:
        raise ValueError(data["aspect"])
    for key in ("resolution", "fps"):
        if not isinstance(data[key], int) or data[key] <= 0:
            raise ValueError(key)
    media_count = len(data["media"])
    for track in data["tracks"]:
        if track["kind"] not in TRACK_KINDS or not isinstance(track["name"], str):
            raise ValueError(track["kind"])
        for clip in track["clips"]:
            float(clip["start"]), float(clip["duration"]), float(clip["in_point"])
            if not isinstance(clip["text"], str):
                raise TypeError("text")
            index = clip["media"]
            if index is not None and not (isinstance(index, int) and 0 <= index < media_count):
                raise ValueError(index)


def _media_path(media: dict, project_path: Path) -> Path:
    absolute = Path(media["path"])
    relative = media.get("relative")
    if not absolute.exists() and relative:
        moved = project_path.parent / relative
        if moved.exists():
            return moved
    return absolute


def build_project(project_file: ProjectFile, media: list[Media | None]) -> tuple[Project, list[str]]:
    """media : le média relu pour chaque entrée du fichier, ou None s'il est introuvable.
    Deux entrées peuvent donner le même média (même fichier listé deux fois) : il n'est ajouté qu'une fois.
    Renvoie le projet et le nom des fichiers dont les clips ont été retirés."""
    data = project_file.data
    project = Project(
        name=project_file.path.stem,
        aspect=data["aspect"],
        resolution=data["resolution"],
        fps=data["fps"],
        media=list({id(item): item for item in media if item is not None}.values()),
        tracks=[],
    )
    removed = []
    for track_data in data["tracks"]:
        track = Track(track_data["name"], track_data["kind"], hidden=bool(track_data.get("hidden")))
        for clip_data in track_data["clips"]:
            index = clip_data["media"]
            clip_media = None if index is None else media[index]
            if index is not None and clip_media is None:
                name = project_file.media_paths[index].name
                if name not in removed:
                    removed.append(name)
                continue
            clip = _clip(clip_data, clip_media)
            # effet d'une version plus récente de Clipso : on ne sait pas le dessiner
            if clip.effect and clip.effect.kind not in EFFECTS:
                continue
            track.clips.append(clip)
        # verrouillée à la fin, pour que l'ajout des clips ne soit pas refusé
        track.locked = bool(track_data.get("locked"))
        project.tracks.append(track)
    return project, removed


def _clip(data: dict, media: Media | None) -> Clip:
    clip = Clip(float(data["start"]), float(data["duration"]), media, float(data["in_point"]), data["text"])
    for name, settings_class in SETTINGS.items():
        setattr(clip, name, _settings(settings_class, data.get(name)))
    if isinstance(data.get("effect"), dict):
        clip.effect = _settings(Effect, data["effect"])
    return clip


def _settings(settings_class, values):
    """Les réglages inconnus sont ignorés et les réglages absents gardent leur valeur par défaut :
    un projet reste lisible quand on ajoute ou retire un réglage dans une version de Clipso."""
    default = settings_class()
    if not isinstance(values, dict):
        return default
    kept = {}
    for field in fields(settings_class):
        value = values.get(field.name)
        expected = type(getattr(default, field.name))
        if expected is float and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        if type(value) is expected:
            kept[field.name] = value
    return settings_class(**kept)

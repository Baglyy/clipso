"""Liste des projets récents, affichée sur la page d'accueil.

On garde quelques infos sur chaque projet (format, durée, miniature…) pour ne pas devoir rouvrir tous les fichiers
à chaque affichage de l'accueil.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

MAX_PROJECTS = 20
THUMBNAILS_FOLDER = "miniatures"


@dataclass
class RecentProject:
    path: str
    name: str
    aspect: str
    duration: float
    saved_at: str  # date ISO

    def __post_init__(self):
        # lève ValueError si la date est abîmée
        datetime.fromisoformat(self.saved_at)

    @property
    def saved_date(self) -> datetime:
        return datetime.fromisoformat(self.saved_at)


class RecentProjects:
    def __init__(self, file: Path):
        self.file = Path(file)
        self.projects = self._load()

    def add(self, project: RecentProject):
        """Le projet passe en tête de liste."""
        self.projects = [project] + [other for other in self.projects if not _same(other.path, project.path)]
        for forgotten in self.projects[MAX_PROJECTS:]:
            self._delete_thumbnail(forgotten.path)
        del self.projects[MAX_PROJECTS:]
        self._save()

    def thumbnail(self, path: str) -> Path | None:
        """Image du projet, ou None s'il n'en a pas (projet vide, image pas encore calculée)."""
        thumbnail = self._thumbnail_path(path)
        return thumbnail if thumbnail.exists() else None

    def save_thumbnail(self, path: str, frame: np.ndarray | None):
        """frame None : le projet n'a plus d'image (vidé), l'ancienne est supprimée."""
        thumbnail = self._thumbnail_path(path)
        if frame is None:
            thumbnail.unlink(missing_ok=True)
            return
        try:
            thumbnail.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(frame).save(thumbnail)
        except OSError:
            # pas grave : la ligne garde sa couleur
            pass

    def _thumbnail_path(self, path: str) -> Path:
        # un nom tiré du chemin : deux projets « Vacances.json » dans deux dossiers ont chacun leur image
        name = hashlib.sha1(str(Path(path).resolve()).encode()).hexdigest()
        return self.file.parent / THUMBNAILS_FOLDER / f"{name}.png"

    def _delete_thumbnail(self, path: str):
        self._thumbnail_path(path).unlink(missing_ok=True)

    def contains(self, path: str) -> bool:
        return any(_same(other.path, path) for other in self.projects)

    def remove(self, path: str):
        self._delete_thumbnail(path)
        self.projects = [other for other in self.projects if not _same(other.path, path)]
        self._save()

    def _load(self) -> list[RecentProject]:
        try:
            entries = json.loads(self.file.read_text(encoding="utf-8"))
            return [RecentProject(**entry) for entry in entries]
        except (OSError, ValueError, TypeError):
            # pas encore de liste, ou fichier abîmé : on repart d'une liste vide plutôt que de bloquer l'accueil
            return []

    def _save(self):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            content = json.dumps([asdict(project) for project in self.projects], ensure_ascii=False, indent=2)
            self.file.write_text(content, encoding="utf-8")
        except OSError:
            # pas grave : la liste ne sera juste pas retenue au prochain lancement
            pass


def _same(first: str, second: str) -> bool:
    return Path(first).resolve() == Path(second).resolve()

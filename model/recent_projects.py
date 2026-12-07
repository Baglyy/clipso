"""Liste des projets récents, affichée sur la page d'accueil.

On garde quelques infos sur chaque projet (format, durée…) pour ne pas devoir rouvrir tous les fichiers
à chaque affichage de l'accueil.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

MAX_PROJECTS = 20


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
        del self.projects[MAX_PROJECTS:]
        self._save()

    def contains(self, path: str) -> bool:
        return any(_same(other.path, path) for other in self.projects)

    def remove(self, path: str):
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

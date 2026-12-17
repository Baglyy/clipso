from model.project import Project


def project_with_overlay(**settings) -> Project:
    """Projet avec une piste vidéo superposée (Vidéo 2) au-dessus de la piste principale, comme après
    « Ajouter une piste » : pistes [Vidéo 2, Vidéo 1, Audio 1]. Pour les tests d'images en surimpression."""
    project = Project(**settings)
    project.add_track("overlay")
    return project

import pytest
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from controller.app_controller import AppController
from view.main_window import MainWindow


@pytest.fixture(autouse=True)
def _isolated_recent_projects(tmp_path, monkeypatch):
    """Les tests ne touchent jamais la vraie liste des projets récents ni le dossier Documents."""
    monkeypatch.setattr("controller.app_controller.recent_projects_file", lambda: tmp_path / "recents.json")
    monkeypatch.setattr("controller.app_controller.projects_folder", lambda: tmp_path)


@pytest.fixture(autouse=True)
def _no_blocking_dialogs(monkeypatch):
    """Une fenêtre de message ou de fichier non prévue bloquerait les tests : on la transforme en échec.
    Un test qui en attend une la remplace avec monkeypatch."""

    def unexpected(*args):
        pytest.fail(f"fenêtre inattendue : {args[1:3]}")

    monkeypatch.setattr(QMessageBox, "question", unexpected)
    monkeypatch.setattr(QMessageBox, "warning", unexpected)
    monkeypatch.setattr(QMessageBox, "information", unexpected)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", unexpected)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", unexpected)


@pytest.fixture
def window(qtbot):
    win = MainWindow()
    # pytest-qt ferme la fenêtre avant d'arrêter le controller : sans ça, elle demanderait d'enregistrer le projet
    qtbot.addWidget(win, before_close_func=lambda w: setattr(w, "close_guard", None))
    return win


@pytest.fixture
def controller(window):
    app_controller = AppController(window)
    yield app_controller
    app_controller.close()


@pytest.fixture
def messages(monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: shown.append(("information", text)))
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: shown.append(("warning", text)))
    return shown


def import_files(controller, qtbot, paths):
    controller.add_media([str(path) for path in paths])
    if controller.import_worker is not None:
        qtbot.waitUntil(lambda: controller.import_worker is None, timeout=30_000)


def add_overlay_track(controller):
    """Ajoute la piste « Vidéo 2 » au-dessus de la piste principale, sans entrée dans l'historique Annuler :
    pistes [Vidéo 2, Vidéo 1, Audio 1]. Pour les tests d'images en surimpression."""
    controller.project.add_track("overlay")
    controller.refresh()

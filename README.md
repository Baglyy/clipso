<p align="center">
  <img src="assets/images/logo.png" alt="Logo de Clipso" width="110">
</p>

# Clipso

Clipso est un logiciel de montage vidéo fait en Python. On importe ses vidéos, ses sons et ses images, on les monte sur une timeline, on ajoute des effets et on exporte le résultat.

On l'a développé à deux pour les ressources R5.A.05 (Programmation avancée) et R5.A.06 (Programmation multimédia).

## Ce qu'on peut faire

- **Importer** des vidéos, des sons et des images
- **Monter** sur plusieurs pistes : déplacer, couper, rogner et supprimer des clips, avec un magnétisme pour les coller entre eux
- **Voir les keyframes** d'une vidéo sur la timeline : les images clés du codec (traits blancs) et les changements de plan (losanges verts)
- **Retoucher un clip** : filtres de couleur, flou, volume, fondus, et pour les images position, taille, rotation, opacité et mode de fusion
- **Ajouter du texte**, avec une animation si on veut
- **Placer les images et les textes à la souris** dans l'aperçu : on tire le cadre pour déplacer, un coin pour changer la taille
- **Enchaîner deux clips** avec un fondu, en les faisant se chevaucher sur deux pistes
- **Ajouter des pistes d'effets** : fondu au noir, flash, vignette, tremblement, zoom, vieux film et glitch
- **Changer une voix** : aiguë, grave, radio, robot, étouffée ou avec de l'écho
- **Lire le montage** avec tous les effets et le son, sans devoir exporter
- **Exporter** en MP4, MOV, WebM ou GIF, en format paysage, vertical ou carré
- **Enregistrer** son projet dans un fichier `.json` pour le reprendre plus tard

## Installation

Il faut **Python 3.10 ou plus récent** et Git. FFmpeg n'est pas à installer : il arrive avec MoviePy.

```bash
git clone https://github.com/Baglyy/clipso.git
cd clipso
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Sous Windows, on crée l'environnement avec `python -m venv .venv` et on l'active avec `.venv\Scripts\activate`.

> Sur Ubuntu ou Debian, si la création de l'environnement échoue : `sudo apt install python3-venv`.

## Premier montage

1. Choisir un format sur la page d'accueil et créer le projet.
2. Importer des fichiers, puis les glisser sur la timeline (ou double-cliquer dessus).
3. Cliquer sur un clip pour le régler dans le panneau de droite.
4. Dans la bibliothèque, ouvrir « Effets » et en glisser un sur la timeline.
5. Lancer la lecture avec Espace, puis cliquer sur « Exporter ».

Les **filtres** changent un seul clip. Les **effets** s'appliquent à tout ce qui se trouve en dessous, pendant la durée choisie.

| Raccourci | Action |
| --- | --- |
| `Espace` | Lecture / pause |
| `C` | Couper le clip à la tête de lecture |
| `Suppr` | Supprimer le clip |
| `Ctrl+Z` / `Ctrl+Y` | Annuler / rétablir |
| `Ctrl+S` / `Ctrl+O` | Enregistrer / ouvrir un projet |
| `Ctrl+E` | Exporter |

La liste complète est dans l'appli, avec le bouton « ? ».

## Nos choix techniques

| Outil | Pourquoi on l'utilise |
| --- | --- |
| **PyQt6** | L'interface. On avait besoin de dessiner notre propre timeline et de gérer le glisser-déposer. |
| **MoviePy** | Assembler les pistes : vidéos, images, textes et sons. |
| **FFmpeg** | Lire les vidéos, encoder l'export et trouver les images clés du codec. |
| **OpenCV** | Calculer les effets visuels et détecter les changements de plan. |
| **Audiomentations** | Les effets de voix. L'écho est codé à la main avec NumPy. |

### Architecture

Le code est découpé en **MVC** :

```
main.py        lance l'appli
model/         le projet, les pistes, les effets et l'export, sans rien de l'interface
controller/    relie l'interface au modèle et lance les tâches longues
view/          les écrans : un fichier .ui (Qt Designer) et un fichier .py par panneau
assets/        polices, images et feuille de style
```

Quatre choix qui expliquent une bonne partie du code :

- **L'aperçu et l'export utilisent le même code** (`build_video` dans `model/export.py`). Ce qu'on voit dans l'aperçu est donc ce qu'on obtient à la fin.
- **Les tâches longues tournent dans des threads** (import, aperçu, export), sinon la fenêtre se fige pendant le calcul.
- **On garde en mémoire ce qui est lent à refaire** : les vidéos déjà ouvertes, les images réduites et les effets de voix. Sur notre montage de test (5 vidéos 1080p), changer un réglage prend environ 10 ms au lieu de 800.
- **Les fichiers d'origine ne sont jamais modifiés.** Un clip garde juste le chemin de son fichier, le passage utilisé et ses réglages.

### Détection des changements de plan

On réduit la vidéo en petites images grises, à 10 images par seconde, et on mesure la différence entre chaque image et la précédente. Un gros écart veut dire que le plan a changé. On compare aussi cet écart au mouvement habituel de la vidéo, pour ne pas confondre une coupe avec une caméra qui bouge. Le code est dans `model/keyframes.py`.

## Développement

```bash
pip install -r requirements-dev.txt

ruff format .   # met le code en forme
ruff check .    # cherche les erreurs
pytest          # lance les tests et affiche la couverture
```

On a plus de 700 tests, qui couvrent 97 % du code. Ils sont rangés dans un dossier `test/` à côté du code qu'ils vérifient. Les tests d'interface simulent de vrais clics avec `pytest-qt`.

Nos règles :

- le code est en anglais, les commentaires et les textes de l'appli en français ;
- le modèle n'importe jamais PyQt, pour pouvoir le tester sans interface ;
- chaque fonctionnalité a sa branche, puis une pull request vers `dev`.

## Limites et idées pour la suite

- Les réglages d'un effet sont fixes pendant toute sa durée. On aimerait ajouter des keyframes d'animation, pour les faire changer dans le temps.
- La seule transition entre deux clips est le fondu enchaîné. On pourrait en ajouter d'autres (volet, glissement).
- L'aperçu et l'export sont calculés sur le processeur. Passer par la carte graphique les rendrait plus rapides.

## Auteurs

Alexis Baron et Nolan Pécheul

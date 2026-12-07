"""KeyFrames d'une vidéo : images clés du codec (FFmpeg) et changements de plan (OpenCV)."""

import re
import subprocess
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

# les images sont comparées en petit et en gris : assez pour voir un changement de plan, et très rapide
SCENE_FPS = 10
SCENE_SIZE = (64, 36)
# part de l'image qui change (0 à 1) à partir de laquelle on parle de changement de plan
SCENE_THRESHOLD = 0.12
# un changement doit aussi trancher sur le mouvement habituel de la vidéo (caméra qui bouge…)
SCENE_CONTRAST = 3
MIN_SCENE_GAP = 1.0  # en secondes


def codec_keyframes(path: Path) -> list[float]:
    """Temps des images complètes (I-frames) : FFmpeg ne décode qu'elles et affiche leur temps."""
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [
        ffmpeg,
        "-hide_banner",
        "-skip_frame",
        "nokey",
        "-i",
        str(path),
        "-an",
        "-vf",
        "showinfo",
        "-f",
        "null",
        "-",
    ]
    output = subprocess.run(command, capture_output=True, text=True, errors="replace").stderr
    return [round(float(time), 3) for time in re.findall(r"pts_time:\s*([\d.]+)", output)]


def scene_changes(path: Path) -> list[float]:
    """Temps où l'image change beaucoup d'un coup : coupe entre deux plans, flash, mouvement brusque."""
    frames = _small_frames(path)
    if len(frames) < 2:
        return []
    # OpenCV : différence entre chaque image et la précédente, de 0 (identique) à 1
    scores = [cv2.absdiff(frames[i], frames[i - 1]).mean() / 255 for i in range(1, len(frames))]
    return pick_changes(scores, SCENE_FPS)


def pick_changes(scores: list[float], fps: float) -> list[float]:
    """scores[i] : différence entre l'image i + 1 et l'image i. Renvoie les temps des changements de plan."""
    usual = float(np.median(scores)) if scores else 0.0
    changes = []
    for i, score in enumerate(scores):
        if score < SCENE_THRESHOLD or score < usual * SCENE_CONTRAST:
            continue
        # on garde le pic : l'image d'avant et celle d'après changent moins
        if (i > 0 and scores[i - 1] > score) or (i + 1 < len(scores) and scores[i + 1] >= score):
            continue
        time = round((i + 1) / fps, 3)
        if changes and time - changes[-1] < MIN_SCENE_GAP:
            continue
        changes.append(time)
    return changes


def _small_frames(path: Path) -> list[np.ndarray]:
    # FFmpeg réduit pendant le décodage : bien plus rapide que de lire du 1080p avec OpenCV
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    width, height = SCENE_SIZE
    command = [ffmpeg, "-loglevel", "error", "-i", str(path), "-an", "-vf", f"fps={SCENE_FPS},scale={width}:{height}"]
    command += ["-pix_fmt", "gray", "-f", "rawvideo", "-"]
    output = subprocess.run(command, capture_output=True).stdout
    count = len(output) // (width * height)
    return list(np.frombuffer(output[: count * width * height], np.uint8).reshape(count, height, width))

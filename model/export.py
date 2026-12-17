"""Export du projet : moviepy assemble les clips, FFmpeg encode."""

import math
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    afx,
    vfx,
)
from moviepy.audio.AudioClip import AudioArrayClip

from model.audio_effects import apply_audio_effect
from model.effects import animate_text, apply_blur, apply_effect, apply_filters, blend
from model.project import Clip, Project, even
from model.settings import AudioSettings

FORMATS = ("mp4", "mov", "webm", "gif")
CODECS = {"mp4": ("libx264", "aac"), "mov": ("libx264", "aac"), "webm": ("libvpx-vp9", "libvorbis")}
FONTS_FOLDER = Path(__file__).parent.parent / "assets" / "fonts"
FONT_FILES = {
    "Nunito Black": "Nunito-Black.ttf",
    "Nunito": "Nunito-Regular.ttf",
    "JetBrains Mono": "JetBrainsMono-Bold.ttf",
}
# au-delà, les navigateurs ralentissent les GIF
GIF_MAX_FPS = 25
TEXT_MARGIN = 0.05
TEXT_CENTER_Y = 0.76  # comme dans la preview
SAMPLES = 3
SAMPLE_DURATION = 1.0
SOUND_RATE = 44100  # pour les effets de voix
READ_CHUNK = 441


class ExportCancelledError(Exception):
    pass


@dataclass
class ExportSettings:
    folder: Path
    file_name: str
    format: str = "mp4"
    resolution: int = 1080
    fps: int = 30
    quality: int = 80  # de 10 à 100

    @property
    def path(self) -> Path:
        name = self.file_name.strip() or "export"
        # « Vacances.mp4 » exporté en WebM → « Vacances.webm »
        if Path(name).suffix.lower().lstrip(".") in FORMATS:
            name = Path(name).stem
        return self.folder / f"{name}.{self.format}"

    @property
    def output_fps(self) -> int:
        return min(self.fps, GIF_MAX_FPS) if self.format == "gif" else self.fps


def crf(settings: ExportSettings) -> int:
    # CRF de FFmpeg : plus il est petit, meilleure est l'image
    if settings.format == "webm":
        return round(50 - settings.quality * 0.35)
    return round(38 - settings.quality * 0.2)


def gif_colors(settings: ExportSettings) -> int:
    return 16 + round(settings.quality * 2.4)


def export(project: Project, settings: ExportSettings, logger="bar") -> Path:
    if project.duration == 0:
        raise ValueError("Le projet est vide : ajoutez des médias avant d'exporter.")
    settings.folder.mkdir(parents=True, exist_ok=True)
    path = settings.path
    try:
        _render(project, settings, path, 0, project.duration, logger)
    except BaseException:
        # on ne laisse pas un fichier à moitié écrit
        path.unlink(missing_ok=True)
        raise
    return path


def estimate_size(project: Project, settings: ExportSettings, logger=None) -> int:
    """Estime la taille en octets en encodant quelques extraits d'une seconde."""
    duration = project.duration
    if duration == 0:
        return 0
    if duration <= SAMPLES * SAMPLE_DURATION:
        ranges = [(0, duration)]
    else:
        starts = [(i + 0.5) * duration / SAMPLES - SAMPLE_DURATION / 2 for i in range(SAMPLES)]
        ranges = [(start, start + SAMPLE_DURATION) for start in starts]
    total = 0
    with tempfile.TemporaryDirectory() as folder:
        for index, (start, end) in enumerate(ranges):
            sample = Path(folder) / f"extrait{index}.{settings.format}"
            _render(project, settings, sample, start, end, logger)
            total += sample.stat().st_size
    encoded = sum(end - start for start, end in ranges)
    return int(total * duration / encoded)


def preview_frame(project: Project, time: float, resolution: int = 120) -> np.ndarray:
    sources = []
    try:
        video = build_video(project, project.frame_size(resolution), sources)
        return video.get_frame(min(time, project.duration - 0.01)).astype(np.uint8)
    finally:
        close_sources(sources)


def _render(project: Project, settings: ExportSettings, path: Path, start: float, end: float, logger):
    sources = []  # fichiers ouverts à refermer
    try:
        video = build_video(project, project.frame_size(settings.resolution), sources)
        if (start, end) != (0, project.duration):
            video = video.subclipped(start, end)
        if settings.format == "gif":
            _write_gif(video, settings, path, logger)
            return
        codec, audio_codec = CODECS[settings.format]
        params = ["-crf", str(crf(settings))]
        if codec == "libvpx-vp9":
            # VP9 n'utilise le CRF que si on ne lui impose pas de débit
            params += ["-b:v", "0"]
            # moviepy ne choisit pas le format de pixels pour VP9 : FFmpeg prendrait gbrap, qu'il refuse ensuite
            params += ["-pix_fmt", "yuv420p"]
        video.write_videofile(
            str(path),
            fps=settings.fps,
            codec=codec,
            audio_codec=audio_codec,
            ffmpeg_params=params,
            temp_audiofile_path=str(path.parent),
            logger=logger,
        )
    finally:
        close_sources(sources)


def _write_gif(video, settings: ExportSettings, path: Path, logger):
    # en deux passes : FFmpeg calcule une palette de couleurs, puis l'utilise (bien plus léger que moviepy)
    dither = "sierra2_4a" if settings.quality >= 70 else "bayer:bayer_scale=4"
    palette = (
        f"split[a][b];[a]palettegen=max_colors={gif_colors(settings)}:stats_mode=diff[p];"
        f"[b][p]paletteuse=dither={dither}"
    )
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "source.mp4"
        video.write_videofile(
            str(source),
            fps=settings.output_fps,
            codec="libx264",
            audio=False,
            ffmpeg_params=["-crf", "12"],
            logger=logger,
        )
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-vf", palette, str(path)]
        subprocess.run(command, check=True, capture_output=True)


def build_video(
    project: Project, size: tuple[int, int], sources: list, with_audio: bool = True, opened: list | None = None
) -> CompositeVideoClip:
    """Les fichiers ouverts sont ajoutés à sources : à refermer avec close_sources().
    opened : vidéos déjà ouvertes, reprises (et retirées de la liste) au lieu d'être rouvertes."""
    layers = [ColorClip(size, color=(0, 0, 0), duration=project.duration)]
    reference = project.frame_size()
    # la première piste est au-dessus, donc on empile à partir de la dernière
    for track in reversed(project.tracks):
        if track.kind == "effect":
            if track.clips and not track.hidden:
                below = CompositeVideoClip(layers, size=size).with_duration(project.duration)
                layers = [_with_effects(below, list(track.clips))]
            continue
        for clip in track.clips:
            if clip.kind == "text" and not clip.text.strip():
                continue
            if clip.kind == "audio" or track.hidden:
                continue
            picture = _picture(clip, size, reference, sources, opened or [])
            if clip.kind == "image" and clip.image.blend != "normal":
                below = CompositeVideoClip(layers, size=size).with_duration(project.duration)
                layers = [_blended(below, picture, clip, size)]
            else:
                layers.append(picture)

    video = CompositeVideoClip(layers, size=size).with_duration(project.duration)
    sounds = [build_sound(clip, sources) for clip in audible_clips(project)] if with_audio else []
    if sounds:
        video = video.with_audio(CompositeAudioClip(sounds).with_duration(project.duration))
    return video


def _with_effects(video, clips: list[Clip]):
    """Les clips d'effet s'appliquent à l'image formée par toutes les pistes du dessous."""

    def process(get_frame, t):
        frame = get_frame(t)
        for clip in clips:
            if clip.start <= t < clip.end:
                frame = apply_effect(frame, clip, t - clip.start)
        return frame

    return _mapped(video, process)


def _blended(below, picture, clip: Clip, size: tuple[int, int]):
    """Image posée avec un mode de fusion : ses couleurs se mélangent à celles des pistes du dessous."""
    # seule sur un fond transparent : on récupère ses couleurs et sa transparence (opacité, coins de la rotation…)
    alone = CompositeVideoClip([picture], size=size)

    def process(get_frame, t):
        frame = get_frame(t)
        if not clip.start <= t < clip.end:
            return frame
        top = alone.get_frame(t)
        alpha = alone.mask.get_frame(t)[:, :, None]
        mixed = blend(frame, top, clip.image.blend)
        return (frame * (1 - alpha) + mixed * alpha).astype("uint8")

    return _mapped(below, process)


@dataclass(eq=False)
class OpenedVideo:
    """Vidéo ouverte avec FFmpeg, et le passage utilisé par un clip."""

    path: Path
    target: tuple[int, int] | None
    source: VideoFileClip
    in_point: float = -1.0
    duration: float = 0.0
    passage: VideoFileClip | None = None

    def close(self):
        self.source.close()


def _open_video(clip: Clip, target: tuple[int, int] | None, opened: list[OpenedVideo]) -> OpenedVideo:
    path = clip.media.path
    same_file = [video for video in opened if video.path == path and video.target == target]
    # de préférence celle qui lisait déjà ce passage
    same_file.sort(key=lambda video: (video.in_point, video.duration) != (clip.in_point, clip.duration))
    if same_file:
        video = same_file[0]
        opened.remove(video)
    else:
        video = OpenedVideo(path, target, VideoFileClip(str(path), audio=False, target_resolution=target))
    if (video.in_point, video.duration) != (clip.in_point, clip.duration):
        video.in_point, video.duration = clip.in_point, clip.duration
        video.passage = video.source.subclipped(clip.in_point, clip.in_point + clip.duration)
    return video


def _mapped(layer, process):
    """Comme layer.transform(process), mais sans lire la première image : pour une vidéo,
    FFmpeg devrait revenir au début à chaque réglage."""
    result = layer.copy()
    result.frame_function = lambda t: process(layer.get_frame, t)
    return result


@lru_cache(maxsize=4)
def _load_image(path: Path, modified: float) -> ImageClip:
    return ImageClip(str(path))


# gardé en mémoire : réduire une grande photo à chaque réglage est lent
@lru_cache(maxsize=16)
def _resized_image(path: Path, modified: float, factor: float) -> ImageClip:
    layer = _load_image(path, modified)
    # au moins 1 pixel, sinon une petite image réduite au minimum fait planter le calcul
    size = max(1, round(layer.w * factor)), max(1, round(layer.h * factor))
    return layer if factor == 1 else layer.resized(size)


def _picture(clip: Clip, size: tuple[int, int], reference: tuple[int, int], sources: list, opened: list):
    if clip.kind == "text":
        layer = _text(clip, size).with_duration(clip.duration)
        return animate_text(layer, clip.text_style.animation).with_start(clip.start)

    if clip.kind == "video":
        media = clip.media
        # FFmpeg redimensionne pendant le décodage : 4 fois plus rapide que de réduire du 1080p après coup
        target = None
        if media.width and media.height:
            factor = min(size[0] / media.width, size[1] / media.height)
            target = (even(media.width * factor), even(media.height * factor))
        video = _open_video(clip, target, opened)
        sources.append(video)
        layer = video.passage
        position = "center"
    else:
        settings = clip.image
        path = clip.media.path
        modified = path.stat().st_mtime
        original = _load_image(path, modified)
        layer = _resized_image(path, modified, image_factor(original.w, original.h, clip, size, reference))
        if settings.rotation:
            if layer.mask is None:
                # sinon les coins ajoutés par la rotation sont noirs
                layer = layer.with_mask()
            # angle positif = sens des aiguilles d'une montre
            layer = layer.rotated(-settings.rotation, expand=True)
        if settings.opacity < 100:
            layer = layer.with_opacity(settings.opacity / 100)
        position = (size[0] * settings.x / 100 - layer.w / 2, size[1] * settings.y / 100 - layer.h / 2)

    if not clip.filters.is_neutral or clip.blur.intensity:
        filters, blur = clip.filters, clip.blur

        def retouch(frame):
            return apply_blur(apply_filters(frame, filters), blur)

        if clip.kind == "video":
            layer = _mapped(layer, lambda get_frame, t: retouch(get_frame(t)))
        else:
            # image fixe : calculé une seule fois
            layer = layer.image_transform(retouch)
    layer = layer.with_duration(clip.duration)
    fades = []
    if clip.filters.fade_in:
        fades.append(vfx.CrossFadeIn(min(clip.filters.fade_in, clip.duration)))
    if clip.filters.fade_out:
        fades.append(vfx.CrossFadeOut(min(clip.filters.fade_out, clip.duration)))
    if fades:
        layer = layer.with_effects(fades)
    return layer.with_start(clip.start).with_position(position)


def _text(clip: Clip, size: tuple[int, int]):
    style = clip.text_style
    font_size = _font_size(clip, size)
    layer = _text_layer(clip.text, style.font, font_size, style.color, style.align)
    return layer.with_position(_text_position(clip, size, layer.size))


def _font_size(clip: Clip, size: tuple[int, int]) -> int:
    return max(8, round(clip.text_style.size * min(size) / 1080))


# gardé en mémoire : le même texte est redemandé à chaque image pour dessiner le cadre de sélection
@lru_cache(maxsize=32)
def _text_layer(text: str, font: str, font_size: int, color: str, align: str) -> TextClip:
    return TextClip(
        font=str(FONTS_FOLDER / FONT_FILES.get(font, FONT_FILES["Nunito Black"])),
        text=text,
        font_size=font_size,
        color=color,
        stroke_color="black",
        stroke_width=max(1, font_size // 40),
        text_align=align,
        # sans cette marge, moviepy coupe le bas des lettres (g, p, q…)
        margin=(10, font_size // 3),
    )


def _text_position(clip: Clip, size: tuple[int, int], layer_size: tuple[int, int]) -> tuple[float, float]:
    style = clip.text_style
    margin = size[0] * TEXT_MARGIN
    x = {"left": margin, "right": size[0] - margin - layer_size[0]}.get(style.align, (size[0] - layer_size[0]) / 2)
    y = size[1] * TEXT_CENTER_Y - layer_size[1] / 2
    return x + size[0] * style.shift_x / 100, y + size[1] * style.shift_y / 100


def text_box(clip: Clip, size: tuple[int, int]) -> tuple[float, float, float, float]:
    """(x, y, largeur, hauteur) en pixels des lettres, sans la marge autour."""
    style = clip.text_style
    arguments = clip.text, style.font, _font_size(clip, size), style.color, style.align
    x, y = _text_position(clip, size, _text_layer(*arguments).size)
    left, top, width, height = _letters_box(*arguments)
    return x + left, y + top, width, height


@lru_cache(maxsize=32)
def _letters_box(*arguments) -> tuple[int, int, int, int]:
    rows, columns = np.nonzero(_text_layer(*arguments).mask.get_frame(0))
    if not len(rows):
        return 0, 0, *_text_layer(*arguments).size
    left, top = int(columns.min()), int(rows.min())
    return left, top, int(columns.max()) - left + 1, int(rows.max()) - top + 1


def audible_clips(project: Project) -> list[Clip]:
    return [
        clip
        for track in project.tracks
        # masquer une piste audio la coupe, mais une piste vidéo masquée garde son son
        if not (track.hidden and track.kind == "audio")
        for clip in track.clips
        if clip.media and clip.media.has_audio and not clip.audio.muted
    ]


def build_sound(clip: Clip, sources: list):
    path = clip.media.path
    if clip.audio.effect != "none":
        # la date du fichier : s'il est remplacé sur le disque, l'effet est recalculé
        samples = _voice(path, path.stat().st_mtime, clip.in_point, clip.duration, clip.audio.effect)
        sound = AudioArrayClip(samples, fps=SOUND_RATE)
    else:
        source = AudioFileClip(str(path))
        sources.append(source)
        sound = source.subclipped(clip.in_point, clip.in_point + clip.duration)
    return _apply_audio(sound, clip.audio, clip.media.max_volume, clip.duration).with_start(clip.start)


# gardé en mémoire : sinon l'effet serait recalculé à chaque réglage du projet
@lru_cache(maxsize=8)
def _voice(path: Path, modified: float, in_point: float, duration: float, effect: str) -> np.ndarray:
    source = AudioFileClip(str(path))
    try:
        # l'effet a besoin de tout le son d'un coup (une voix aiguë dépend des sons d'avant et d'après)
        samples = read_samples(source.subclipped(in_point, in_point + duration), SOUND_RATE)
    finally:
        source.close()
    return apply_audio_effect(samples, SOUND_RATE, effect)


def read_samples(sound, rate: int) -> np.ndarray:
    """Tout le son en tableau (échantillons, canaux). Par petits morceaux : moviepy échoue
    si on lit d'un coup plus de la moitié d'un fichier court (bruitages)."""
    times = np.arange(int(sound.duration * rate)) / rate
    pieces = [sound.get_frame(times[start : start + READ_CHUNK]) for start in range(0, len(times), READ_CHUNK)]
    return np.concatenate(pieces) if pieces else np.zeros((0, 2))


def _apply_audio(sound, settings: AudioSettings, max_volume: float, duration: float):
    effects = []
    volume = settings.volume / 100
    if settings.normalize:
        volume = volume / max_volume
    if volume != 1:
        effects.append(afx.MultiplyVolume(volume))
    if settings.fade_in:
        effects.append(afx.AudioFadeIn(min(settings.fade_in, duration)))
    if settings.fade_out:
        effects.append(afx.AudioFadeOut(min(settings.fade_out, duration)))
    return sound.with_effects(effects) if effects else sound


def image_factor(width: int, height: int, clip: Clip, size: tuple[int, int], reference: tuple[int, int]) -> float:
    """Calculé dans l'image du projet (reference) puis ramené à size, pour qu'un logo occupe
    la même place en 360p (aperçu) qu'en 1080p (export)."""
    fit = min(reference[0] / width, reference[1] / height, 1)
    return fit * clip.image.scale / 100 * size[0] / reference[0]


def image_box(clip: Clip, size: tuple[int, int], reference: tuple[int, int]) -> tuple[float, float, float, float]:
    """(x, y, largeur, hauteur) en pixels d'une image de taille size."""
    settings = clip.image
    factor = image_factor(clip.media.width, clip.media.height, clip, size, reference)
    width, height = clip.media.width * factor, clip.media.height * factor
    if settings.rotation:
        # une image tournée prend plus de place : on garde le rectangle qui l'entoure
        angle = math.radians(settings.rotation)
        cos, sin = abs(math.cos(angle)), abs(math.sin(angle))
        width, height = width * cos + height * sin, width * sin + height * cos
    x = size[0] * settings.x / 100 - width / 2
    y = size[1] * settings.y / 100 - height / 2
    return x, y, width, height


def close_sources(sources: list):
    for source in sources:
        source.close()

"""Projet de montage : ses médias et ses pistes de clips."""

import copy
from dataclasses import dataclass, field
from pathlib import Path

from model.effects import EFFECTS, TIMED_EFFECTS
from model.media import Media
from model.settings import AudioSettings, Blur, Effect, Filters, ImageSettings, TextStyle

ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}
IMAGE_DURATION = 5.0
TEXT_DURATION = 5.0
EFFECT_DURATION = 5.0
FLASH_DURATION = 1.0
MIN_DURATION = 0.1
# pistes acceptées pour chaque type de média, la première est celle par défaut
TRACKS_FOR_MEDIA = {
    "video": ("video", "overlay"),
    "image": ("overlay", "video"),
    "audio": ("audio",),
    "text": ("text",),
    "effect": ("effect",),
}


@dataclass
class Clip:
    start: float
    duration: float
    media: Media | None = None  # None pour un clip texte ou effet
    in_point: float = 0.0  # début du clip dans le fichier source
    text: str = ""
    text_style: TextStyle = field(default_factory=TextStyle)
    image: ImageSettings = field(default_factory=ImageSettings)
    filters: Filters = field(default_factory=Filters)
    blur: Blur = field(default_factory=Blur)
    audio: AudioSettings = field(default_factory=AudioSettings)
    effect: Effect | None = None  # seulement pour un clip de la piste Effets

    @property
    def kind(self) -> str:
        if self.media:
            return self.media.kind
        return "effect" if self.effect else "text"

    @property
    def name(self) -> str:
        if self.media:
            return self.media.name
        return EFFECTS[self.effect.kind] if self.effect else f"Titre « {self.text} »"

    @property
    def end(self) -> float:
        return self.start + self.duration

    @property
    def has_source_time(self) -> bool:
        return self.kind in ("video", "audio")


@dataclass
class Track:
    name: str
    kind: str  # "effect", "text", "overlay", "video" ou "audio"
    clips: list[Clip] = field(default_factory=list)
    hidden: bool = False
    locked: bool = False

    @property
    def end(self) -> float:
        return max((clip.end for clip in self.clips), default=0.0)

    def free_start(self, start: float, duration: float) -> float:
        """Premier moment à partir de start où le clip tient sans chevaucher les autres."""
        for clip in sorted(self.clips, key=lambda c: c.start):
            if clip.end <= start:
                continue
            if clip.start >= start + duration:
                break
            start = clip.end
        return start


@dataclass
class Project:
    name: str = "Projet sans titre"
    aspect: str = "16:9"
    resolution: int = 1080  # petit côté de l'image
    fps: int = 30
    media: list[Media] = field(default_factory=list)
    tracks: list[Track] = field(
        # une piste vidéo de plus (pour superposer une image, par exemple) s'ajoute avec « Ajouter une piste »
        default_factory=lambda: [Track("Vidéo 1", "video"), Track("Audio 1", "audio")]
    )

    @property
    def duration(self) -> float:
        return max((track.end for track in self.tracks), default=0.0)

    def frame_size(self, resolution: int | None = None) -> tuple[int, int]:
        # les codecs vidéo veulent des dimensions paires
        short_side = resolution or self.resolution
        width, height = ASPECTS[self.aspect]
        scale = short_side / min(width, height)
        return even(width * scale), even(height * scale)

    def is_used(self, media: Media) -> bool:
        return any(clip.media is media for track in self.tracks for clip in track.clips)

    def has_media(self, path: str | Path) -> bool:
        path = Path(path).resolve()
        return any(media.path.resolve() == path for media in self.media)

    def add_media(self, media: Media):
        self.media.append(media)

    def place(self, media: Media, track: Track | None = None, start: float | None = None) -> Clip:
        """Pose le média sur une piste (par défaut à la fin de sa piste). Si la place est prise, le clip est décalé,
        sauf une image déposée sur une piste : elle va au-dessus, au même moment."""
        accepted = TRACKS_FOR_MEDIA[media.kind]
        if track is None:
            track = self.default_track(accepted)
        if track.kind not in accepted:
            raise ValueError(f"{media.name} ne peut pas aller sur la piste {track.name}.")
        if track.locked:
            raise ValueError(f"La piste {track.name} est verrouillée.")
        duration = media.duration or IMAGE_DURATION
        if media.kind == "image" and start is not None:
            track = self._track_above(track, max(0.0, start), duration)
        start = track.end if start is None else max(0.0, start)
        clip = Clip(track.free_start(start, duration), duration, media)
        track.clips.append(clip)
        return clip

    def _track_above(self, track: Track, start: float, duration: float) -> Track:
        """La piste elle-même si elle est libre à start, sinon une piste vidéo au-dessus (créée s'il n'y en a pas)."""
        index = next(i for i, other in enumerate(self.tracks) if other is track)
        above = [t for t in reversed(self.tracks[:index]) if t.kind == "overlay" and not t.locked and not t.hidden]
        for candidate in [track, *above]:
            if candidate.free_start(start, duration) == start:
                return candidate
        return self.add_track("overlay")

    def track_of(self, clip: Clip) -> Track:
        for track in self.tracks:
            for other in track.clips:
                if other is clip:
                    return track
        raise ValueError("Ce clip n'est pas dans le projet.")

    def delete(self, clip: Clip):
        track = self.unlocked_track_of(clip)
        track.clips = [other for other in track.clips if other is not clip]

    def cut(self, clip: Clip, time: float) -> Clip:
        track = self.unlocked_track_of(clip)
        if time - clip.start < MIN_DURATION or clip.end - time < MIN_DURATION:
            raise ValueError("Placez la tête de lecture sur le clip à couper.")
        right = Clip(
            time,
            clip.end - time,
            clip.media,
            clip.in_point + time - clip.start,
            clip.text,
            copy.copy(clip.text_style),
            copy.copy(clip.image),
            copy.copy(clip.filters),
            copy.copy(clip.blur),
            copy.copy(clip.audio),
            copy.copy(clip.effect),
        )
        right.audio.fade_in = 0.0
        right.filters.fade_in = 0.0
        clip.filters.fade_out = 0.0
        right.text_style.animation = "none"
        clip.audio.fade_out = 0.0
        if clip.effect and clip.effect.kind in TIMED_EFFECTS:
            right.effect.fade_in = 0.0
            clip.effect.fade_out = 0.0
        clip.duration = time - clip.start
        track.clips.append(right)
        return right

    def move(self, clip: Clip, track: Track, start: float):
        old_track = self.unlocked_track_of(clip)
        if track is not old_track:
            if track.kind not in TRACKS_FOR_MEDIA[clip.kind]:
                raise ValueError(f"{clip.name} ne peut pas aller sur la piste {track.name}.")
            if track.locked:
                raise ValueError(f"La piste {track.name} est verrouillée.")
        # avant de chercher une place : le clip ne doit pas se gêner lui-même
        old_track.clips = [other for other in old_track.clips if other is not clip]
        if track is not old_track and clip.kind == "image":
            track = self._track_above(track, max(0.0, start), clip.duration)
        clip.start = track.free_start(max(0.0, start), clip.duration)
        track.clips.append(clip)

    def trim_start(self, clip: Clip, time: float):
        track = self.unlocked_track_of(clip)
        earliest = 0.0
        for other in track.clips:
            if other.start < clip.start:
                earliest = max(earliest, other.end)
        if clip.has_source_time:
            earliest = max(earliest, clip.start - clip.in_point)
        start = max(min(time, clip.end - MIN_DURATION), earliest)
        end = clip.end
        if clip.has_source_time:
            clip.in_point = max(0.0, clip.in_point + start - clip.start)
        clip.start = start
        clip.duration = end - start

    def trim_end(self, clip: Clip, time: float):
        track = self.unlocked_track_of(clip)
        end = max(time, clip.start + MIN_DURATION)
        for other in track.clips:
            if other.start > clip.start:
                end = min(end, other.start)
        if clip.has_source_time:
            end = min(end, clip.start + clip.media.duration - clip.in_point)
        clip.duration = end - clip.start

    def unlocked_track_of(self, clip: Clip) -> Track:
        track = self.track_of(clip)
        if track.locked:
            raise ValueError(f"La piste {track.name} est verrouillée.")
        return track

    def add_track(self, kind: str) -> Track:
        """Nouvelle piste vide : "overlay" (vidéo ou image), "audio" ou "effect"."""
        same = [track for track in self.tracks if track.kind == kind or {track.kind, kind} <= {"video", "overlay"}]
        if kind == "effect":
            track = Track(f"Effets {len(same) + 1}" if same else "Effets", kind)
            self.tracks.insert(0, track)
        elif kind == "audio":
            track = Track(f"Audio {len(same) + 1}", kind)
            self.tracks.append(track)
        else:
            track = Track(f"Vidéo {len(same) + 1}", "overlay")
            # au-dessus des autres pistes vidéo, sous les effets et le texte
            above = [i for i, other in enumerate(self.tracks) if other.kind in ("video", "overlay")]
            self.tracks.insert(above[0] if above else len(self.tracks), track)
        return track

    def default_track(self, accepted: tuple[str, ...]) -> Track:
        """Première piste qui accepte le média, dans l'ordre de préférence (une image : Vidéo 2, sinon Vidéo 1).
        S'il n'y en a plus (pistes supprimées), une nouvelle est créée."""
        for kind in accepted:
            track = next((track for track in self.tracks if track.kind == kind), None)
            if track is not None:
                return track
        # la piste principale ("video") ne se recrée pas : une piste vidéo ordinaire la remplace
        return self.add_track("overlay" if accepted[0] == "video" else accepted[0])

    def delete_track_problem(self, track: Track) -> str | None:
        """Pourquoi la piste ne peut pas être supprimée, ou None si elle peut l'être."""
        if track.locked:
            return f"La piste {track.name} est verrouillée."
        if track.kind == "video":
            return f"{track.name} est la piste principale du montage : elle ne peut pas être supprimée."
        return None

    def delete_track(self, track: Track):
        """Supprime la piste et ses clips. Lève ValueError si elle doit être gardée."""
        problem = self.delete_track_problem(track)
        if problem:
            raise ValueError(problem)
        self.tracks = [other for other in self.tracks if other is not track]

    def add_text(self, start: float, text: str = "Votre texte") -> Clip:
        track = next((track for track in self.tracks if track.kind == "text"), None)
        if track is None:
            track = Track("Texte", "text")
            # sous les pistes Effets, pour que les effets s'appliquent aussi au texte
            self.tracks.insert(sum(1 for other in self.tracks if other.kind == "effect"), track)
        if track.locked:
            raise ValueError(f"La piste {track.name} est verrouillée.")
        clip = Clip(track.free_start(start, TEXT_DURATION), TEXT_DURATION, text=text)
        track.clips.append(clip)
        return clip

    def add_effect(self, kind: str, start: float) -> Clip:
        """Pose l'effet sur la première piste Effets libre à start, sinon sur une nouvelle piste au-dessus."""
        start = max(0.0, start)
        duration = FLASH_DURATION if kind == "flash" else EFFECT_DURATION
        effect_tracks = [track for track in self.tracks if track.kind == "effect"]
        track = next(
            (t for t in reversed(effect_tracks) if not t.locked and t.free_start(start, duration) == start),
            None,
        )
        if track is None:
            name = "Effets" if not effect_tracks else f"Effets {len(effect_tracks) + 1}"
            track = Track(name, "effect")
            self.tracks.insert(0, track)
        clip = Clip(start, duration, effect=Effect(kind))
        if kind == "flash":
            clip.effect.fade_in = clip.effect.fade_out = duration / 2
        track.clips.append(clip)
        return clip


def even(value: float) -> int:
    return int(round(value / 2)) * 2

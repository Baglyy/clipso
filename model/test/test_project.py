from pathlib import Path

import pytest

from model.media import Media
from model.project import IMAGE_DURATION, MIN_DURATION, Clip, Project
from model.test.conftest import project_with_overlay


def media(kind: str, duration: float = 0.0, name: str = "fichier") -> Media:
    return Media(Path(f"{name}.{kind}"), kind, duration)


def test_new_project_is_empty():
    project = Project()
    assert project.duration == 0
    # pas de piste « Vidéo 2 » au départ : elle s'ajoute au besoin
    assert [(track.name, track.kind) for track in project.tracks] == [("Vidéo 1", "video"), ("Audio 1", "audio")]


@pytest.mark.parametrize(
    ("aspect", "resolution", "size"),
    [("16:9", 1080, (1920, 1080)), ("16:9", 720, (1280, 720)), ("9:16", 1080, (1080, 1920)), ("1:1", 720, (720, 720))],
)
def test_frame_size(aspect, resolution, size):
    assert Project(aspect=aspect).frame_size(resolution) == size


def test_frame_size_is_even():
    width, height = Project().frame_size(90)
    assert width % 2 == 0 and height % 2 == 0


def test_add_media_only_goes_to_library():
    project = Project()
    video = media("video", 4)
    project.add_media(video)
    assert project.media == [video]
    assert project.duration == 0
    assert not project.is_used(video)


def test_has_media(tmp_path):
    project = Project()
    project.add_media(Media(tmp_path / "a.mp4", "video", 1))
    assert project.has_media(tmp_path / "a.mp4")
    assert project.has_media(str(tmp_path / "dossier" / ".." / "a.mp4"))
    assert not project.has_media(tmp_path / "b.mp4")


def test_place_at_end_of_default_track():
    project = Project()
    first = project.place(media("video", 4))
    second = project.place(media("video", 3))
    sound = project.place(media("audio", 10))
    photo = project.place(media("image"))

    # sans piste vidéo superposée, l'image se place à la suite sur la piste principale
    assert project.tracks[0].clips == [first, second, photo]
    assert second.start == 4 and photo.start == 7
    assert project.tracks[1].clips == [sound]
    assert photo.duration == IMAGE_DURATION
    assert project.duration == 12
    assert len(project.tracks) == 2


def test_place_on_default_tracks_with_overlay():
    project = project_with_overlay()
    first = project.place(media("video", 4))
    second = project.place(media("video", 3))
    sound = project.place(media("audio", 10))
    logo = project.place(media("image"))

    assert project.tracks[1].clips == [first, second]
    assert second.start == 4
    assert project.tracks[2].clips == [sound]
    assert project.tracks[0].clips == [logo]
    assert logo.duration == IMAGE_DURATION
    assert project.duration == 10


def test_place_at_chosen_time():
    project = project_with_overlay()
    clip = project.place(media("video", 2), project.tracks[1], 7.5)
    assert clip.start == 7.5


def test_place_is_shifted_when_taken():
    project = project_with_overlay()
    track = project.tracks[1]
    project.place(media("video", 4), track, 0)
    project.place(media("video", 2), track, 6)
    # 3 s ne tiennent ni à 1 s (pris jusqu'à 4) ni à 4 s (le clip suivant commence à 6)
    clip = project.place(media("video", 3), track, 1)
    assert clip.start == 8


def test_video_can_go_on_overlay_but_not_on_audio():
    project = project_with_overlay()
    assert project.place(media("video", 1), project.tracks[0]).start == 0
    with pytest.raises(ValueError, match="Audio 1"):
        project.place(media("video", 1), project.tracks[2])


def test_locked_track_is_refused():
    project = project_with_overlay()
    project.tracks[1].locked = True
    with pytest.raises(ValueError, match="verrouillée"):
        project.place(media("video", 1))


def test_text_clip():
    clip = Clip(1, 2, text="Été 2026")
    assert clip.kind == "text"
    assert clip.name == "Titre « Été 2026 »"
    assert clip.end == 3


def test_each_clip_has_its_own_settings():
    a, b = Clip(0, 1), Clip(0, 1)
    a.audio.volume = 50
    assert b.audio.volume == 100


def test_add_text_creates_text_track():
    project = project_with_overlay()
    first = project.add_text(2)
    second = project.add_text(10, "Fin")
    assert [track.kind for track in project.tracks] == ["text", "overlay", "video", "audio"]
    assert project.tracks[0].clips == [first, second]
    assert (first.start, first.duration, first.text) == (2, 5, "Votre texte")
    assert second.text == "Fin"


def test_text_is_not_moved_by_images():
    project = Project()
    project.place(media("image"))
    assert project.add_text(1).start == 1
    assert project.add_text(3).start == 6


def test_add_text_on_locked_track():
    project = Project()
    project.add_text(0)
    project.tracks[0].locked = True
    with pytest.raises(ValueError, match="verrouillée"):
        project.add_text(10)


def test_media_cannot_go_on_text_track():
    project = Project()
    project.add_text(0)
    with pytest.raises(ValueError, match="Texte"):
        project.place(media("image"), project.tracks[0])


@pytest.fixture
def edited():
    project = project_with_overlay()
    project.place(media("video", 4))
    project.place(media("video", 6))
    return project


def test_track_of(edited):
    assert edited.track_of(edited.tracks[1].clips[1]) is edited.tracks[1]


def test_delete_leaves_a_hole(edited):
    first, second = edited.tracks[1].clips
    edited.delete(first)
    assert edited.tracks[1].clips == [second]
    assert second.start == 4


def test_delete_only_removes_this_clip():
    project = Project()
    project.tracks[0].clips = [Clip(0, 1, text="a"), Clip(0, 1, text="a")]
    first, second = project.tracks[0].clips
    project.delete(second)
    assert len(project.tracks[0].clips) == 1
    assert project.tracks[0].clips[0] is first


def test_cut_video(edited):
    video = edited.tracks[1].clips[1]
    video.in_point = 1
    right = edited.cut(video, 6.5)
    assert (video.start, video.duration, video.in_point) == (4, 2.5, 1)
    assert (right.start, right.duration, right.in_point) == (6.5, 3.5, 3.5)
    assert right.media is video.media
    assert edited.tracks[1].clips[2] is right


def test_cut_copies_settings(edited):
    video = edited.tracks[1].clips[0]
    video.filters.brightness = 20
    right = edited.cut(video, 2)
    right.filters.brightness = 50
    assert video.filters.brightness == 20


def test_cut_keeps_fades_at_the_ends(edited):
    video = edited.tracks[1].clips[0]
    video.audio.fade_in, video.audio.fade_out = 0.5, 0.8
    right = edited.cut(video, 2)
    assert (video.audio.fade_in, video.audio.fade_out) == (0.5, 0)
    assert (right.audio.fade_in, right.audio.fade_out) == (0, 0.8)


def test_cut_text_is_not_animated_twice():
    project = Project()
    text = project.add_text(0)
    right = project.cut(text, 2)
    assert right.text == text.text
    assert text.text_style.animation == "fade"
    assert right.text_style.animation == "none"


@pytest.mark.parametrize("time", [0, 4, 9, 0.05, 3.95])
def test_cut_outside_clip(edited, time):
    with pytest.raises(ValueError, match="tête de lecture"):
        edited.cut(edited.tracks[1].clips[0], time)
    assert len(edited.tracks[1].clips) == 2


def test_move_on_same_track(edited):
    video = edited.tracks[1].clips[1]
    edited.move(video, edited.tracks[1], 20)
    assert video.start == 20
    assert len(edited.tracks[1].clips) == 2


def test_move_can_overlap_its_old_place(edited):
    video = edited.tracks[1].clips[1]
    edited.move(video, edited.tracks[1], 5)
    assert video.start == 5


def test_move_is_shifted_when_taken(edited):
    first, second = edited.tracks[1].clips
    edited.move(second, edited.tracks[1], 1)
    assert second.start == 4
    edited.move(first, edited.tracks[1], 2)
    assert first.start == 10


def test_move_never_before_zero(edited):
    first = edited.tracks[1].clips[0]
    edited.move(first, edited.tracks[1], -3)
    assert first.start == 0


def test_move_to_other_track(edited):
    video = edited.tracks[1].clips[1]
    edited.move(video, edited.tracks[0], 0)
    assert edited.tracks[0].clips == [video]
    assert video.start == 0
    assert len(edited.tracks[1].clips) == 1


def test_move_to_wrong_track(edited):
    video = edited.tracks[1].clips[1]
    with pytest.raises(ValueError, match="Audio 1"):
        edited.move(video, edited.tracks[2], 0)
    assert edited.tracks[1].clips[1] is video
    assert video.start == 4


def test_move_text():
    project = project_with_overlay()
    text = project.add_text(0)
    project.move(text, project.tracks[0], 8)
    assert text.start == 8
    with pytest.raises(ValueError, match="Vidéo 2"):
        project.move(text, project.tracks[1], 0)


def test_trim_start(edited):
    video = edited.tracks[1].clips[1]
    edited.trim_start(video, 6)
    assert (video.start, video.duration, video.in_point) == (6, 4, 2)


def test_trim_start_can_be_undone(edited):
    video = edited.tracks[1].clips[1]
    edited.trim_start(video, 6)
    edited.trim_start(video, 0)
    assert (video.start, video.duration, video.in_point) == (4, 6, 0)


def test_trim_end(edited):
    video = edited.tracks[1].clips[1]
    edited.trim_end(video, 7)
    assert (video.start, video.duration, video.in_point) == (4, 3, 0)


def test_trim_end_stops_at_end_of_media(edited):
    video = edited.tracks[1].clips[1]
    video.in_point, video.duration = 2, 1
    edited.trim_end(video, 50)
    assert video.duration == 4


def test_trim_stops_at_neighbours(edited):
    first, second = edited.tracks[1].clips
    second.in_point = 3
    edited.trim_start(second, 1)
    assert second.start == 4
    first.duration = 2
    first.media.duration = 10
    edited.trim_end(first, 9)
    assert first.end == 4


def test_trim_keeps_minimum_duration(edited):
    video = edited.tracks[1].clips[0]
    edited.trim_end(video, -5)
    assert video.duration == pytest.approx(MIN_DURATION)
    edited.trim_start(video, 8)
    assert video.duration == pytest.approx(MIN_DURATION)
    assert video.start == 0


def test_trim_image_can_be_longer():
    project = Project()
    logo = project.place(media("image"), start=3)
    project.trim_end(logo, 30)
    assert logo.end == 30
    project.trim_start(logo, -2)
    assert (logo.start, logo.end, logo.in_point) == (0, 30, 0)


def test_locked_clip_cannot_be_edited(edited):
    track = edited.tracks[1]
    video = track.clips[0]
    track.locked = True
    with pytest.raises(ValueError, match="verrouillée"):
        edited.delete(video)
    with pytest.raises(ValueError, match="verrouillée"):
        edited.cut(video, 2)
    with pytest.raises(ValueError, match="verrouillée"):
        edited.move(video, edited.tracks[0], 2)
    with pytest.raises(ValueError, match="verrouillée"):
        edited.trim_start(video, 2)
    with pytest.raises(ValueError, match="verrouillée"):
        edited.trim_end(video, 2)
    assert (video.start, video.duration) == (0, 4)


def test_move_to_locked_track(edited):
    edited.tracks[0].locked = True
    with pytest.raises(ValueError, match="Vidéo 2 est verrouillée"):
        edited.move(edited.tracks[1].clips[0], edited.tracks[0], 2)


def test_cut_piece_fits_back_in_its_place():
    project = project_with_overlay()
    track = project.tracks[1]
    left = project.place(media("video", 3.1), track, 0.3)
    middle = project.cut(left, 1.1)
    right = project.cut(middle, 1.7)
    project.move(middle, track, 50)
    project.move(middle, track, 0.9)
    assert middle.start == pytest.approx(1.1)
    project.trim_end(left, 100)
    project.trim_start(right, 0)
    assert left.end == pytest.approx(1.1)
    assert right.start == pytest.approx(1.7)


def test_add_effect_creates_effect_track_on_top():
    project = project_with_overlay()
    project.add_text(0)
    effect = project.add_effect("vignette", 2)
    project.add_text(8)
    assert [track.kind for track in project.tracks] == ["effect", "text", "overlay", "video", "audio"]
    assert project.tracks[0].clips == [effect]
    assert (effect.kind, effect.name, effect.start, effect.duration) == ("effect", "Vignette", 2, 5)
    assert (effect.effect.intensity, effect.effect.fade_in, effect.effect.fade_out) == (100, 1, 1)


def test_text_track_goes_under_effect_tracks():
    project = Project()
    project.add_effect("film", 0)
    project.add_effect("glitch", 0)
    project.add_text(0)
    assert [track.kind for track in project.tracks][:3] == ["effect", "effect", "text"]


def test_busy_effect_track_creates_new_one_on_top():
    project = Project()
    first = project.add_effect("film", 0)
    second = project.add_effect("vignette", 3)
    third = project.add_effect("glitch", 6)
    assert [track.name for track in project.tracks[:2]] == ["Effets 2", "Effets"]
    assert project.tracks[0].clips == [second]
    assert project.tracks[1].clips == [first, third]


def test_effect_never_before_zero():
    assert Project().add_effect("film", -2).start == 0


def test_locked_effect_track_is_skipped():
    project = Project()
    project.add_effect("film", 0)
    project.tracks[0].locked = True
    effect = project.add_effect("glitch", 10)
    assert project.tracks[0].name == "Effets 2"
    assert project.tracks[0].clips == [effect]


def test_effect_and_media_stay_on_their_tracks():
    project = project_with_overlay()
    effect = project.add_effect("film", 0)
    with pytest.raises(ValueError, match="Effets"):
        project.place(media("image"), project.tracks[0])
    with pytest.raises(ValueError, match="Vidéo 1"):
        project.move(effect, project.tracks[2], 0)


def test_cut_fade_keeps_fades_at_the_ends():
    project = Project()
    effect = project.add_effect("fade", 0)
    right = project.cut(effect, 2)
    assert (effect.effect.fade_in, effect.effect.fade_out) == (1, 0)
    assert (right.effect.fade_in, right.effect.fade_out) == (0, 1)
    assert right.effect is not effect.effect


def test_cut_other_effect_copies_settings():
    project = Project()
    effect = project.add_effect("vignette", 0)
    effect.effect.intensity = 40
    right = project.cut(effect, 2)
    assert (right.effect.kind, right.effect.intensity, right.effect.fade_in) == ("vignette", 40, 1)


def test_flash_is_short_and_peaks_in_the_middle():
    flash = Project().add_effect("flash", 0)
    assert (flash.duration, flash.effect.fade_in, flash.effect.fade_out) == (1, 0.5, 0.5)


def test_cut_flash_keeps_fades_at_the_ends():
    project = Project()
    flash = project.add_effect("flash", 0)
    right = project.cut(flash, 0.4)
    assert (flash.effect.fade_out, right.effect.fade_in) == (0, 0)


def test_add_tracks_in_the_right_place():
    project = project_with_overlay()
    project.add_text(0)
    video = project.add_track("overlay")
    audio = project.add_track("audio")
    effect = project.add_track("effect")
    assert [track.name for track in project.tracks] == [
        "Effets",
        "Texte",
        "Vidéo 3",
        "Vidéo 2",
        "Vidéo 1",
        "Audio 1",
        "Audio 2",
    ]
    assert (video.kind, audio.kind, effect.kind) == ("overlay", "audio", "effect")
    assert project.add_track("effect").name == "Effets 2"


def test_new_video_track_accepts_media():
    project = Project()
    track = project.add_track("overlay")
    clip = project.place(media("video", 2), track)
    assert track.clips == [clip]


def test_added_tracks_can_be_deleted():
    project = project_with_overlay()
    tracks = [project.add_track(kind) for kind in ("overlay", "audio", "effect")]
    project.add_text(0)
    tracks.append(project.tracks[1])  # la piste Texte, sous les effets
    assert tracks[-1].kind == "text"
    for track in tracks:
        assert project.delete_track_problem(track) is None
        project.delete_track(track)
    assert [track.name for track in project.tracks] == ["Vidéo 2", "Vidéo 1", "Audio 1"]


def test_deleting_a_track_removes_its_clips():
    project = project_with_overlay()
    first_overlay = project.tracks[0]
    project.add_track("overlay")
    project.place(media("image", 0), first_overlay)
    project.delete_track(first_overlay)
    assert all(not track.clips for track in project.tracks)
    # une autre piste vidéo reste : on peut encore ajouter une image
    assert project.place(media("image", 0)).media.kind == "image"


def test_main_video_track_is_kept():
    project = project_with_overlay()
    track = project.tracks[1]
    assert "piste principale" in project.delete_track_problem(track)
    with pytest.raises(ValueError, match="piste principale"):
        project.delete_track(track)
    assert track in project.tracks


def test_last_overlay_and_audio_tracks_can_be_deleted():
    project = project_with_overlay()
    project.delete_track(project.tracks[0])  # Vidéo 2
    project.delete_track(project.tracks[-1])  # Audio 1
    assert [track.name for track in project.tracks] == ["Vidéo 1"]

    # une image va alors sur la piste principale, sans créer de piste
    image = project.place(media("image", 0))
    assert project.track_of(image).name == "Vidéo 1"
    # un son recrée une piste audio
    sound = project.place(media("audio", 3))
    assert project.track_of(sound).name == "Audio 1"
    assert [track.name for track in project.tracks] == ["Vidéo 1", "Audio 1"]


def test_image_still_prefers_overlay_track():
    project = project_with_overlay()
    assert project.track_of(project.place(media("image", 0))).kind == "overlay"
    assert project.track_of(project.place(media("video", 2))).kind == "video"


def test_locked_track_is_kept():
    project = Project()
    track = project.add_track("audio")
    track.locked = True
    with pytest.raises(ValueError, match="verrouillée"):
        project.delete_track(track)


def test_cut_keeps_cross_fades_at_the_ends(edited):
    video = edited.tracks[1].clips[0]
    video.filters.fade_in, video.filters.fade_out = 0.5, 0.8
    right = edited.cut(video, video.start + video.duration / 2)
    assert (video.filters.fade_in, video.filters.fade_out) == (0.5, 0)
    assert (right.filters.fade_in, right.filters.fade_out) == (0, 0.8)


def test_image_dropped_on_video_goes_above():
    project = project_with_overlay()
    overlay, main = project.tracks[0], project.tracks[1]
    project.place(media("video", 10), main)
    first = project.place(media("image"), main, 4)
    assert project.track_of(first) is overlay and first.start == 4
    # Vidéo 2 est prise à ce moment : nouvelle piste au-dessus
    second = project.place(media("image"), main, 5)
    assert second.start == 5 and project.track_of(second) is project.tracks[0]
    assert [track.name for track in project.tracks[:3]] == ["Vidéo 3", "Vidéo 2", "Vidéo 1"]
    # à un endroit libre, l'image reste sur la piste visée
    assert project.track_of(project.place(media("image"), main, 10)) is main


def test_image_moved_onto_video_stays_above():
    project = project_with_overlay()
    overlay, main = project.tracks[0], project.tracks[1]
    project.place(media("video", 10), main)
    image = project.place(media("image"), overlay, 12)
    project.move(image, main, 3)
    assert project.track_of(image) is overlay and image.start == 3
    # décalage plus petit que sa durée : pas de piste créée pour rien
    project.move(image, main, 4)
    assert project.track_of(image) is overlay and image.start == 4


def test_image_dropped_on_busy_video_creates_track_above():
    """Nouveau projet (sans Vidéo 2) : une image déposée sur la vidéo crée la piste au-dessus."""
    project = Project()
    main = project.tracks[0]
    project.place(media("video", 10), main)
    image = project.place(media("image"), main, 4)
    assert project.track_of(image).name == "Vidéo 2" and image.start == 4
    assert [track.name for track in project.tracks] == ["Vidéo 2", "Vidéo 1", "Audio 1"]

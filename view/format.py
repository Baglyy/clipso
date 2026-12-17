"""Mise en forme des temps et des valeurs affichées dans l'interface."""

from datetime import datetime


def timecode(seconds: float, fps: int, hours: bool = True) -> str:
    """00:01:05:12 (heures:minutes:secondes:images), ou 01:05:12 sans les heures."""
    frames = int(round(seconds * fps))
    s, f = divmod(frames, fps)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    if not hours:
        # au-delà d'une heure, les minutes continuent (61:05:12) plutôt que de perdre l'heure
        return f"{h * 60 + m:02d}:{s:02d}:{f:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def mm_ss(seconds: float) -> str:
    """01:05"""
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def seconds_text(seconds: float) -> str:
    """5,6 s (virgule française)."""
    return f"{seconds:.1f} s".replace(".", ",")


def percent(value: int) -> str:
    return f"{value} %"


def signed(value: int) -> str:
    """+12, -5 ou 0."""
    return f"{value:+d}" if value else "0"


def file_size(size: int) -> str:
    """850 Ko, 65 Mo ou 1,2 Go."""
    if size >= 1_000_000_000:
        return f"{size / 1_000_000_000:.1f} Go".replace(".", ",")
    if size >= 1_000_000:
        return f"{size / 1_000_000:.0f} Mo"
    return f"{max(1, round(size / 1000))} Ko"


def when(moment: datetime, now: datetime) -> str:
    """« aujourd'hui à 14:32 », « hier à 09:05 » ou « le 03/12/2026 »."""
    days = (now.date() - moment.date()).days
    if days == 0:
        return f"aujourd'hui à {moment:%H:%M}"
    if days == 1:
        return f"hier à {moment:%H:%M}"
    return f"le {moment:%d/%m/%Y}"

"""Persistent audio and user settings storage for Snake AI."""

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import cast

from human.audio import DEFAULT_MUSIC_VOLUME, DEFAULT_SFX_VOLUME, SoundManager
from shared import config


def _parse_bool(value: object, default: bool) -> bool:
    """Return value if it is a bool, otherwise return default."""
    return value if isinstance(value, bool) else default


def _parse_volume(value: object, default: float) -> float:
    """Return a clamped finite volume float, or default if invalid."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    numeric = float(value)
    if not math.isfinite(numeric):
        return default
    return max(0.0, min(1.0, numeric))


@dataclass
class GameSettings:
    """User-configurable settings persisted across sessions."""

    music_enabled: bool = True
    sfx_enabled: bool = True
    music_volume: float = DEFAULT_MUSIC_VOLUME
    sfx_volume: float = DEFAULT_SFX_VOLUME


class SettingsStore:
    """Loads and saves GameSettings to a JSON configuration file."""

    path: Path

    def __init__(self, path: Path | None = None) -> None:
        """Initialize the settings store with the target JSON path."""
        self.path = Path(path) if path is not None else config.SETTINGS_PATH

    def load(self) -> GameSettings:
        """Load settings from disk, falling back to defaults on errors."""
        defaults = GameSettings()
        if not self.path.exists():
            return defaults

        try:
            raw_payload: object = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            return defaults

        if not isinstance(raw_payload, dict):
            return defaults
        payload = cast(dict[object, object], raw_payload)

        return GameSettings(
            music_enabled=_parse_bool(
                payload.get("music_enabled"), defaults.music_enabled
            ),
            sfx_enabled=_parse_bool(payload.get("sfx_enabled"), defaults.sfx_enabled),
            music_volume=_parse_volume(
                payload.get("music_volume"), defaults.music_volume
            ),
            sfx_volume=_parse_volume(payload.get("sfx_volume"), defaults.sfx_volume),
        )

    def save(self, settings: GameSettings) -> None:
        """Persist settings to disk as formatted JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(settings)
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    @staticmethod
    def apply_to_sound(settings: GameSettings, sound: SoundManager) -> None:
        """Apply loaded or updated settings to a SoundManager instance."""
        sound.set_music_volume(settings.music_volume)
        sound.set_sfx_volume(settings.sfx_volume)
        sound.set_music_enabled(settings.music_enabled)
        sound.set_sfx_enabled(settings.sfx_enabled)

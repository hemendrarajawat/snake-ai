"""Audio playback and mute management for Human mode."""

import math
from pathlib import Path
from typing import cast

import pygame

from shared.config import (
    SOUND_BACKGROUND_PATH,
    SOUND_CLICK_PATH,
    SOUND_EAT_PATH,
    SOUND_GAME_OVER_PATH,
)

DEFAULT_MUSIC_VOLUME: float = 0.25
DEFAULT_SFX_VOLUME: float = 0.5


def _clamp_volume(volume: float) -> float:
    """Clamp a finite volume level into the [0.0, 1.0] range."""
    value = float(volume)
    if not math.isfinite(value):
        raise ValueError("volume must be a finite number.")
    return max(0.0, min(1.0, value))


class SoundManager:
    """Manages sound effects and background music with safe headless fallbacks."""

    _muted: bool
    _music_enabled: bool
    _sfx_enabled: bool
    _available: bool
    _music_started: bool
    _music_volume: float
    _sfx_volume: float
    _eat_sound: pygame.mixer.Sound | None
    _game_over_sound: pygame.mixer.Sound | None
    _click_sound: pygame.mixer.Sound | None

    def __init__(
        self,
        muted: bool = False,
        music_enabled: bool = True,
        sfx_enabled: bool = True,
        music_volume: float = DEFAULT_MUSIC_VOLUME,
        sfx_volume: float = DEFAULT_SFX_VOLUME,
    ) -> None:
        """Initialize the mixer safely and load sound assets."""
        self._muted = muted
        self._music_enabled = music_enabled
        self._sfx_enabled = sfx_enabled
        self._available = False
        self._music_started = False
        self._music_volume = _clamp_volume(music_volume)
        self._sfx_volume = _clamp_volume(sfx_volume)
        self._eat_sound = None
        self._game_over_sound = None
        self._click_sound = None

        self._init_mixer()
        if self._available:
            self._eat_sound = self._load_sound(SOUND_EAT_PATH)
            self._game_over_sound = self._load_sound(SOUND_GAME_OVER_PATH)
            self._click_sound = self._load_sound(SOUND_CLICK_PATH)

    def _init_mixer(self) -> None:
        """Initialize pygame.mixer if needed, failing gracefully when unavailable."""
        try:
            if cast(tuple[int, int, int] | None, pygame.mixer.get_init()) is None:
                pygame.mixer.init()
            self._available = (
                cast(tuple[int, int, int] | None, pygame.mixer.get_init()) is not None
            )
        except pygame.error:
            self._available = False

    def _load_sound(self, path: Path) -> pygame.mixer.Sound | None:
        """Load a sound effect from disk and apply default SFX volume."""
        try:
            sound = pygame.mixer.Sound(str(path))
            sound.set_volume(self._sfx_volume)
            return sound
        except (pygame.error, FileNotFoundError):
            return None

    def _play_sound(self, sound: pygame.mixer.Sound | None) -> None:
        """Play a loaded sound effect when audio is enabled and unmuted."""
        if self._muted or not self._sfx_enabled or not self._available or sound is None:
            return
        try:
            sound.play()
        except pygame.error:
            pass

    def _sync_music_playback(self) -> None:
        """Pause or unpause background music based on mute and music flags."""
        if not self._available:
            return
        try:
            if self._muted or not self._music_enabled:
                if self._music_started or pygame.mixer.music.get_busy():
                    pygame.mixer.music.pause()
            elif self._music_started:
                pygame.mixer.music.unpause()
        except pygame.error:
            pass

    @property
    def is_muted(self) -> bool:
        """Return whether global audio playback is currently muted."""
        return self._muted

    @property
    def music_enabled(self) -> bool:
        """Return whether background music is enabled."""
        return self._music_enabled

    @property
    def sfx_enabled(self) -> bool:
        """Return whether sound effects are enabled."""
        return self._sfx_enabled

    @property
    def music_volume(self) -> float:
        """Return the configured background music volume in [0.0, 1.0]."""
        return self._music_volume

    @property
    def sfx_volume(self) -> float:
        """Return the configured sound-effect volume in [0.0, 1.0]."""
        return self._sfx_volume

    @property
    def is_available(self) -> bool:
        """Return whether the audio mixer initialized successfully."""
        return self._available

    def set_muted(self, muted: bool) -> None:
        """Update mute state and pause or resume background music accordingly."""
        self._muted = muted
        self._sync_music_playback()

    def toggle_mute(self) -> bool:
        """Toggle the mute state and return the updated mute flag."""
        self.set_muted(not self._muted)
        return self._muted

    def set_music_enabled(self, enabled: bool) -> None:
        """Enable or disable background music playback independently of SFX."""
        self._music_enabled = enabled
        self._sync_music_playback()

    def toggle_music(self) -> bool:
        """Toggle background music enabled state and return the new flag."""
        self.set_music_enabled(not self._music_enabled)
        return self._music_enabled

    def set_sfx_enabled(self, enabled: bool) -> None:
        """Enable or disable sound effect playback independently of music."""
        self._sfx_enabled = enabled

    def toggle_sfx(self) -> bool:
        """Toggle sound effects enabled state and return the new flag."""
        self.set_sfx_enabled(not self._sfx_enabled)
        return self._sfx_enabled

    def set_music_volume(self, volume: float) -> float:
        """Set background music volume in [0.0, 1.0] and apply immediately."""
        self._music_volume = _clamp_volume(volume)
        if self._available:
            try:
                pygame.mixer.music.set_volume(self._music_volume)
            except pygame.error:
                pass
        return self._music_volume

    def set_sfx_volume(self, volume: float) -> float:
        """Set sound-effect volume in [0.0, 1.0] and apply to loaded SFX."""
        self._sfx_volume = _clamp_volume(volume)
        if self._available:
            for sound in (self._eat_sound, self._game_over_sound, self._click_sound):
                if sound is not None:
                    try:
                        sound.set_volume(self._sfx_volume)
                    except pygame.error:
                        pass
        return self._sfx_volume

    def play_eat(self) -> None:
        """Play the food-eaten sound effect."""
        self._play_sound(self._eat_sound)

    def play_game_over(self) -> None:
        """Play the game-over sound effect."""
        self._play_sound(self._game_over_sound)

    def play_click(self) -> None:
        """Play the UI click sound effect."""
        self._play_sound(self._click_sound)

    def start_music(self, loops: int = -1) -> None:
        """Load and start looping background music if audio is available."""
        if not self._available:
            return
        try:
            pygame.mixer.music.load(str(SOUND_BACKGROUND_PATH))
            pygame.mixer.music.set_volume(self._music_volume)
            pygame.mixer.music.play(loops=loops)
            self._music_started = True
            if self._muted or not self._music_enabled:
                pygame.mixer.music.pause()
        except (pygame.error, FileNotFoundError):
            self._music_started = False

    def stop_music(self) -> None:
        """Stop background music safely."""
        if not self._available:
            return
        try:
            pygame.mixer.music.stop()
            self._music_started = False
        except pygame.error:
            pass

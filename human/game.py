"""Human-controlled Pygame game loop and input orchestration."""

from collections.abc import Callable
from typing import cast

import pygame

from human.audio import SoundManager
from human.buttons import Button, ButtonGroup
from human.leaderboard import Leaderboard
from human.renderer import SnakeRenderer
from human.settings import GameSettings, SettingsStore
from shared.config import RENDER_FPS, SNAKE_SPEED_TPS
from shared.direction import Direction
from shared.engine import SnakeEngine
from shared.game_state import GameStatus

_VOLUME_STEPS: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)


def _next_volume_step(current: float) -> float:
    """Return the next discrete volume step in [0.0, 1.0], wrapping to 0.0."""
    for step in _VOLUME_STEPS:
        if step > current + 1e-6:
            return step
    return _VOLUME_STEPS[0]


def _extract_size_pair(raw_size: object) -> tuple[int, int] | None:
    """Extract an integer (width, height) pair from a resize event size tuple."""
    if not isinstance(raw_size, tuple):
        return None
    items = cast(tuple[object, ...], raw_size)
    if len(items) != 2:
        return None
    raw_w, raw_h = items
    if (
        isinstance(raw_w, (int, float))
        and isinstance(raw_h, (int, float))
        and not isinstance(raw_w, bool)
        and not isinstance(raw_h, bool)
    ):
        return (int(raw_w), int(raw_h))
    return None


_DIRECTION_KEYS: dict[int, Direction] = {
    pygame.K_UP: Direction.UP,
    pygame.K_w: Direction.UP,
    pygame.K_RIGHT: Direction.RIGHT,
    pygame.K_d: Direction.RIGHT,
    pygame.K_DOWN: Direction.DOWN,
    pygame.K_s: Direction.DOWN,
    pygame.K_LEFT: Direction.LEFT,
    pygame.K_a: Direction.LEFT,
}


class HumanGame:
    """Coordinate Pygame events, fixed-timestep updates, audio, and rendering."""

    engine: SnakeEngine
    renderer: SnakeRenderer
    sound: SoundManager
    leaderboard: Leaderboard
    settings_store: SettingsStore
    settings: GameSettings
    fps: int
    ticks_per_second: int
    high_score: int
    new_best: bool
    won: bool
    running: bool
    in_settings: bool
    menu_notice: str | None
    _tick_accumulator: float
    _tick_interval: float
    _on_ai_mode: Callable[[], None] | None
    _on_train_mode: Callable[[], None] | None
    _on_settings: Callable[[], None] | None
    _on_high_score: Callable[[int], None] | None
    _screen_buttons: dict[GameStatus, ButtonGroup]
    _settings_buttons: ButtonGroup
    _music_toggle_btn: Button
    _sfx_toggle_btn: Button
    _music_vol_btn: Button
    _sfx_vol_btn: Button

    def __init__(
        self,
        engine: SnakeEngine | None = None,
        renderer: SnakeRenderer | None = None,
        sound: SoundManager | None = None,
        fps: int = RENDER_FPS,
        ticks_per_second: int = SNAKE_SPEED_TPS,
        initial_high_score: int | None = None,
        on_high_score: Callable[[int], None] | None = None,
        on_ai_mode: Callable[[], None] | None = None,
        on_train_mode: Callable[[], None] | None = None,
        on_settings: Callable[[], None] | None = None,
        leaderboard: Leaderboard | None = None,
        settings_store: SettingsStore | None = None,
    ) -> None:
        """Initialize the game controller, Pygame, and injected subsystems."""
        if fps <= 0:
            raise ValueError("fps must be greater than 0.")
        if ticks_per_second <= 0:
            raise ValueError("ticks_per_second must be greater than 0.")

        if not pygame.get_init():
            pygame.init()

        self.engine = engine if engine is not None else SnakeEngine()
        self.leaderboard = leaderboard if leaderboard is not None else Leaderboard()
        self.settings_store = (
            settings_store if settings_store is not None else SettingsStore()
        )
        self.settings = self.settings_store.load()

        if sound is None:
            self.sound = SoundManager(
                music_enabled=self.settings.music_enabled,
                sfx_enabled=self.settings.sfx_enabled,
                music_volume=self.settings.music_volume,
                sfx_volume=self.settings.sfx_volume,
            )
        else:
            self.sound = sound
            if settings_store is not None:
                SettingsStore.apply_to_sound(self.settings, self.sound)

        self.renderer = (
            renderer
            if renderer is not None
            else SnakeRenderer(
                cols=self.engine.grid_width,
                rows=self.engine.grid_height,
            )
        )
        self.fps = fps
        self.ticks_per_second = ticks_per_second
        resolved_high = (
            self.leaderboard.high_score
            if initial_high_score is None
            else initial_high_score
        )
        self.high_score = max(0, resolved_high)
        self.new_best = False
        self.won = False
        self.running = True
        self.in_settings = False
        self.menu_notice = None
        self._tick_accumulator = 0.0
        self._tick_interval = 1.0 / ticks_per_second
        self._on_ai_mode = on_ai_mode
        self._on_train_mode = on_train_mode
        self._on_settings = on_settings
        self._on_high_score = on_high_score
        self._screen_buttons = self._build_screen_buttons()
        self._settings_buttons = self._build_settings_buttons()
        self._sync_settings_labels()
        self._sync_button_layout()

    def _build_screen_buttons(self) -> dict[GameStatus, ButtonGroup]:
        """Construct reusable button groups for menu, pause, and game-over."""
        menu_group = ButtonGroup(
            [
                Button(
                    "Human Mode",
                    on_click=lambda: self._begin_play(restart=False),
                    variant="primary",
                ),
                Button(
                    "AI Mode",
                    on_click=self._handle_ai_mode_button,
                    variant="secondary",
                ),
                Button(
                    "Train Mode",
                    on_click=self._handle_train_mode_button,
                    variant="secondary",
                ),
                Button(
                    "Settings",
                    on_click=self._handle_settings_button,
                    variant="secondary",
                ),
                Button(
                    "Quit",
                    on_click=self._quit_game,
                    variant="danger",
                ),
            ]
        )
        pause_group = ButtonGroup(
            [
                Button("Resume", on_click=self._resume_game, variant="primary"),
                Button(
                    "Restart",
                    on_click=lambda: self._begin_play(restart=True),
                    variant="secondary",
                ),
                Button("Main Menu", on_click=self._go_to_menu, variant="secondary"),
            ]
        )
        game_over_group = ButtonGroup(
            [
                Button(
                    "Play Again",
                    on_click=lambda: self._begin_play(restart=True),
                    variant="primary",
                ),
                Button("Main Menu", on_click=self._go_to_menu, variant="secondary"),
                Button("Quit", on_click=self._quit_game, variant="danger"),
            ]
        )
        return {
            GameStatus.MENU: menu_group,
            GameStatus.PAUSED: pause_group,
            GameStatus.GAME_OVER: game_over_group,
        }

    def _build_settings_buttons(self) -> ButtonGroup:
        """Construct interactive audio preference buttons for Settings."""
        self._music_toggle_btn = Button(
            "Music: ON",
            on_click=self._toggle_music_setting,
            variant="secondary",
        )
        self._sfx_toggle_btn = Button(
            "SFX: ON",
            on_click=self._toggle_sfx_setting,
            variant="secondary",
        )
        self._music_vol_btn = Button(
            "Music Vol: 25%",
            on_click=self._cycle_music_volume,
            variant="secondary",
        )
        self._sfx_vol_btn = Button(
            "SFX Vol: 50%",
            on_click=self._cycle_sfx_volume,
            variant="secondary",
        )
        back_btn = Button(
            "Back",
            on_click=self._close_settings,
            variant="primary",
        )
        return ButtonGroup(
            [
                self._music_toggle_btn,
                self._sfx_toggle_btn,
                self._music_vol_btn,
                self._sfx_vol_btn,
                back_btn,
            ]
        )

    def _sync_settings_labels(self) -> None:
        """Refresh Settings button labels from current audio preferences."""
        music_state = "ON" if self.settings.music_enabled else "OFF"
        sfx_state = "ON" if self.settings.sfx_enabled else "OFF"
        music_pct = round(self.settings.music_volume * 100)
        sfx_pct = round(self.settings.sfx_volume * 100)
        self._music_toggle_btn.text = f"Music: {music_state}"
        self._sfx_toggle_btn.text = f"SFX: {sfx_state}"
        self._music_vol_btn.text = f"Music Vol: {music_pct}%"
        self._sfx_vol_btn.text = f"SFX Vol: {sfx_pct}%"

    def _persist_and_apply_settings(self) -> None:
        """Apply current settings to SoundManager, update labels, and save."""
        SettingsStore.apply_to_sound(self.settings, self.sound)
        self._sync_settings_labels()
        self.settings_store.save(self.settings)

    def _toggle_music_setting(self) -> None:
        """Toggle music enabled preference and persist it."""
        self.settings.music_enabled = not self.settings.music_enabled
        self._persist_and_apply_settings()
        self.sound.play_click()

    def _toggle_sfx_setting(self) -> None:
        """Toggle SFX enabled preference and persist it."""
        self.settings.sfx_enabled = not self.settings.sfx_enabled
        self._persist_and_apply_settings()
        self.sound.play_click()

    def _cycle_music_volume(self) -> None:
        """Step background music volume and persist the change."""
        self.settings.music_volume = _next_volume_step(self.settings.music_volume)
        self._persist_and_apply_settings()
        self.sound.play_click()

    def _cycle_sfx_volume(self) -> None:
        """Step SFX volume and persist the change."""
        self.settings.sfx_volume = _next_volume_step(self.settings.sfx_volume)
        self._persist_and_apply_settings()
        self.sound.play_click()

    def _open_settings(self) -> None:
        """Display the Settings screen overlay."""
        self.in_settings = True
        self.menu_notice = None
        self._sync_settings_labels()
        self._sync_button_layout()

    def _close_settings(self) -> None:
        """Return from the Settings screen to the Main Menu."""
        self.in_settings = False
        self.sound.play_click()
        self._sync_button_layout()

    def _overlay_screen(self) -> str | None:
        """Return active sub-screen name for overlay rendering, if any."""
        if self.engine.state.status == GameStatus.MENU and self.in_settings:
            return "settings"
        return None

    @property
    def active_buttons(self) -> ButtonGroup | None:
        """Return the button group for the current game status, if any."""
        if self._overlay_screen() == "settings":
            return self._settings_buttons
        return self._screen_buttons.get(self.engine.state.status)

    def _sync_button_layout(self) -> None:
        """Recompute active screen button bounds for the current window size."""
        self.renderer.layout_overlay_buttons(
            state=self.engine.state,
            buttons=self.active_buttons,
            high_score=self.high_score,
            won=self.won,
            menu_notice=self.menu_notice,
            new_best=self.new_best,
            overlay_screen=self._overlay_screen(),
        )

    def _begin_play(self, restart: bool = False) -> None:
        """Start or restart an active play session with background music."""
        if restart:
            self.engine.restart_game()
        else:
            self.engine.start_game()
        self.won = False
        self.new_best = False
        self.in_settings = False
        self.menu_notice = None
        self._tick_accumulator = 0.0
        self.sound.play_click()
        self.sound.start_music()

    def _resume_game(self) -> None:
        """Resume gameplay from the pause overlay."""
        if self.engine.state.status == GameStatus.PAUSED:
            self.engine.toggle_pause()
            self.sound.play_click()

    def _go_to_menu(self) -> None:
        """Return to the main menu and stop round music."""
        self.engine.return_to_menu()
        self.won = False
        self.new_best = False
        self.in_settings = False
        self.menu_notice = None
        self._tick_accumulator = 0.0
        self.sound.stop_music()
        self.sound.play_click()
        self._sync_button_layout()

    def _quit_game(self) -> None:
        """Exit the game loop cleanly."""
        self.sound.play_click()
        self.running = False

    def _handle_ai_mode_button(self) -> None:
        """Handle AI Mode menu button selection."""
        self.sound.play_click()
        if self._on_ai_mode is not None:
            self._on_ai_mode()
            return
        self.menu_notice = "AI Mode coming in Milestone 7"
        self._sync_button_layout()

    def _handle_train_mode_button(self) -> None:
        """Handle Train Mode menu button selection."""
        self.sound.play_click()
        if self._on_train_mode is not None:
            self._on_train_mode()
            return
        self.menu_notice = "Train Mode coming in Milestone 6"
        self._sync_button_layout()

    def _handle_settings_button(self) -> None:
        """Handle Settings menu button selection."""
        self.sound.play_click()
        if self._on_settings is not None:
            self._on_settings()
            return
        self._open_settings()

    def _handle_resize(self, width: int, height: int) -> None:
        """Resize the renderer and recompute active overlay button rects."""
        self.renderer.resize(width, height)
        self._sync_button_layout()

    def _handle_menu_key(self, key: int) -> None:
        """Handle keyboard input while on the menu or settings screen."""
        if self.in_settings:
            if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                self._close_settings()
            return
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._begin_play(restart=False)
        elif key == pygame.K_s:
            self.sound.play_click()
            self._open_settings()
        elif key in (pygame.K_q, pygame.K_ESCAPE):
            self.running = False

    def _handle_playing_key(self, key: int) -> None:
        """Handle keyboard input during active gameplay."""
        direction = _DIRECTION_KEYS.get(key)
        if direction is not None:
            self.engine.queue_direction(direction)
            return
        if key in (pygame.K_p, pygame.K_ESCAPE):
            self.engine.toggle_pause()
            self.sound.play_click()
            self._sync_button_layout()
        elif key == pygame.K_r:
            self._begin_play(restart=True)

    def _handle_paused_key(self, key: int) -> None:
        """Handle keyboard input while the game is paused."""
        if key in (pygame.K_p, pygame.K_ESCAPE, pygame.K_SPACE):
            self._resume_game()
        elif key == pygame.K_r:
            self._begin_play(restart=True)
        elif key == pygame.K_BACKSPACE:
            self._go_to_menu()

    def _handle_game_over_key(self, key: int) -> None:
        """Handle keyboard input on the game-over overlay."""
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_r):
            self._begin_play(restart=True)
        elif key == pygame.K_ESCAPE:
            self._go_to_menu()
        elif key == pygame.K_q:
            self.running = False

    def _handle_resize_event(self, event: pygame.event.Event) -> bool:
        """Handle Pygame resize events; return True if event was consumed."""
        if event.type == pygame.VIDEORESIZE:
            parsed_size = _extract_size_pair(getattr(event, "size", None))
            if parsed_size is not None:
                self._handle_resize(*parsed_size)
            else:
                w: object = getattr(event, "w", None)
                h: object = getattr(event, "h", None)
                if isinstance(w, int) and isinstance(h, int):
                    self._handle_resize(w, h)
            return True

        if event.type == pygame.WINDOWRESIZED:
            width = getattr(event, "x", None)
            height = getattr(event, "y", None)
            if isinstance(width, int) and isinstance(height, int):
                self._handle_resize(width, height)
            return True

        return False

    def handle_event(self, event: pygame.event.Event) -> None:
        """Process a single Pygame event and update game/input state."""
        if event.type == pygame.QUIT:
            self.running = False
            return

        if self._handle_resize_event(event):
            return

        active_buttons = self.active_buttons
        if active_buttons is not None and event.type in (
            pygame.MOUSEMOTION,
            pygame.MOUSEBUTTONDOWN,
            pygame.MOUSEBUTTONUP,
        ):
            self._sync_button_layout()
            active_buttons.handle_event(event)
            return

        if event.type != pygame.KEYDOWN:
            return

        key: object = getattr(event, "key", None)
        if not isinstance(key, int):
            return

        if key == pygame.K_m:
            self.sound.toggle_mute()
            self.sound.play_click()
            return

        handlers: dict[GameStatus, Callable[[int], None]] = {
            GameStatus.MENU: self._handle_menu_key,
            GameStatus.PLAYING: self._handle_playing_key,
            GameStatus.PAUSED: self._handle_paused_key,
            GameStatus.GAME_OVER: self._handle_game_over_key,
        }
        handler = handlers.get(self.engine.state.status)
        if handler is not None:
            handler(key)

    def update(self, dt_seconds: float) -> None:
        """Advance simulation ticks using accumulated elapsed frame time."""
        if self.engine.state.status != GameStatus.PLAYING or dt_seconds < 0.0:
            return

        self._tick_accumulator += dt_seconds
        while (
            self._tick_accumulator >= self._tick_interval
            and self.engine.state.status == GameStatus.PLAYING
        ):
            self._tick_accumulator -= self._tick_interval
            result = self.engine.step()
            if result.score > self.high_score:
                self.high_score = result.score
                self.new_best = True
                if self._on_high_score is not None:
                    self._on_high_score(self.high_score)
            if result.ate_food:
                self.sound.play_eat()
            if result.game_over:
                self.won = result.won
                self.leaderboard.record_score(result.score, mode="human")
                self.high_score = max(self.high_score, self.leaderboard.high_score)
                self.sound.stop_music()
                self.sound.play_game_over()
                self._sync_button_layout()

    def run_once(self, dt_seconds: float) -> None:
        """Poll events, update simulation, and render a single frame."""
        for event in pygame.event.get():
            self.handle_event(event)
        self.update(dt_seconds)
        self.renderer.render(
            self.engine.state,
            high_score=self.high_score,
            is_muted=self.sound.is_muted,
            won=self.won,
            buttons=self.active_buttons,
            menu_notice=self.menu_notice,
            new_best=self.new_best,
            overlay_screen=self._overlay_screen(),
        )

    def run(self) -> None:
        """Run the main Pygame loop until the user quits."""
        clock = pygame.time.Clock()
        try:
            while self.running:
                dt = min(clock.tick(self.fps) / 1000.0, 0.1)
                self.run_once(dt)
        finally:
            self.sound.stop_music()
            pygame.quit()

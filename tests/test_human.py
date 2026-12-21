"""Unit and headless smoke tests for human gameplay, audio, rendering, and CLI."""

from collections.abc import Callable, Iterator
import math
from pathlib import Path

import pygame
import pytest

import human
from human import (
    Button,
    ButtonGroup,
    GameSettings,
    HumanGame,
    Leaderboard,
    SettingsStore,
    SnakeRenderer,
    SoundManager,
)
from main import parse_args
from shared import Direction, GameState, GameStatus, Point, SnakeEngine, config


@pytest.fixture(autouse=True)
def headless_pygame(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Configure dummy SDL drivers, isolate persistence paths, and clean up Pygame."""
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setattr(config, "LEADERBOARD_PATH", tmp_path / "leaderboard.json")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    pygame.init()
    yield
    pygame.quit()


def _make_surface(
    width: int = config.DEFAULT_WINDOW_WIDTH,
    height: int = config.DEFAULT_WINDOW_HEIGHT,
) -> pygame.Surface:
    """Create an offscreen Pygame surface matching the configured window size."""
    return pygame.Surface((width, height))


def _make_game(
    status: GameStatus = GameStatus.MENU,
    muted: bool = False,
    ticks_per_second: int = 10,
    initial_high_score: int | None = 0,
    on_high_score: Callable[[int], None] | None = None,
    on_ai_mode: Callable[[], None] | None = None,
    on_train_mode: Callable[[], None] | None = None,
    on_settings: Callable[[], None] | None = None,
    leaderboard: Leaderboard | None = None,
    settings_store: SettingsStore | None = None,
) -> HumanGame:
    """Create a headless-safe HumanGame instance using an offscreen surface."""
    renderer = SnakeRenderer(surface=_make_surface())
    sound = SoundManager(muted=muted)
    engine = SnakeEngine()
    if status == GameStatus.PLAYING:
        engine.start_game()
    elif status == GameStatus.PAUSED:
        engine.start_game()
        engine.toggle_pause()
    elif status == GameStatus.GAME_OVER:
        engine.start_game()
        engine.state.status = GameStatus.GAME_OVER
    return HumanGame(
        engine=engine,
        renderer=renderer,
        sound=sound,
        ticks_per_second=ticks_per_second,
        initial_high_score=initial_high_score,
        on_high_score=on_high_score,
        on_ai_mode=on_ai_mode,
        on_train_mode=on_train_mode,
        on_settings=on_settings,
        leaderboard=leaderboard,
        settings_store=settings_store,
    )


def _keydown(key: int) -> pygame.event.Event:
    """Construct a synthetic Pygame KEYDOWN event."""
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _click_button(game: HumanGame, label: str) -> None:
    """Simulate a left mouse click on the active screen button with matching text."""
    buttons = game.active_buttons
    assert buttons is not None
    target = next((b for b in buttons.buttons if b.text == label), None)
    assert (
        target is not None
    ), f"Button {label!r} not found on {game.engine.state.status}"
    center = target.rect.center
    game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=center))
    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=center))
    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=center))


def test_human_package_exports() -> None:
    """Verify public classes re-exported from the human package."""
    assert human.Button is Button
    assert human.ButtonGroup is ButtonGroup
    assert human.GameSettings is GameSettings
    assert human.HumanGame is HumanGame
    assert human.Leaderboard is Leaderboard
    assert human.SettingsStore is SettingsStore
    assert human.SnakeRenderer is SnakeRenderer
    assert human.SoundManager is SoundManager


def test_sound_manager_mute_state_and_toggle() -> None:
    """Verify initial mute state, set_muted, and toggle_mute transitions."""
    unmuted = SoundManager()
    assert unmuted.is_muted is False

    muted = SoundManager(muted=True)
    assert muted.is_muted is True

    unmuted.set_muted(True)
    assert unmuted.is_muted is True
    assert unmuted.toggle_mute() is False
    assert unmuted.is_muted is False
    assert unmuted.toggle_mute() is True
    assert unmuted.is_muted is True


@pytest.mark.parametrize("initially_muted", [False, True])
def test_sound_manager_playback_does_not_raise(initially_muted: bool) -> None:
    """Verify music and SFX calls are safe under dummy audio and mute states."""
    sound = SoundManager(muted=initially_muted)
    sound.start_music()
    sound.play_eat()
    sound.play_game_over()
    sound.play_click()
    sound.set_muted(not initially_muted)
    sound.play_eat()
    sound.stop_music()


@pytest.mark.parametrize("direction", list(Direction))
def test_renderer_playing_all_directions(direction: Direction) -> None:
    """Verify SnakeRenderer renders active gameplay for all four directions."""
    surface = _make_surface()
    surface.fill((0, 0, 0))
    renderer = SnakeRenderer(surface=surface)
    state = GameState(
        snake=[Point(5, 5), Point(4, 5), Point(3, 5)],
        direction=direction,
        food=Point(10, 10),
        score=3,
        status=GameStatus.PLAYING,
    )

    renderer.render(state, high_score=15, is_muted=True, won=False)

    assert surface.get_at((10, 10))[:3] != (0, 0, 0)


@pytest.mark.parametrize(
    ("status", "won"),
    [
        (GameStatus.MENU, False),
        (GameStatus.PAUSED, False),
        (GameStatus.GAME_OVER, False),
        (GameStatus.GAME_OVER, True),
    ],
)
def test_renderer_overlays_muted_and_high_score(status: GameStatus, won: bool) -> None:
    """Verify SnakeRenderer renders overlays with muted HUD and high score."""
    surface = _make_surface()
    surface.fill((0, 0, 0))
    renderer = SnakeRenderer(surface=surface)
    state = GameState(
        snake=[Point(6, 6), Point(5, 6), Point(4, 6)],
        direction=Direction.RIGHT,
        food=Point(12, 12),
        score=20,
        status=status,
    )

    renderer.render(state, high_score=42, is_muted=True, won=won)

    assert surface.get_at((10, 10))[:3] != (0, 0, 0)


@pytest.mark.parametrize(
    ("fps", "ticks_per_second"),
    [(0, 10), (-1, 10), (60, 0), (60, -5)],
)
def test_human_game_invalid_timing_raises(fps: int, ticks_per_second: int) -> None:
    """Verify non-positive fps or ticks_per_second raises ValueError."""
    with pytest.raises(ValueError):
        HumanGame(
            renderer=SnakeRenderer(surface=_make_surface()),
            sound=SoundManager(muted=True),
            fps=fps,
            ticks_per_second=ticks_per_second,
        )


@pytest.mark.parametrize("key", [pygame.K_RETURN, pygame.K_SPACE])
def test_menu_start_keys_transition_to_playing(key: int) -> None:
    """Verify Enter and Space start gameplay from the menu."""
    game = _make_game(status=GameStatus.MENU)
    game.handle_event(_keydown(key))
    assert game.engine.state.status == GameStatus.PLAYING


@pytest.mark.parametrize("key", [pygame.K_q, pygame.K_ESCAPE])
def test_menu_quit_keys_stop_running(key: int) -> None:
    """Verify Q and Escape exit the game loop from the menu."""
    game = _make_game(status=GameStatus.MENU)
    game.handle_event(_keydown(key))
    assert game.running is False


@pytest.mark.parametrize(
    ("keys", "expected_directions"),
    [
        (
            [pygame.K_UP, pygame.K_LEFT, pygame.K_DOWN, pygame.K_RIGHT],
            [Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT],
        ),
        (
            [pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d],
            [Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT],
        ),
    ],
)
def test_playing_movement_keys_queue_directions(
    keys: list[int], expected_directions: list[Direction]
) -> None:
    """Verify arrow and WASD keys queue expected direction turns."""
    game = _make_game(status=GameStatus.PLAYING)
    for key, expected in zip(keys, expected_directions):
        game.handle_event(_keydown(key))
        game.engine.step()
        assert game.engine.state.direction == expected


@pytest.mark.parametrize("key", [pygame.K_p, pygame.K_ESCAPE])
def test_playing_pause_keys_pause_game(key: int) -> None:
    """Verify P and Escape pause active gameplay."""
    game = _make_game(status=GameStatus.PLAYING)
    game.handle_event(_keydown(key))
    assert game.engine.state.status == GameStatus.PAUSED


def test_playing_restart_key_resets_game() -> None:
    """Verify R restarts the active game and resets the score."""
    game = _make_game(status=GameStatus.PLAYING)
    game.engine.state.score = 7

    game.handle_event(_keydown(pygame.K_r))

    assert game.engine.state.status == GameStatus.PLAYING
    assert game.engine.state.score == 0


@pytest.mark.parametrize("key", [pygame.K_p, pygame.K_SPACE])
def test_paused_resume_keys_resume_playing(key: int) -> None:
    """Verify P and Space resume gameplay from the pause overlay."""
    game = _make_game(status=GameStatus.PAUSED)
    game.handle_event(_keydown(key))
    assert game.engine.state.status == GameStatus.PLAYING


def test_paused_restart_and_menu_keys() -> None:
    """Verify R restarts and Backspace returns to menu while paused."""
    restart_game = _make_game(status=GameStatus.PAUSED)
    restart_game.engine.state.score = 4
    restart_game.handle_event(_keydown(pygame.K_r))
    assert restart_game.engine.state.status == GameStatus.PLAYING
    assert restart_game.engine.state.score == 0

    menu_game = _make_game(status=GameStatus.PAUSED)
    menu_game.handle_event(_keydown(pygame.K_BACKSPACE))
    assert menu_game.engine.state.status == GameStatus.MENU


@pytest.mark.parametrize("key", [pygame.K_RETURN, pygame.K_r])
def test_game_over_play_again_keys_restart(key: int) -> None:
    """Verify Enter and R restart gameplay from the game-over screen."""
    game = _make_game(status=GameStatus.GAME_OVER)
    game.engine.state.score = 9

    game.handle_event(_keydown(key))

    assert game.engine.state.status == GameStatus.PLAYING
    assert game.engine.state.score == 0


def test_game_over_menu_and_quit_keys() -> None:
    """Verify Escape returns to menu and Q quits from the game-over screen."""
    menu_game = _make_game(status=GameStatus.GAME_OVER)
    menu_game.handle_event(_keydown(pygame.K_ESCAPE))
    assert menu_game.engine.state.status == GameStatus.MENU

    quit_game = _make_game(status=GameStatus.GAME_OVER)
    quit_game.handle_event(_keydown(pygame.K_q))
    assert quit_game.running is False


@pytest.mark.parametrize("status", list(GameStatus))
def test_global_mute_key_toggles_sound(status: GameStatus) -> None:
    """Verify M toggles sound mute across all game statuses."""
    game = _make_game(status=status, muted=False)
    game.handle_event(_keydown(pygame.K_m))
    assert game.sound.is_muted is True
    game.handle_event(_keydown(pygame.K_m))
    assert game.sound.is_muted is False


def test_quit_event_sets_running_false() -> None:
    """Verify pygame.QUIT stops the HumanGame loop."""
    game = _make_game(status=GameStatus.PLAYING)
    game.handle_event(pygame.event.Event(pygame.QUIT))
    assert game.running is False


def test_update_eat_updates_high_score_and_collision_triggers_game_over_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify update() triggers eat/game-over audio and updates high_score."""
    game = _make_game(status=GameStatus.PLAYING, ticks_per_second=10)
    eat_calls: int = 0
    stop_calls: int = 0
    game_over_calls: int = 0

    def spy_play_eat() -> None:
        nonlocal eat_calls
        eat_calls += 1

    def spy_stop_music() -> None:
        nonlocal stop_calls
        stop_calls += 1

    def spy_play_game_over() -> None:
        nonlocal game_over_calls
        game_over_calls += 1

    monkeypatch.setattr(game.sound, "play_eat", spy_play_eat)
    monkeypatch.setattr(game.sound, "stop_music", spy_stop_music)
    monkeypatch.setattr(game.sound, "play_game_over", spy_play_game_over)

    head = game.engine.state.snake[0]
    game.engine.state.food = Point(head.x + 1, head.y)
    game.update(0.1)

    assert game.engine.state.score == 1
    assert game.high_score == 1
    assert eat_calls == 1
    assert stop_calls == 0
    assert game_over_calls == 0

    right_edge = game.engine.grid_width - 1
    game.engine.state.snake = [
        Point(right_edge, 2),
        Point(right_edge - 1, 2),
        Point(right_edge - 2, 2),
    ]
    game.engine.state.direction = Direction.RIGHT
    game.engine.state.food = Point(0, 0)
    game.update(0.1)

    assert game.engine.state.status == GameStatus.GAME_OVER
    assert game.high_score == 1
    assert stop_calls == 1
    assert game_over_calls == 1


def test_run_once_processes_events_and_renders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify run_once() drains queued Pygame events and renders a frame."""
    game = _make_game(status=GameStatus.MENU)
    render_calls: int = 0
    original_render = game.renderer.render

    def spy_render(
        state: GameState,
        **kwargs: object,
    ) -> None:
        nonlocal render_calls
        render_calls += 1
        original_render(state, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(game.renderer, "render", spy_render)

    pygame.event.clear()
    pygame.event.post(_keydown(pygame.K_RETURN))
    game.run_once(0.0)

    assert game.engine.state.status == GameStatus.PLAYING
    assert render_calls == 1


def test_main_parse_args_defaults_and_human_mode() -> None:
    """Verify CLI parser defaults to human mode and accepts --mode human."""
    assert parse_args([]).mode == "human"
    assert parse_args(["--mode", "human"]).mode == "human"


def test_button_hover_press_click_and_disabled() -> None:
    """Verify Button hover, click completion, drag-off cancel, and disabled state."""
    clicks: int = 0

    def on_click() -> None:
        nonlocal clicks
        clicks += 1

    with pytest.raises(ValueError):
        Button("Bad", variant="unknown")

    btn = Button("Play", rect=(10, 20, 120, 40), on_click=on_click, variant="primary")
    inside = (50, 40)
    outside = (200, 200)

    # Hover tracking
    assert btn.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=inside)) is False
    assert btn.hovered is True
    assert (
        btn.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=outside)) is False
    )
    assert btn.hovered is False

    # Right-click does not press or trigger
    btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=inside))
    btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=3, pos=inside))
    assert clicks == 0

    # Left-press inside + release outside cancels click
    btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=inside))
    assert btn.pressed is True
    assert (
        btn.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=outside)
        )
        is False
    )
    assert btn.pressed is False
    assert clicks == 0

    # Left-press inside + release inside triggers callback
    btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=inside))
    assert (
        btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=inside))
        is True
    )
    assert clicks == 1

    # Disabled button ignores clicks and draws without error
    btn.enabled = False
    btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=inside))
    assert (
        btn.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=inside))
        is False
    )
    assert btn.trigger() is False
    assert clicks == 1

    surface = _make_surface()
    font = pygame.font.Font(None, 20)
    btn.draw(surface, font)


def test_button_group_layout_dispatch_and_draw() -> None:
    """Verify ButtonGroup stacks buttons vertically and dispatches click events."""
    triggered: list[str] = []
    b1 = Button("First", on_click=lambda: triggered.append("first"))
    b2 = Button("Second", on_click=lambda: triggered.append("second"))
    group = ButtonGroup([b1, b2])

    total_height = group.layout_vertical(
        center_x=200, top_y=100, width=160, height=40, gap=10
    )
    assert total_height == 90
    assert b1.rect == pygame.Rect(120, 100, 160, 40)
    assert b2.rect == pygame.Rect(120, 150, 160, 40)

    pos = b2.rect.center
    group.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    clicked = group.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos)
    )
    assert clicked is b2
    assert triggered == ["second"]

    surface = _make_surface()
    group.draw(surface, pygame.font.Font(None, 20))


def test_renderer_initializes_resizable_display_and_handles_resize() -> None:
    """Verify SnakeRenderer enables RESIZABLE display and scales grid on resize."""
    renderer = SnakeRenderer()
    assert renderer.surface.get_size() == (
        config.DEFAULT_WINDOW_WIDTH,
        config.DEFAULT_WINDOW_HEIGHT,
    )
    assert (renderer.surface.get_flags() & pygame.RESIZABLE) != 0

    renderer.resize(900, 700)
    assert renderer.surface.get_size() == (900, 700)
    assert renderer.grid.window_width == 900
    assert renderer.grid.window_height == 700
    assert renderer.grid.cell_size == (700 - renderer.grid.hud_height) // 20

    # Clamps below minimum window dimensions
    renderer.resize(150, 150)
    assert renderer.surface.get_size() == (
        config.MIN_WINDOW_WIDTH,
        config.MIN_WINDOW_HEIGHT,
    )


def _video_resize_with_size(w: int, h: int) -> pygame.event.Event:
    """Build a VIDEORESIZE event carrying both size tuple and w/h attributes."""
    return pygame.event.Event(pygame.VIDEORESIZE, size=(w, h), w=w, h=h)


def _video_resize_without_size(w: int, h: int) -> pygame.event.Event:
    """Build a VIDEORESIZE event carrying only w and h attributes."""
    return pygame.event.Event(pygame.VIDEORESIZE, w=w, h=h)


def _window_resized(w: int, h: int) -> pygame.event.Event:
    """Build a WINDOWRESIZED event carrying x and y attributes."""
    return pygame.event.Event(pygame.WINDOWRESIZED, x=w, y=h)


@pytest.mark.parametrize(
    "event_factory",
    [
        _video_resize_with_size,
        _video_resize_without_size,
        _window_resized,
    ],
)
def test_human_game_resize_events_update_grid_and_buttons(
    event_factory: Callable[[int, int], pygame.event.Event],
) -> None:
    """Verify HumanGame handles VIDEORESIZE and WINDOWRESIZED cleanly."""
    game = _make_game(status=GameStatus.MENU)
    menu_buttons = game.active_buttons
    assert menu_buttons is not None
    initial_center = menu_buttons.buttons[0].rect.center

    event = event_factory(1000, 800)
    game.handle_event(event)

    assert game.renderer.surface.get_size() == (1000, 800)
    assert game.renderer.grid.window_width == 1000
    assert game.renderer.grid.window_height == 800
    assert menu_buttons.buttons[0].rect.center != initial_center


def test_menu_buttons_expose_all_modes_and_actions() -> None:
    """Verify Main Menu exposes Human, AI, Train, Settings, and Quit buttons."""
    called: list[str] = []
    game = _make_game(
        status=GameStatus.MENU,
        on_ai_mode=lambda: called.append("ai"),
        on_train_mode=lambda: called.append("train"),
        on_settings=lambda: called.append("settings"),
    )
    menu_buttons = game.active_buttons
    assert menu_buttons is not None
    assert [b.text for b in menu_buttons.buttons] == [
        "Human Mode",
        "AI Mode",
        "Train Mode",
        "Settings",
        "Quit",
    ]

    _click_button(game, "AI Mode")
    _click_button(game, "Train Mode")
    _click_button(game, "Settings")
    assert called == ["ai", "train", "settings"]

    _click_button(game, "Human Mode")
    assert game.engine.state.status == GameStatus.PLAYING

    game.handle_event(_keydown(pygame.K_p))
    _click_button(game, "Main Menu")
    _click_button(game, "Quit")
    assert game.running is False


def test_menu_mode_placeholders_show_notice_without_callbacks() -> None:
    """Verify AI and Train placeholders show notices while Settings opens UI."""
    game = _make_game(status=GameStatus.MENU)
    for label in ("AI Mode", "Train Mode"):
        _click_button(game, label)
        assert game.menu_notice is not None
        assert game.engine.state.status == GameStatus.MENU
        game.run_once(0.0)

    _click_button(game, "Settings")
    assert game.in_settings is True
    assert game.menu_notice is None
    assert game.engine.state.status == GameStatus.MENU
    game.run_once(0.0)


def test_pause_and_game_over_buttons_work() -> None:
    """Verify clickable buttons on Pause and End Game screens."""
    pause_game = _make_game(status=GameStatus.PAUSED)
    _click_button(pause_game, "Resume")
    assert pause_game.engine.state.status == GameStatus.PLAYING

    pause_game.engine.toggle_pause()
    pause_game.engine.state.score = 6
    _click_button(pause_game, "Restart")
    assert pause_game.engine.state.status == GameStatus.PLAYING
    assert pause_game.engine.state.score == 0

    pause_game.engine.toggle_pause()
    _click_button(pause_game, "Main Menu")
    assert pause_game.engine.state.status == GameStatus.MENU

    end_game = _make_game(status=GameStatus.GAME_OVER)
    _click_button(end_game, "Play Again")
    assert end_game.engine.state.status == GameStatus.PLAYING

    end_game.engine.state.status = GameStatus.GAME_OVER
    _click_button(end_game, "Main Menu")
    assert end_game.engine.state.status == GameStatus.MENU

    end_game.engine.state.status = GameStatus.GAME_OVER
    _click_button(end_game, "Quit")
    assert end_game.running is False


def test_high_score_callback_and_new_best_flag() -> None:
    """Verify initial_high_score, new_best flag, and on_high_score callback."""
    recorded: list[int] = []
    game = _make_game(
        status=GameStatus.PLAYING,
        initial_high_score=1,
        on_high_score=recorded.append,
    )
    head = game.engine.state.snake[0]
    game.engine.state.food = Point(head.x + 1, head.y)
    game.update(0.1)
    assert game.high_score == 1
    assert game.new_best is False
    assert recorded == []

    head = game.engine.state.snake[0]
    game.engine.state.food = Point(head.x + 1, head.y)
    game.update(0.1)
    assert game.high_score == 2
    assert game.new_best is True
    assert recorded == [2]


def test_sound_manager_independent_toggles_and_volume_controls() -> None:
    """Verify independent music/SFX toggles and clamped runtime volume controls."""
    sound = SoundManager(
        muted=False,
        music_enabled=True,
        sfx_enabled=True,
        music_volume=0.4,
        sfx_volume=0.8,
    )
    assert sound.music_enabled is True
    assert sound.sfx_enabled is True
    assert sound.music_volume == pytest.approx(0.4)
    assert sound.sfx_volume == pytest.approx(0.8)

    assert sound.set_music_volume(-0.5) == 0.0
    assert sound.set_music_volume(1.7) == 1.0
    assert sound.set_sfx_volume(-1.0) == 0.0
    assert sound.set_sfx_volume(2.5) == 1.0

    with pytest.raises(ValueError):
        sound.set_music_volume(math.nan)
    with pytest.raises(ValueError):
        sound.set_sfx_volume(math.inf)

    sound.start_music()
    assert sound.toggle_music() is False
    assert sound.music_enabled is False
    assert sound.sfx_enabled is True
    assert sound.toggle_sfx() is False
    assert sound.sfx_enabled is False
    sound.play_click()
    assert sound.toggle_music() is True
    assert sound.toggle_sfx() is True
    sound.stop_music()


def test_leaderboard_persistence_and_corrupt_recovery(tmp_path: Path) -> None:
    """Verify Leaderboard saves/loads scores and recovers from bad JSON."""
    lb_path = tmp_path / "nested" / "leaderboard.json"
    with pytest.raises(ValueError):
        Leaderboard(lb_path, max_entries=0)

    lb = Leaderboard(lb_path, max_entries=3)
    assert lb.high_score == 0
    assert lb.entries == []

    with pytest.raises(ValueError):
        lb.record_score(-1)
    assert lb.record_score(0) is False
    assert lb.entries == []

    assert lb.record_score(5, mode="human") is True
    assert lb.record_score(3, mode="human") is False
    assert lb.record_score(12, mode="ai") is True
    assert lb.record_score(8, mode="human") is False
    assert lb.high_score == 12
    assert lb.get_high_score(mode="human") == 8
    assert [e.score for e in lb.get_scores()] == [12, 8, 5]
    assert [e.score for e in lb.get_scores(limit=2, mode="human")] == [8, 5]

    reloaded = Leaderboard(lb_path, max_entries=3)
    assert reloaded.high_score == 12
    assert [e.score for e in reloaded.entries] == [12, 8, 5]

    reloaded.clear()
    assert reloaded.high_score == 0
    assert reloaded.entries == []

    # Corrupt JSON and non-dict payloads fall back safely
    lb_path.write_text("{bad json", encoding="utf-8")
    corrupt = Leaderboard(lb_path)
    assert corrupt.high_score == 0
    assert corrupt.entries == []

    lb_path.write_text('["unexpected"]', encoding="utf-8")
    assert Leaderboard(lb_path).high_score == 0

    lb_path.write_text(
        '{"high_score": "bad", "entries": [{"score": -5}, "nope", {"score": 7}]}',
        encoding="utf-8",
    )
    partial = Leaderboard(lb_path)
    assert partial.high_score == 7
    assert [e.score for e in partial.entries] == [7]


def test_settings_store_persistence_and_corrupt_recovery(tmp_path: Path) -> None:
    """Verify SettingsStore saves/loads preferences and handles bad files."""
    settings_path = tmp_path / "settings.json"
    store = SettingsStore(settings_path)

    defaults = store.load()
    assert defaults == GameSettings()

    updated = GameSettings(
        music_enabled=False,
        sfx_enabled=True,
        music_volume=0.75,
        sfx_volume=0.25,
    )
    store.save(updated)
    assert store.load() == updated

    settings_path.write_text("{corrupt", encoding="utf-8")
    assert store.load() == GameSettings()

    settings_path.write_text("[1, 2, 3]", encoding="utf-8")
    assert store.load() == GameSettings()

    settings_path.write_text(
        '{"music_enabled": "yes", "sfx_enabled": false, "music_volume": 2.0, "sfx_volume": true}',
        encoding="utf-8",
    )
    sanitized = store.load()
    assert sanitized.music_enabled is True
    assert sanitized.sfx_enabled is False
    assert sanitized.music_volume == 1.0
    assert sanitized.sfx_volume == GameSettings().sfx_volume


def test_settings_ui_toggles_volumes_and_persists_across_sessions(
    tmp_path: Path,
) -> None:
    """Verify Settings screen buttons/keys update SoundManager and persist."""
    settings_path = tmp_path / "settings.json"
    store = SettingsStore(settings_path)
    game = _make_game(status=GameStatus.MENU, settings_store=store)

    # Open via keyboard shortcut S, close via Escape
    game.handle_event(_keydown(pygame.K_s))
    assert game.in_settings is True
    game.handle_event(_keydown(pygame.K_ESCAPE))
    assert game.in_settings is False

    # Open via button click and toggle all audio preferences
    _click_button(game, "Settings")
    assert game.in_settings is True
    _click_button(game, "Music: ON")
    _click_button(game, "SFX: ON")
    _click_button(game, "Music Vol: 25%")
    _click_button(game, "SFX Vol: 50%")
    game.run_once(0.0)

    assert game.sound.music_enabled is False
    assert game.sound.sfx_enabled is False
    assert game.sound.music_volume == pytest.approx(0.5)
    assert game.sound.sfx_volume == pytest.approx(0.75)

    _click_button(game, "Back")
    assert game.in_settings is False

    # New session loads persisted audio preferences into SoundManager
    restarted = HumanGame(
        renderer=SnakeRenderer(surface=_make_surface()),
        settings_store=SettingsStore(settings_path),
        leaderboard=Leaderboard(tmp_path / "leaderboard.json"),
    )
    assert restarted.sound.music_enabled is False
    assert restarted.sound.sfx_enabled is False
    assert restarted.sound.music_volume == pytest.approx(0.5)
    assert restarted.sound.sfx_volume == pytest.approx(0.75)


def test_game_over_persists_high_score_for_next_session(tmp_path: Path) -> None:
    """Verify End Game records score to Leaderboard and reloads it next session."""
    lb_path = tmp_path / "leaderboard.json"
    game = _make_game(
        status=GameStatus.PLAYING,
        initial_high_score=None,
        leaderboard=Leaderboard(lb_path),
        settings_store=SettingsStore(tmp_path / "settings.json"),
    )
    assert game.high_score == 0

    head = game.engine.state.snake[0]
    game.engine.state.food = Point(head.x + 1, head.y)
    game.update(0.1)
    assert game.engine.state.score == 1

    right_edge = game.engine.grid_width - 1
    game.engine.state.snake = [
        Point(right_edge, 2),
        Point(right_edge - 1, 2),
        Point(right_edge - 2, 2),
    ]
    game.engine.state.direction = Direction.RIGHT
    game.engine.state.food = Point(0, 0)
    game.update(0.1)
    assert game.engine.state.status == GameStatus.GAME_OVER

    next_session = _make_game(
        status=GameStatus.MENU,
        initial_high_score=None,
        leaderboard=Leaderboard(lb_path),
        settings_store=SettingsStore(tmp_path / "settings.json"),
    )
    assert next_session.high_score == 1

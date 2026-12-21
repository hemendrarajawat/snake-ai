"""Unit tests for shared.config, shared exports, and shared.engine."""

import random

import pytest

import shared
from shared import (
    Direction,
    GameState,
    GameStatus,
    Grid,
    Point,
    SnakeEngine,
    StepResult,
    config,
)


def test_shared_package_exports() -> None:
    """Verify public symbols re-exported from the shared package."""
    assert shared.Direction is Direction
    assert shared.GameState is GameState
    assert shared.GameStatus is GameStatus
    assert shared.Grid is Grid
    assert shared.Point is Point
    assert shared.SnakeEngine is SnakeEngine
    assert shared.StepResult is StepResult
    assert shared.config is config


def test_config_dimensions_and_assets_exist() -> None:
    """Verify board dimensions are consistent and all configured assets exist."""
    assert config.DEFAULT_WINDOW_WIDTH == config.GRID_WIDTH * config.DEFAULT_CELL_SIZE
    assert (
        config.DEFAULT_WINDOW_HEIGHT
        == config.GRID_HEIGHT * config.DEFAULT_CELL_SIZE + config.HUD_HEIGHT
    )
    assert config.MIN_WINDOW_WIDTH > 0
    assert config.MIN_WINDOW_HEIGHT > config.HUD_HEIGHT
    assert config.MAX_DIRECTION_QUEUE >= 1
    assert config.INITIAL_SNAKE_LENGTH >= 1

    asset_paths = [
        config.ASSETS_DIR,
        config.FONT_PATH,
        config.ICON_PATH,
        config.SOUNDS_DIR,
        config.SOUND_EAT_PATH,
        config.SOUND_GAME_OVER_PATH,
        config.SOUND_CLICK_PATH,
        config.SOUND_BACKGROUND_PATH,
    ]
    for path in asset_paths:
        assert path.exists(), f"Missing asset path: {path}"


def test_engine_init_validation() -> None:
    """Verify invalid board dimensions or snake lengths raise ValueError."""
    with pytest.raises(ValueError):
        SnakeEngine(grid_width=3)
    with pytest.raises(ValueError):
        SnakeEngine(grid_height=3)
    with pytest.raises(ValueError):
        SnakeEngine(initial_length=0)
    with pytest.raises(ValueError):
        SnakeEngine(grid_width=6, initial_length=5)

    engine = SnakeEngine(grid_width=4, grid_height=4, initial_length=3)
    assert len(engine.state.snake) == 3


def test_reset_initial_state() -> None:
    """Verify reset centers the snake, sets defaults, and avoids spawning on snake."""
    engine = SnakeEngine(
        grid_width=10,
        grid_height=8,
        initial_length=3,
        rng=random.Random(42),
    )
    state = engine.state

    assert state.status == GameStatus.MENU
    assert state.direction == Direction.RIGHT
    assert state.score == 0
    assert state.snake == [Point(5, 4), Point(4, 4), Point(3, 4)]
    assert state.food not in state.snake
    assert 0 <= state.food.x < 10
    assert 0 <= state.food.y < 8


def test_movement_in_all_four_directions() -> None:
    """Verify snake head moves one cell in each of the four cardinal directions."""
    engine = SnakeEngine(grid_width=10, grid_height=10, rng=random.Random(1))
    engine.start_game()
    engine.state.food = Point(0, 0)

    # Initial direction is RIGHT
    result = engine.step()
    assert result == StepResult(ate_food=False, game_over=False, won=False, score=0)
    assert engine.state.snake[0] == Point(6, 5)

    # Turn UP
    assert engine.queue_direction(Direction.UP) is True
    engine.step()
    assert engine.state.snake[0] == Point(6, 4)

    # Turn LEFT
    assert engine.queue_direction(Direction.LEFT) is True
    engine.step()
    assert engine.state.snake[0] == Point(5, 4)

    # Turn DOWN
    assert engine.queue_direction(Direction.DOWN) is True
    engine.step()
    assert engine.state.snake[0] == Point(5, 5)


@pytest.mark.parametrize(
    ("current_direction", "opposite_direction"),
    [
        (Direction.UP, Direction.DOWN),
        (Direction.RIGHT, Direction.LEFT),
        (Direction.DOWN, Direction.UP),
        (Direction.LEFT, Direction.RIGHT),
    ],
)
def test_opposite_direction_rejected(
    current_direction: Direction,
    opposite_direction: Direction,
) -> None:
    """Verify 180-degree reversal is rejected for all four orientations."""
    engine = SnakeEngine(grid_width=10, grid_height=10, rng=random.Random(1))
    engine.start_game()
    engine.state.direction = current_direction

    assert engine.queue_direction(opposite_direction) is False
    assert engine.queue_direction(current_direction) is False


def test_turn_buffering_and_queue_limits() -> None:
    """Verify rapid 2-step turns execute over 2 ticks and invalid/excess turns fail."""
    engine = SnakeEngine(grid_width=10, grid_height=10, rng=random.Random(2))
    engine.start_game()
    engine.state.food = Point(0, 0)

    # Initially heading RIGHT: UP then LEFT forms a valid 2-step U-turn
    assert engine.queue_direction(Direction.UP) is True
    assert engine.queue_direction(Direction.DOWN) is False
    assert engine.queue_direction(Direction.UP) is False
    assert engine.queue_direction(Direction.LEFT) is True
    # Queue is now at MAX_DIRECTION_QUEUE (2), further inputs are rejected
    assert engine.queue_direction(Direction.DOWN) is False

    engine.step()
    assert engine.state.direction == Direction.UP
    assert engine.state.snake[0] == Point(5, 4)

    engine.step()
    assert engine.state.direction == Direction.LEFT
    assert engine.state.snake[0] == Point(4, 4)


def test_eating_food_grows_snake_and_increments_score() -> None:
    """Verify eating food extends snake length, increments score, and moves food."""
    engine = SnakeEngine(grid_width=10, grid_height=10, rng=random.Random(3))
    engine.start_game()
    initial_length = len(engine.state.snake)
    target_food = Point(engine.state.snake[0].x + 1, engine.state.snake[0].y)
    engine.state.food = target_food

    result = engine.step()

    assert result == StepResult(ate_food=True, game_over=False, won=False, score=1)
    assert len(engine.state.snake) == initial_length + 1
    assert engine.state.snake[0] == target_food
    assert engine.state.score == 1
    assert engine.state.food != target_food
    assert engine.state.food not in engine.state.snake


@pytest.mark.parametrize(
    ("head", "direction"),
    [
        (Point(0, 3), Direction.LEFT),
        (Point(5, 3), Direction.RIGHT),
        (Point(3, 0), Direction.UP),
        (Point(3, 5), Direction.DOWN),
    ],
)
def test_wall_collisions_trigger_game_over(
    head: Point,
    direction: Direction,
) -> None:
    """Verify hitting any of the four walls sets status to GAME_OVER."""
    engine = SnakeEngine(grid_width=6, grid_height=6, initial_length=1)
    engine.start_game()
    engine.state.snake = [head]
    engine.state.direction = direction
    engine.state.food = Point(2, 2)

    result = engine.step()

    assert result == StepResult(ate_food=False, game_over=True, won=False, score=0)
    assert engine.state.status == GameStatus.GAME_OVER


def test_self_collision_triggers_game_over() -> None:
    """Verify moving into a non-vacated body segment ends the game."""
    engine = SnakeEngine(grid_width=8, grid_height=8)
    engine.start_game()
    engine.state.snake = [
        Point(3, 3),
        Point(4, 3),
        Point(4, 4),
        Point(3, 4),
        Point(2, 4),
    ]
    engine.state.direction = Direction.DOWN
    engine.state.food = Point(0, 0)

    result = engine.step()

    assert result == StepResult(ate_food=False, game_over=True, won=False, score=0)
    assert engine.state.status == GameStatus.GAME_OVER


def test_moving_into_tail_cell_when_not_eating_vs_eating() -> None:
    """Verify vacated tail cell is safe when not eating, fatal if eating."""
    engine = SnakeEngine(grid_width=6, grid_height=6)
    engine.start_game()
    loop_snake = [
        Point(2, 2),
        Point(3, 2),
        Point(3, 3),
        Point(2, 3),
    ]
    engine.state.snake = list(loop_snake)
    engine.state.direction = Direction.DOWN
    engine.state.food = Point(0, 0)

    # Not eating: tail at (2, 3) moves out of the way simultaneously
    safe_result = engine.step()
    assert safe_result == StepResult(
        ate_food=False,
        game_over=False,
        won=False,
        score=0,
    )
    assert engine.state.snake[0] == Point(2, 3)
    assert engine.state.status == GameStatus.PLAYING

    # Eating: tail stays in place, so stepping into the tail cell collides
    engine.state.snake = list(loop_snake)
    engine.state.direction = Direction.DOWN
    engine.state.food = Point(2, 3)
    fatal_result = engine.step()
    assert fatal_result == StepResult(
        ate_food=False,
        game_over=True,
        won=False,
        score=0,
    )
    assert engine.state.status == GameStatus.GAME_OVER


def test_full_board_win_condition() -> None:
    """Verify filling the entire 4x4 grid marks the game as won and over."""
    engine = SnakeEngine(grid_width=4, grid_height=4, initial_length=2)
    engine.start_game()
    # 15-cell snake snaking across a 4x4 board, leaving only (0, 0) free
    engine.state.snake = [
        Point(1, 0),
        Point(2, 0),
        Point(3, 0),
        Point(3, 1),
        Point(2, 1),
        Point(1, 1),
        Point(0, 1),
        Point(0, 2),
        Point(1, 2),
        Point(2, 2),
        Point(3, 2),
        Point(3, 3),
        Point(2, 3),
        Point(1, 3),
        Point(0, 3),
    ]
    engine.state.direction = Direction.LEFT
    engine.state.food = Point(0, 0)
    engine.state.score = 13

    result = engine.step()

    assert result == StepResult(ate_food=True, game_over=True, won=True, score=14)
    assert engine.state.status == GameStatus.GAME_OVER
    assert len(engine.state.snake) == 16
    assert engine.spawn_food() is None


def test_state_transitions_and_non_playing_step_noops() -> None:
    """Verify lifecycle transitions and that step() is a no-op outside PLAYING."""
    engine = SnakeEngine(grid_width=10, grid_height=10, rng=random.Random(9))

    # MENU: step() and toggle_pause() and queue_direction() are no-ops
    initial_snake = list(engine.state.snake)
    assert engine.state.status == GameStatus.MENU
    assert engine.queue_direction(Direction.UP) is False
    assert engine.toggle_pause() == GameStatus.MENU
    assert engine.step() == StepResult(
        ate_food=False,
        game_over=False,
        won=False,
        score=0,
    )
    assert engine.state.snake == initial_snake

    # MENU -> PLAYING -> PAUSED -> PLAYING
    engine.start_game()
    assert engine.state.status == GameStatus.PLAYING
    assert engine.toggle_pause() == GameStatus.PAUSED
    paused_snake = list(engine.state.snake)
    assert engine.queue_direction(Direction.UP) is False
    assert engine.step() == StepResult(
        ate_food=False,
        game_over=False,
        won=False,
        score=0,
    )
    assert engine.state.snake == paused_snake
    assert engine.toggle_pause() == GameStatus.PLAYING

    # Force GAME_OVER -> step() no-op, toggle_pause() no-op, start_game() resets
    engine.state.status = GameStatus.GAME_OVER
    engine.state.score = 5
    assert engine.toggle_pause() == GameStatus.GAME_OVER
    assert engine.step() == StepResult(
        ate_food=False,
        game_over=True,
        won=False,
        score=5,
    )
    restarted = engine.start_game()
    assert restarted.status == GameStatus.PLAYING
    assert restarted.score == 0

    # restart_game() and return_to_menu()
    engine.state.score = 4
    engine.restart_game()
    assert engine.state.status == GameStatus.PLAYING
    assert engine.state.score == 0

    engine.return_to_menu()
    assert engine.state.status == GameStatus.MENU
    assert engine.state.score == 0

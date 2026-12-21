"""Pure-Python Snake game engine shared by human play and RL agents."""

from collections import deque
from dataclasses import dataclass
import random

from shared.config import (
    GRID_HEIGHT,
    GRID_WIDTH,
    INITIAL_SNAKE_LENGTH,
    MAX_DIRECTION_QUEUE,
)
from shared.direction import Direction
from shared.game_state import GameState, GameStatus
from shared.point import Point

_DIRECTION_DELTAS: dict[Direction, Point] = {
    Direction.UP: Point(0, -1),
    Direction.RIGHT: Point(1, 0),
    Direction.DOWN: Point(0, 1),
    Direction.LEFT: Point(-1, 0),
}

_OPPOSITE_DIRECTIONS: dict[Direction, Direction] = {
    Direction.UP: Direction.DOWN,
    Direction.RIGHT: Direction.LEFT,
    Direction.DOWN: Direction.UP,
    Direction.LEFT: Direction.RIGHT,
}


@dataclass(frozen=True)
class StepResult:
    """Outcome produced by advancing the game simulation by one tick."""

    ate_food: bool
    game_over: bool
    won: bool
    score: int


class SnakeEngine:
    """Deterministic, renderer-agnostic Snake game simulation engine."""

    grid_width: int
    grid_height: int
    initial_length: int
    _rng: random.Random
    _direction_queue: deque[Direction]
    state: GameState

    def __init__(
        self,
        grid_width: int = GRID_WIDTH,
        grid_height: int = GRID_HEIGHT,
        initial_length: int = INITIAL_SNAKE_LENGTH,
        rng: random.Random | None = None,
    ) -> None:
        """Initialize the Snake engine and reset state to the menu."""
        if grid_width < 4:
            raise ValueError("grid_width must be at least 4.")
        if grid_height < 4:
            raise ValueError("grid_height must be at least 4.")
        max_initial_length = grid_width // 2 + 1
        if not 1 <= initial_length <= max_initial_length:
            raise ValueError(
                f"initial_length must be between 1 and {max_initial_length}."
            )

        self.grid_width = grid_width
        self.grid_height = grid_height
        self.initial_length = initial_length
        self._rng = rng if rng is not None else random.Random()
        self._direction_queue = deque()
        self.state = self.reset(status=GameStatus.MENU)

    def reset(self, status: GameStatus = GameStatus.MENU) -> GameState:
        """Reset the board with a centered snake and freshly spawned food."""
        head_x = self.grid_width // 2
        head_y = self.grid_height // 2
        snake = [Point(head_x - i, head_y) for i in range(self.initial_length)]
        self._direction_queue.clear()
        self.state = GameState(
            snake=snake,
            direction=Direction.RIGHT,
            food=Point(0, 0),
            score=0,
            status=status,
        )
        food = self.spawn_food()
        if food is None:
            raise RuntimeError("No unoccupied cell available to spawn initial food.")
        self.state.food = food
        return self.state

    def start_game(self) -> GameState:
        """Transition from MENU or GAME_OVER into active PLAYING state."""
        if self.state.status == GameStatus.GAME_OVER:
            return self.reset(status=GameStatus.PLAYING)
        if self.state.status == GameStatus.MENU:
            self.state.status = GameStatus.PLAYING
        return self.state

    def restart_game(self) -> GameState:
        """Reset the board and begin playing immediately."""
        return self.reset(status=GameStatus.PLAYING)

    def toggle_pause(self) -> GameStatus:
        """Toggle between PLAYING and PAUSED; no-op in MENU or GAME_OVER."""
        if self.state.status == GameStatus.PLAYING:
            self.state.status = GameStatus.PAUSED
        elif self.state.status == GameStatus.PAUSED:
            self.state.status = GameStatus.PLAYING
        return self.state.status

    def return_to_menu(self) -> GameState:
        """Reset the board and return to the MENU state."""
        return self.reset(status=GameStatus.MENU)

    def queue_direction(self, new_direction: Direction) -> bool:
        """Buffer a direction change if playing and the turn is valid."""
        if self.state.status != GameStatus.PLAYING:
            return False
        if len(self._direction_queue) >= MAX_DIRECTION_QUEUE:
            return False

        reference = (
            self._direction_queue[-1] if self._direction_queue else self.state.direction
        )
        if (
            new_direction == reference
            or new_direction == _OPPOSITE_DIRECTIONS[reference]
        ):
            return False

        self._direction_queue.append(new_direction)
        return True

    def step(self) -> StepResult:
        """Advance the simulation by one tick and return the step outcome."""
        if self.state.status != GameStatus.PLAYING:
            return StepResult(
                ate_food=False,
                game_over=self.state.status == GameStatus.GAME_OVER,
                won=False,
                score=self.state.score,
            )

        if self._direction_queue:
            self.state.direction = self._direction_queue.popleft()

        next_head = self._compute_next_head()
        if not self._is_within_bounds(next_head):
            self.state.status = GameStatus.GAME_OVER
            return StepResult(
                ate_food=False,
                game_over=True,
                won=False,
                score=self.state.score,
            )

        will_eat = next_head == self.state.food
        body_to_check = self.state.snake if will_eat else self.state.snake[:-1]
        if next_head in body_to_check:
            self.state.status = GameStatus.GAME_OVER
            return StepResult(
                ate_food=False,
                game_over=True,
                won=False,
                score=self.state.score,
            )

        self.state.snake.insert(0, next_head)
        if not will_eat:
            self.state.snake.pop()
            return StepResult(
                ate_food=False,
                game_over=False,
                won=False,
                score=self.state.score,
            )

        self.state.score += 1
        next_food = self.spawn_food()
        if next_food is None:
            self.state.status = GameStatus.GAME_OVER
            return StepResult(
                ate_food=True,
                game_over=True,
                won=True,
                score=self.state.score,
            )

        self.state.food = next_food
        return StepResult(
            ate_food=True,
            game_over=False,
            won=False,
            score=self.state.score,
        )

    def spawn_food(self) -> Point | None:
        """Select a random unoccupied board cell, or None if board is full."""
        occupied = set(self.state.snake)
        candidates = [
            Point(x, y)
            for y in range(self.grid_height)
            for x in range(self.grid_width)
            if Point(x, y) not in occupied
        ]
        if not candidates:
            return None
        return self._rng.choice(candidates)

    def _compute_next_head(self) -> Point:
        """Compute the next head position from current head and direction."""
        head = self.state.snake[0]
        delta = _DIRECTION_DELTAS[self.state.direction]
        return Point(head.x + delta.x, head.y + delta.y)

    def _is_within_bounds(self, point: Point) -> bool:
        """Return whether a point lies inside the board boundaries."""
        return 0 <= point.x < self.grid_width and 0 <= point.y < self.grid_height

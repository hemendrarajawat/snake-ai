"""Resolution-independent grid geometry and coordinate conversion."""

from shared.config import (
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    GRID_HEIGHT,
    GRID_WIDTH,
    HUD_HEIGHT,
)
from shared.point import Point


class Grid:
    """Maps logical grid coordinates onto dynamically sized window pixels."""

    cols: int
    rows: int
    base_hud_height: int
    window_width: int
    window_height: int
    hud_height: int
    cell_size: int
    board_width: int
    board_height: int
    offset_x: int
    offset_y: int

    def __init__(
        self,
        cols: int = GRID_WIDTH,
        rows: int = GRID_HEIGHT,
        window_width: int = DEFAULT_WINDOW_WIDTH,
        window_height: int = DEFAULT_WINDOW_HEIGHT,
        hud_height: int = HUD_HEIGHT,
    ) -> None:
        """Initialize grid dimensions and compute layout for the initial window size."""
        if cols < 1:
            raise ValueError("cols must be at least 1.")
        if rows < 1:
            raise ValueError("rows must be at least 1.")
        if hud_height < 0:
            raise ValueError("hud_height must be non-negative.")

        self.cols = cols
        self.rows = rows
        self.base_hud_height = hud_height
        self.resize(window_width, window_height)

    def resize(self, window_width: int, window_height: int) -> None:
        """Recalculate cell size, board size, and offsets for a new window size."""
        if window_width < 1 or window_height < 1:
            raise ValueError("window_width and window_height must be at least 1.")

        self.window_width = window_width
        self.window_height = window_height

        max_hud = max(0, window_height - self.rows)
        self.hud_height = min(self.base_hud_height, max_hud)

        available_width = max(self.cols, window_width)
        available_height = max(self.rows, window_height - self.hud_height)

        self.cell_size = max(
            1, min(available_width // self.cols, available_height // self.rows)
        )
        self.board_width = self.cols * self.cell_size
        self.board_height = self.rows * self.cell_size

        self.offset_x = max(0, (window_width - self.board_width) // 2)
        self.offset_y = self.hud_height + max(
            0, (available_height - self.board_height) // 2
        )

    def grid_to_screen(self, point: Point) -> tuple[int, int]:
        """Return the top-left pixel (x, y) for the given logical grid cell."""
        return (
            self.offset_x + point.x * self.cell_size,
            self.offset_y + point.y * self.cell_size,
        )

    def cell_center(self, point: Point) -> tuple[int, int]:
        """Return the center pixel (x, y) for the given logical grid cell."""
        px, py = self.grid_to_screen(point)
        half = self.cell_size // 2
        return (px + half, py + half)

    def cell_rect(self, point: Point, inset: int = 0) -> tuple[int, int, int, int]:
        """Return (x, y, width, height) for the cell with optional pixel inset."""
        px, py = self.grid_to_screen(point)
        clamped_inset = max(0, min(inset, (self.cell_size - 1) // 2))
        size = max(1, self.cell_size - 2 * clamped_inset)
        return (px + clamped_inset, py + clamped_inset, size, size)

    def screen_to_grid(self, px: int, py: int) -> Point | None:
        """Convert screen pixel coordinates to a grid Point, or None if outside."""
        rel_x = px - self.offset_x
        rel_y = py - self.offset_y
        if not (0 <= rel_x < self.board_width and 0 <= rel_y < self.board_height):
            return None
        return Point(rel_x // self.cell_size, rel_y // self.cell_size)

    def board_rect(self) -> tuple[int, int, int, int]:
        """Return (x, y, width, height) of the active playfield board."""
        return (self.offset_x, self.offset_y, self.board_width, self.board_height)

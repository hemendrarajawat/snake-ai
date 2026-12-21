"""Unit tests for the resolution-independent shared.grid.Grid system."""

import pytest

from shared import Grid, Point, config


def test_grid_default_dimensions() -> None:
    """Verify default Grid geometry matches default config dimensions."""
    grid = Grid()
    assert grid.cols == config.GRID_WIDTH
    assert grid.rows == config.GRID_HEIGHT
    assert grid.cell_size == config.DEFAULT_CELL_SIZE
    assert grid.hud_height == config.HUD_HEIGHT
    assert grid.board_width == config.GRID_WIDTH * config.DEFAULT_CELL_SIZE
    assert grid.board_height == config.GRID_HEIGHT * config.DEFAULT_CELL_SIZE
    assert grid.offset_x == 0
    assert grid.offset_y == config.HUD_HEIGHT
    assert grid.board_rect() == (0, config.HUD_HEIGHT, 600, 600)


def test_grid_validation_errors() -> None:
    """Verify invalid grid or window dimensions raise ValueError."""
    with pytest.raises(ValueError):
        Grid(cols=0)
    with pytest.raises(ValueError):
        Grid(rows=0)
    with pytest.raises(ValueError):
        Grid(hud_height=-1)

    grid = Grid()
    with pytest.raises(ValueError):
        grid.resize(0, 500)
    with pytest.raises(ValueError):
        grid.resize(500, 0)


def test_grid_resize_centers_square_cells() -> None:
    """Verify resizing wider or taller centers square cells below the HUD."""
    grid = Grid(cols=20, rows=20, hud_height=56)

    # Wide window: constrained by vertical space (756 - 56 = 700 -> cell_size=35)
    grid.resize(1100, 756)
    assert grid.cell_size == 35
    assert grid.board_width == 700
    assert grid.board_height == 700
    assert grid.offset_x == 200
    assert grid.offset_y == 56

    # Tall window: constrained by horizontal space (400 -> cell_size=20)
    grid.resize(400, 800)
    assert grid.cell_size == 20
    assert grid.board_width == 400
    assert grid.board_height == 400
    assert grid.offset_x == 0
    assert grid.offset_y == 56 + (800 - 56 - 400) // 2

    # Tiny window clamps hud_height and keeps cell_size >= 1
    grid.resize(25, 30)
    assert grid.cell_size == 1
    assert grid.hud_height == 10


def test_grid_coordinate_conversions() -> None:
    """Verify grid_to_screen, cell_center, cell_rect, and screen_to_grid."""
    grid = Grid(
        cols=10,
        rows=10,
        window_width=500,
        window_height=456,
        hud_height=56,
    )
    assert grid.cell_size == 40
    assert grid.offset_x == 50
    assert grid.offset_y == 56

    cell = Point(3, 2)
    assert grid.grid_to_screen(cell) == (170, 136)
    assert grid.cell_center(cell) == (190, 156)
    assert grid.cell_rect(cell, inset=4) == (174, 140, 32, 32)

    assert grid.screen_to_grid(170, 136) == cell
    assert grid.screen_to_grid(209, 175) == cell
    assert grid.screen_to_grid(0, 100) is None
    assert grid.screen_to_grid(100, 10) is None
    assert grid.screen_to_grid(499, 455) is None

"""Pygame renderer for Human Snake gameplay, HUD, and state overlays."""

from dataclasses import dataclass
from typing import cast

import pygame

from human.buttons import ButtonGroup
from shared.config import (
    COLOR_ACCENT,
    COLOR_BG,
    COLOR_FOOD,
    COLOR_GRID,
    COLOR_HUD_BG,
    COLOR_OVERLAY_BG,
    COLOR_SNAKE_BODY,
    COLOR_SNAKE_HEAD,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    ColorRGB,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    FONT_PATH,
    GRID_HEIGHT,
    GRID_WIDTH,
    HUD_HEIGHT,
    ICON_PATH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    OVERLAY_ALPHA,
    WINDOW_TITLE,
)
from shared.direction import Direction
from shared.game_state import GameState, GameStatus
from shared.grid import Grid
from shared.point import Point

_OverlayRow = tuple[str, pygame.font.Font, ColorRGB, int]

_EYE_FACTORS: dict[Direction, tuple[tuple[float, float], tuple[float, float]]] = {
    Direction.UP: ((0.28, 0.28), (0.72, 0.28)),
    Direction.RIGHT: ((0.72, 0.28), (0.72, 0.72)),
    Direction.DOWN: ((0.28, 0.72), (0.72, 0.72)),
    Direction.LEFT: ((0.28, 0.28), (0.28, 0.72)),
}


@dataclass(frozen=True)
class _OverlayLayout:
    """Computed card geometry and rows for an overlay screen."""

    card_rect: pygame.Rect
    header_rows: list[_OverlayRow]
    footer_rows: list[_OverlayRow]
    buttons_top_y: int
    button_width: int
    button_height: int
    button_gap: int
    pad_y: int


class SnakeRenderer:
    """Renders the Snake board, HUD, and menu/pause/game-over overlays."""

    grid: Grid
    surface: pygame.Surface
    _owns_display: bool
    title_font: pygame.font.Font
    heading_font: pygame.font.Font
    hud_font: pygame.font.Font
    small_font: pygame.font.Font

    def __init__(
        self,
        surface: pygame.Surface | None = None,
        grid: Grid | None = None,
        cols: int = GRID_WIDTH,
        rows: int = GRID_HEIGHT,
        hud_height: int = HUD_HEIGHT,
    ) -> None:
        """Initialize display surface (if omitted), grid layout, and UI fonts."""
        pygame.font.init()

        if surface is None:
            self._init_window_icon()
            pygame.display.set_caption(WINDOW_TITLE)
            self.surface = pygame.display.set_mode(
                (DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT),
                pygame.RESIZABLE,
            )
            self._owns_display = True
        else:
            self.surface = surface
            self._owns_display = False

        width, height = self.surface.get_size()
        if grid is not None:
            self.grid = grid
            self.grid.resize(width, height)
        else:
            self.grid = Grid(
                cols=cols,
                rows=rows,
                window_width=width,
                window_height=height,
                hud_height=hud_height,
            )

        self._update_fonts()

    def _init_window_icon(self) -> None:
        """Load and set the window icon if the asset exists."""
        try:
            if ICON_PATH.exists():
                icon = pygame.image.load(str(ICON_PATH))
                pygame.display.set_icon(icon)
        except (pygame.error, OSError):
            pass

    def _load_font(self, size: int) -> pygame.font.Font:
        """Load the configured TTF font at the given size with default fallback."""
        try:
            if FONT_PATH.exists():
                return pygame.font.Font(str(FONT_PATH), size)
        except (pygame.error, OSError):
            pass
        return pygame.font.Font(None, size)

    def _update_fonts(self) -> None:
        """Scale typography proportionally to the current surface dimensions."""
        min_dim = min(self.surface.get_width(), self.surface.get_height())
        self.title_font = self._load_font(max(24, min(48, int(min_dim * 0.065))))
        self.heading_font = self._load_font(max(18, min(30, int(min_dim * 0.04))))
        self.hud_font = self._load_font(max(15, min(22, int(min_dim * 0.032))))
        self.small_font = self._load_font(max(12, min(16, int(min_dim * 0.023))))

    def resize(self, width: int, height: int) -> None:
        """Update the display surface and recalculate grid and font metrics."""
        target_w = max(1, width)
        target_h = max(1, height)

        if self._owns_display:
            target_w = max(MIN_WINDOW_WIDTH, target_w)
            target_h = max(MIN_WINDOW_HEIGHT, target_h)
            current_surface = cast(pygame.Surface | None, pygame.display.get_surface())
            if current_surface is not None:
                self.surface = current_surface
            if self.surface.get_size() != (target_w, target_h):
                self.surface = pygame.display.set_mode(
                    (target_w, target_h),
                    pygame.RESIZABLE,
                )
            target_w, target_h = self.surface.get_size()
        elif self.surface.get_size() != (target_w, target_h):
            self.surface = pygame.Surface((target_w, target_h))

        self.grid.resize(target_w, target_h)
        self._update_fonts()

    def layout_overlay_buttons(
        self,
        state: GameState,
        buttons: ButtonGroup | None,
        high_score: int = 0,
        won: bool = False,
        menu_notice: str | None = None,
        new_best: bool = False,
        overlay_screen: str | None = None,
    ) -> None:
        """Position overlay buttons inside the computed card for hit-testing."""
        if buttons is None or state.status == GameStatus.PLAYING:
            return
        layout = self._compute_overlay_layout(
            state=state,
            buttons=buttons,
            high_score=high_score,
            won=won,
            menu_notice=menu_notice,
            new_best=new_best,
            overlay_screen=overlay_screen,
        )
        buttons.layout_vertical(
            center_x=layout.card_rect.centerx,
            top_y=layout.buttons_top_y,
            width=layout.button_width,
            height=layout.button_height,
            gap=layout.button_gap,
        )

    def render(
        self,
        state: GameState,
        high_score: int = 0,
        is_muted: bool = False,
        won: bool = False,
        buttons: ButtonGroup | None = None,
        menu_notice: str | None = None,
        new_best: bool = False,
        overlay_screen: str | None = None,
    ) -> None:
        """Render the complete frame for the current game state."""
        self.surface.fill(COLOR_BG)
        self._draw_hud(state.score, high_score, is_muted)
        self._draw_grid()
        self._draw_food(state.food)
        self._draw_snake(state.snake, state.direction)
        if state.status != GameStatus.PLAYING:
            self._draw_overlay(
                state=state,
                high_score=high_score,
                won=won,
                buttons=buttons,
                menu_notice=menu_notice,
                new_best=new_best,
                overlay_screen=overlay_screen,
            )
        if self._owns_display:
            pygame.display.flip()

    def _draw_hud(self, score: int, high_score: int, is_muted: bool) -> None:
        """Draw the top HUD bar with score, high score, and control hints."""
        width = self.surface.get_width()
        hud_height = self.grid.hud_height
        hud_rect = pygame.Rect(0, 0, width, hud_height)
        pygame.draw.rect(self.surface, COLOR_HUD_BG, hud_rect)
        pygame.draw.line(
            self.surface,
            COLOR_GRID,
            (0, max(0, hud_height - 1)),
            (width, max(0, hud_height - 1)),
            1,
        )

        center_y = hud_height // 2
        score_surf = self.hud_font.render(f"Score: {score}", True, COLOR_TEXT)
        best_surf = self.hud_font.render(f"Best: {high_score}", True, COLOR_ACCENT)
        score_rect = score_surf.get_rect(midleft=(16, center_y))
        best_rect = best_surf.get_rect(midleft=(score_rect.right + 20, center_y))
        self.surface.blit(score_surf, score_rect)
        self.surface.blit(best_surf, best_rect)

        sound_label = "Sound: OFF [M]" if is_muted else "Sound: ON [M]"
        sound_color = COLOR_TEXT_MUTED if is_muted else COLOR_SNAKE_HEAD
        pause_surf = self.small_font.render("[P] Pause", True, COLOR_TEXT_MUTED)
        sound_surf = self.small_font.render(sound_label, True, sound_color)

        pause_rect = pause_surf.get_rect(midright=(width - 16, center_y))
        sound_rect = sound_surf.get_rect(midright=(pause_rect.left - 14, center_y))
        self.surface.blit(sound_surf, sound_rect)
        self.surface.blit(pause_surf, pause_rect)

    def _draw_grid(self) -> None:
        """Draw subtle grid lines and border around the centered playfield."""
        bx, by, bw, bh = self.grid.board_rect()
        cell_size = self.grid.cell_size

        for col in range(self.grid.cols + 1):
            x = bx + col * cell_size
            pygame.draw.line(self.surface, COLOR_GRID, (x, by), (x, by + bh), 1)
        for row in range(self.grid.rows + 1):
            y = by + row * cell_size
            pygame.draw.line(self.surface, COLOR_GRID, (bx, y), (bx + bw, y), 1)

        pygame.draw.rect(
            self.surface,
            COLOR_GRID,
            pygame.Rect(bx, by, bw, bh),
            width=2,
        )

    def _draw_food(self, food: Point) -> None:
        """Draw the food pellet with an inner specular highlight."""
        cell_size = self.grid.cell_size
        radius = max(3, (cell_size - 6) // 2)
        center = self.grid.cell_center(food)
        pygame.draw.circle(self.surface, COLOR_FOOD, center, radius)

        highlight_offset = max(1, radius // 3)
        highlight_radius = max(1, radius // 3)
        highlight_color: ColorRGB = (
            min(255, COLOR_FOOD[0] + 50),
            min(255, COLOR_FOOD[1] + 120),
            min(255, COLOR_FOOD[2] + 100),
        )
        pygame.draw.circle(
            self.surface,
            highlight_color,
            (center[0] - highlight_offset, center[1] - highlight_offset),
            highlight_radius,
        )

    def _draw_snake(self, snake: list[Point], direction: Direction) -> None:
        """Draw the snake body segments and directional head."""
        if not snake:
            return

        cell_size = self.grid.cell_size
        body_inset = max(1, cell_size // 10)
        body_radius = max(2, cell_size // 4)
        for segment in snake[1:]:
            rect = pygame.Rect(self.grid.cell_rect(segment, inset=body_inset))
            pygame.draw.rect(
                self.surface, COLOR_SNAKE_BODY, rect, border_radius=body_radius
            )

        head = snake[0]
        head_inset = max(1, cell_size // 15)
        head_rect = pygame.Rect(self.grid.cell_rect(head, inset=head_inset))
        pygame.draw.rect(
            self.surface, COLOR_SNAKE_HEAD, head_rect, border_radius=body_radius + 1
        )
        head_x, head_y = self.grid.grid_to_screen(head)
        self._draw_snake_eyes(head_x, head_y, direction)

    def _draw_snake_eyes(self, head_x: int, head_y: int, direction: Direction) -> None:
        """Draw two eyes on the snake head oriented toward its movement direction."""
        cell_size = self.grid.cell_size
        eye_radius = max(1, cell_size // 10)
        for fx, fy in _EYE_FACTORS[direction]:
            ex = int(head_x + cell_size * fx)
            ey = int(head_y + cell_size * fy)
            pygame.draw.circle(self.surface, COLOR_BG, (ex, ey), eye_radius)

    def _build_overlay_sections(
        self,
        state: GameState,
        high_score: int,
        won: bool,
        menu_notice: str | None,
        new_best: bool,
        overlay_screen: str | None = None,
    ) -> tuple[list[_OverlayRow], list[_OverlayRow]]:
        """Build header and footer text rows for the active overlay status."""
        if state.status == GameStatus.MENU and overlay_screen == "settings":
            header = [
                ("SETTINGS", self.title_font, COLOR_ACCENT, 6),
                ("Audio Preferences", self.small_font, COLOR_TEXT_MUTED, 14),
            ]
            footer = [
                (
                    "Esc / Backspace: Back  |  M: Mute All",
                    self.small_font,
                    COLOR_TEXT_MUTED,
                    0,
                )
            ]
            return header, footer

        if state.status == GameStatus.MENU:
            subtitle = menu_notice if menu_notice else "Select Mode"
            subtitle_color = COLOR_ACCENT if menu_notice else COLOR_TEXT_MUTED
            header = [
                ("SNAKE AI", self.title_font, COLOR_ACCENT, 6),
                (subtitle, self.small_font, subtitle_color, 14),
            ]
            footer = [
                (
                    "Enter: Human  |  M: Mute  |  Q: Quit",
                    self.small_font,
                    COLOR_TEXT_MUTED,
                    0,
                )
            ]
            return header, footer

        if state.status == GameStatus.PAUSED:
            header = [
                ("PAUSED", self.title_font, COLOR_ACCENT, 16),
            ]
            footer = [
                (
                    "P / Esc / Space: Resume  |  R: Restart  |  Backspace: Menu",
                    self.small_font,
                    COLOR_TEXT_MUTED,
                    0,
                )
            ]
            return header, footer

        title_text = "YOU WIN!" if won else "GAME OVER"
        title_color = COLOR_SNAKE_HEAD if won else COLOR_FOOD
        best_suffix = " (New Best!)" if new_best else ""
        header = [
            (title_text, self.title_font, title_color, 10),
            (
                f"Score: {state.score}   |   Best: {high_score}{best_suffix}",
                self.heading_font,
                COLOR_TEXT,
                16,
            ),
        ]
        footer = [
            (
                "Enter / R: Play Again  |  Esc: Menu  |  Q: Quit",
                self.small_font,
                COLOR_TEXT_MUTED,
                0,
            )
        ]
        return header, footer

    def _compute_overlay_layout(
        self,
        state: GameState,
        buttons: ButtonGroup | None,
        high_score: int,
        won: bool,
        menu_notice: str | None,
        new_best: bool,
        overlay_screen: str | None = None,
    ) -> _OverlayLayout:
        """Compute responsive card bounds and button sizing for an overlay."""
        window_width = self.surface.get_width()
        window_height = self.surface.get_height()
        hud_height = self.grid.hud_height
        area_height = max(1, window_height - hud_height)

        header_rows, footer_rows = self._build_overlay_sections(
            state=state,
            high_score=high_score,
            won=won,
            menu_notice=menu_notice,
            new_best=new_best,
            overlay_screen=overlay_screen,
        )
        header_height = sum(
            font.size(text)[1] + spacing for text, font, _, spacing in header_rows
        )
        footer_height = sum(
            font.size(text)[1] + spacing for text, font, _, spacing in footer_rows
        )

        button_count = len(buttons.buttons) if buttons is not None else 0
        button_height = max(30, min(42, int(area_height * 0.072)))
        button_gap = max(6, min(12, int(area_height * 0.016)))
        buttons_height = (
            button_count * button_height + max(0, button_count - 1) * button_gap
        )
        footer_top_gap = 12 if button_count > 0 and footer_rows else 0
        pad_y = max(16, min(28, int(area_height * 0.045)))

        card_width = min(460, max(240, window_width - 32))
        card_height = (
            2 * pad_y + header_height + buttons_height + footer_top_gap + footer_height
        )
        center_x = window_width // 2
        center_y = hud_height + area_height // 2

        card_rect = pygame.Rect(0, 0, card_width, card_height)
        card_rect.center = (center_x, center_y)

        return _OverlayLayout(
            card_rect=card_rect,
            header_rows=header_rows,
            footer_rows=footer_rows,
            buttons_top_y=card_rect.top + pad_y + header_height,
            button_width=min(260, card_width - 48),
            button_height=button_height,
            button_gap=button_gap,
            pad_y=pad_y,
        )

    def _draw_overlay(
        self,
        state: GameState,
        high_score: int,
        won: bool,
        buttons: ButtonGroup | None,
        menu_notice: str | None,
        new_best: bool,
        overlay_screen: str | None = None,
    ) -> None:
        """Draw a translucent backdrop, centered status card, and buttons."""
        window_width = self.surface.get_width()
        area_height = max(0, self.surface.get_height() - self.grid.hud_height)
        backdrop = pygame.Surface((window_width, area_height), pygame.SRCALPHA)
        backdrop.fill((*COLOR_OVERLAY_BG, OVERLAY_ALPHA))
        self.surface.blit(backdrop, (0, self.grid.hud_height))

        layout = self._compute_overlay_layout(
            state=state,
            buttons=buttons,
            high_score=high_score,
            won=won,
            menu_notice=menu_notice,
            new_best=new_best,
            overlay_screen=overlay_screen,
        )
        card_rect = layout.card_rect
        pygame.draw.rect(self.surface, COLOR_HUD_BG, card_rect, border_radius=12)
        pygame.draw.rect(self.surface, COLOR_GRID, card_rect, width=2, border_radius=12)

        cursor_y = card_rect.top + layout.pad_y
        for text, font, color, spacing in layout.header_rows:
            line_height = self._draw_centered_text(
                text, font, color, card_rect.centerx, cursor_y
            )
            cursor_y += line_height + spacing

        if buttons is not None and buttons.buttons:
            buttons_height = buttons.layout_vertical(
                center_x=card_rect.centerx,
                top_y=layout.buttons_top_y,
                width=layout.button_width,
                height=layout.button_height,
                gap=layout.button_gap,
            )
            buttons.draw(self.surface, self.hud_font)
            cursor_y = layout.buttons_top_y + buttons_height + 12

        for text, font, color, spacing in layout.footer_rows:
            line_height = self._draw_centered_text(
                text, font, color, card_rect.centerx, cursor_y
            )
            cursor_y += line_height + spacing

    def _draw_centered_text(
        self,
        text: str,
        font: pygame.font.Font,
        color: ColorRGB,
        center_x: int,
        top_y: int,
    ) -> int:
        """Render horizontally centered text at top_y and return its height."""
        text_surf = font.render(text, True, color)
        text_rect = text_surf.get_rect(midtop=(center_x, top_y))
        self.surface.blit(text_surf, text_rect)
        return text_rect.height

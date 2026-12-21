"""Reusable Pygame button components with hover and click handling."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

import pygame

from shared.config import (
    COLOR_ACCENT,
    COLOR_BG,
    COLOR_FOOD,
    COLOR_GRID,
    COLOR_HUD_BG,
    COLOR_SNAKE_BODY,
    COLOR_SNAKE_HEAD,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    ColorRGB,
)


@dataclass(frozen=True)
class ButtonColors:
    """Color palette for a button visual variant."""

    bg: ColorRGB
    bg_hover: ColorRGB
    bg_pressed: ColorRGB
    bg_disabled: ColorRGB
    border: ColorRGB
    border_hover: ColorRGB
    text: ColorRGB
    text_disabled: ColorRGB


_VARIANT_COLORS: dict[str, ButtonColors] = {
    "primary": ButtonColors(
        bg=COLOR_SNAKE_BODY,
        bg_hover=COLOR_SNAKE_HEAD,
        bg_pressed=(22, 163, 74),
        bg_disabled=(30, 41, 59),
        border=COLOR_SNAKE_HEAD,
        border_hover=(134, 239, 172),
        text=COLOR_BG,
        text_disabled=COLOR_TEXT_MUTED,
    ),
    "secondary": ButtonColors(
        bg=COLOR_GRID,
        bg_hover=(51, 65, 85),
        bg_pressed=(23, 33, 49),
        bg_disabled=COLOR_HUD_BG,
        border=(71, 85, 105),
        border_hover=COLOR_ACCENT,
        text=COLOR_TEXT,
        text_disabled=COLOR_TEXT_MUTED,
    ),
    "danger": ButtonColors(
        bg=(127, 29, 29),
        bg_hover=COLOR_FOOD,
        bg_pressed=(153, 27, 27),
        bg_disabled=COLOR_HUD_BG,
        border=COLOR_FOOD,
        border_hover=(251, 113, 133),
        text=COLOR_TEXT,
        text_disabled=COLOR_TEXT_MUTED,
    ),
}


def _extract_pos(event: pygame.event.Event) -> tuple[int, int] | None:
    """Extract a 2D integer cursor position from a Pygame mouse event."""
    raw_pos: object = getattr(event, "pos", None)
    if not isinstance(raw_pos, tuple):
        return None
    items = cast(tuple[object, ...], raw_pos)
    if len(items) == 2 and isinstance(items[0], int) and isinstance(items[1], int):
        return (items[0], items[1])
    return None


class Button:
    """Interactive rounded rectangle button supporting hover, press, and click."""

    text: str
    rect: pygame.Rect
    on_click: Callable[[], None] | None
    enabled: bool
    variant: str
    hovered: bool
    pressed: bool

    def __init__(
        self,
        text: str,
        rect: pygame.Rect | tuple[int, int, int, int] = (0, 0, 180, 40),
        on_click: Callable[[], None] | None = None,
        enabled: bool = True,
        variant: str = "secondary",
    ) -> None:
        """Initialize a reusable UI button."""
        if variant not in _VARIANT_COLORS:
            raise ValueError(f"Unknown button variant: {variant!r}")

        self.text = text
        self.rect = pygame.Rect(rect)
        self.on_click = on_click
        self.enabled = enabled
        self.variant = variant
        self.hovered = False
        self.pressed = False

    def set_rect(self, rect: pygame.Rect | tuple[int, int, int, int]) -> None:
        """Update the button bounding box (e.g. during window resize)."""
        self.rect = pygame.Rect(rect)

    def update_hover(self, pos: tuple[int, int]) -> bool:
        """Update hover state from a cursor position and return whether hovered."""
        self.hovered = self.enabled and self.rect.collidepoint(pos)
        if not self.hovered and not self.enabled:
            self.pressed = False
        return self.hovered

    def trigger(self) -> bool:
        """Invoke the click callback if enabled and return whether it fired."""
        if not self.enabled:
            return False
        if self.on_click is not None:
            self.on_click()
        return True

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Process a Pygame mouse event; return True if this button was clicked."""
        if event.type == pygame.MOUSEMOTION:
            pos = _extract_pos(event)
            if pos is not None:
                self.update_hover(pos)
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", None) == 1:
            pos = _extract_pos(event)
            if pos is not None and self.enabled and self.rect.collidepoint(pos):
                self.hovered = True
                self.pressed = True
            return False

        if event.type == pygame.MOUSEBUTTONUP and getattr(event, "button", None) == 1:
            was_pressed = self.pressed
            self.pressed = False
            pos = _extract_pos(event)
            if pos is not None:
                self.update_hover(pos)
                if was_pressed and self.enabled and self.rect.collidepoint(pos):
                    return self.trigger()
            return False

        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        """Render the button background, border, and centered label."""
        palette = _VARIANT_COLORS[self.variant]
        if not self.enabled:
            bg_color = palette.bg_disabled
            border_color = palette.border
            text_color = palette.text_disabled
        elif self.pressed:
            bg_color = palette.bg_pressed
            border_color = palette.border_hover
            text_color = palette.text
        elif self.hovered:
            bg_color = palette.bg_hover
            border_color = palette.border_hover
            text_color = palette.text
        else:
            bg_color = palette.bg
            border_color = palette.border
            text_color = palette.text

        border_radius = min(10, max(4, self.rect.height // 4))
        pygame.draw.rect(surface, bg_color, self.rect, border_radius=border_radius)
        pygame.draw.rect(
            surface, border_color, self.rect, width=2, border_radius=border_radius
        )

        label_surf = font.render(self.text, True, text_color)
        label_rect = label_surf.get_rect(center=self.rect.center)
        surface.blit(label_surf, label_rect)


class ButtonGroup:
    """Manages layout, event dispatch, and rendering for a group of buttons."""

    buttons: list[Button]

    def __init__(self, buttons: list[Button] | None = None) -> None:
        """Initialize the group with an optional ordered list of buttons."""
        self.buttons = list(buttons) if buttons is not None else []

    def layout_vertical(
        self,
        center_x: int,
        top_y: int,
        width: int,
        height: int,
        gap: int = 10,
    ) -> int:
        """Position buttons in a centered vertical stack and return total height."""
        if not self.buttons:
            return 0

        cursor_y = top_y
        left_x = center_x - width // 2
        for button in self.buttons:
            button.set_rect((left_x, cursor_y, width, height))
            cursor_y += height + gap
        return len(self.buttons) * height + (len(self.buttons) - 1) * gap

    def update_hover(self, pos: tuple[int, int]) -> None:
        """Update hover state across all buttons in the group."""
        for button in self.buttons:
            button.update_hover(pos)

    def handle_event(self, event: pygame.event.Event) -> Button | None:
        """Dispatch an event to all buttons and return the clicked button if any."""
        clicked: Button | None = None
        for button in self.buttons:
            if button.handle_event(event) and clicked is None:
                clicked = button
        return clicked

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        """Draw all buttons in order."""
        for button in self.buttons:
            button.draw(surface, font)

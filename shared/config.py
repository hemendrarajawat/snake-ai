"""Centralized configuration constants and asset paths for Snake AI."""

from pathlib import Path

ColorRGB = tuple[int, int, int]

# Board and window geometry
GRID_WIDTH: int = 20
GRID_HEIGHT: int = 20
DEFAULT_CELL_SIZE: int = 30
HUD_HEIGHT: int = 56
DEFAULT_WINDOW_WIDTH: int = GRID_WIDTH * DEFAULT_CELL_SIZE
DEFAULT_WINDOW_HEIGHT: int = GRID_HEIGHT * DEFAULT_CELL_SIZE + HUD_HEIGHT
MIN_WINDOW_WIDTH: int = 360
MIN_WINDOW_HEIGHT: int = 420
WINDOW_TITLE: str = "Snake AI"

# Timing and gameplay rules
RENDER_FPS: int = 60
SNAKE_SPEED_TPS: int = 10
INITIAL_SNAKE_LENGTH: int = 3
MAX_DIRECTION_QUEUE: int = 2

# Modern dark-theme palette
COLOR_BG: ColorRGB = (15, 23, 42)
COLOR_GRID: ColorRGB = (30, 41, 59)
COLOR_HUD_BG: ColorRGB = (17, 24, 39)
COLOR_TEXT: ColorRGB = (248, 250, 252)
COLOR_TEXT_MUTED: ColorRGB = (148, 163, 184)
COLOR_ACCENT: ColorRGB = (56, 189, 248)
COLOR_SNAKE_HEAD: ColorRGB = (74, 222, 128)
COLOR_SNAKE_BODY: ColorRGB = (34, 197, 94)
COLOR_FOOD: ColorRGB = (244, 63, 94)
COLOR_OVERLAY_BG: ColorRGB = (10, 15, 28)
OVERLAY_ALPHA: int = 190

# Project paths
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
LEADERBOARD_PATH: Path = DATA_DIR / "leaderboard.json"
SETTINGS_PATH: Path = DATA_DIR / "settings.json"
ASSETS_DIR: Path = PROJECT_ROOT / "assets"
FONT_PATH: Path = ASSETS_DIR / "fonts" / "arial.ttf"
ICON_PATH: Path = ASSETS_DIR / "images" / "icon.png"
SOUNDS_DIR: Path = ASSETS_DIR / "sounds"
SOUND_EAT_PATH: Path = SOUNDS_DIR / "eat.wav"
SOUND_GAME_OVER_PATH: Path = SOUNDS_DIR / "game_over.wav"
SOUND_CLICK_PATH: Path = SOUNDS_DIR / "click.wav"
SOUND_BACKGROUND_PATH: Path = SOUNDS_DIR / "background.wav"

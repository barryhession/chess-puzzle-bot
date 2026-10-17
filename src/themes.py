"""
themes.py
---------
Board colour themes for visual variety across reels and posts.
"""

from typing import Any

BOARD_THEMES: dict[str, dict[str, Any]] = {
    "classic": {
        "square light": "#f0d9b5",
        "square dark":  "#b58863",
        "arrow":        "#cc0000cc",
        "bg": (18, 18, 18),
        "accent": (139, 90, 43),
    },
    "blue": {
        "square light": "#dee3e6",
        "square dark":  "#8ca2ad",
        "arrow":        "#2196F3cc",
        "bg": (15, 20, 30),
        "accent": (66, 165, 245),
    },
    "green": {
        "square light": "#ffffdd",
        "square dark":  "#86a666",
        "arrow":        "#4CAF50cc",
        "bg": (15, 22, 15),
        "accent": (102, 187, 106),
    },
    "purple": {
        "square light": "#e8d0e8",
        "square dark":  "#9b649b",
        "arrow":        "#ab47bccc",
        "bg": (22, 15, 25),
        "accent": (171, 71, 188),
    },
    "dark": {
        "square light": "#b9b9b9",
        "square dark":  "#4a4a4a",
        "arrow":        "#ff9800cc",
        "bg": (10, 10, 10),
        "accent": (255, 152, 0),
    },
    "midnight": {
        "square light": "#c9d1d9",
        "square dark":  "#1a2332",
        "arrow":        "#00bcd4cc",
        "bg": (10, 12, 18),
        "accent": (0, 188, 212),
    },
}

THEME_NAMES = list(BOARD_THEMES.keys())


def get_theme(name: str) -> dict[str, Any]:
    """Return a theme by name, falling back to classic."""
    return BOARD_THEMES.get(name, BOARD_THEMES["classic"])


def board_colors(name: str) -> dict[str, str]:
    """Return just the chess.svg board color dict for a theme."""
    theme = get_theme(name)
    return {
        "square light": theme["square light"],
        "square dark":  theme["square dark"],
        "arrow":        theme["arrow"],
    }

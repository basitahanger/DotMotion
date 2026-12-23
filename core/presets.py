"""Rendering settings and quality presets."""
from dataclasses import dataclass, replace

MODES = ["pure-dot", "dense", "stippling", "color-dot", "monochrome"]

@dataclass
class Settings:
    mode: str = "color-dot"
    width: int = 1280
    height: int = 0            # 0 = keep the original aspect ratio
    fps: float = 0             # 0 = keep the source frame rate
    spacing: int = 6           # pixels between dot centres
    dot_size: float = 1.0
    density: float = 1.0       # above 1 packs more dots
    brightness: float = 0.0    # -1 to 1
    contrast: float = 1.15
    gamma: float = 0.9
    sharpness: float = 0.6
    color: str = "rgb"         # rgb, gray or mono (color-dot always uses rgb)
    fg: str = "#ffffff"
    bg: str = "#000000"
    audio: bool = True

PRESETS = {
    "fast": dict(width=640, spacing=6),
    "balanced": dict(width=1280, spacing=6),
    "high": dict(width=1920, spacing=6),
    "ultra": dict(width=1920, spacing=4),
}

def make_settings(quality="balanced", **overrides):
    """Start from a preset, then apply any values the user set."""
    chosen = {k: v for k, v in overrides.items() if v is not None}
    return replace(Settings(**PRESETS[quality]), **chosen)

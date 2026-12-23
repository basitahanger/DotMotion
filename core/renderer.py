"""Turn one RGB frame into a picture made of dots.

Dots are drawn once into a small "atlas" of stamps (every brightness level),
then each cell of the frame just picks a stamp. NumPy does this without a
Python loop over pixels, and a dot never moves between frames (no flicker).
"""
import cv2
import numpy as np

LEVELS, VARIANTS = 64, 8

def hex_to_rgb(text):
    text = text.lstrip("#")
    return np.array([int(text[i:i + 2], 16) for i in (0, 2, 4)], np.float32)

class DotRenderer:
    def __init__(self, settings, width, height):
        self.s, self.width, self.height = settings, width, height
        dense = 0.7 if settings.mode == "dense" else 1.0
        self.cell = max(3, round(settings.spacing * dense / max(settings.density, 0.1)))
        self.cols = -(-width // self.cell)      # round up
        self.rows = -(-height // self.cell)
        self.bg = hex_to_rgb(settings.bg)
        self.fg = hex_to_rgb(settings.fg)
        # On a light background, dark areas need the big dots
        self.light_bg = float(self.bg.mean()) > 127
        self.atlas = self._build_atlas()
        rng = np.random.default_rng(7)          # fixed seed: stable pattern
        self.variant = rng.integers(0, VARIANTS, (self.rows, self.cols))

    def _build_atlas(self):
        cell, big = self.cell, self.cell * 8    # draw 8x larger for smooth edges
        atlas = np.zeros((VARIANTS, LEVELS, cell, cell), np.float32)
        rng = np.random.default_rng(3)
        stipple = self.s.mode == "stippling"
        for v in range(VARIANTS):
            jitter = rng.uniform(-0.18, 0.18, 2) if stipple else np.zeros(2)
            for level in range(1, LEVELS):
                t = level / (LEVELS - 1)
                if stipple:                     # dot area follows tone
                    radius, opacity = 0.60 * t ** 0.5, 1.0
                else:                           # size and opacity follow tone
                    radius, opacity = 0.16 + 0.32 * t ** 0.5, min(1.0, 0.15 + t)
                radius = radius * big * self.s.dot_size
                centre = ((0.5 + jitter) * big * 16).astype(int)
                canvas = np.zeros((big, big), np.uint8)
                cv2.circle(canvas, tuple(map(int, centre)), int(radius * 16),
                           255, -1, cv2.LINE_AA, shift=4)
                small = cv2.resize(canvas, (cell, cell), interpolation=cv2.INTER_AREA)
                atlas[v, level] = small / 255.0 * opacity
        return atlas

    def render(self, frame):
        """frame: RGB uint8 array. Returns an RGB uint8 array (height x width)."""
        s = self.s
        small = cv2.resize(frame, (self.cols, self.rows), interpolation=cv2.INTER_AREA)
        img = small.astype(np.float32) / 255.0
        if s.sharpness > 0:
            blur = cv2.GaussianBlur(img, (0, 0), 1.0)
            img = img + s.sharpness * (img - blur)
        img = np.clip((img - 0.5) * s.contrast + 0.5 + s.brightness, 0, 1) ** s.gamma
        luma = img @ np.array([0.299, 0.587, 0.114], np.float32)
        tone = 1 - luma if self.light_bg else luma
        levels = np.clip(tone * (LEVELS - 1), 0, LEVELS - 1).astype(np.intp)

        # (rows, cols, cell, cell) -> one full-size alpha mask
        alpha = self.atlas[self.variant, levels].swapaxes(1, 2)
        alpha = alpha.reshape(self.rows * self.cell, self.cols * self.cell)
        alpha = alpha[:self.height, :self.width, None]

        color_mode = "rgb" if s.mode == "color-dot" else s.color
        if s.mode == "monochrome" and color_mode == "rgb":
            color_mode = "mono"
        if color_mode == "mono":
            ink = self.fg
        else:
            if color_mode == "gray":
                cells = np.repeat(luma[..., None], 3, axis=2)
            else:
                cells = img
            if not self.light_bg:
                # Dot size already shows darkness, so lift the colour a little
                peak = cells.max(axis=2, keepdims=True)
                cells = cells * (np.clip(peak, 0.05, 1) ** -0.4)
            cells = (np.clip(cells, 0, 1) * 255).astype(np.float32)
            ink = cv2.resize(cells, (self.cols * self.cell, self.rows * self.cell),
                             interpolation=cv2.INTER_NEAREST)[:self.height, :self.width]
        out = self.bg + alpha * (ink - self.bg)
        return out.astype(np.uint8)

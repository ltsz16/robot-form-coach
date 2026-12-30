"""Small 2-D/3-D geometry helpers. Image coordinates: x right, y DOWN."""
from __future__ import annotations

import math

import numpy as np


def dist(a, b) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def angle_at(a, b, c) -> float:
    """Interior angle ABC in degrees (0..180). Works in 2-D or 3-D."""
    v1 = np.asarray(a, float) - np.asarray(b, float)
    v2 = np.asarray(c, float) - np.asarray(b, float)
    n = np.linalg.norm(v1) * np.linalg.norm(v2)
    if n < 1e-9:
        return 180.0
    return math.degrees(math.acos(float(np.clip(np.dot(v1, v2) / n, -1.0, 1.0))))


def lean_from_vertical(bottom, top, forward: int = 1) -> float:
    """Signed angle of the segment bottom->top from vertical-up, in degrees.

    0 = upright, +90 = horizontal pointing in the `forward` image direction,
    negative = leaning backwards.
    """
    dx = (float(top[0]) - float(bottom[0])) * forward
    dy = float(bottom[1]) - float(top[1])  # up is positive
    return math.degrees(math.atan2(dx, dy))


def tilt_from_horizontal(a, b) -> float:
    """Angle (deg) of line a-b from horizontal, 0 = level. Sign: + if b is lower."""
    dx = abs(float(b[0]) - float(a[0]))
    dy = float(b[1]) - float(a[1])
    return math.degrees(math.atan2(dy, dx if dx > 1e-9 else 1e-9))


def sign(x: float) -> int:
    return 1 if x > 0 else (-1 if x < 0 else 0)

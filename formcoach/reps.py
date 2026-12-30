"""Rep detection from a single joint-angle signal using hysteresis.

Every supported lift has an "extended" end (standing tall / arms locked out) where the
tracked angle is large, and a "flexed" end where it is small. A rep is one excursion
away from the extended end and back.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class RepEvent:
    min_value: float   # smallest angle reached during the excursion
    duration: float    # seconds spent away from the top
    top_peak: float    # largest angle seen at the top before this excursion (-inf if unknown)


class RepCounter:
    def __init__(self, top_thr: float, leave_thr: float, min_duration: float = 0.35):
        assert leave_thr < top_thr
        self.top_thr = top_thr
        self.leave_thr = leave_thr
        self.min_duration = min_duration
        self.reset()

    def reset(self) -> None:
        self.in_top = False
        self.seen_top = False
        self.min_value = math.inf
        self.top_peak = -math.inf
        self._prev_top_peak = -math.inf
        self._t_leave = None
        self._last = None

    def update(self, value: float, t: float) -> RepEvent | None:
        self._last = value
        if self.in_top:
            self.top_peak = max(self.top_peak, value)
            if value <= self.leave_thr:
                self.in_top = False
                self.min_value = value
                self._t_leave = t
                self._prev_top_peak = self.top_peak
            return None

        if self._t_leave is None:
            self._t_leave = t
        self.min_value = min(self.min_value, value)
        if value >= self.top_thr:
            event = None
            if self.seen_top and t - self._t_leave >= self.min_duration:
                event = RepEvent(self.min_value, t - self._t_leave, self._prev_top_peak)
            self.in_top = True
            self.seen_top = True
            self.top_peak = value
            self.min_value = math.inf
            self._t_leave = None
            return event
        return None

    @property
    def phase(self) -> str:
        """'top', 'down' (moving toward / at the flexed end) or 'up' (returning)."""
        if self.in_top or self._last is None:
            return "top"
        return "down" if self._last <= self.min_value + 4.0 else "up"

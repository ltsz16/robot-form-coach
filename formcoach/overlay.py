"""Draws the skeleton, guide lines, joint angles and alert tint onto camera frames."""
from __future__ import annotations

from typing import Iterable, Optional

import cv2
import numpy as np

from .exercises.base import Analysis
from .feedback import Issue
from .landmarks import FRONT_SEGMENTS, SIDES, PoseFrame, chain_segments

GREEN = (110, 220, 90)
RED = (60, 60, 240)
AMBER = (0, 190, 255)
WHITE = (255, 255, 255)
DARK = (30, 30, 30)
DRAW_VIS = 0.4


def _ip(p) -> tuple:
    return (int(round(p[0])), int(round(p[1])))


def dashed_line(img, p1, p2, color, thickness, dash: int = 14) -> None:
    p1, p2 = np.asarray(p1, float), np.asarray(p2, float)
    length = float(np.linalg.norm(p2 - p1))
    if length < 1:
        return
    n = max(int(length // dash), 1)
    for k in range(0, n, 2):
        a = p1 + (p2 - p1) * (k / n)
        b = p1 + (p2 - p1) * (min(k + 1, n) / n)
        cv2.line(img, _ip(a), _ip(b), color, thickness, cv2.LINE_AA)


def label(img, text: str, org, scale: float, color=WHITE, bg=DARK) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    thick = max(1, int(round(scale * 2)))
    (tw, th), base = cv2.getTextSize(text, font, scale, thick)
    x, y = int(org[0]), int(org[1])
    cv2.rectangle(img, (x - 4, y - th - 6), (x + tw + 4, y + base + 2), bg, -1)
    cv2.putText(img, text, (x, y), font, scale, color, thick, cv2.LINE_AA)


def draw_view(frame: np.ndarray, pose: Optional[PoseFrame], view: str, analysis: Optional[Analysis],
              active: Iterable[Issue] = (), show_skeleton: bool = True, title: str = "") -> np.ndarray:
    """Annotate `frame` in place for one camera view ('side' or 'front')."""
    h = frame.shape[0]
    s = h / 720.0
    line_w = max(2, int(round(4 * s)))
    if title:
        label(frame, title, (int(14 * s), int(34 * s)), 0.8 * s)
    if pose is None:
        label(frame, "No person detected", (int(14 * s), int(h - 20 * s)), 0.7 * s, AMBER)
        return frame
    if not show_skeleton:
        return frame

    bad = {j for issue in active if issue.view == view for j in issue.joints}
    if view == "side":
        side = (analysis.side_used if analysis else None) or "left"
        segments = chain_segments(SIDES[side])
    else:
        segments = FRONT_SEGMENTS

    if analysis:
        for g in analysis.guides:
            if g.view != view:
                continue
            color = GREEN if g.ok else RED
            (dashed_line if g.dashed else cv2.line)(frame, _ip(g.p1), _ip(g.p2), color, max(2, line_w - 1))

    joints = set()
    for a, b in segments:
        if pose.vis[a] < DRAW_VIS or pose.vis[b] < DRAW_VIS:
            continue
        color = RED if (a in bad and b in bad) else GREEN
        cv2.line(frame, _ip(pose.xy[a]), _ip(pose.xy[b]), color, line_w, cv2.LINE_AA)
        joints.update((a, b))
    for j in joints:
        color = RED if j in bad else WHITE
        radius = int(round((9 if j in bad else 6) * s))
        cv2.circle(frame, _ip(pose.xy[j]), radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, _ip(pose.xy[j]), radius, DARK, max(1, int(s)), cv2.LINE_AA)

    if analysis:
        for v, idx, text in analysis.angle_labels:
            if v == view and pose.vis[idx] >= DRAW_VIS:
                x, y = pose.xy[idx]
                label(frame, text, (x + 14 * s, y - 10 * s), 0.6 * s)
    return frame


def apply_alert(frame: np.ndarray, intensity: float) -> np.ndarray:
    """Red tint + border; `intensity` 0..1 pulses over time to create the flash."""
    if intensity <= 0:
        return frame
    red = np.zeros_like(frame)
    red[:] = RED
    alpha = 0.10 + 0.25 * float(np.clip(intensity, 0, 1))
    cv2.addWeighted(red, alpha, frame, 1 - alpha, 0, dst=frame)
    border = max(8, frame.shape[0] // 45)
    cv2.rectangle(frame, (0, 0), (frame.shape[1] - 1, frame.shape[0] - 1), RED, border)
    return frame

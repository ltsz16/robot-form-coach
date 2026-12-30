"""Shared logic for standing barbell lifts (squat and the deadlift variants)."""
from __future__ import annotations

import math
from typing import Optional

from ..landmarks import LEFT, RIGHT, L_HIP, R_HIP, L_SHOULDER, R_SHOULDER, PoseFrame
from ..reps import RepCounter, RepEvent
from .base import (Analysis, Baseline, ExerciseAnalyzer, FrontMetrics, Guide, SideMetrics,
                   SideSelector, compute_front, compute_side, pt)


class LowerBodyLift(ExerciseAnalyzer):
    # --- rep detection (degrees of the tracked joint angle)
    signal = "knee_angle"
    top_thr = 160.0
    leave_thr = 140.0
    count_thr = 115.0          # excursion must go at least this deep to count as a rep

    # --- shared fault thresholds (tune here)
    ROUNDING_RATIO = 0.86      # shoulder-hip chord / standing torso length
    ROUNDING_MIN_LEAN = 30.0   # only judge the back when the torso is inclined
    HIPS_FIRST_KNEE = 20.0     # knees have extended this much from the bottom ...
    HIPS_FIRST_LEAN = 10.0     # ... while the torso tipped this much further forward
    VALGUS = 0.10              # knee inside the hip-ankle line, fraction of leg length
    SHOULDER_TILT = 7.0        # degrees
    HIP_SHIFT = 0.18           # fraction of shoulder width

    def reset(self) -> None:
        self.count = 0
        self.sel = SideSelector()
        self.reps = RepCounter(self.top_thr, self.leave_thr)
        self.torso_ref = Baseline()
        self.heel_ref = Baseline()
        self._reset_excursion()

    def _reset_excursion(self) -> None:
        self.knee_min = math.inf
        self.lean_at_bottom: Optional[float] = None
        self.max_hip_drop = -math.inf

    # ------------------------------------------------------------------ main loop
    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float) -> Analysis:
        a = Analysis()
        m = compute_side(side, self.sel)
        if m is not None:
            a.side_used = m.side
            was_top = self.reps.in_top
            event = self.reps.update(getattr(m, self.signal), t)
            if event is not None:
                self._on_rep(event, a)
            if self.reps.in_top and not was_top:
                self._reset_excursion()
            if self.reps.in_top:
                if abs(m.lean) < 20:
                    self.torso_ref.add(m.torso_len)
                    if m.heel_rise is not None:
                        self.heel_ref.add(m.heel_rise)
            else:
                if m.knee_angle < self.knee_min:
                    self.knee_min, self.lean_at_bottom = m.knee_angle, m.lean
                self.max_hip_drop = max(self.max_hip_drop, m.hip_drop)
            self._common_side_rules(m, a)
            self.side_rules(m, a)
            self._side_overlay(m, a)
            a.phase = self.phase_names[self.reps.phase]
            a.metrics = [("Knee", f"{m.knee_angle:.0f}°"), ("Hip", f"{m.hip_angle:.0f}°"),
                         ("Torso lean", f"{m.lean:.0f}°")]
        elif side is not None:
            a.status = "Side camera: show your whole body from shoulder to foot"
        else:
            a.status = "Side camera: no person detected (needed for rep counting)"

        f = compute_front(front)
        if f is not None:
            moving = m is None or not self.reps.in_top
            self._front_rules(f, front, a, moving)
        a.reps = self.count
        return a

    # ------------------------------------------------------------------ hooks
    def side_rules(self, m: SideMetrics, a: Analysis) -> None:
        """Exercise-specific side-view checks."""

    def is_real_rep(self, event: RepEvent) -> bool:
        """Last check before a deep-enough excursion is counted."""
        return True

    def on_counted_rep(self, event: RepEvent, a: Analysis) -> None:
        """Exercise-specific end-of-rep cues."""

    def plumb_ok(self, m: SideMetrics) -> bool:
        return True

    # ------------------------------------------------------------------ shared rules
    def _on_rep(self, event: RepEvent, a: Analysis) -> None:
        if event.min_value <= self.count_thr and self.is_real_rep(event):
            self.count += 1
            self.on_counted_rep(event, a)

    def _common_side_rules(self, m: SideMetrics, a: Analysis) -> None:
        i = m.idx
        ref = self.torso_ref.value
        if ref and m.lean > self.ROUNDING_MIN_LEAN and m.torso_len / ref < self.ROUNDING_RATIO:
            a.issues.append(self.error(
                "rounding", "Back is rounding — brace, chest up, keep your spine straight",
                joints=(i["shoulder"], i["hip"])))
        if (not self.reps.in_top and self.lean_at_bottom is not None
                and m.knee_angle - self.knee_min > self.HIPS_FIRST_KNEE
                and m.lean - self.lean_at_bottom > self.HIPS_FIRST_LEAN):
            a.issues.append(self.error(
                "hips_first", "Hips rising faster than your chest — drive chest and hips up together",
                joints=(i["hip"], i["shoulder"])))

    def _front_rules(self, f: FrontMetrics, pose: PoseFrame, a: Analysis, moving: bool) -> None:
        if f.legs_ok:
            caving = []
            for name, idx in (("left", LEFT), ("right", RIGHT)):
                dev = f.valgus.get(name)
                if dev is None:
                    continue
                bad = moving and dev > self.VALGUS
                a.guides.append(Guide("front", pt(pose.xy[idx["hip"]]), pt(pose.xy[idx["ankle"]]), ok=not bad))
                if bad:
                    caving.append(idx["knee"])
            if caving:
                a.issues.append(self.error(
                    "valgus", "Knees caving in — push your knees out over your toes",
                    view="front", joints=caving))
            if f.hip_shift is not None and moving and abs(f.hip_shift) > self.HIP_SHIFT:
                a.issues.append(self.warn(
                    "hip_shift", "Hips shifting to one side — load both legs evenly",
                    view="front", joints=(L_HIP, R_HIP)))
        if f.shoulder_tilt > self.SHOULDER_TILT:
            a.issues.append(self.warn(
                "tilt", "Shoulders uneven — keep the bar level",
                view="front", joints=(L_SHOULDER, R_SHOULDER)))

    def _side_overlay(self, m: SideMetrics, a: Analysis) -> None:
        i = m.idx
        a.angle_labels += [("side", i["knee"], f"{m.knee_angle:.0f}"), ("side", i["hip"], f"{m.hip_angle:.0f}")]
        if m.has_foot:
            top_y = float(m.shoulder[1]) - 0.35 * m.torso_len
            a.guides.append(Guide("side", (m.midfoot_x, m.foot_y), (m.midfoot_x, top_y), ok=self.plumb_ok(m)))

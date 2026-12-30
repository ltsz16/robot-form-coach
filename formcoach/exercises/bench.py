"""Barbell bench press.

Side camera: perpendicular to the bench at bench height.
Front camera: looking along the bench from the foot end (or head end), slightly raised.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..geometry import angle_at, dist, lean_from_vertical, tilt_from_horizontal
from ..landmarks import (LEFT, RIGHT, L_ELBOW, R_ELBOW, L_SHOULDER, R_SHOULDER, L_WRIST,
                         R_WRIST, PoseFrame)
from ..reps import RepCounter
from .base import VIS, Analysis, Baseline, ExerciseAnalyzer, Guide, SideSelector, pt


class BenchPress(ExerciseAnalyzer):
    key = "bench_press"
    name = "Bench Press"
    cues = ("Wrists stacked over elbows", "Lower to the lower chest, press back over the shoulders",
            "Elbows tucked ~45–70°, not flared to 90°", "Glutes stay on the bench", "Bar level — press evenly")
    camera_tip = ("Side camera at bench height, square to the bench. Front camera at the foot of the "
                  "bench, raised so both arms are visible.")
    phase_names = {"top": "Lockout", "down": "Lowering", "up": "Pressing"}
    side_needs = ("shoulder", "elbow", "wrist", "hip")
    front_needs = ("shoulder", "elbow", "wrist")

    TOP_THR, LEAVE_THR, COUNT_THR = 155.0, 135.0, 115.0
    FULL_DEPTH = 95.0        # elbow angle expected at the chest
    FOREARM_TILT = 20.0      # forearm off vertical in the side view (deg)
    BAR_NECK = 0.05          # bar position along torso at the bottom (0 = shoulder, 1 = hip)
    BAR_BELLY = 0.50
    LOCKOUT_OFF = 0.28
    HIP_LIFT = 0.12          # hip rise over baseline, fraction of torso length
    BAR_TILT = 7.0           # deg, front view
    STACK = 0.22             # wrist-elbow horizontal offset / shoulder width, front view
    FLARE = 80.0             # upper-arm abduction from the torso (deg, 3-D estimate)

    def reset(self) -> None:
        self.count = 0
        self.sel = SideSelector()
        self.reps = RepCounter(self.TOP_THR, self.LEAVE_THR)
        self.hip_ref = Baseline()

    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float) -> Analysis:
        a = Analysis()
        elbow_angle = self._side(side, a, t)
        if elbow_angle is None:
            a.status = "Side camera: show your shoulder, elbow and wrist (needed for rep counting)"
        self._front(front, a, elbow_angle)
        a.reps = self.count
        return a

    # ------------------------------------------------------------------ side
    def _side(self, pose, a: Analysis, t: float) -> Optional[float]:
        if pose is None:
            return None
        i = self.sel.pick(pose, names=("shoulder", "elbow", "wrist"))
        if not pose.visible(i["shoulder"], i["elbow"], i["wrist"], thr=VIS):
            return None
        a.side_used = self.sel.side
        sh, el, wr = pose.xy[i["shoulder"]], pose.xy[i["elbow"]], pose.xy[i["wrist"]]
        elbow_angle = angle_at(sh, el, wr)
        event = self.reps.update(elbow_angle, t)
        if event is not None and event.min_value <= self.COUNT_THR:
            self.count += 1
            if event.min_value > self.FULL_DEPTH:
                a.events.append(self.warn("partial", "Partial rep — lower the bar all the way to your chest"))
        moving = not self.reps.in_top
        forearm_tilt = abs(lean_from_vertical(el, wr))
        stacked = forearm_tilt <= self.FOREARM_TILT
        if moving and not stacked:
            a.issues.append(self.error(
                "forearm", "Forearms not vertical — keep wrists stacked directly over elbows",
                joints=(i["elbow"], i["wrist"])))
        a.guides.append(Guide("side", pt(el), (float(el[0]), float(wr[1])), ok=stacked or not moving))

        if pose.visible(i["hip"], thr=VIS):
            hip = pose.xy[i["hip"]]
            torso = dist(sh, hip)
            if torso > 1.0:
                axis = (hip - sh) / torso
                bar_pos = float(np.dot(wr - sh, axis)) / torso
                if moving and elbow_angle < 110:
                    if bar_pos < self.BAR_NECK:
                        a.issues.append(self.error(
                            "bar_high", "Bar too close to your neck — lower it to your lower chest",
                            joints=(i["wrist"], i["shoulder"])))
                    elif bar_pos > self.BAR_BELLY:
                        a.issues.append(self.warn(
                            "bar_low", "Bar too low on your torso — touch the lower chest",
                            joints=(i["wrist"],)))
                if not moving:
                    self.hip_ref.add(hip[1])
                    if abs(bar_pos) > self.LOCKOUT_OFF:
                        a.issues.append(self.warn(
                            "lockout", "Finish with the bar over your shoulders", joints=(i["wrist"], i["shoulder"])))
                ref = self.hip_ref.value
                if ref is not None and moving and (ref - float(hip[1])) / torso > self.HIP_LIFT:
                    a.issues.append(self.error(
                        "hips_up", "Hips lifting off the bench — keep your glutes down", joints=(i["hip"],)))
        a.angle_labels.append(("side", i["elbow"], f"{elbow_angle:.0f}"))
        a.metrics = [("Elbow", f"{elbow_angle:.0f}°"), ("Forearm off vertical", f"{forearm_tilt:.0f}°")]
        a.phase = self.phase_names[self.reps.phase]
        return elbow_angle

    # ------------------------------------------------------------------ front
    def _front(self, pose, a: Analysis, side_elbow: Optional[float]) -> None:
        if pose is None or not pose.visible(L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST, thr=VIS):
            return
        xy = pose.xy
        sw = dist(xy[L_SHOULDER], xy[R_SHOULDER])
        if sw < 1.0:
            return
        if abs(tilt_from_horizontal(xy[L_WRIST], xy[R_WRIST])) > self.BAR_TILT:
            a.issues.append(self.error(
                "bar_tilt", "Bar is tilting — press evenly with both arms", view="front",
                joints=(L_WRIST, R_WRIST)))
        moving = side_elbow is None or not self.reps.in_top
        unstacked = []
        for idx in (LEFT, RIGHT):
            el, wr = xy[idx["elbow"]], xy[idx["wrist"]]
            ok = abs(float(wr[0] - el[0])) / sw <= self.STACK
            a.guides.append(Guide("front", pt(el), (float(el[0]), float(wr[1])), ok=ok or not moving))
            if moving and not ok:
                unstacked += [idx["elbow"], idx["wrist"]]
        if unstacked:
            a.issues.append(self.warn(
                "grip", "Wrists not over elbows — adjust your grip width", view="front", joints=unstacked))
        if pose.world is not None:
            w = pose.world
            flares, elbows = [], []
            for idx in (LEFT, RIGHT):
                flares.append(angle_at(w[idx["elbow"]], w[idx["shoulder"]], w[idx["hip"]]))
                elbows.append(angle_at(w[idx["shoulder"]], w[idx["elbow"]], w[idx["wrist"]]))
            near_bottom = (side_elbow if side_elbow is not None else min(elbows)) < 115
            if near_bottom and min(flares) > self.FLARE:
                a.issues.append(self.warn(
                    "flare", "Elbows flared wide — tuck them to roughly 45–70° from your sides",
                    view="front", joints=(L_ELBOW, R_ELBOW)))

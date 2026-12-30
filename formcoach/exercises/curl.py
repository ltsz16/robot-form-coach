"""Standing dumbbell curl. Reps are counted on the arm nearest the side camera."""
from __future__ import annotations

import math
from typing import Optional

from ..geometry import angle_at, lean_from_vertical
from ..landmarks import LEFT, RIGHT, L_SHOULDER, R_SHOULDER, PoseFrame
from ..reps import RepCounter
from .base import VIS, Analysis, Baseline, ExerciseAnalyzer, Guide, SideSelector, compute_front, pt


class DumbbellCurl(ExerciseAnalyzer):
    key = "dumbbell_curl"
    name = "Dumbbell Curl"
    cues = ("Elbows pinned to your sides", "No swinging — torso stays still",
            "Full range: arm straight at the bottom, squeeze at the top", "Shoulders down, wrists neutral")
    camera_tip = "Stand side-on to the side camera with the working arm nearest it; face the front camera."
    phase_names = {"top": "Arms extended", "down": "Curling up", "up": "Lowering"}
    side_needs = ("shoulder", "elbow", "wrist", "hip")
    front_needs = ("shoulder", "elbow", "wrist", "hip")

    TOP_THR, LEAVE_THR, COUNT_THR = 140.0, 120.0, 95.0
    FULL_FLEX = 60.0         # elbow angle expected at the top of the curl
    FULL_EXTEND = 152.0      # elbow angle expected at the bottom
    ELBOW_DRIFT = 30.0       # upper arm away from the torso line (deg)
    SWING = 12.0             # torso lean change from standing baseline (deg)
    ELBOW_OUT = 0.40         # elbows outside shoulders / shoulder width (front)
    SHRUG = 0.78             # ear-shoulder height vs baseline (front)
    SIDE_LEAN = 8.0          # deg (front)

    def reset(self) -> None:
        self.count = 0
        self.sel = SideSelector()
        self.reps = RepCounter(self.TOP_THR, self.LEAVE_THR)
        self.lean_ref = Baseline()
        self.shrug_ref = Baseline()

    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float) -> Analysis:
        a = Analysis()
        if not self._side(side, a, t):
            a.status = "Side camera: show your shoulder, elbow, wrist and hip (needed for rep counting)"
        self._front(front, a)
        a.reps = self.count
        return a

    def _side(self, pose, a: Analysis, t: float) -> bool:
        if pose is None:
            return False
        i = self.sel.pick(pose, names=("shoulder", "elbow", "wrist", "hip"))
        if not pose.visible(i["shoulder"], i["elbow"], i["wrist"], i["hip"], thr=VIS):
            return False
        a.side_used = self.sel.side
        sh, el, wr, hip = (pose.xy[i[k]] for k in ("shoulder", "elbow", "wrist", "hip"))
        elbow_angle = angle_at(sh, el, wr)
        upper_arm = angle_at(el, sh, hip)
        lean = lean_from_vertical(hip, sh)

        event = self.reps.update(elbow_angle, t)
        if event is not None and event.min_value <= self.COUNT_THR:
            self.count += 1
            if event.min_value > self.FULL_FLEX:
                a.events.append(self.warn("short_top", "Curl all the way up and squeeze at the top"))
            elif math.isfinite(event.top_peak) and event.top_peak < self.FULL_EXTEND:
                a.events.append(self.warn("short_bottom", "Lower all the way — straighten your arm at the bottom"))

        drifting = upper_arm > self.ELBOW_DRIFT
        if drifting:
            a.issues.append(self.error(
                "elbow_drift", "Elbow drifting — keep it pinned to your side", joints=(i["elbow"], i["shoulder"])))
        if self.reps.in_top:
            self.lean_ref.add(lean)
        ref = self.lean_ref.value
        if ref is not None and abs(lean - ref) > self.SWING:
            a.issues.append(self.error(
                "swing", "Swinging your body — stand tall and use less weight if needed",
                joints=(i["shoulder"], i["hip"])))
        a.guides.append(Guide("side", pt(sh), pt(hip), ok=not drifting))
        a.angle_labels.append(("side", i["elbow"], f"{elbow_angle:.0f}"))
        a.metrics = [("Elbow", f"{elbow_angle:.0f}°"), ("Upper-arm drift", f"{upper_arm:.0f}°")]
        a.phase = self.phase_names[self.reps.phase]
        return True

    def _front(self, pose, a: Analysis) -> None:
        f = compute_front(pose)
        if f is None:
            return
        flared = [idx["elbow"] for name, idx in (("left", LEFT), ("right", RIGHT))
                  if f.elbow_out.get(name) is not None and f.elbow_out[name] > self.ELBOW_OUT]
        if flared:
            a.issues.append(self.warn(
                "elbows_out", "Elbows flaring out — tuck them in against your ribs", view="front",
                joints=flared))
        if f.shrug is not None:
            if self.reps.in_top:
                self.shrug_ref.add(f.shrug)
            ref = self.shrug_ref.value
            if ref and f.shrug < self.SHRUG * ref:
                a.issues.append(self.warn(
                    "shrug", "Shoulders shrugging — keep them down and back", view="front",
                    joints=(L_SHOULDER, R_SHOULDER)))
        if f.lateral_lean > self.SIDE_LEAN:
            a.issues.append(self.warn(
                "side_lean", "Leaning sideways — stay square and upright", view="front",
                joints=(L_SHOULDER, R_SHOULDER)))

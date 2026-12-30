"""Barbell back squat."""
from __future__ import annotations

from ..reps import RepEvent
from .base import Analysis, SideMetrics
from .lower_body import LowerBodyLift


class Squat(LowerBodyLift):
    key = "squat"
    name = "Squat"
    cues = ("Bar stays over mid-foot", "Hip crease to at least knee level",
            "Knees track out over the toes", "Chest up, back straight", "Whole foot planted — heels down")
    camera_tip = "Side camera at hip height, 2.5–3.5 m away. Front camera facing you, feet in frame."
    phase_names = {"top": "Standing", "down": "Descending", "up": "Driving up"}

    signal = "knee_angle"
    top_thr = 160.0
    leave_thr = 140.0
    count_thr = 115.0

    MAX_LEAN = 60.0        # torso forward lean (deg)
    DEPTH = -0.04          # hip_drop needed for "parallel" (hip joint ~ level with knee joint)
    HEEL_LIFT = 0.035      # heel rise over standing baseline, fraction of leg length
    BALANCE = 0.22         # shoulders ahead/behind mid-foot, fraction of leg length

    def plumb_ok(self, m: SideMetrics) -> bool:
        return m.shoulder_off is None or abs(m.shoulder_off) <= self.BALANCE

    def side_rules(self, m: SideMetrics, a: Analysis) -> None:
        i = m.idx
        if self.reps.in_top:
            return
        if m.lean > self.MAX_LEAN:
            a.issues.append(self.error(
                "lean", "Chest dropping — keep your torso more upright", joints=(i["shoulder"], i["hip"])))
        ref = self.heel_ref.value
        if ref is not None and m.heel_rise is not None and m.heel_rise - ref > self.HEEL_LIFT:
            a.issues.append(self.error(
                "heels", "Heels lifting — keep your whole foot on the floor", joints=(i["heel"], i["ankle"])))
        if m.shoulder_off is not None and abs(m.shoulder_off) > self.BALANCE:
            where = "toes" if m.shoulder_off > 0 else "heels"
            a.issues.append(self.warn(
                "balance", f"Weight shifting to your {where} — keep the bar over mid-foot",
                joints=(i["shoulder"],)))

    def on_counted_rep(self, event: RepEvent, a: Analysis) -> None:
        if self.max_hip_drop < self.DEPTH:
            a.events.append(self.warn("depth", "Squat deeper — hip crease to at least knee level"))

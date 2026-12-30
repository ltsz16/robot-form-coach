"""Conventional barbell deadlift and trap (hex) bar deadlift."""
from __future__ import annotations

from .base import Analysis, SideMetrics
from .lower_body import LowerBodyLift


class Deadlift(LowerBodyLift):
    key = "deadlift"
    name = "Deadlift"
    cues = ("Bar over mid-foot, close to the shins", "Flat back, chest up, lats tight",
            "Hips and shoulders rise together", "Stand tall at lockout — no lean-back",
            "Knees track over the toes")
    camera_tip = "Side camera level with your hips, 2.5–3.5 m away, whole body and feet in frame."
    phase_names = {"top": "Lockout", "down": "Lowering / setup", "up": "Pulling"}

    signal = "hip_angle"
    top_thr = 165.0
    leave_thr = 145.0
    count_thr = 120.0

    BAR_DRIFT = 0.12       # wrists ahead of mid-foot, fraction of leg length (~10 cm)
    LEAN_BACK = -10.0      # torso angle at lockout (deg, negative = leaning back)
    HIPS_LOW = -0.05       # hip_drop above this = hips at/below knee height
    MAX_LEAN: float | None = None
    bar_word = "Bar"

    def plumb_ok(self, m: SideMetrics) -> bool:
        return m.wrist_off is None or m.wrist_off <= self.BAR_DRIFT

    def side_rules(self, m: SideMetrics, a: Analysis) -> None:
        i = m.idx
        moving = not self.reps.in_top
        if (moving and m.wrist_off is not None and m.wrist[1] > m.hip[1]
                and m.wrist_off > self.BAR_DRIFT):
            a.issues.append(self.error(
                "bar_drift", f"{self.bar_word} drifting forward — keep it over mid-foot, close to your body",
                joints=(i["wrist"], i["elbow"])))
        if self.reps.in_top and m.lean < self.LEAN_BACK:
            a.issues.append(self.warn(
                "lean_back", "Leaning back at lockout — finish standing tall, glutes tight",
                joints=(i["shoulder"], i["hip"])))
        if moving and m.hip_drop > self.HIPS_LOW:
            a.issues.append(self.warn(
                "hips_low", "Hips too low — this is a hinge, not a squat. Raise hips, push them back",
                joints=(i["hip"], i["knee"])))
        if self.MAX_LEAN is not None and moving and m.lean > self.MAX_LEAN:
            a.issues.append(self.warn(
                "chest_down", "Chest up — you're tipping too far forward",
                joints=(i["shoulder"], i["hip"])))


class TrapBarDeadlift(Deadlift):
    key = "trap_bar_deadlift"
    name = "Trap Bar Deadlift"
    cues = ("Stand centred — handles over mid-foot", "Shoulders over the feet, chest up",
            "Back straight, brace before you pull", "Push the floor away; hips and chest rise together",
            "Knees track over the toes")
    BAR_DRIFT = 0.15
    HIPS_LOW = 0.0         # more knee bend is normal with a trap bar
    MAX_LEAN = 65.0        # the trap bar allows a more upright torso
    bar_word = "Handles"

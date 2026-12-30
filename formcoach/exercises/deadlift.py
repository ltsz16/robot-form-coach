"""Conventional barbell deadlift and trap (hex) bar deadlift."""
from __future__ import annotations

from collections import deque

from ..reps import RepEvent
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

    # --- "was there a bar in the hands?" gate for rep counting
    GRIP_HEIGHT = 0.45     # wrists must get this low: height above the ankle / leg length (~knee level)
    GRIP_ELBOW = 145.0     # arms count as holding the bar when at least this straight (deg)
    GRIP_FRACTION = 0.8    # share of the upper pull that must be done with straight arms
    BOTTOM_BAND = 15.0     # hip angles within this of the deepest point are "the bottom" (deg)
    UPPER_PULL = 0.4       # judge the arms after this share of the way from bottom to lockout
    bar_word = "Bar"

    def plumb_ok(self, m: SideMetrics) -> bool:
        return m.wrist_off is None or m.wrist_off <= self.BAR_DRIFT

    def _reset_excursion(self) -> None:
        super()._reset_excursion()
        # (hip angle, wrist height, elbow angle) per frame; the last two are None when hidden
        self._grip_log: deque = deque(maxlen=3000)

    def is_real_rep(self, event: RepEvent) -> bool:
        """Reject bends without a bar: hands never got low, or arms bent while standing up.

        Plates often hide the hands. When the arm was hidden for most of a phase, that
        phase is not judged, so a real rep is never dropped just for being out of sight.
        """
        log = self._grip_log
        if not log:
            return True
        lowest = min(angle for angle, _, _ in log)

        bottom = [h for angle, h, _ in log if angle <= lowest + self.BOTTOM_BAND]
        heights = [h for h in bottom if h is not None]
        if len(heights) >= len(bottom) / 2 and min(heights) > self.GRIP_HEIGHT:
            return False

        # Only the final rise counts: time spent setting the grip at the floor is ignored.
        mark = lowest + self.UPPER_PULL * (self.top_thr - lowest)
        pull = []
        for angle, _, elbow in reversed(log):
            if angle < mark:
                break
            pull.append(elbow)
        elbows = [e for e in pull if e is not None]
        if elbows and len(elbows) >= len(pull) / 2:
            straight = sum(e >= self.GRIP_ELBOW for e in elbows)
            return straight / len(elbows) >= self.GRIP_FRACTION
        return True

    def side_rules(self, m: SideMetrics, a: Analysis) -> None:
        i = m.idx
        moving = not self.reps.in_top
        if moving:
            height = float(m.ankle[1] - m.wrist[1]) / m.scale if m.has_arm else None
            self._grip_log.append((m.hip_angle, height, m.elbow_angle))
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
    GRIP_HEIGHT = 0.55     # raised handles sit higher than a straight bar
    HIPS_LOW = 0.0         # more knee bend is normal with a trap bar
    MAX_LEAN = 65.0        # the trap bar allows a more upright torso
    bar_word = "Handles"

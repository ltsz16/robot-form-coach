"""Shared building blocks for the exercise analyzers.

Each analyzer receives the latest pose from the SIDE camera and the FRONT camera and
returns an `Analysis`: live issues, one-shot rep cues, rep count, guide lines and
angle labels for the overlay.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from statistics import median
from typing import Optional

import numpy as np

from ..feedback import Issue, Severity
from ..geometry import angle_at, dist, lean_from_vertical, sign, tilt_from_horizontal
from ..landmarks import (LEFT, RIGHT, NOSE, L_EAR, R_EAR, L_SHOULDER, R_SHOULDER, L_HIP,
                         R_HIP, L_ANKLE, R_ANKLE, L_WRIST, R_WRIST, PoseFrame)

VIS = 0.5  # minimum landmark visibility for a measurement to be trusted


# --------------------------------------------------------------------------- results
@dataclass
class Guide:
    """A reference line drawn on one camera view."""
    view: str
    p1: tuple
    p2: tuple
    ok: bool = True
    dashed: bool = True


@dataclass
class Analysis:
    issues: list = field(default_factory=list)        # continuous faults (debounced later)
    events: list = field(default_factory=list)        # one-shot cues (end of rep)
    reps: int = 0
    phase: str = ""
    status: str = ""                                  # camera / visibility hints
    metrics: list = field(default_factory=list)       # [(label, text)] for the sidebar
    guides: list = field(default_factory=list)
    angle_labels: list = field(default_factory=list)  # [(view, landmark_idx, text)]
    side_used: Optional[str] = None                   # 'left' / 'right' body side facing the side camera


# --------------------------------------------------------------------------- helpers
class Baseline:
    """Rolling median of a measurement taken in a known-good reference position."""

    def __init__(self, maxlen: int = 60, min_n: int = 8):
        self._d = deque(maxlen=maxlen)
        self._min_n = min_n

    def add(self, v: float) -> None:
        self._d.append(float(v))

    @property
    def value(self) -> Optional[float]:
        return median(self._d) if len(self._d) >= self._min_n else None


class SideSelector:
    """Chooses which body side faces the side camera, and which way the lifter faces."""

    def __init__(self):
        self.side: Optional[str] = None
        self._fwd = 0.0

    def pick(self, pose: PoseFrame, names=("shoulder", "hip", "knee", "ankle")) -> dict:
        l = float(np.mean([pose.vis[LEFT[n]] for n in names]))
        r = float(np.mean([pose.vis[RIGHT[n]] for n in names]))
        if self.side is None:
            self.side = "left" if l >= r else "right"
        elif self.side == "left" and r > l + 0.15:
            self.side = "right"
        elif self.side == "right" and l > r + 0.15:
            self.side = "left"
        return LEFT if self.side == "left" else RIGHT

    def forward(self, pose: PoseFrame, idx: dict) -> int:
        """+1 if the lifter faces image-right, -1 if image-left."""
        raw = 0
        if pose.visible(idx["toe"], idx["heel"]):
            raw = sign(pose.xy[idx["toe"]][0] - pose.xy[idx["heel"]][0])
        elif pose.visible(NOSE, idx["ear"]):
            raw = sign(pose.xy[NOSE][0] - pose.xy[idx["ear"]][0])
        self._fwd = raw if self._fwd == 0 else 0.9 * self._fwd + 0.1 * raw
        return 1 if self._fwd >= 0 else -1


# --------------------------------------------------------------------------- side view
@dataclass
class SideMetrics:
    side: str
    idx: dict
    fwd: int
    shoulder: np.ndarray
    hip: np.ndarray
    knee: np.ndarray
    ankle: np.ndarray
    knee_angle: float       # hip-knee-ankle, 180 = straight leg
    hip_angle: float        # shoulder-hip-knee, 180 = standing tall
    lean: float             # torso forward lean from vertical (deg), negative = leaning back
    shin: float             # shin forward lean from vertical (deg)
    torso_len: float        # shoulder-hip distance (px)
    scale: float            # thigh + shin length (px), used to normalise distances
    hip_drop: float         # (hip.y - knee.y) / scale; >= 0 means hip at/below knee level
    has_arm: bool = False
    elbow: Optional[np.ndarray] = None
    wrist: Optional[np.ndarray] = None
    elbow_angle: Optional[float] = None
    has_foot: bool = False
    midfoot_x: Optional[float] = None
    foot_y: Optional[float] = None
    heel_rise: Optional[float] = None    # (toe.y - heel.y) / scale; grows when the heel lifts
    wrist_off: Optional[float] = None    # wrist ahead (+) / behind (-) of mid-foot, / scale
    shoulder_off: Optional[float] = None


def compute_side(pose: Optional[PoseFrame], sel: SideSelector) -> Optional[SideMetrics]:
    if pose is None:
        return None
    idx = sel.pick(pose)
    if not pose.visible(idx["shoulder"], idx["hip"], idx["knee"], idx["ankle"], thr=VIS):
        return None
    fwd = sel.forward(pose, idx)
    sh, hip, knee, ankle = (pose.xy[idx[k]] for k in ("shoulder", "hip", "knee", "ankle"))
    scale = dist(hip, knee) + dist(knee, ankle)
    if scale < 1.0:
        return None
    m = SideMetrics(
        side=sel.side, idx=idx, fwd=fwd, shoulder=sh, hip=hip, knee=knee, ankle=ankle,
        knee_angle=angle_at(hip, knee, ankle), hip_angle=angle_at(sh, hip, knee),
        lean=lean_from_vertical(hip, sh, fwd), shin=lean_from_vertical(ankle, knee, fwd),
        torso_len=dist(sh, hip), scale=scale, hip_drop=float(hip[1] - knee[1]) / scale,
    )
    if pose.visible(idx["heel"], idx["toe"], thr=VIS):
        heel, toe = pose.xy[idx["heel"]], pose.xy[idx["toe"]]
        m.has_foot = True
        m.midfoot_x = float(heel[0] + toe[0]) / 2.0
        m.foot_y = float(max(heel[1], toe[1]))
        m.heel_rise = float(toe[1] - heel[1]) / scale
        m.shoulder_off = (float(sh[0]) - m.midfoot_x) * fwd / scale
    if pose.visible(idx["elbow"], idx["wrist"], thr=VIS):
        m.has_arm = True
        m.elbow, m.wrist = pose.xy[idx["elbow"]], pose.xy[idx["wrist"]]
        m.elbow_angle = angle_at(sh, m.elbow, m.wrist)
        if m.has_foot:
            m.wrist_off = (float(m.wrist[0]) - m.midfoot_x) * fwd / scale
    return m


# --------------------------------------------------------------------------- front view
@dataclass
class FrontMetrics:
    sw: float                      # shoulder width (px)
    shoulder_tilt: float           # deg from level
    lateral_lean: float            # trunk side-lean from vertical (deg)
    legs_ok: bool = False
    arms_ok: bool = False
    valgus: dict = field(default_factory=dict)     # side -> knee deviation inside hip-ankle line / leg length
    hip_shift: Optional[float] = None              # mid-hip offset from mid-ankle / shoulder width
    wrist_tilt: Optional[float] = None
    elbow_out: dict = field(default_factory=dict)  # side -> elbow distance outside shoulder / shoulder width
    shrug: Optional[float] = None                  # ear-to-shoulder height / shoulder width


def compute_front(pose: Optional[PoseFrame]) -> Optional[FrontMetrics]:
    if pose is None or not pose.visible(L_SHOULDER, R_SHOULDER, L_HIP, R_HIP, thr=VIS):
        return None
    xy = pose.xy
    ls, rs, lh, rh = xy[L_SHOULDER], xy[R_SHOULDER], xy[L_HIP], xy[R_HIP]
    sw = dist(ls, rs)
    if sw < 1.0:
        return None
    mid_sh, mid_hip = (ls + rs) / 2, (lh + rh) / 2
    f = FrontMetrics(sw=sw, shoulder_tilt=abs(tilt_from_horizontal(ls, rs)),
                     lateral_lean=abs(lean_from_vertical(mid_hip, mid_sh)))
    if pose.visible(LEFT["knee"], RIGHT["knee"], L_ANKLE, R_ANKLE, thr=VIS):
        f.legs_ok = True
        for name, idx, other_hip in (("left", LEFT, rh), ("right", RIGHT, lh)):
            hip, knee, ankle = xy[idx["hip"]], xy[idx["knee"]], xy[idx["ankle"]]
            leg = dist(hip, ankle)
            dy = float(ankle[1] - hip[1])
            if leg < 1.0 or abs(dy) < 1.0:
                continue
            tt = float(knee[1] - hip[1]) / dy
            x_line = float(hip[0]) + tt * float(ankle[0] - hip[0])
            medial = sign(float(other_hip[0] - hip[0])) or 1
            f.valgus[name] = (float(knee[0]) - x_line) * medial / leg
        f.hip_shift = float(mid_hip[0] - (xy[L_ANKLE][0] + xy[R_ANKLE][0]) / 2) / sw
    if pose.visible(LEFT["elbow"], RIGHT["elbow"], L_WRIST, R_WRIST, thr=VIS):
        f.arms_ok = True
        f.wrist_tilt = abs(tilt_from_horizontal(xy[L_WRIST], xy[R_WRIST]))
        cx = float(mid_sh[0])
        for name, idx in (("left", LEFT), ("right", RIGHT)):
            s, e = xy[idx["shoulder"]], xy[idx["elbow"]]
            outward = sign(float(s[0]) - cx) or 1
            f.elbow_out[name] = (float(e[0]) - float(s[0])) * outward / sw
    if pose.visible(L_EAR, R_EAR, thr=VIS):
        f.shrug = float(mid_sh[1] - (xy[L_EAR][1] + xy[R_EAR][1]) / 2) / sw
    return f


BODY_PARTS = {"shoulder": "shoulders", "elbow": "elbows", "wrist": "hands", "hip": "hips",
              "knee": "knees", "ankle": "feet", "heel": "feet", "toe": "feet"}


def framing_problem(pose: Optional[PoseFrame], view: str, needs: tuple, sides: tuple) -> str:
    """Why this camera can't judge the lift yet, or '' when everything it needs is in view."""
    cam = f"{view.title()} camera"
    if pose is None:
        return f"{cam} can't see you — step into view"

    def parts(bad) -> str:
        names = list(dict.fromkeys(BODY_PARTS[n] for n in needs if any(bad(n, s) for s in sides)))
        return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)

    cut = parts(lambda n, s: not pose.in_frame(s[n]))
    if cut:
        return f"{cam}: your {cut} are out of the picture — move back or adjust the camera"
    # Heels and toes are left out here: plates routinely hide them in a deadlift.
    hidden = parts(lambda n, s: n not in ("heel", "toe") and pose.vis[s[n]] < VIS)
    return f"{cam} can't see your {hidden} clearly" if hidden else ""


def pt(p) -> tuple:
    return (float(p[0]), float(p[1]))


# --------------------------------------------------------------------------- base class
class ExerciseAnalyzer:
    key = ""
    name = ""
    cues: tuple = ()          # coaching points shown in the sidebar
    camera_tip = ""           # how to place the cameras for this lift
    phase_names = {"top": "Top", "down": "Lowering", "up": "Lifting"}
    # joints that must be in the picture before the app may say anything about form
    side_needs = ("shoulder", "hip", "knee", "ankle", "heel", "toe")
    front_needs = ("shoulder", "hip", "knee", "ankle")

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.count = 0

    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float) -> Analysis:
        raise NotImplementedError

    @property
    def in_rep(self) -> bool:
        """True once the lifter has left the start position."""
        return self.reps.seen_top and not self.reps.in_top

    def framing(self, side: Optional[PoseFrame], front: Optional[PoseFrame]) -> dict:
        """{view: problem text} for both cameras; '' means that view is good to go."""
        near = LEFT if self.sel.side != "right" else RIGHT
        return {"side": framing_problem(side, "side", self.side_needs, (near,)),
                "front": framing_problem(front, "front", self.front_needs, (LEFT, RIGHT))}

    # convenience constructors
    @staticmethod
    def error(code, message, view="side", joints=()) -> Issue:
        return Issue(code, message, Severity.ERROR, view, tuple(joints))

    @staticmethod
    def warn(code, message, view="side", joints=()) -> Issue:
        return Issue(code, message, Severity.WARNING, view, tuple(joints))

    @staticmethod
    def info(code, message, view="side", joints=()) -> Issue:
        return Issue(code, message, Severity.INFO, view, tuple(joints))

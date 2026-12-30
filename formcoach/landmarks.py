"""Landmark indices (MediaPipe BlazePose, 33 points) and the PoseFrame container."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

NOSE = 0
L_EAR, R_EAR = 7, 8
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28
L_HEEL, R_HEEL = 29, 30
L_TOE, R_TOE = 31, 32
NUM_LANDMARKS = 33

LEFT = dict(ear=L_EAR, shoulder=L_SHOULDER, elbow=L_ELBOW, wrist=L_WRIST, hip=L_HIP,
            knee=L_KNEE, ankle=L_ANKLE, heel=L_HEEL, toe=L_TOE)
RIGHT = dict(ear=R_EAR, shoulder=R_SHOULDER, elbow=R_ELBOW, wrist=R_WRIST, hip=R_HIP,
             knee=R_KNEE, ankle=R_ANKLE, heel=R_HEEL, toe=R_TOE)
SIDES = {"left": LEFT, "right": RIGHT}


def chain_segments(idx: dict) -> list[tuple[int, int]]:
    """Skeleton segments for one side of the body."""
    return [
        (idx["ear"], idx["shoulder"]), (idx["shoulder"], idx["hip"]),
        (idx["hip"], idx["knee"]), (idx["knee"], idx["ankle"]),
        (idx["ankle"], idx["heel"]), (idx["heel"], idx["toe"]), (idx["ankle"], idx["toe"]),
        (idx["shoulder"], idx["elbow"]), (idx["elbow"], idx["wrist"]),
    ]


FRONT_SEGMENTS = (
    [s for s in chain_segments(LEFT) if L_EAR not in s]
    + [s for s in chain_segments(RIGHT) if R_EAR not in s]
    + [(L_SHOULDER, R_SHOULDER), (L_HIP, R_HIP)]
)


@dataclass
class PoseFrame:
    """One detected pose.

    xy     (33, 2) pixel coordinates in the source frame (x right, y down)
    vis    (33,)   per-landmark visibility 0..1
    world  (33, 3) metric 3-D coordinates centred on the hips (may be None)
    """
    xy: np.ndarray
    vis: np.ndarray
    world: Optional[np.ndarray]
    width: int
    height: int
    t: float

    def in_frame(self, i: int, margin: float = 0.02) -> bool:
        """False when the model placed the joint outside the picture (i.e. guessed it)."""
        x, y = self.xy[i]
        mx, my = margin * self.width, margin * self.height
        return -mx <= x <= self.width + mx and -my <= y <= self.height + my

    def visible(self, *indices: int, thr: float = 0.5) -> bool:
        return all(self.vis[i] >= thr and self.in_frame(i) for i in indices)

    def p(self, i: int) -> np.ndarray:
        return self.xy[i]

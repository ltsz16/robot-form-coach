"""Stick-figure pose generators so the biomechanics rules can be tested without cameras."""
from __future__ import annotations

import math

import numpy as np

from formcoach.landmarks import LEFT, RIGHT, NOSE, NUM_LANDMARKS, PoseFrame

W, H, GROUND = 1280, 820, 760.0   # tall enough for raised hands to stay in the picture
SHIN, THIGH, TORSO, UPPER_ARM, FOREARM, NECK = 190.0, 200.0, 240.0, 130.0, 120.0, 70.0


def _vec(length, deg_from_up, fwd=1):
    r = math.radians(deg_from_up)
    return np.array([length * math.sin(r) * fwd, -length * math.cos(r)])  # image coords (y down)


def side_pose(t, *, shin=5.0, thigh=0.0, lean=3.0, elbow_flex=0.0, upper_arm=0.0, arm_fwd=0.0,
              torso_scale=1.0, heel_lift=0.0, fwd=1, near="left"):
    """Side view. Angles in degrees: shin forward lean, thigh backward lean (0 = vertical),
    torso forward lean, upper arm forward of hanging-down, elbow flexion (0 = straight)."""
    ankle = np.array([600.0, GROUND - 30])
    heel = np.array([ankle[0] - 45 * fwd, GROUND - heel_lift])
    toe = np.array([ankle[0] + 135 * fwd, GROUND])
    knee = ankle + _vec(SHIN, shin, fwd)
    hip = knee + _vec(THIGH, -thigh, fwd)
    shoulder = hip + _vec(TORSO * torso_scale, lean, fwd)
    ear = shoulder + _vec(NECK, lean * 0.6, fwd)
    nose = ear + np.array([35.0 * fwd, 5.0])
    elbow = shoulder + _vec(UPPER_ARM, 180 - upper_arm, fwd) + np.array([arm_fwd * fwd, 0])
    wrist = elbow + _vec(FOREARM, 180 - upper_arm - elbow_flex, fwd)
    xy = np.zeros((NUM_LANDMARKS, 2))
    vis = np.full(NUM_LANDMARKS, 0.2)
    pts = dict(ear=ear, shoulder=shoulder, elbow=elbow, wrist=wrist, hip=hip, knee=knee,
               ankle=ankle, heel=heel, toe=toe)
    near_idx, far_idx = (LEFT, RIGHT) if near == "left" else (RIGHT, LEFT)
    for k, p in pts.items():
        xy[near_idx[k]], vis[near_idx[k]] = p, 0.95
        xy[far_idx[k]] = p + 6
    xy[NOSE], vis[NOSE] = nose, 0.9
    return PoseFrame(xy=xy, vis=vis, world=None, width=W, height=H, t=t)


def front_pose(t, *, knee_in=0.0, squat=0.0, shoulder_drop=0.0, elbow_out=0.0):
    """Front view. knee_in: px each knee moves toward the midline; squat 0..1 lowers the hips."""
    cx = 640.0
    xy = np.zeros((NUM_LANDMARKS, 2))
    vis = np.full(NUM_LANDMARKS, 0.95)
    hip_y = 360 + 150 * squat
    for idx, s in ((LEFT, 1), (RIGHT, -1)):   # subject's left appears on image right
        xy[idx["shoulder"]] = (cx + 95 * s, hip_y - 230 + (shoulder_drop if s == 1 else 0))
        xy[idx["ear"]] = (cx + 40 * s, hip_y - 300)
        xy[idx["elbow"]] = (cx + (115 + elbow_out) * s, hip_y - 100)
        xy[idx["wrist"]] = (cx + (120 + elbow_out) * s, hip_y + 10)
        xy[idx["hip"]] = (cx + 60 * s, hip_y)
        xy[idx["ankle"]] = (cx + 110 * s, 630)
        xy[idx["knee"]] = (cx + (85 + 40 * squat - knee_in) * s, (hip_y + 630) / 2)
        xy[idx["heel"]] = (cx + 105 * s, 650)
        xy[idx["toe"]] = (cx + 130 * s, 655)
    xy[NOSE] = (cx, hip_y - 300)
    return PoseFrame(xy=xy, vis=vis, world=None, width=W, height=H, t=t)


def bench_side_pose(t, *, depth=0.0, forearm_tilt=0.0, bar_shift=0.0, hip_lift=0.0):
    """Lifter lying with head at image-left. depth 0 = lockout, 1 = bar on chest."""
    xy = np.zeros((NUM_LANDMARKS, 2))
    vis = np.full(NUM_LANDMARKS, 0.2)
    shoulder = np.array([450.0, 480.0])
    hip = np.array([690.0, 490.0 - hip_lift])
    knee, ankle = np.array([880.0, 430.0]), np.array([900.0, 620.0])
    elbow = shoulder + np.array([70.0 * depth + bar_shift, -120.0 + 150.0 * depth])
    r = math.radians(forearm_tilt)
    wrist = elbow + FOREARM * np.array([math.sin(r), -math.cos(r)])
    pts = dict(shoulder=shoulder, elbow=elbow, wrist=wrist, hip=hip, knee=knee, ankle=ankle,
               ear=shoulder + (-70, -10), heel=ankle + (-20, 30), toe=ankle + (40, 30))
    for k, p in pts.items():
        xy[LEFT[k]], vis[LEFT[k]] = p, 0.95
        xy[RIGHT[k]] = np.asarray(p, float) + 6
    return PoseFrame(xy=xy, vis=vis, world=None, width=W, height=H, t=t)


def ramp(n_down, n_up, hold=6):
    """0 -> 1 -> 0 profile with holds at both ends."""
    return ([0.0] * hold + list(np.linspace(0, 1, n_down)) + [1.0] * hold
            + list(np.linspace(1, 0, n_up)) + [0.0] * hold)

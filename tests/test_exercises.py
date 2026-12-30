"""Simulated good and bad reps through every analyzer."""
import numpy as np
import pytest

from formcoach.coach import Coach
from formcoach.feedback import Severity
from formcoach.geometry import angle_at, lean_from_vertical
from formcoach.landmarks import LEFT
from formcoach.reps import RepCounter
from synthetic import bench_side_pose, front_pose, ramp, side_pose

DT = 1 / 30


def run(key, side_fn=None, front_fn=None, reps=3, profile=None):
    """Drive a Coach with synthetic poses. Returns (rep count, {code: severity} ever shown)."""
    coach, seen, t = Coach(key), {}, 0.0
    profile = profile or ramp(30, 30)
    views = tuple(v for v, fn in (("side", side_fn), ("front", front_fn)) if fn)
    for _ in range(reps):
        for s in profile:
            t += DT
            state = coach.update(side_fn(t, s) if side_fn else None, front_fn(t, s) if front_fn else None, t, views)
            seen.update({i.code: i.severity for i in state.active})
    return state.analysis.reps, seen


def errors(seen):
    return {c for c, sev in seen.items() if sev == Severity.ERROR}


# ----------------------------------------------------------------- primitives
def test_geometry():
    assert angle_at((0, 0), (1, 0), (2, 0)) == pytest.approx(180)
    assert angle_at((0, 1), (0, 0), (1, 0)) == pytest.approx(90)
    assert lean_from_vertical((0, 100), (0, 0)) == pytest.approx(0)
    assert lean_from_vertical((0, 100), (100, 100), forward=1) == pytest.approx(90)
    assert lean_from_vertical((0, 100), (-50, 50), forward=-1) == pytest.approx(45)


def test_rep_counter_ignores_jitter():
    rc, events = RepCounter(160, 140), []
    for k, v in enumerate([170, 168, 172, 150, 171, 169] + list(np.linspace(170, 80, 20)) + list(np.linspace(80, 172, 20))):
        e = rc.update(v, k * DT)
        if e:
            events.append(e)
    assert len(events) == 1 and events[0].min_value == pytest.approx(80)


# ----------------------------------------------------------------- squat
def squat(t, s, **kw):
    return side_pose(t, shin=5 + 25 * s, thigh=95 * s, lean=3 + 37 * s, **kw)


def test_squat_good_reps_both_facing_directions():
    for fwd, near in ((1, "left"), (-1, "right")):
        n, seen = run("squat", lambda t, s: squat(t, s, fwd=fwd, near=near), lambda t, s: front_pose(t, squat=s))
        assert n == 3 and not seen, seen


def test_squat_shallow_gets_depth_cue():
    n, seen = run("squat", lambda t, s: side_pose(t, shin=5 + 20 * s, thigh=65 * s, lean=3 + 30 * s))
    assert n == 3 and "depth" in seen and not errors(seen)


def test_squat_faults():
    _, seen = run("squat", lambda t, s: side_pose(t, shin=5 + 25 * s, thigh=95 * s, lean=3 + 67 * s))
    assert "lean" in errors(seen)
    _, seen = run("squat", lambda t, s: squat(t, s, heel_lift=30 * s))
    assert "heels" in errors(seen)
    _, seen = run("squat", lambda t, s: squat(t, s, torso_scale=1 - 0.2 * s))
    assert "rounding" in errors(seen)
    _, seen = run("squat", squat, lambda t, s: front_pose(t, squat=s, knee_in=70 * s))
    assert "valgus" in errors(seen)
    _, seen = run("squat", squat, lambda t, s: front_pose(t, squat=s, shoulder_drop=35))
    assert seen.get("tilt") == Severity.WARNING


def test_squat_hips_rise_first():
    def bad(t, s):   # on the way up the knees straighten while the chest stays down
        up = t % (len(PROFILE) * DT) > (len(PROFILE) / 2) * DT
        lean = 40 + (14 if up and 0.3 < s < 1 else 0) if s > 0.3 else 3 + 37 * s / 0.3 * 1.0
        return side_pose(t, shin=5 + 25 * s, thigh=95 * s, lean=min(lean, 54))
    PROFILE = ramp(30, 30)
    _, seen = run("squat", bad, profile=PROFILE)
    assert "hips_first" in errors(seen)


# ----------------------------------------------------------------- deadlifts
def hinge(t, s, **kw):
    return side_pose(t, shin=5 + 7 * s, thigh=62 * s, lean=3 + 60 * s, **kw)


@pytest.mark.parametrize("key", ["deadlift", "trap_bar_deadlift"])
def test_deadlift_good(key):
    n, seen = run(key, hinge, lambda t, s: front_pose(t, squat=0.4 * s))
    assert n == 3 and not seen, seen


@pytest.mark.parametrize("key", ["deadlift", "trap_bar_deadlift"])
def test_deadlift_faults(key):
    _, seen = run(key, lambda t, s: hinge(t, s, arm_fwd=110 * s))
    assert "bar_drift" in errors(seen)
    _, seen = run(key, lambda t, s: hinge(t, s, torso_scale=1 - 0.2 * s))
    assert "rounding" in errors(seen)
    _, seen = run(key, hinge, lambda t, s: front_pose(t, squat=0.4 * s, knee_in=60 * s))
    assert "valgus" in errors(seen)
    _, seen = run(key, lambda t, s: side_pose(t, shin=5 + 7 * s, thigh=62 * s, lean=(3 + 60 * s) if s > 0 else -16))
    assert seen.get("lean_back") == Severity.WARNING


def test_conventional_deadlift_squatted_start():
    _, seen = run("deadlift", lambda t, s: side_pose(t, shin=5 + 25 * s, thigh=92 * s, lean=3 + 42 * s))
    assert seen.get("hips_low") == Severity.WARNING


BOTH = pytest.mark.parametrize("key", ["deadlift", "trap_bar_deadlift"])


@BOTH
def test_deadlift_ignores_bend_with_hands_high(key):
    n, _ = run(key, lambda t, s: hinge(t, s, elbow_flex=70))
    assert n == 0


@BOTH
def test_deadlift_ignores_standing_up_after_setting_bar_down(key):
    """Two real reps, then lower the bar and stand up bringing the hands to the hips."""
    coach, t, half = Coach(key), 0.0, 36
    for rep in range(3):
        for k, s in enumerate(ramp(30, 30)):
            t += DT
            letting_go = rep == 2 and k > half + 6
            state = coach.update(hinge(t, s, elbow_flex=80 * (1 - s) if letting_go else 0), None, t)
    assert state.analysis.reps == 2


@BOTH
def test_deadlift_counts_after_fidgeting_with_grip(key):
    """Bent arms while setting up at the floor must not cost the rep."""
    coach, t = Coach(key), 0.0
    frames = ([(s, 0) for s in np.linspace(0, 1, 30)] + [(1.0, 50)] * 90
              + [(s, 0) for s in np.linspace(1, 0, 30)] + [(0.0, 0)] * 6)
    for s, flex in [(0.0, 0)] * 6 + frames:
        t += DT
        state = coach.update(hinge(t, s, elbow_flex=flex), None, t)
    assert state.analysis.reps == 1


@BOTH
def test_deadlift_counts_when_plates_hide_hands(key):
    def hidden(t, s):
        pose = hinge(t, s, elbow_flex=70)      # would be rejected if it were visible
        pose.vis[LEFT["wrist"]] = 0.1
        return pose
    n, _ = run(key, hidden)
    assert n == 3


# ----------------------------------------------------------------- bench
def test_bench_good_and_faults():
    n, seen = run("bench_press", lambda t, s: bench_side_pose(t, depth=s))
    assert n == 3 and not seen, seen
    n, seen = run("bench_press", lambda t, s: bench_side_pose(t, depth=0.72 * s))
    assert n == 3 and "partial" in seen
    _, seen = run("bench_press", lambda t, s: bench_side_pose(t, depth=s, forearm_tilt=32 * s))
    assert "forearm" in errors(seen)
    _, seen = run("bench_press", lambda t, s: bench_side_pose(t, depth=s, bar_shift=-75 * s))
    assert "bar_high" in errors(seen)
    _, seen = run("bench_press", lambda t, s: bench_side_pose(t, depth=s, hip_lift=45 * s))
    assert "hips_up" in errors(seen)


# ----------------------------------------------------------------- curl
def curl(t, s, **kw):
    return side_pose(t, elbow_flex=8 + 130 * s, **kw)


def test_curl_good_and_faults():
    n, seen = run("dumbbell_curl", curl, lambda t, s: front_pose(t))
    assert n == 3 and not seen, seen
    n, seen = run("dumbbell_curl", lambda t, s: side_pose(t, elbow_flex=8 + 95 * s))
    assert n == 3 and "short_top" in seen
    _, seen = run("dumbbell_curl", lambda t, s: curl(t, s, upper_arm=45 * s))
    assert "elbow_drift" in errors(seen)
    _, seen = run("dumbbell_curl", lambda t, s: curl(t, s, lean=3 - 18 * s))
    assert "swing" in errors(seen)
    _, seen = run("dumbbell_curl", curl, lambda t, s: front_pose(t, elbow_out=70))
    assert seen.get("elbows_out") == Severity.WARNING


def test_no_side_camera_still_checks_front():
    n, seen = run("squat", None, lambda t, s: front_pose(t, squat=s, knee_in=70 * s))
    assert n == 0 and "valgus" in errors(seen)

"""The banner must not praise form it hasn't seen."""
import pytest

from formcoach.coach import Coach
from formcoach.exercises import EXERCISES
from formcoach.landmarks import LEFT, RIGHT
from synthetic import bench_side_pose, front_pose, ramp, side_pose

DT = 1 / 30
BOTH = ("side", "front")


def play(coach, frames, t=0.0, views=BOTH):
    """frames: iterable of (side_fn, front_fn) taking t. Returns (states, t)."""
    states = []
    for side_fn, front_fn in frames:
        t += DT
        states.append(coach.update(side_fn(t) if side_fn else None, front_fn(t) if front_fn else None, t, views))
    return states, t


def squat(s, **kw):
    return lambda t: side_pose(t, shin=5 + 25 * s, thigh=95 * s, lean=3 + 37 * s, **kw)


def front(s=0.0):
    return lambda t: front_pose(t, squat=s)


def shifted(fn, dx=0, dy=0):
    def f(t):
        pose = fn(t)
        pose.xy = pose.xy + (dx, dy)
        return pose
    return f


@pytest.mark.parametrize("key", list(EXERCISES))
def test_standing_still_is_ready_not_praised(key):
    side = (lambda t: bench_side_pose(t)) if key == "bench_press" else squat(0)
    states, _ = play(Coach(key), [(side, front())] * 60)
    assert not any(s.praise for s in states)
    assert states[-1].headline == "Ready — start when you are"


def test_nobody_in_view():
    states, _ = play(Coach("squat"), [(None, None)] * 30)
    assert states[-1].headline.startswith("Step into view") and not states[-1].praise


def test_feet_cut_off():
    states, _ = play(Coach("squat"), [(shifted(squat(0), dy=120), front())] * 30)
    assert "Side camera: your feet are out of the picture" in states[-1].headline
    states, _ = play(Coach("squat"), [(squat(0), shifted(front(), dy=250))] * 30)
    assert "Front camera: your feet are out of the picture" in states[-1].headline
    assert not states[-1].praise


def test_moving_while_cut_off_is_not_praised():
    frames = [(shifted(squat(s), dy=120), front(s)) for s in ramp(30, 30)]
    states, _ = play(Coach("squat"), frames)
    assert not any(s.praise for s in states)
    assert states[-1].analysis.reps == 0


def test_one_camera_missing_person():
    states, _ = play(Coach("squat"), [(squat(0), None)] * 30)
    assert states[-1].headline.startswith("Front camera can't see you")
    states, _ = play(Coach("squat"), [(squat(0), None)] * 30, views=("side",))
    assert states[-1].headline == "Ready — start when you are"
    states, _ = play(Coach("squat"), [(None, front())] * 30, views=("front",))
    assert states[-1].headline.startswith("Front camera only") and not states[-1].praise


def test_no_alert_before_the_lift_starts():
    """Walking in, or bending to adjust something, must not flash red."""
    knees_in = lambda t: front_pose(t, knee_in=70)
    bent = lambda t: side_pose(t, shin=20, thigh=30, lean=65)
    for frames in ([(None, knees_in)] * 30, [(bent, knees_in)] * 30):
        states, _ = play(Coach("squat"), frames)
        assert not any(s.active or s.flashing for s in states)


def test_clean_rep_is_praised_then_ready():
    coach = Coach("squat")
    states, t = play(coach, [(squat(s), front(s)) for s in ramp(30, 30)])
    texts = [s.headline for s in states]
    assert "Good form — keep going" in texts
    assert states[-1].analysis.reps == 1
    states, _ = play(coach, [(squat(0), front())] * 120, t)
    assert "Good rep — keep going" in [s.headline for s in states]
    assert states[-1].headline == "Ready for your next rep" and not states[-1].praise


def test_faulty_rep_is_not_called_good():
    coach = Coach("squat")
    bad = [(squat(s, torso_scale=1 - 0.2 * s), front(s)) for s in ramp(30, 30)]
    states, _ = play(coach, bad + [(squat(0), front())] * 120)
    assert states[-1].analysis.reps == 1
    assert "Good rep — keep going" not in [s.headline for s in states]


def test_single_dropped_frame_does_not_flicker():
    def blink(t):
        pose = squat(0)(t)
        for side in (LEFT, RIGHT):
            pose.vis[side["knee"]] = 0.1
        return pose
    states, _ = play(Coach("squat"), [(squat(0), front())] * 30 + [(blink, front())] * 3 + [(squat(0), front())] * 30)
    assert {s.headline for s in states} == {"Ready — start when you are"}

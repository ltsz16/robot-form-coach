"""The coaching engine: exercise analyzer + alert debouncing. No GUI dependencies."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .exercises import EXERCISES, Analysis, ExerciseAnalyzer
from .feedback import Issue, IssueTracker, Severity
from .landmarks import PoseFrame

STALE_AFTER = 0.5   # seconds after which a pose is considered out of date
SETTLE = 0.3        # seconds a new headline must hold before it is shown (stops flicker)
PRAISE_FOR = 3.0    # seconds a clean rep is acknowledged at the top


@dataclass
class CoachState:
    analysis: Analysis = field(default_factory=Analysis)
    active: list = field(default_factory=list)       # debounced issues, most severe first
    flashing: bool = False
    announce: list = field(default_factory=list)     # issues that just became active (for speech)
    rep_completed: bool = False
    headline: str = ""                               # banner text when there is no active issue
    praise: bool = False                             # True only when form was actually judged good

    @property
    def severity(self) -> Optional[Severity]:
        return self.active[0].severity if self.active else None


class Coach:
    def __init__(self, exercise_key: str = "deadlift"):
        self.tracker = IssueTracker()
        self.analyzer: ExerciseAnalyzer = EXERCISES[exercise_key]()
        self._reset_state()

    def _reset_state(self) -> None:
        self.state = CoachState()
        self._rep_clean = True
        self._last_clean_rep = float("-inf")
        self._shown = None        # (headline, praise) on screen
        self._pending = None      # (headline, praise) waiting to settle
        self._pending_since = 0.0

    def set_exercise(self, key: str) -> None:
        self.analyzer = EXERCISES[key]()
        self.tracker.reset()
        self._reset_state()

    def reset_reps(self) -> None:
        self.analyzer.reset()
        self.tracker.reset()
        self._reset_state()

    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float,
               views: tuple = ("side", "front")) -> CoachState:
        """`views` lists the cameras in use, so an unused one isn't reported as a problem."""
        if side is not None and t - side.t > STALE_AFTER:
            side = None
        if front is not None and t - front.t > STALE_AFTER:
            front = None
        prev_reps = self.state.analysis.reps
        analysis = self.analyzer.update(side, front, t)
        # Nothing is judged until the lifter has been seen in the start position, so walking
        # in or bending to adjust something can't raise an alert. (Front-only can't tell.)
        started = self.analyzer.reps.seen_top or "side" not in views
        self.tracker.update(analysis.issues if started else [], t)
        for event in analysis.events:
            self.tracker.push_event(event, t)
        active = self.tracker.active()
        rep_completed = analysis.reps > prev_reps
        if active:
            self._rep_clean = False
        if rep_completed and self._rep_clean:
            self._last_clean_rep = t
        if not self.analyzer.in_rep and not active:
            self._rep_clean = True
        headline, praise = self._settle(self._headline(side, front, analysis, t, views), t)
        self.state = CoachState(
            analysis=analysis,
            active=active,
            flashing=self.tracker.flashing,
            announce=self.tracker.new_announcements(),
            rep_completed=rep_completed,
            headline=headline,
            praise=praise,
        )
        return self.state

    def _headline(self, side, front, analysis: Analysis, t: float, views: tuple) -> tuple[str, bool]:
        """(text, praise). Praise needs a lift in progress that the cameras can really see."""
        if side is None and front is None:
            return "Step into view of the cameras", False
        problems = self.analyzer.framing(side, front)
        side_problem = problems["side"] or analysis.status
        front_problem = problems["front"] if "front" in views else ""
        if "side" not in views:
            return front_problem or "Front camera only — add a side camera to count reps and judge the lift", False
        if side_problem:
            return side_problem, False
        if self.analyzer.in_rep:
            return (f"Good form from the side\n{front_problem}" if front_problem
                    else "Good form — keep going"), True
        if front_problem:
            return front_problem, False
        if t - self._last_clean_rep <= PRAISE_FOR:
            return "Good rep — keep going", True
        return ("Ready for your next rep" if analysis.reps else "Ready — start when you are"), False

    def _settle(self, new: tuple, t: float) -> tuple:
        if self._shown is None or new == self._shown:
            self._shown, self._pending = new, None
        elif new != self._pending:
            self._pending, self._pending_since = new, t
        elif t - self._pending_since >= SETTLE:
            self._shown, self._pending = new, None
        return self._shown

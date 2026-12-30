"""The coaching engine: exercise analyzer + alert debouncing. No GUI dependencies."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .exercises import EXERCISES, Analysis, ExerciseAnalyzer
from .feedback import Issue, IssueTracker, Severity
from .landmarks import PoseFrame

STALE_AFTER = 0.5   # seconds after which a pose is considered out of date


@dataclass
class CoachState:
    analysis: Analysis = field(default_factory=Analysis)
    active: list = field(default_factory=list)       # debounced issues, most severe first
    flashing: bool = False
    announce: list = field(default_factory=list)     # issues that just became active (for speech)
    rep_completed: bool = False

    @property
    def severity(self) -> Optional[Severity]:
        return self.active[0].severity if self.active else None


class Coach:
    def __init__(self, exercise_key: str = "deadlift"):
        self.tracker = IssueTracker()
        self.analyzer: ExerciseAnalyzer = EXERCISES[exercise_key]()
        self.state = CoachState()

    def set_exercise(self, key: str) -> None:
        self.analyzer = EXERCISES[key]()
        self.tracker.reset()
        self.state = CoachState()

    def reset_reps(self) -> None:
        self.analyzer.reset()
        self.tracker.reset()
        self.state = CoachState()

    def update(self, side: Optional[PoseFrame], front: Optional[PoseFrame], t: float) -> CoachState:
        if side is not None and t - side.t > STALE_AFTER:
            side = None
        if front is not None and t - front.t > STALE_AFTER:
            front = None
        prev_reps = self.state.analysis.reps
        analysis = self.analyzer.update(side, front, t)
        self.tracker.update(analysis.issues, t)
        for event in analysis.events:
            self.tracker.push_event(event, t)
        self.state = CoachState(
            analysis=analysis,
            active=self.tracker.active(),
            flashing=self.tracker.flashing,
            announce=self.tracker.new_announcements(),
            rep_completed=analysis.reps > prev_reps,
        )
        return self.state

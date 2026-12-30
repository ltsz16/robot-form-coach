"""Issues raised by the analyzers and the debouncing that turns them into alerts."""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Severity(IntEnum):
    INFO = 0
    WARNING = 1   # amber banner
    ERROR = 2     # red flash


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    severity: Severity = Severity.ERROR
    view: str = "side"            # which camera saw it: 'side' or 'front'
    joints: tuple = ()            # landmark indices to highlight in that view


class IssueTracker:
    """Debounces per-frame issues so the screen doesn't flicker on pose noise.

    An issue must persist for `on_delay` seconds before it is shown, and stays on
    screen for `hold` seconds after it clears so it can actually be read.
    """

    def __init__(self, on_delay: float = 0.25, hold: float = 1.5, gap: float = 0.15):
        self.on_delay, self.hold, self.gap = on_delay, hold, gap
        self.reset()

    def reset(self) -> None:
        self._streak: dict[str, tuple[float, float]] = {}   # code -> (first_seen, last_seen)
        self._active: dict[str, tuple[Issue, float]] = {}   # code -> (issue, expires_at)
        self._announced: set[str] = set()

    def update(self, issues: list[Issue], t: float) -> list[Issue]:
        present = set()
        for issue in issues:
            present.add(issue.code)
            first, last = self._streak.get(issue.code, (t, t))
            if t - last > self.gap:
                first = t
            self._streak[issue.code] = (first, t)
            if t - first >= self.on_delay:
                self._active[issue.code] = (issue, t + self.hold)
        for code in [c for c, (_, last) in self._streak.items() if t - last > self.gap]:
            del self._streak[code]
        for code in [c for c, (_, exp) in self._active.items() if exp < t]:
            del self._active[code]
            self._announced.discard(code)
        return self.active()

    def push_event(self, issue: Issue, t: float, duration: float = 3.5) -> None:
        """Show a one-shot cue (e.g. end-of-rep feedback) immediately."""
        self._active[issue.code] = (issue, t + duration)
        self._announced.discard(issue.code)

    def active(self) -> list[Issue]:
        return sorted((i for i, _ in self._active.values()),
                      key=lambda i: (-int(i.severity), i.code))

    def new_announcements(self) -> list[Issue]:
        """Active issues that have not been announced (spoken) yet."""
        fresh = [i for i in self.active() if i.code not in self._announced]
        self._announced.update(i.code for i in fresh)
        return fresh

    @property
    def flashing(self) -> bool:
        return any(i.severity == Severity.ERROR for i, _ in self._active.values())

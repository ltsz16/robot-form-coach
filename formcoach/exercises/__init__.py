"""Exercise registry. To add a lift: subclass ExerciseAnalyzer and list it here."""
from .base import Analysis, ExerciseAnalyzer
from .bench import BenchPress
from .curl import DumbbellCurl
from .deadlift import Deadlift, TrapBarDeadlift
from .squat import Squat

EXERCISES: dict[str, type[ExerciseAnalyzer]] = {
    cls.key: cls for cls in (Deadlift, TrapBarDeadlift, Squat, BenchPress, DumbbellCurl)
}

__all__ = ["EXERCISES", "Analysis", "ExerciseAnalyzer"]

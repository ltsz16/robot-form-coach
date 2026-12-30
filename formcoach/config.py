"""User settings persisted between runs (~/.formcoach/config.json)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Union


def config_path() -> Path:
    return Path(os.environ.get("FORMCOACH_HOME", Path.home() / ".formcoach")) / "config.json"


@dataclass
class Config:
    side_source: Optional[Union[int, str]] = 0
    front_source: Optional[Union[int, str]] = 1
    exercise: str = "deadlift"
    model: str = "full"            # lite | full | heavy
    mirror_front: bool = True
    show_skeleton: bool = True
    voice: bool = True

    @classmethod
    def load(cls) -> "Config":
        try:
            data = json.loads(config_path().read_text())
            return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        except Exception:
            return cls()

    def save(self) -> None:
        try:
            path = config_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), indent=2))
        except OSError:
            pass

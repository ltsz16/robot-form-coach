"""Entry point:  python -m formcoach [--side 0] [--front 1] [--model full]"""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

from . import __version__
from .config import Config, config_path
from .pose import MODEL_VARIANTS


def _source(text: str):
    return int(text) if text.isdigit() else text


def _open_log() -> None:
    """The installed app has no console, so send messages and crashes to a log file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        path = config_path().with_name("formcoach.log")
        path.parent.mkdir(parents=True, exist_ok=True)
        log = open(path, "w", encoding="utf-8", buffering=1)
    except OSError:
        log = open(os.devnull, "w")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log
    sys.excepthook = lambda *exc: traceback.print_exception(*exc, file=log)


def main(argv=None) -> int:
    _open_log()
    parser = argparse.ArgumentParser(prog="formcoach", description="Two-camera lifting form coach")
    parser.add_argument("--side", type=_source, help="side camera index or video file")
    parser.add_argument("--front", type=_source, help="front camera index or video file")
    parser.add_argument("--model", choices=MODEL_VARIANTS, help="pose model: lite (fastest), full, heavy (most accurate)")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--version", action="version", version=f"FormCoach {__version__}")
    parser.add_argument("--self-test", type=Path, metavar="REPORT", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("PySide6 is not installed. Run:  pip install -r requirements.txt", file=sys.stderr)
        return 1
    from .ui.main_window import MainWindow

    # On Linux, OpenCV points Qt at its own incompatible plugins when it is imported
    os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
    if args.self_test:
        from .selftest import run
        return run(args.self_test)

    cfg = Config.load()
    extra = tuple(s for s in (args.side, args.front) if s is not None)
    if args.side is not None:
        cfg.side_source = args.side
    if args.front is not None:
        cfg.front_source = args.front
    if args.model:
        cfg.model = args.model

    app = QApplication(sys.argv[:1])
    window = MainWindow(cfg, extra_sources=extra)
    if args.fullscreen:
        window.showFullScreen()
    else:
        window.resize(1500, 860)
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

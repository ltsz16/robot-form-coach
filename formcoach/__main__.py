"""Entry point:  python -m formcoach [--side 0] [--front 1] [--model full]"""
from __future__ import annotations

import argparse
import sys

from .config import Config
from .pose import MODEL_VARIANTS


def _source(text: str):
    return int(text) if text.isdigit() else text


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="formcoach", description="Two-camera lifting form coach")
    parser.add_argument("--side", type=_source, help="side camera index or video file")
    parser.add_argument("--front", type=_source, help="front camera index or video file")
    parser.add_argument("--model", choices=MODEL_VARIANTS, help="pose model: lite (fastest), full, heavy (most accurate)")
    parser.add_argument("--fullscreen", action="store_true")
    args = parser.parse_args(argv)

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("PySide6 is not installed. Run:  pip install -r requirements.txt", file=sys.stderr)
        return 1
    from .ui.main_window import MainWindow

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

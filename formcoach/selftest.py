"""`--self-test`: starts the real window on two generated clips and checks everything loads.

Used by the GitHub build to prove a packaged app works before it is published. It covers
Qt, OpenCV, MediaPipe and the pose model, but not real cameras or a real person.
"""
from __future__ import annotations

import tempfile
import time
import traceback
from pathlib import Path

import cv2
import numpy as np


def _clip(path: Path, shade: int) -> str:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (640, 480))
    if not writer.isOpened():
        raise RuntimeError("OpenCV cannot write the test clip")
    for k in range(60):
        frame = np.full((480, 640, 3), shade, np.uint8)
        cv2.circle(frame, (100 + 7 * k, 240), 40, (90, 200, 250), -1)
        writer.write(frame)
    writer.release()
    return str(path)


def run(report: Path, timeout: float = 120.0) -> int:
    try:
        text = "PASS " + _run(report, timeout)
        code = 0
    except Exception:
        text, code = "FAIL\n" + traceback.format_exc(), 1
    report.write_text(text + "\n", encoding="utf-8")
    return code


def _run(report: Path, timeout: float) -> str:
    from PySide6.QtWidgets import QApplication

    from .config import Config
    from .exercises import EXERCISES
    from .ui.main_window import MainWindow

    app = QApplication(["formcoach"])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        clips = [_clip(Path(tmp) / f"{name}.avi", shade) for name, shade in (("side", 60), ("front", 120))]
        window = MainWindow(Config(side_source=clips[0], front_source=clips[1], voice=False))
        window.resize(1500, 860)
        window.show()
        window._start()
        try:
            deadline = time.monotonic() + timeout
            seen = {}
            while time.monotonic() < deadline and not (len(seen) == 2 and min(seen.values()) >= 10):
                app.processEvents()
                for view, worker in window.workers.items():
                    if worker.error:
                        raise RuntimeError(f"{view} camera: {worker.error}")
                    seen[view] = worker.latest()[0]
                time.sleep(0.01)
            if len(seen) < 2 or min(seen.values()) < 10:
                raise RuntimeError(f"timed out, frames processed: {seen}, "
                                   f"status: {[w.status for w in window.workers.values()]}")
            for key in EXERCISES:
                window._select_exercise(key)
                window._tick()
                app.processEvents()
                if window.coach.analyzer.key != key:
                    raise RuntimeError(f"could not select {key}")
            banner = window.banner.text()
            window.grab().save(str(report.with_suffix(".png")))
            fps = [round(w.fps) for w in window.workers.values()]
        finally:
            window._stop()
    return f"frames={seen} fps={fps} banner={banner!r}"

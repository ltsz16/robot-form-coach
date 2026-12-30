"""Camera capture + pose estimation, one background thread per camera."""
from __future__ import annotations

import sys
import threading
import time
from typing import Optional, Union

import cv2
import numpy as np

from .landmarks import PoseFrame

Source = Union[int, str]   # camera index or path to a video file


def open_capture(source: Source) -> cv2.VideoCapture:
    if isinstance(source, int):
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        cap = cv2.VideoCapture(source, backend)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    else:
        cap = cv2.VideoCapture(source)
    return cap


def list_cameras(max_index: int = 5) -> list[int]:
    """Probe camera indices 0..max_index and return the ones that deliver frames."""
    found = []
    for i in range(max_index + 1):
        cap = open_capture(i)
        try:
            if cap.isOpened() and cap.read()[0]:
                found.append(i)
        finally:
            cap.release()
    return found


class CameraWorker(threading.Thread):
    """Continuously grabs frames from one source and runs pose estimation on them.

    The GUI polls `latest()`; only the newest frame is kept, so a slow model never
    builds up lag.
    """

    def __init__(self, source: Source, model: str = "full", mirror: bool = False, label: str = ""):
        super().__init__(daemon=True, name=f"camera-{label or source}")
        self.source, self.model, self.mirror, self.label = source, model, mirror, label
        self.status = "Starting…"
        self.error: Optional[str] = None
        self.fps = 0.0
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._seq = 0
        self._frame: Optional[np.ndarray] = None
        self._pose: Optional[PoseFrame] = None

    def stop(self) -> None:
        self._stop_event.set()

    def latest(self) -> tuple[int, Optional[np.ndarray], Optional[PoseFrame]]:
        with self._lock:
            return self._seq, self._frame, self._pose

    def run(self) -> None:
        cap = estimator = None
        try:
            from .pose import PoseEstimator
            self.status = "Loading pose model…"
            estimator = PoseEstimator(self.model)
            self.status = "Opening camera…"
            cap = open_capture(self.source)
            if not cap.isOpened():
                raise RuntimeError(f"Cannot open {'camera' if isinstance(self.source, int) else 'video'} {self.source}")
            is_file = not isinstance(self.source, int)
            frame_dt = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 30.0) if is_file else 0.0
            self.status = "Running"
            misses, last = 0, time.monotonic()
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    if is_file:                      # loop video files
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    misses += 1
                    if misses > 60:
                        raise RuntimeError(f"Camera {self.source} stopped delivering frames")
                    time.sleep(0.02)
                    continue
                misses = 0
                if self.mirror:
                    frame = cv2.flip(frame, 1)
                now = time.monotonic()
                pose = estimator.process(frame, now)
                with self._lock:
                    self._seq += 1
                    self._frame, self._pose = frame, pose
                dt = time.monotonic() - last
                last = time.monotonic()
                if dt > 0:
                    self.fps = 0.9 * self.fps + 0.1 / dt if self.fps else 1.0 / dt
                if is_file and dt < frame_dt:
                    time.sleep(frame_dt - dt)
                    last = time.monotonic()
        except Exception as exc:  # surfaced in the UI
            self.error = str(exc)
            self.status = "Error"
        finally:
            if cap is not None:
                cap.release()
            if estimator is not None:
                estimator.close()

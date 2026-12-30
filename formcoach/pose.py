"""Pose estimation with the MediaPipe Tasks PoseLandmarker (BlazePose, 33 landmarks).

The legacy `mp.solutions.pose` API no longer ships in current MediaPipe wheels, so this
uses the Tasks API, which needs a `.task` model file. It is downloaded once on first run.
"""
from __future__ import annotations

import os
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .landmarks import NUM_LANDMARKS, PoseFrame
from .smoothing import OneEuroFilter

MODEL_VARIANTS = ("lite", "full", "heavy")
_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
              "pose_landmarker_{v}/float16/latest/pose_landmarker_{v}.task")
_download_lock = threading.Lock()


def model_dir() -> Path:
    d = Path(os.environ.get("FORMCOACH_HOME", Path.home() / ".formcoach")) / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_model(variant: str = "full") -> Path:
    """Return the local path of the pose model, downloading it if necessary."""
    if variant not in MODEL_VARIANTS:
        raise ValueError(f"model must be one of {MODEL_VARIANTS}")
    name = f"pose_landmarker_{variant}.task"
    bundled = Path(getattr(sys, "_MEIPASS", "")) / "models" / name   # inside the installed app
    if hasattr(sys, "_MEIPASS") and bundled.exists():
        return bundled
    path = model_dir() / name
    with _download_lock:
        if path.exists() and path.stat().st_size > 100_000:
            return path
        url = _MODEL_URL.format(v=variant)
        tmp = path.with_suffix(".part")
        try:
            urllib.request.urlretrieve(url, tmp)
            tmp.replace(path)
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(
                f"Could not download the pose model.\nDownload it manually from\n  {url}\n"
                f"and save it as\n  {path}\n({exc})") from exc
    return path


class PoseEstimator:
    """One instance per camera (the landmarker keeps tracking state between frames)."""

    def __init__(self, variant: str = "full", smooth: bool = True):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        self._mp = mp
        options = vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(ensure_model(variant))),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)
        self._filter = OneEuroFilter() if smooth else None
        self._last_ts = -1

    def process(self, frame_bgr: np.ndarray, t: float) -> Optional[PoseFrame]:
        h, w = frame_bgr.shape[:2]
        rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        ts = max(int(t * 1000), self._last_ts + 1)   # must be strictly increasing
        self._last_ts = ts
        result = self._landmarker.detect_for_video(image, ts)
        if not result.pose_landmarks:
            if self._filter:
                self._filter.reset()
            return None
        lms = result.pose_landmarks[0]
        xy = np.array([[lm.x * w, lm.y * h] for lm in lms[:NUM_LANDMARKS]], dtype=float)
        vis = np.array([getattr(lm, "visibility", 1.0) or 0.0 for lm in lms[:NUM_LANDMARKS]], dtype=float)
        world = None
        if result.pose_world_landmarks:
            world = np.array([[lm.x, lm.y, lm.z] for lm in result.pose_world_landmarks[0][:NUM_LANDMARKS]])
        if self._filter:
            xy = self._filter(xy, t)
        return PoseFrame(xy=xy, vis=vis, world=world, width=w, height=h, t=t)

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception:
            pass

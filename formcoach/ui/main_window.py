"""Main window: exercise picker, two live camera views side by side, feedback banner."""
from __future__ import annotations

import math
import time
from typing import Optional

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..capture import CameraWorker, list_cameras
from ..coach import Coach
from ..config import Config
from ..exercises import EXERCISES
from ..feedback import Severity
from ..overlay import apply_alert, draw_view
from ..speech import Speaker

STYLE = """
QWidget { background: #14171c; color: #e8eaed; font-size: 14px; }
QListWidget { background: #1c2027; border: 1px solid #2c323c; border-radius: 6px; font-size: 17px; }
QListWidget::item { padding: 11px 10px; }
QListWidget::item:selected { background: #2f6fed; color: white; border-radius: 4px; }
QPushButton { background: #2a303a; border: 1px solid #3a4250; border-radius: 6px; padding: 9px 12px; }
QPushButton:hover { background: #343c49; }
QPushButton#primary { background: #2f6fed; border: none; font-weight: bold; font-size: 16px; }
QComboBox { background: #1c2027; border: 1px solid #2c323c; border-radius: 4px; padding: 5px; }
QLabel#heading { color: #8b95a5; font-size: 12px; font-weight: bold; }
QLabel#reps { font-size: 84px; font-weight: bold; }
QLabel#banner { font-size: 26px; font-weight: bold; border-radius: 8px; padding: 14px; }
"""
BANNER_COLORS = {"ok": "#1f7a3d", "idle": "#2a303a", "warn": "#b36b00", "error_a": "#d11f1f", "error_b": "#7a1010"}


class VideoPanel(QWidget):
    """Paints the latest frame scaled to fit, keeping aspect ratio."""

    def __init__(self, placeholder: str):
        super().__init__()
        self._image: Optional[QImage] = None
        self._placeholder = placeholder
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self._image = None
        self.update()

    def set_frame(self, frame_bgr: np.ndarray) -> None:
        h, w = frame_bgr.shape[:2]
        self._image = QImage(frame_bgr.data, w, h, 3 * w, QImage.Format.Format_BGR888).copy()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._image is None:
            painter.setPen(Qt.GlobalColor.gray)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder)
            painter.end()
            return
        scaled = self._image.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        painter.drawImage((self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled)
        painter.end()


def _heading(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setObjectName("heading")
    return lab


class MainWindow(QMainWindow):
    def __init__(self, config: Config, extra_sources: tuple = ()):
        super().__init__()
        self.cfg = config
        self.coach = Coach(config.exercise if config.exercise in EXERCISES else "deadlift")
        self.speaker = Speaker()
        self.speaker.enabled = config.voice
        self.workers: dict[str, Optional[CameraWorker]] = {"side": None, "front": None}
        self._seen = {"side": -1, "front": -1}
        self._banner_key = ""

        self.setWindowTitle("FormCoach")
        self.setStyleSheet(STYLE)
        self._build_ui(extra_sources)
        self._select_exercise(self.coach.analyzer.key)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    # ------------------------------------------------------------------ layout
    def _build_ui(self, extra_sources: tuple) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(12)

        # ---- sidebar
        side = QVBoxLayout()
        side.setSpacing(8)
        side.addWidget(_heading("Exercise"))
        self.exercise_list = QListWidget()
        for key, cls in EXERCISES.items():
            item = QListWidgetItem(cls.name)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.exercise_list.addItem(item)
        self.exercise_list.setFixedHeight(5 * 48 + 6)
        self.exercise_list.currentItemChanged.connect(self._on_exercise_changed)
        side.addWidget(self.exercise_list)

        side.addWidget(_heading("Reps"))
        self.reps_label = QLabel("0")
        self.reps_label.setObjectName("reps")
        self.reps_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(self.reps_label)
        self.phase_label = QLabel("")
        self.phase_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(self.phase_label)
        reset = QPushButton("Reset reps")
        reset.clicked.connect(self._reset_reps)
        side.addWidget(reset)

        side.addWidget(_heading("Key points"))
        self.cues_label = QLabel("")
        self.cues_label.setWordWrap(True)
        side.addWidget(self.cues_label)
        self.metrics_label = QLabel("")
        self.metrics_label.setStyleSheet("color: #8b95a5;")
        side.addWidget(self.metrics_label)
        side.addStretch(1)

        side.addWidget(_heading("Cameras"))
        form = QFormLayout()
        self.side_combo, self.front_combo = QComboBox(), QComboBox()
        sources: list = list(list_cameras())
        for s in (self.cfg.side_source, self.cfg.front_source, *extra_sources):
            if s is not None and s not in sources:
                sources.append(s)
        for combo, current in ((self.side_combo, self.cfg.side_source), (self.front_combo, self.cfg.front_source)):
            combo.addItem("None", None)
            for s in sources:
                combo.addItem(f"Camera {s}" if isinstance(s, int) else str(s), s)
            pos = combo.findData(current)
            combo.setCurrentIndex(pos if pos >= 0 else 0)
        form.addRow("Side", self.side_combo)
        form.addRow("Front", self.front_combo)
        side.addLayout(form)
        swap = QPushButton("Swap cameras")
        swap.clicked.connect(self._swap)
        side.addWidget(swap)

        self.mirror_box = QCheckBox("Mirror front view")
        self.mirror_box.setChecked(self.cfg.mirror_front)
        self.skeleton_box = QCheckBox("Show joint lines")
        self.skeleton_box.setChecked(self.cfg.show_skeleton)
        self.voice_box = QCheckBox("Spoken cues")
        self.voice_box.setChecked(self.cfg.voice)
        self.voice_box.toggled.connect(lambda on: setattr(self.speaker, "enabled", on))
        for box in (self.mirror_box, self.skeleton_box, self.voice_box):
            side.addWidget(box)

        self.start_btn = QPushButton("Start")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._toggle_running)
        side.addWidget(self.start_btn)

        side_frame = QFrame()
        side_frame.setLayout(side)
        side_frame.setFixedWidth(290)
        outer.addWidget(side_frame)

        # ---- videos + banner
        right = QVBoxLayout()
        right.setSpacing(10)
        videos = QHBoxLayout()
        videos.setSpacing(10)
        self.panels = {"side": VideoPanel("Side camera\n\nPress Start"), "front": VideoPanel("Front camera\n\nPress Start")}
        videos.addWidget(self.panels["side"], 1)
        videos.addWidget(self.panels["front"], 1)
        right.addLayout(videos, 1)
        self.banner = QLabel("Select an exercise and press Start")
        self.banner.setObjectName("banner")
        self.banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.banner.setWordWrap(True)
        self.banner.setMinimumHeight(96)
        right.addWidget(self.banner)
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #8b95a5;")
        right.addWidget(self.status_label)
        outer.addLayout(right, 1)
        self._set_banner("Select an exercise and press Start", "idle")

    # ------------------------------------------------------------------ actions
    def _select_exercise(self, key: str) -> None:
        for row in range(self.exercise_list.count()):
            if self.exercise_list.item(row).data(Qt.ItemDataRole.UserRole) == key:
                self.exercise_list.setCurrentRow(row)

    def _on_exercise_changed(self, item, _prev=None) -> None:
        if item is None:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        self.coach.set_exercise(key)
        cls = EXERCISES[key]
        self.cues_label.setText("\n".join(f"• {c}" for c in cls.cues) + f"\n\n{cls.camera_tip}")
        self.reps_label.setText("0")
        self.cfg.exercise = key

    def _reset_reps(self) -> None:
        self.coach.reset_reps()
        self.reps_label.setText("0")

    def _swap(self) -> None:
        a, b = self.side_combo.currentIndex(), self.front_combo.currentIndex()
        self.side_combo.setCurrentIndex(b)
        self.front_combo.setCurrentIndex(a)
        if self._running:
            self._stop()
            self._start()

    @property
    def _running(self) -> bool:
        return any(w is not None for w in self.workers.values())

    def _toggle_running(self) -> None:
        self._stop() if self._running else self._start()

    def _start(self) -> None:
        side_src, front_src = self.side_combo.currentData(), self.front_combo.currentData()
        if side_src is None and front_src is None:
            self._set_banner("Choose at least one camera", "warn")
            return
        if side_src is not None and side_src == front_src:
            self._set_banner("Side and front must be different cameras", "warn")
            return
        self.cfg.side_source, self.cfg.front_source = side_src, front_src
        self.cfg.mirror_front = self.mirror_box.isChecked()
        self.coach.reset_reps()
        for view, src in (("side", side_src), ("front", front_src)):
            if src is None:
                self.panels[view].set_placeholder(f"{view.title()} camera not selected")
                continue
            worker = CameraWorker(src, self.cfg.model, mirror=(view == "front" and self.cfg.mirror_front), label=view)
            worker.start()
            self.workers[view] = worker
            self._seen[view] = -1
            self.panels[view].set_placeholder(f"{view.title()} camera\n\nStarting…")
        self.start_btn.setText("Stop")
        self._set_banner("Get into position", "idle")

    def _stop(self) -> None:
        for view, worker in self.workers.items():
            if worker is not None:
                worker.stop()
                worker.join(timeout=2.0)
                self.workers[view] = None
            self.panels[view].set_placeholder(f"{view.title()} camera\n\nPress Start")
        self.start_btn.setText("Start")
        self.status_label.setText("")
        self._set_banner("Stopped", "idle")

    # ------------------------------------------------------------------ frame loop
    def _tick(self) -> None:
        if not self._running:
            return
        now = time.monotonic()
        frames, poses, fresh, status = {}, {"side": None, "front": None}, False, []
        for view, worker in self.workers.items():
            if worker is None:
                continue
            if worker.error:
                self.panels[view].set_placeholder(f"{view.title()} camera error\n\n{worker.error}")
                status.append(f"{view}: error")
                continue
            seq, frame, pose = worker.latest()
            if frame is None:
                self.panels[view].set_placeholder(f"{view.title()} camera\n\n{worker.status}")
                continue
            poses[view] = pose
            status.append(f"{view}: {worker.fps:.0f} fps")
            if seq != self._seen[view]:
                self._seen[view] = seq
                frames[view] = frame
                fresh = True
        if not fresh:
            return

        in_use = tuple(v for v, w in self.workers.items() if w is not None)
        state = self.coach.update(poses["side"], poses["front"], now, views=in_use)
        pulse = 0.5 + 0.5 * math.sin(now * 2 * math.pi * 3.0) if state.flashing else 0.0
        for view, frame in frames.items():
            canvas = frame.copy()
            draw_view(canvas, poses[view], view, state.analysis, state.active,
                      show_skeleton=self.skeleton_box.isChecked(), title=f"{view.upper()} VIEW")
            if state.flashing:
                apply_alert(canvas, pulse)
            self.panels[view].set_frame(canvas)

        a = state.analysis
        self.reps_label.setText(str(a.reps))
        self.phase_label.setText(a.phase)
        self.metrics_label.setText("\n".join(f"{k}: {v}" for k, v in a.metrics))
        self.status_label.setText("   |   ".join(status + ([a.status] if a.status else [])))

        if state.active:
            text = "\n".join(i.message for i in state.active[:2])
            sev = state.active[0].severity
            if sev == Severity.ERROR:
                self._set_banner(text, "error_a" if pulse > 0.5 else "error_b")
            else:
                self._set_banner(text, "warn" if sev == Severity.WARNING else "ok")
        elif any(self.workers[v].error for v in in_use):
            self._set_banner("A camera stopped working — see its panel for details", "warn")
        elif any(self.workers[v].latest()[1] is None for v in in_use):
            self._set_banner("Starting cameras…", "idle")
        else:
            self._set_banner(state.headline, "ok" if state.praise else "idle")

        for issue in state.announce:
            if issue.severity >= Severity.WARNING:
                self.speaker.say(issue.message.split(" — ")[-1])   # speak the fix, not the diagnosis
        if state.rep_completed and not state.announce:
            self.speaker.say(str(a.reps))

    def _set_banner(self, text: str, kind: str) -> None:
        key = f"{kind}|{text}"
        if key == self._banner_key:
            return
        self._banner_key = key
        self.banner.setText(text)
        self.banner.setStyleSheet(f"background: {BANNER_COLORS[kind]}; color: white;")

    # ------------------------------------------------------------------ shutdown
    def closeEvent(self, event) -> None:
        self.cfg.show_skeleton = self.skeleton_box.isChecked()
        self.cfg.voice = self.voice_box.isChecked()
        self.cfg.mirror_front = self.mirror_box.isChecked()
        self._stop()
        self.cfg.save()
        super().closeEvent(event)

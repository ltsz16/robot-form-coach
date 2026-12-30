"""Optional spoken cues (you can't read a screen mid-deadlift).

Uses pyttsx3 (offline). If it isn't installed or fails to start, speech is silently off.
"""
from __future__ import annotations

import queue
import threading
import time


class Speaker:
    def __init__(self, repeat_gap: float = 6.0):
        self.enabled = True
        self.available = False
        self._gap = repeat_gap
        self._last: dict[str, float] = {}
        self._q: queue.Queue = queue.Queue(maxsize=2)
        threading.Thread(target=self._run, daemon=True, name="speech").start()

    def say(self, text: str) -> None:
        if not (self.enabled and self.available):
            return
        now = time.monotonic()
        if now - self._last.get(text, -1e9) < self._gap:
            return
        self._last[text] = now
        try:
            self._q.put_nowait(text)
        except queue.Full:
            pass   # never build a backlog of stale cues

    def _run(self) -> None:
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 185)
            self.available = True
        except Exception:
            return
        while True:
            text = self._q.get()
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass

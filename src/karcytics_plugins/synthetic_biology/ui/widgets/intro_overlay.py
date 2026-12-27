"""The layer an intro animation is drawn on, and the gate for the opening one.

An overlay covers its target from the first frame, plays once, clears to show
the real interface and deletes itself. A click skips it. It takes that click
rather than passing it on, because what lies underneath cannot be seen yet.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from karcytics_sdk.plugin.theme_fallback import Colors
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

#: How long the SDK's own loader takes to leave once ``data_ready`` fires. Only
#: waited for when this window, not the Hub, is the one showing the loader.
LOADER_EXIT_MS = 700

#: Tab-sized scenes are drawn in this frame, centred and scaled to fit.
SCENE_WIDTH = 1160.0
SCENE_HEIGHT = 560.0


def clamp01(t: float) -> float:
    return max(0.0, min(1.0, t))


def ease(now: float, start: float, end: float) -> float:
    """Smooth 0 to 1 as ``now`` goes from ``start`` to ``end`` (milliseconds)."""
    t = clamp01((now - start) / (end - start))
    return t * t * (3 - 2 * t)


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """The colour ``t`` of the way from ``a`` to ``b``."""
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


class IntroOverlay(QWidget):
    """Base for the intro animations. Subclasses draw in :meth:`paint_scene`."""

    finished = Signal()

    #: Whole length, and when the cover starts to clear, in milliseconds.
    DURATION_MS = 2000
    CLEAR_FROM_MS = 1400

    def __init__(self, target: QWidget) -> None:
        super().__init__(target)
        self._target = target
        self.now = 0.0
        self._done = False
        self.setObjectName("intro_overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet("background: transparent; border: none;")
        self.hide()

        self._clock = QVariantAnimation(self)
        self._clock.setDuration(self.DURATION_MS)
        self._clock.setStartValue(0.0)
        self._clock.setEndValue(float(self.DURATION_MS))
        self._clock.valueChanged.connect(self._on_tick)
        self._clock.finished.connect(self.finish)

    @property
    def is_running(self) -> bool:
        return self._clock.state() == QVariantAnimation.State.Running

    def play(self, delay_ms: int = 0) -> None:
        """Cover the target now, and start moving after ``delay_ms``."""
        target = self._target
        target.installEventFilter(self)
        self.setGeometry(target.rect())
        self.show()
        self.raise_()
        QTimer.singleShot(delay_ms, self, self._start)

    def _start(self) -> None:
        if not self._done:
            self._clock.start()

    def finish(self) -> None:
        """Uncover the target and go away. Safe to call more than once."""
        if self._done:
            return
        self._done = True
        self._clock.stop()
        self._target.removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def _on_tick(self, value: float) -> None:
        self.now = float(value)
        self.update()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(self._target.rect())
        return False

    def mousePressEvent(self, event: Any) -> None:
        event.accept()
        self.finish()

    def wheelEvent(self, event: Any) -> None:
        event.accept()

    # ── Drawing ───────────────────────────────────────────────────────

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_cover(painter)
        self.paint_scene(painter)
        painter.end()

    def paint_cover(self, painter: QPainter) -> None:
        painter.setOpacity(1 - ease(self.now, self.CLEAR_FROM_MS, self.DURATION_MS))
        painter.fillRect(self.rect(), QColor(Colors.BG_DARKEST))
        painter.setOpacity(1)

    def paint_scene(self, painter: QPainter) -> None:
        raise NotImplementedError

    def enter_scene(self, painter: QPainter) -> None:
        """Move the origin to the middle and scale so the scene frame fits."""
        scale = min(1.0, self.width() / SCENE_WIDTH, self.height() / SCENE_HEIGHT)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(scale, scale)


class OpeningGate(QObject):
    """Plays ``make_overlay()`` once, when the panel is ready and really visible.

    The Hub builds this window off screen behind its own loader and reveals it
    afterwards, so the first show event is one nobody can see.
    """

    def __init__(self, panel: Any, make_overlay: Callable[[], IntroOverlay | None]) -> None:
        super().__init__(panel)
        self._panel = panel
        self._make_overlay = make_overlay
        self._ready = False
        self._was_off_screen = False
        self._opened = False
        # Someone opening saved work wants their circuit, not a show.
        self._skip = os.environ.get("KARCYTICS_PENDING_WORKFLOW") == "1"
        panel.installEventFilter(self)
        panel.data_ready.connect(self._on_ready)

    def _on_ready(self) -> None:
        self._ready = True
        self._try_open()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show:
            self._try_open()
        return False

    def _try_open(self) -> None:
        if self._opened:
            return
        if self._panel.window().testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            self._was_off_screen = True
            return
        if not self._ready or not self._panel.isVisible():
            return
        self._opened = True
        self._panel.removeEventFilter(self)
        overlay = None if self._skip else self._make_overlay()
        if overlay is not None:
            overlay.play(0 if self._was_off_screen else LOADER_EXIT_MS)

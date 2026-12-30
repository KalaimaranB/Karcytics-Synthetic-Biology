"""The layer an intro animation is drawn on.

An overlay covers its target from the first frame, plays once, clears to show
the real interface and deletes itself. A click skips it. It takes that click
rather than passing it on, because what lies underneath cannot be seen yet.
"""

from __future__ import annotations

from typing import Any

from karcytics_sdk.plugin.theme_fallback import Colors
from PySide6.QtCore import QEvent, QObject, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..colony import ease

#: Tab-sized scenes are drawn in this frame, centred and scaled to fit.
SCENE_WIDTH = 1160.0
SCENE_HEIGHT = 560.0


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

    def play(self) -> None:
        """Cover the target and start moving."""
        target = self._target
        target.installEventFilter(self)
        self.setGeometry(target.rect())
        self.show()
        self.raise_()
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

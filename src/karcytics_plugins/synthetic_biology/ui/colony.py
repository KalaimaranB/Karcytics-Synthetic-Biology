"""The loading picture: one cell grows into a colony that pulses until it parts.

Also a program of its own. Building this module's window blocks the thread
that would draw it, so ``loading_screen.py`` runs this file as a second process
that keeps the colony moving in front. It therefore imports nothing but Python
and PySide6, both to be on screen quickly and because it runs by path.
"""

from __future__ import annotations

import contextlib
import json
import math
import random
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QLineF, QObject, QPointF, QRect, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

FRAME_MS = 16
#: After lost frames time moves on by at most this much, so nothing jumps.
LONGEST_STEP_S = 0.05
#: The colony is on screen for at least this long, however quick the load.
SHORTEST_SHOW_S = 1.2
EXIT_S = 0.95
#: Where a still colony is drawn for people who turned animations off.
STILL_AT_S = 3.4

#: The scene is laid out in this frame, then scaled to the window.
SCENE_WIDTH = 1400.0
SCENE_HEIGHT = 900.0
CENTRE_Y = -50.0

CELL_COUNT = 620
GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))
CELL_WIDTH = 9.5
GLOW_WIDTH = 24.0
#: Cells are drawn in batches of one colour: this many hues by this many levels.
HUES = 5
LEVELS = 14

DARK = {"inner": "#4df0a8", "outer": "#00d5e8", "resting": "#26303a"}
LIGHT = {"inner": "#0f9f6a", "outer": "#0592ad", "resting": "#d5dbe1"}


#: The window process closes this one. This is for when it hangs instead.
LONGEST_SHOW_S = 120.0
FRONT_CHECK_MS = 250
#: macOS takes a never-active app's windows off screen as it finishes launching,
#: so the first show waits until that is over.
FIRST_SHOW_MS = 50
#: NSApplicationActivationPolicyProhibited: no Dock icon, and never the active
#: app. With "accessory", macOS makes this process the active one as it starts,
#: which takes the keyboard from the user and makes the colony step aside.
_NEVER_ACTIVE = 2


def clamp01(t: float) -> float:
    return max(0.0, min(1.0, t))


def ease(now: float, start: float, end: float) -> float:
    """Smooth 0 to 1 as ``now`` goes from ``start`` to ``end``."""
    t = clamp01((now - start) / (end - start))
    return t * t * (3 - 2 * t)


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """The colour ``t`` of the way from ``a`` to ``b``."""
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


@dataclass(frozen=True)
class Cell:
    """One rod-shaped cell: where it sits, which way it lies, how long it is."""

    radius: float
    angle: float
    x: float
    y: float
    dx: float
    dy: float
    hue: int


def _grow_colony() -> list[Cell]:
    """The full-grown colony, oldest cell first. The same one every time."""
    rng = random.Random(7)  # noqa: S311 - decoration
    cells = []
    for i in range(CELL_COUNT):
        radius = 12.6 * math.sqrt(i + 0.15)
        angle = i * GOLDEN_ANGLE
        x = math.cos(angle) * radius + rng.uniform(-1.5, 1.5)
        y = math.sin(angle) * radius + rng.uniform(-1.5, 1.5)
        # Neighbours lie nearly the same way, as rod-shaped bacteria do.
        lie = 1.5 * math.sin(x * 0.013) + 1.4 * math.cos(y * 0.016) + rng.uniform(-0.25, 0.25)
        half = rng.uniform(6.5, 11.0)
        hue = clamp01(radius / 314 + rng.uniform(-0.1, 0.15))
        cells.append(
            Cell(
                radius,
                angle,
                x,
                y,
                math.cos(lie) * half,
                math.sin(lie) * half,
                round(hue * (HUES - 1)),
            )
        )
    return cells


def _pen(colour: QColor, width: float) -> QPen:
    return QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)


class ColonyScene:
    """What the loading screen looks like at any moment of its own time."""

    def __init__(self) -> None:
        self._cells = _grow_colony()
        self.title = ""
        self.status = ""
        self.now = 0.0
        self._leave_asked = False
        self._leaving_since: float | None = None
        self.set_colours("#0d1117", "#c9d1d9", "#8b949e")

    def set_colours(self, background: str, ink: str, soft_ink: str) -> None:
        self.background = QColor(background)
        self.ink = QColor(ink)
        self.soft_ink = QColor(soft_ink)

    def leave(self) -> None:
        """Part the cells, once the colony has been on screen long enough."""
        self._leave_asked = True

    @property
    def leaving(self) -> float:
        """How far the cells have parted, 0 to 1."""
        if self._leaving_since is None:
            return 0.0
        return clamp01((self.now - self._leaving_since) / EXIT_S)

    def advance(self, seconds: float) -> bool:
        """Move on. False once the cells have parted and nothing is left."""
        self.now += min(seconds, LONGEST_STEP_S)
        if self._leave_asked and self._leaving_since is None and self.now >= SHORTEST_SHOW_S:
            self._leaving_since = self.now
        return self.leaving < 1

    # ── Drawing ───────────────────────────────────────────────────────

    def paint(self, painter: QPainter, size: QSizeF) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(size.width() / SCENE_WIDTH, size.height() / SCENE_HEIGHT)
        middle = QPointF(size.width() / 2, size.height() / 2 + CENTRE_Y * scale)
        self._paint_cover(painter, size, middle)
        painter.translate(middle)
        painter.scale(scale, scale)
        self._paint_cells(painter)
        self._paint_words(painter)

    def _paint_cover(self, painter: QPainter, size: QSizeF, middle: QPointF) -> None:
        """The background, with a hole that widens as the cells part."""
        area = QRectF(QPointF(0, 0), size)
        if self.leaving <= 0:
            painter.fillRect(area, self.background)
            return
        cover = QPainterPath()
        cover.addRect(area)
        hole = ease(self.leaving, 0, 1) * math.hypot(size.width(), size.height()) * 0.62
        cover.addEllipse(middle, hole, hole)  # odd-even fill leaves this out
        painter.fillPath(cover, self.background)

    def _paint_cells(self, painter: QPainter) -> None:
        palette = DARK if self.background.lightnessF() < 0.5 else LIGHT  # noqa: PLR2004
        resting = QColor(palette["resting"])
        hues = [
            mix(QColor(palette["inner"]), QColor(palette["outer"]), i / (HUES - 1))
            for i in range(HUES)
        ]
        out = ease(self.leaving, 0, 1)
        fade = 1 - ease(self.leaving, 0.55, 1)
        batches: dict[tuple[int, int], list[QLineF]] = {}
        newborn: list[tuple[QLineF, int, int, float]] = []
        alive = 1 + (CELL_COUNT - 1) * (1 - math.exp(-(self.now**1.7) / 3.4))

        for i, cell in enumerate(self._cells):
            if i >= alive:
                break
            grown = clamp01((alive - i) / (8 + i * 0.12))
            wave = math.cos(
                cell.radius * 0.03
                - self.now * 2.6
                + 0.55 * math.sin(cell.angle * 2 + self.now * 0.4)
            )
            level = round((0.5 + 0.5 * wave) ** 2.4 * (LEVELS - 1))
            push = out * (520 + cell.radius * 2.2)
            x = cell.x + math.cos(cell.angle) * push
            y = cell.y + math.sin(cell.angle) * push
            dx, dy = cell.dx * grown, cell.dy * grown
            line = QLineF(x - dx, y - dy, x + dx, y + dy)
            if grown < 1:
                newborn.append((line, cell.hue, level, grown))
            else:
                batches.setdefault((cell.hue, level), []).append(line)

        for (hue, level), lines in batches.items():
            glow = level / (LEVELS - 1)
            if glow > 0.25:  # noqa: PLR2004 - dimmer than this it cannot be seen
                painter.setOpacity(0.2 * glow * fade)
                painter.setPen(_pen(hues[hue], GLOW_WIDTH))
                painter.drawLines(lines)
        painter.setOpacity(fade)
        for (hue, level), lines in batches.items():
            glow = level / (LEVELS - 1)
            painter.setPen(_pen(mix(resting, hues[hue], 0.18 + 0.82 * glow), CELL_WIDTH))
            painter.drawLines(lines)
        for line, hue, level, grown in newborn:
            colour = mix(resting, hues[hue], 0.18 + 0.82 * level / (LEVELS - 1))
            painter.setOpacity(fade * grown)
            painter.setPen(_pen(colour, CELL_WIDTH * max(0.3, grown)))
            painter.drawLine(line)

    def _paint_words(self, painter: QPainter) -> None:
        shown = ease(self.now, 0.1, 0.7) * (1 - ease(self.leaving, 0, 0.3))
        if shown <= 0:
            return
        painter.setOpacity(shown)
        for text, top, pixels, weight, colour in (
            (self.title, 372, 34, QFont.Weight.Bold, self.ink),
            (self.status, 418, 18, QFont.Weight.Normal, self.soft_ink),
        ):
            font = QFont("sans-serif")
            font.setStyleHint(QFont.StyleHint.SansSerif)
            font.setPixelSize(pixels)
            font.setWeight(weight)
            painter.setFont(font)
            painter.setPen(colour)
            painter.drawText(QRectF(-600, top, 1200, 44), Qt.AlignmentFlag.AlignCenter, text)


# ── The process that shows it in front ────────────────────────────────────


class _Orders(QObject):
    """Lines the window process writes to this one, one JSON object each."""

    came = Signal(object)
    ended = Signal()

    def listen(self) -> None:
        def read() -> None:
            for line in sys.stdin:
                with contextlib.suppress(ValueError):
                    self.came.emit(json.loads(line))
            self.ended.emit()

        threading.Thread(target=read, daemon=True).start()


class ColonyWindow(QWidget):
    """The colony over the whole screen area the module's window will fill.

    Clicks and keys go through it, and it steps aside while the user is in
    another app.
    """

    def __init__(self, app_pids: set[int]) -> None:
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.scene = ColonyScene()
        self._app_pids = app_pids
        self._last_tick = time.monotonic()
        self._frames = QTimer(self)
        self._frames.setTimerType(Qt.TimerType.PreciseTimer)
        self._frames.timeout.connect(self._tick)
        self._frames.start(FRAME_MS)
        self._front = QTimer(self)
        self._front.timeout.connect(self._step_aside)
        self._front.start(FRONT_CHECK_MS)

    def obey(self, order: dict[str, Any]) -> None:
        """Act on one line from the window process."""
        if "status" in order:
            self.scene.status = str(order["status"])
        if "colours" in order:
            self.scene.set_colours(*order["colours"])
        if "part" in order:
            if order["part"]:
                self.setGeometry(QRect(*order["part"]))
            self.scene.leave()

    def _tick(self) -> None:
        moment = time.monotonic()
        going = self.scene.advance(moment - self._last_tick)
        self._last_tick = moment
        if going and self.scene.now < LONGEST_SHOW_S:
            self.update()
        else:
            self.close()
            QApplication.quit()

    def _step_aside(self) -> None:
        front = _front_app_pid()
        wanted = front is None or front in self._app_pids
        if wanted and self.isVisible() and _dropped_by_macos(self):
            self.hide()  # Qt still believes it is showing, so show() alone does nothing
        self.setVisible(wanted)

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        self.scene.paint(painter, QSizeF(self.size()))
        painter.end()


def _front_app_pid() -> int | None:
    """Which app the user is in, or None where that cannot be told."""
    if sys.platform != "darwin":
        return None
    try:
        from AppKit import NSWorkspace  # type: ignore[import]

        return int(NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier())
    except Exception:  # noqa: BLE001 - only a courtesy, never worth failing for
        return None


def _dropped_by_macos(window: QWidget) -> bool:
    """Whether macOS took a window off screen without Qt noticing."""
    if QApplication.platformName() != "cocoa":  # elsewhere winId() is no macOS view
        return False
    try:
        import objc  # type: ignore[import]

        return not objc.objc_object(c_void_p=int(window.winId())).window().isVisible()
    except Exception:  # noqa: BLE001 - only a courtesy, never worth failing for
        return False


def _never_take_over() -> None:
    """Keep the user's app active, and this process out of the Dock."""
    if sys.platform != "darwin":
        return
    with contextlib.suppress(Exception):
        from AppKit import NSApplication

        NSApplication.sharedApplication().setActivationPolicy_(_NEVER_ACTIVE)


def main(first_order: str) -> int:
    """Show the colony until told to part, or until the window process ends."""
    order = json.loads(first_order)
    app = QApplication(sys.argv[:1])
    _never_take_over()
    window = ColonyWindow(set(order["app_pids"]))
    window.scene.title = order["title"]
    window.obey(order)
    window.setGeometry(app.primaryScreen().availableGeometry())
    orders = _Orders()
    orders.came.connect(window.obey)
    orders.ended.connect(app.quit)
    QTimer.singleShot(FIRST_SHOW_MS, window.show)
    orders.listen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

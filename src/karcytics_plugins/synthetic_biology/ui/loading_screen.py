"""What this module shows while its window is being built.

One picture, a growing colony of cells (``colony.py``), from soon after the
module is opened until the cells part and the workspace shows between them.

Two things draw it. Building the window blocks this process's only drawing
thread for a second or more, so a :class:`ColonyFront` process holds the
picture in front, moving, all the way through. ``ColonyLoader`` stands in for
the SDK's ``GalacticLoader`` inside the window, with the same methods and
signals. It passes messages on, and draws the picture itself if the front
process could not start or has died.

:func:`use_colony_loader` replaces that SDK class in this process only. Other
modules run in their own processes and keep theirs.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

from karcytics_sdk.plugin import get_logger
from karcytics_sdk.plugin.theme_fallback import Colors
from PySide6.QtCore import QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from .animation_settings import animations_enabled, last_colours, remember_colours
from .colony import FRAME_MS, ColonyScene

logger = get_logger(__name__, "synthetic_biology")

#: Where a still colony is drawn for people who turned animations off.
STILL_AT_S = 3.4
#: Lets the workspace reach the screen before the cells in front of it part.
UNCOVER_MS = 80


class ColonyFront:
    """The second process, seen from this one."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[str] | None = None

    @property
    def showing(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, title: str) -> bool:
        """Put the colony in front. False where it should not or cannot be."""
        if self._process is not None or not self._wanted():
            return False
        first_order = {
            "title": title,
            "status": "Starting the module",
            "colours": last_colours(),
            # The user is "in" Karcytics while either process is frontmost.
            "app_pids": [os.getppid(), os.getpid()],
        }
        script = Path(__file__).with_name("colony.py")
        try:
            self._process = subprocess.Popen(  # noqa: S603 - our own file
                [sys.executable, "-P", str(script), json.dumps(first_order)],
                stdin=subprocess.PIPE,
                # Never inherited: this process's stdout is the Hub's channel.
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                env={k: v for k, v in os.environ.items() if k != "KARCYTICS_CORE_SERVICES_TOKEN"},
            )
        except OSError as ex:
            logger.warning(f"Could not start the loading screen's process: {ex}")
            return False
        return True

    @staticmethod
    def _wanted() -> bool:
        """Only for a real start by the Hub, on a screen where windows can be placed."""
        platform = os.environ.get("QT_QPA_PLATFORM", "")
        return (
            bool(os.environ.get("KARCYTICS_CORE_SERVICES_PORT"))
            and not platform.startswith(("offscreen", "minimal", "wayland"))
            and not (sys.platform.startswith("linux") and "WAYLAND_DISPLAY" in os.environ)
            and animations_enabled()
        )

    def tell(self, **order: Any) -> None:
        """Send one order. A process that has gone is not an error."""
        if not self.showing or self._process is None or self._process.stdin is None:
            return
        with contextlib.suppress(OSError, ValueError):
            self._process.stdin.write(json.dumps(order) + "\n")
            self._process.stdin.flush()


#: The one front process of this module process.
front = ColonyFront()


class ColonyLoader(QWidget):
    """Covers the window while it loads, then uncovers the workspace."""

    warp_out_finished = Signal()
    fade_out_finished = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("colony_loader")
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent; border: none;")
        self.scene = ColonyScene()
        self._moving = animations_enabled()
        if not self._moving:
            self.scene.now = STILL_AT_S
        self._leaving = False
        self._left = False
        self._last_tick = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self.update_colors()
        if self._moving:
            self._timer.start(FRAME_MS)

    # ── What the SDK calls ────────────────────────────────────────────

    def set_module(self, name: str) -> None:
        self.scene.title = name
        self.update()

    def set_status_message(self, msg: str) -> None:
        self.scene.status = msg.rstrip("….")
        front.tell(status=self.scene.status)
        self.update()

    def update_colors(self) -> None:
        colours = [str(Colors.BG_DARKEST), str(Colors.FG_PRIMARY), str(Colors.FG_SECONDARY)]
        self.scene.set_colours(*colours)
        front.tell(colours=colours)
        remember_colours(colours)
        self.update()

    def warp_out(self) -> None:
        """The workspace is ready: uncover it."""
        self._leaving = True
        if front.showing:
            self._finish_leaving()
            frame = list(cast("tuple[int, ...]", self.window().frameGeometry().getRect()))
            # Not a method of this widget: the SDK deletes it before then.
            QTimer.singleShot(UNCOVER_MS, lambda: front.tell(part=frame))
        elif self._moving:
            self.scene.leave()
        else:
            self._finish_leaving()

    def fade_out(self, duration_ms: int = 500) -> None:  # noqa: ARG002 - the SDK passes it
        """Nothing is left to fade: the workspace already shows."""
        QTimer.singleShot(0, self, self.fade_out_finished.emit)

    # ── Leaving ───────────────────────────────────────────────────────

    def _tick(self) -> None:
        moment = time.monotonic()
        self.advance(moment - self._last_tick)
        self._last_tick = moment

    def advance(self, seconds: float) -> None:
        """Move the scene on, and finish when its cells have parted."""
        if front.showing:
            if QApplication.activeModalWidget() is not None:
                front.tell(part=None)  # a question is waiting behind it
            return  # the front is the one being looked at
        if not self.scene.advance(seconds):
            self._finish_leaving()
        self.update()

    def _finish_leaving(self) -> None:
        if self._left:
            return
        self._left = True
        self._timer.stop()
        self.update()
        self.warp_out_finished.emit()

    def mousePressEvent(self, event: Any) -> None:
        """A click ends the exit early. It never reaches the hidden workspace."""
        event.accept()
        if self._leaving:
            self._finish_leaving()

    def paintEvent(self, event: Any) -> None:
        if self._left:
            return
        painter = QPainter(self)
        if front.showing:
            painter.fillRect(self.rect(), QColor(Colors.BG_DARKEST))
        else:
            self.scene.paint(painter, QSizeF(self.size()))
        painter.end()


def use_colony_loader() -> bool:
    """Make the SDK show :class:`ColonyLoader` in this process.

    Call before ``run_ui_daemon()``, which looks its loader up as it starts.
    With an SDK that has no such loader this changes nothing, and the module
    opens with whatever that SDK shows.
    """
    try:
        from karcytics_sdk.plugin import galactic_loader
    except ImportError:
        logger.warning("This SDK has no loading screen to replace.")
        return False
    if not hasattr(galactic_loader, "GalacticLoader"):
        logger.warning("This SDK's loading screen has changed; keeping its own.")
        return False
    galactic_loader.GalacticLoader = ColonyLoader  # type: ignore[assignment,misc]
    return True

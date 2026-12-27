"""The four intro animations: opening, demo, Plasmid Assembly and CRISPR Design.

Each scene is a function of ``self.now`` (milliseconds) and nothing else, so
any moment can be drawn on its own.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from karcytics_sdk.plugin.theme_fallback import Colors
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QWidget

from ...analysis.parts.components import CDS, RBS, Promoter, Terminator
from ..canvas.circuit_canvas import (
    CDS_COLOUR,
    INSULATOR_COLOUR,
    PROMOTER_COLOUR,
    RBS_COLOUR,
    TERMINATOR_COLOUR,
)
from .intro_overlay import IntroOverlay, ease, mix

HALF_LINE = 500.0  # the empty design canvas draws its backbone from -500 to 500


def _pen(colour: QColor | str, width: float) -> QPen:
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _font(pixels: int, *, mono: bool = False) -> QFont:
    font = QFont("monospace" if mono else "sans-serif")
    font.setStyleHint(QFont.StyleHint.Monospace if mono else QFont.StyleHint.SansSerif)
    font.setPixelSize(pixels)
    font.setWeight(QFont.Weight.DemiBold)
    return font


def _centred(painter: QPainter, x: float, baseline: float, text: str) -> None:
    painter.drawText(
        QRectF(x - 200, baseline - 40, 400, 48),
        Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
        text,
    )


# ── Opening ───────────────────────────────────────────────────────────────


class HelixIntro(IntroOverlay):
    """A double helix that flattens into the design canvas's own backbone."""

    DURATION_MS = 1800
    CLEAR_FROM_MS = 1190
    TURNS = 3
    RUNGS = 48

    def __init__(self, panel: QWidget, canvas: Any) -> None:
        super().__init__(panel)
        self._canvas = canvas

    def _backbone(self) -> tuple[QPointF, QPointF]:
        """Ends of the empty canvas's backbone, wherever the window puts them."""
        view = self._canvas.viewport()
        left, right = (
            QPointF(view.mapTo(self.parentWidget(), self._canvas.mapFromScene(x, 0)))
            for x in (-HALF_LINE, HALF_LINE)
        )
        return left, right

    def paint_scene(self, painter: QPainter) -> None:
        left, right = self._backbone()
        width = right.x() - left.x()
        flat = ease(self.now, 630, 1260)
        grown = ease(self.now, 0, 450)
        height = 80 * (1 - flat)
        turn = self.now / 200
        line = QColor(Colors.FG_SECONDARY)

        def at(fraction: float, phase: float) -> QPointF:
            angle = fraction * 2 * math.pi * self.TURNS + turn + phase
            return QPointF(
                left.x() + width * (0.5 + (fraction - 0.5) * grown),
                left.y() + height * math.sin(angle),
            )

        clear = 1 - ease(self.now, self.CLEAR_FROM_MS, self.DURATION_MS)
        painter.setOpacity(0.55 * (1 - flat) * clear)
        painter.setPen(_pen(line, 2))
        for i in range(1, self.RUNGS):
            painter.drawLine(at(i / self.RUNGS, 0), at(i / self.RUNGS, math.pi))

        painter.setOpacity(clear)
        for name, phase in (("DNA_PRIMARY", 0.0), ("DNA_SECONDARY", math.pi)):
            painter.setPen(_pen(mix(QColor(getattr(Colors, name)), line, flat), 5 - 2 * flat))
            painter.drawPolyline(QPolygonF([at(i / 160, phase) for i in range(161)]))


# ── Demo ──────────────────────────────────────────────────────────────────


class CircuitIntro(IntroOverlay):
    """The demo strand assembles, its repression closes, and it oscillates.

    Drawn from the strand and the simulation result it is handed, so it cannot
    show a circuit or a curve that the demo did not load.
    """

    DURATION_MS = 2800
    CLEAR_FROM_MS = 2350
    LINE_Y = -20.0
    PLOT_Y = 235.0
    PLOT_HEIGHT = 150.0
    PLOT_MINUTES = 140.0

    def __init__(self, target: QWidget, parts: Sequence[Any], result: Any = None) -> None:
        super().__init__(target)
        self._parts = list(parts)
        self._pitch = 2 * HALF_LINE / max(1, len(self._parts))
        genes = [i for i, part in enumerate(self._parts) if isinstance(part, CDS)]
        self._gene_order = {self._parts[i].product: n for n, i in enumerate(genes)}
        gene_at = {self._parts[i].product: i for i in genes}
        self._links = [
            (gene_at[name], i, self._gene_order[name])
            for i, part in enumerate(self._parts)
            if isinstance(part, Promoter)
            for name in (part.repressors or [])
            if name in gene_at
        ]
        self._links.sort(key=lambda link: link[2])
        self._curves = self._scaled_curves(result)

    def _scaled_curves(self, result: Any) -> list[tuple[int, list[QPointF]]]:
        """The first oscillations of each gene, as points in the scene."""
        if result is None or not getattr(result, "success", False):
            return []
        times = list(result.time_points)
        shown = [i for i, t in enumerate(times) if t <= self.PLOT_MINUTES]
        if len(shown) < 2:  # noqa: PLR2004 - a line needs two points
            return []
        span = times[shown[-1]] - times[0]
        series = result.species_concentrations
        peak = max((max(values[: len(shown)]) for values in series.values()), default=0.0)
        if peak <= 0 or span <= 0:
            return []
        curves = []
        for part in self._parts:
            if not isinstance(part, CDS):
                continue
            # A trace is labelled "LacI (E. coli lac operon)" where the source is known.
            names = (part.product, part.name)
            values = next((v for key, v in series.items() if key.split(" (")[0] in names), None)
            if values is None:
                continue
            points = [
                QPointF(
                    -HALF_LINE + 2 * HALF_LINE * (times[i] - times[0]) / span,
                    self.PLOT_Y - self.PLOT_HEIGHT * values[i] / peak,
                )
                for i in shown
            ]
            curves.append((self._gene_order[part.product], points))
        return curves

    def _x(self, index: int) -> float:
        return -HALF_LINE + self._pitch * (index + 0.5)

    @staticmethod
    def _colour(order: int) -> QColor:
        palette = list(Colors.CHART_COLORS)
        return QColor(palette[order % len(palette)])

    def paint_scene(self, painter: QPainter) -> None:
        self.enter_scene(painter)
        fade = 1 - ease(self.now, 2250, 2650)
        painter.setOpacity(fade)
        reach = HALF_LINE * ease(self.now, 0, 380)
        painter.setPen(_pen(Colors.FG_SECONDARY, 3))
        painter.drawLine(QPointF(-reach, self.LINE_Y), QPointF(reach, self.LINE_Y))

        stagger = 740 / max(1, len(self._parts))
        for i, part in enumerate(self._parts):
            grown = ease(self.now, 260 + i * stagger, 480 + i * stagger)
            if grown > 0:
                painter.save()
                painter.setOpacity(grown * fade)
                painter.translate(self._x(i), self.LINE_Y)
                pop = grown + 0.25 * math.sin(grown * math.pi)
                painter.scale(pop, pop)
                self._draw_part(painter, part)
                painter.restore()

        painter.setOpacity(fade)
        for n, (source, target, order) in enumerate(self._links):
            self._draw_repression(painter, source, target, self._colour(order), n)
        self._draw_curves(painter)

    def _draw_part(self, painter: QPainter, part: Any) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        if isinstance(part, Promoter):
            painter.setBrush(QColor(PROMOTER_COLOUR))
            painter.drawPolygon(QPolygonF([QPointF(13, -46), QPointF(24, -40), QPointF(13, -34)]))
            painter.setPen(_pen(PROMOTER_COLOUR, 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolyline(QPolygonF([QPointF(-12, 0), QPointF(-12, -40), QPointF(13, -40)]))
        elif isinstance(part, RBS):
            painter.setBrush(QColor(RBS_COLOUR))
            painter.drawPie(QRectF(-15, -15, 30, 30), 0, 180 * 16)
        elif isinstance(part, CDS):
            painter.setBrush(QColor(CDS_COLOUR))
            corners = ((-40, -15), (20, -15), (40, 0), (20, 15), (-40, 15))
            painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in corners]))
            painter.setPen(QColor(Colors.FG_PRIMARY))
            painter.setFont(_font(17))
            _centred(painter, 0, 40, part.product)
        elif isinstance(part, Terminator):
            painter.setPen(_pen(TERMINATOR_COLOUR, 3))
            painter.drawLine(QPointF(0, 0), QPointF(0, -35))
            painter.drawLine(QPointF(-15, -35), QPointF(15, -35))
        else:
            painter.setBrush(QColor(INSULATOR_COLOUR))
            painter.drawRect(QRectF(-10, -10, 20, 20))

    def _draw_repression(
        self, painter: QPainter, source: int, target: int, colour: QColor, order: int
    ) -> None:
        drawn = ease(self.now, 1080 + order * 130, 1400 + order * 130)
        if drawn <= 0:
            return
        x1, x2 = self._x(source), self._x(target) - 4
        # Tall enough to clear the parts between, but never out of the scene.
        peak = max(-430.0, -90 - abs(x1 - x2) * 0.28)

        def at(v: float) -> QPointF:
            return QPointF(
                (1 - v) ** 2 * x1 + v * (1 - v) * (x1 + x2) + v * v * x2,
                self.LINE_Y + (1 - v) ** 2 * -18 + 2 * v * (1 - v) * peak + v * v * -54,
            )

        steps = max(2, math.ceil(drawn * 40))
        painter.setPen(_pen(colour, 2.5))
        painter.drawPolyline(QPolygonF([at(drawn * i / steps) for i in range(steps + 1)]))
        if drawn >= 1:
            painter.setPen(_pen(colour, 4))
            end = at(1)
            painter.drawLine(end + QPointF(-10, 0), end + QPointF(10, 0))

    def _draw_curves(self, painter: QPainter) -> None:
        reach = max(0.0, min(1.0, (self.now - 1350) / 900))
        if reach <= 0 or not self._curves:
            return
        painter.setPen(_pen(Colors.BORDER, 1.5))
        painter.drawLine(QPointF(-HALF_LINE, self.PLOT_Y), QPointF(HALF_LINE, self.PLOT_Y))
        for order, points in self._curves:
            painter.setPen(_pen(self._colour(order), 3))
            painter.drawPolyline(QPolygonF(points[: max(2, round(reach * len(points)))]))


# ── Plasmid Assembly ──────────────────────────────────────────────────────


class PlasmidIntro(IntroOverlay):
    """A plasmid draws itself, EcoRI cuts it once, and the ring unrolls.

    The ring and the line are one curve whose bend goes to zero. Its length
    never changes, so nothing is stretched on the way.
    """

    DURATION_MS = 2200
    CLEAR_FROM_MS = 1600
    RADIUS = HALF_LINE / math.pi
    #: Start and end along the ring, and colour.
    FEATURES = (
        (0.04, 0.13, PROMOTER_COLOUR),
        (0.17, 0.24, RBS_COLOUR),
        (0.27, 0.55, CDS_COLOUR),
        (0.60, 0.68, TERMINATOR_COLOUR),
        (0.74, 0.92, INSULATOR_COLOUR),
    )

    def paint_scene(self, painter: QPainter) -> None:
        self.enter_scene(painter)
        opened = ease(self.now, 1000, 1590)
        bend = max(1e-6, (1 - opened) / self.RADIUS)
        base = self.RADIUS * (1 - opened)
        spin = 2.2 * (1 - ease(self.now, 0, 1000))
        cos, sin = math.cos(spin), math.sin(spin)

        def at(fraction: float) -> QPointF:
            angle = (fraction - 0.5) * 2 * HALF_LINE * bend
            x = math.sin(angle) / bend
            y = base - 2 * math.sin(angle / 2) ** 2 / bend
            return QPointF(x * cos - y * sin, x * sin + y * cos)

        def stretch(start: float, end: float) -> QPolygonF:
            return QPolygonF([at(start + (end - start) * i / 100) for i in range(101)])

        painter.setOpacity(1 - ease(self.now, 1700, 2150))
        painter.setPen(_pen(Colors.FG_SECONDARY, 3))
        painter.drawPolyline(stretch(0, ease(self.now, 0, 620)))

        painter.setOpacity(1 - ease(self.now, 1450, 1900))
        for i, (start, end, colour) in enumerate(self.FEATURES):
            grown = ease(self.now, 350 + i * 90, 640 + i * 90)
            if grown > 0:
                painter.setPen(_pen(colour, 13 - 8 * opened))
                painter.drawPolyline(stretch(start, start + (end - start) * grown))

        cut = ease(self.now, 820, 960) * (1 - ease(self.now, 1080, 1250))
        if cut > 0:
            top = -self.RADIUS
            painter.setOpacity(cut)
            painter.setPen(_pen(Colors.ACCENT_PRIMARY, 3))
            painter.drawLine(QPointF(0, top - 46), QPointF(0, top + 26))
            painter.setPen(QColor(Colors.FG_PRIMARY))
            painter.setFont(_font(20))
            _centred(painter, 0, top - 58, "EcoRI")


# ── CRISPR Design ─────────────────────────────────────────────────────────

#: Bases shown, and the distance from the middle of them (the cut) to the PAM.
_BASES = 40
_CUT_TO_PAM = 3
_GUIDE = 20
#: Used when the tab's sequence has no usable site: from the lac promoter, BBa_R0010.
_FALLBACK_SITE = "GTTGGCCGATTCATTAATGCAGCTGGCACGACAGGTTTCC"
_COMPLEMENT = str.maketrans("ACGT", "TGCA")


def find_cut_site(sequence: str) -> str:
    """Forty bases of ``sequence`` with an SpCas9 cut in the middle.

    The PAM is NGG, and the cut falls three bases before it.
    """
    bases = "".join(sequence.upper().split())
    if bases and set(bases) <= set("ACGT"):
        half = _BASES // 2
        for start in range(len(bases) - _BASES + 1):
            pam = start + half + _CUT_TO_PAM
            if bases[pam + 1 : pam + 3] == "GG":
                return bases[start : start + _BASES]
    return _FALLBACK_SITE


class CrisprIntro(IntroOverlay):
    """A guide finds its site, Cas9 cuts, and the cover parts along the cut."""

    DURATION_MS = 2000
    PART_FROM_MS = 1250
    STEP = 2 * HALF_LINE / _BASES

    def __init__(self, target: QWidget, sequence: str = "") -> None:
        super().__init__(target)
        self._site = find_cut_site(sequence)
        self._curtain: QPixmap | None = None

    def paint_cover(self, painter: QPainter) -> None:
        """Nothing: the cover belongs to the scene, because it moves."""

    def paint_scene(self, painter: QPainter) -> None:
        if self.now < self.PART_FROM_MS:
            self._draw_page(painter)
            return
        # Laying out eighty letters is the slow part, so the two halves are
        # slid from one picture instead of being drawn again each frame.
        curtain = self._curtain
        if curtain is None or curtain.deviceIndependentSize().toSize() != self.size():
            curtain = self._curtain = self._snapshot()
        gap = ease(self.now, self.PART_FROM_MS, self.DURATION_MS) * (self.width() / 2 + 4)
        half = self.width() / 2
        height = float(self.height())
        ratio = curtain.devicePixelRatio()
        for x, source_x in ((-gap, 0.0), (half + gap, half)):
            painter.drawPixmap(
                QRectF(x, 0, half, height),
                curtain,
                QRectF(source_x * ratio, 0, half * ratio, height * ratio),
            )
        painter.setPen(_pen(Colors.ACCENT_PRIMARY, 3))
        for x in (half - gap, half + gap):
            painter.drawLine(QPointF(x, 0), QPointF(x, height))

    def _snapshot(self) -> QPixmap:
        ratio = self.devicePixelRatioF()
        picture = QPixmap(self.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._draw_page(painter)
        painter.end()
        return picture

    def _draw_page(self, painter: QPainter) -> None:
        now = min(self.now, float(self.PART_FROM_MS))
        painter.fillRect(self.rect(), QColor(Colors.BG_DARKEST))
        self.enter_scene(painter)
        found = ease(now, 820, 950)
        guide_from = _BASES // 2 + _CUT_TO_PAM - _GUIDE
        pam_from = guide_from + _GUIDE

        if found > 0:
            for start, count, name, strength in (
                (guide_from, _GUIDE, "DNA_SECONDARY", 0.35),
                (pam_from, 3, "ACCENT_WARNING", 0.6),
            ):
                painter.setOpacity(found * strength)
                painter.fillRect(
                    QRectF(-HALF_LINE + start * self.STEP, -38, count * self.STEP, 32),
                    QColor(getattr(Colors, name)),
                )

        painter.setFont(_font(25, mono=True))
        painter.setPen(QColor(Colors.FG_PRIMARY))
        for i, base in enumerate(self._site):
            shown = ease(now, i * 6, 140 + i * 6)
            x = -HALF_LINE + (i + 0.5) * self.STEP
            painter.setOpacity(shown)
            _centred(painter, x, -10, base)
            painter.setOpacity(shown * 0.6)
            _centred(painter, x, 30, base.translate(_COMPLEMENT))

        slide = -160 * (1 - ease(now, 150, 820))
        painter.setOpacity(ease(now, 100, 250))
        painter.setPen(_pen(Colors.ACCENT_PRIMARY, 3))
        outline = QPainterPath()
        outline.addRoundedRect(
            QRectF(
                -HALF_LINE + guide_from * self.STEP - 14 + slide,
                -64,
                (_GUIDE + 3) * self.STEP + 28,
                124,
            ),
            34,
            34,
        )
        painter.drawPath(outline)

        painter.setOpacity(ease(now, 900, 1000))
        painter.setPen(QColor(Colors.FG_PRIMARY))
        painter.setFont(_font(20))
        _centred(painter, -HALF_LINE + (pam_from + 1.5) * self.STEP, -80, "PAM")

        cut = ease(now, 1020, 1200)
        if cut > 0:
            painter.setOpacity(cut)
            painter.setPen(_pen(Colors.ACCENT_PRIMARY, 4))
            painter.drawLine(QPointF(0, -120 * cut), QPointF(0, 120 * cut))

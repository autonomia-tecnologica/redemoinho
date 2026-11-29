#!/usr/bin/env python3
"""Fractal sheets for A4 printing — single-file Qt app.

    fractals.py

A page on screen, white against the Qt chrome, laid out exactly like a sheet printed on a
<marca-impressora> <modelo-impressora>: 210x297mm, nothing drawn within 5mm of the edge (sequencer-score's
conservative figure for this exact printer). Pick a fractal, tune it, print it. The formula or
recursive rule behind whatever is on the page is always shown next to the controls.

Fractals are generated from an arbitrary complex equation (sympy-parsed, "z**2 + c" style,
Julia or Mandelbrot convention) and from closed-form IFS / L-system constructions: fractal
tree, Pythagoras tree, Sierpinski triangle/carpet, Vicsek cross, Koch snowflake, dragon curve,
Hilbert curve, Levy C curve, Barnsley fern, Apollonian gasket.

Names, comments and docstrings are English; every string the user reads is Portuguese.
"""

from __future__ import annotations

import cmath
import math
import random
import sys
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import sympy as sp
from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPen,
    QPolygonF,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# ============================================================================================
# Fractal geometry generators
#
# Each function returns a `Drawing`: lines, filled polygons, points and/or circles in an
# arbitrary local coordinate space. `bounds` is computed from whatever was actually produced,
# so the caller can fit the shape into any target rectangle without knowing its native scale.
# No Qt here — this section only does geometry.
# ============================================================================================

Point = tuple[float, float]
Segment = tuple[float, float, float, float]
Polygon = list[Point]
Circle = tuple[float, float, float]  # center x, center y, radius


@dataclass
class Drawing:
    lines: list[Segment] = field(default_factory=list)
    polygons: list[Polygon] = field(default_factory=list)
    points: list[Point] = field(default_factory=list)
    circles: list[Circle] = field(default_factory=list)
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)


def _bounds(
    lines: list[Segment],
    polygons: list[Polygon],
    points: list[Point],
    circles: list[Circle] = (),
) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for x1, y1, x2, y2 in lines:
        xs += [x1, x2]
        ys += [y1, y2]
    for polygon in polygons:
        for x, y in polygon:
            xs.append(x)
            ys.append(y)
    for x, y in points:
        xs.append(x)
        ys.append(y)
    for x, y, r in circles:
        xs += [x - r, x + r]
        ys += [y - r, y + r]
    if not xs:
        return (0.0, 0.0, 1.0, 1.0)
    return (min(xs), min(ys), max(xs), max(ys))


def _l_system(start: str, rules: dict[str, str], iterations: int) -> str:
    s = start
    for _ in range(iterations):
        s = "".join(rules.get(ch, ch) for ch in s)
    return s


def _turtle(instructions: str, angle_deg: float) -> Drawing:
    """Walks an L-system string: F draws forward one unit, + / - turn the heading."""
    angle = math.radians(angle_deg)
    x, y, heading = 0.0, 0.0, 0.0
    lines: list[Segment] = []
    for ch in instructions:
        if ch == "F":
            x2, y2 = x + math.cos(heading), y + math.sin(heading)
            lines.append((x, y, x2, y2))
            x, y = x2, y2
        elif ch == "+":
            heading += angle
        elif ch == "-":
            heading -= angle
    return Drawing(lines=lines, bounds=_bounds(lines, [], []))


def fractal_tree(depth: int, angle_deg: float, ratio: float) -> Drawing:
    """A branching tree: each branch splits in two, shrinking by `ratio` and opening by
    `angle_deg` on either side of its parent's heading."""
    angle = math.radians(angle_deg)
    lines: list[Segment] = []

    def branch(x: float, y: float, length: float, heading: float, left: int) -> None:
        if left == 0 or length < 0.002:
            return
        x2 = x + length * math.sin(heading)
        y2 = y - length * math.cos(heading)
        lines.append((x, y, x2, y2))
        branch(x2, y2, length * ratio, heading - angle, left - 1)
        branch(x2, y2, length * ratio, heading + angle, left - 1)

    branch(0.0, 0.0, 1.0, 0.0, depth)
    return Drawing(lines=lines, bounds=_bounds(lines, [], []))


def sierpinski_triangle(depth: int) -> Drawing:
    """The classic gasket: an equilateral triangle, recursively split into 3 corner triangles
    with the middle one discarded, kept as filled polygons."""
    triangles: list[Polygon] = []

    def midpoint(a: Point, b: Point) -> Point:
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    def subdivide(p1: Point, p2: Point, p3: Point, left: int) -> None:
        if left == 0:
            triangles.append([p1, p2, p3])
            return
        m12, m23, m31 = midpoint(p1, p2), midpoint(p2, p3), midpoint(p3, p1)
        subdivide(p1, m12, m31, left - 1)
        subdivide(m12, p2, m23, left - 1)
        subdivide(m31, m23, p3, left - 1)

    subdivide((0.0, 0.0), (1.0, 0.0), (0.5, math.sqrt(3) / 2), depth)
    return Drawing(polygons=triangles, bounds=_bounds([], triangles, []))


def sierpinski_carpet(depth: int) -> Drawing:
    """A square, split into a 3x3 grid with the center cell removed, kept as filled squares."""
    squares: list[tuple[float, float, float]] = []

    def subdivide(x: float, y: float, size: float, left: int) -> None:
        if left == 0:
            squares.append((x, y, size))
            return
        step = size / 3
        for i in range(3):
            for j in range(3):
                if i == 1 and j == 1:
                    continue
                subdivide(x + i * step, y + j * step, step, left - 1)

    subdivide(0.0, 0.0, 1.0, depth)
    polygons = [
        [(x, y), (x + size, y), (x + size, y + size), (x, y + size)] for x, y, size in squares
    ]
    return Drawing(polygons=polygons, bounds=_bounds([], polygons, []))


def koch_snowflake(depth: int) -> Drawing:
    """An equilateral triangle with each side replaced, recursively, by a Koch bump."""

    def koch(p1: Point, p2: Point, left: int) -> list[Point]:
        if left == 0:
            return [p1, p2]
        dx, dy = (p2[0] - p1[0]) / 3, (p2[1] - p1[1]) / 3
        a = p1
        b = (p1[0] + dx, p1[1] + dy)
        d = (p1[0] + 2 * dx, p1[1] + 2 * dy)
        ang = -math.pi / 3
        bx, by = d[0] - b[0], d[1] - b[1]
        c = (
            b[0] + bx * math.cos(ang) - by * math.sin(ang),
            b[1] + bx * math.sin(ang) + by * math.cos(ang),
        )
        return koch(a, b, left - 1)[:-1] + koch(b, c, left - 1)[:-1] + koch(c, d, left - 1)[:-1] + koch(d, p2, left - 1)

    p1, p2, p3 = (0.0, 0.0), (1.0, 0.0), (0.5, math.sqrt(3) / 2)
    pts = koch(p1, p2, depth)[:-1] + koch(p2, p3, depth)[:-1] + koch(p3, p1, depth)
    lines = [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]
    return Drawing(lines=lines, bounds=_bounds(lines, [], []))


def dragon_curve(depth: int) -> Drawing:
    """The Heighway dragon: L-system X -> X+YF+, Y -> -FX-Y, angle 90 degrees."""
    s = _l_system("FX", {"X": "X+YF+", "Y": "-FX-Y"}, depth)
    return _turtle(s, 90.0)


def hilbert_curve(depth: int) -> Drawing:
    """The Hilbert space-filling curve: L-system A -> -BF+AFA+FB-, B -> +AF-BFB-FA+,
    angle 90 degrees."""
    s = _l_system("A", {"A": "-BF+AFA+FB-", "B": "+AF-BFB-FA+"}, depth)
    return _turtle(s, 90.0)


def levy_c_curve(depth: int) -> Drawing:
    """The Levy C curve: L-system F -> +F--F+, angle 45 degrees."""
    s = _l_system("F", {"F": "+F--F+"}, depth)
    return _turtle(s, 45.0)


def pythagoras_tree(depth: int, angle_deg: float = 45.0) -> Drawing:
    """A square with a right triangle erected on top, splitting its hypotenuse's two legs into
    two smaller squares — recursive, the classic tiled tree. `angle_deg` sets where the right
    angle of that triangle sits (45 = symmetric; off-center angles lean the tree)."""
    angle = math.radians(angle_deg)
    lines: list[Segment] = []

    def square_from_base(bl: Point, br: Point) -> list[Point]:
        dx, dy = br[0] - bl[0], br[1] - bl[1]
        up = (-dy, dx)
        tl = (bl[0] + up[0], bl[1] + up[1])
        tr = (br[0] + up[0], br[1] + up[1])
        return [bl, br, tr, tl]

    def recurse(bl: Point, br: Point, left: int) -> None:
        square = square_from_base(bl, br)
        for i in range(4):
            x1, y1 = square[i]
            x2, y2 = square[(i + 1) % 4]
            lines.append((x1, y1, x2, y2))
        if left == 0:
            return
        tl, tr = square[3], square[2]
        side = math.hypot(br[0] - bl[0], br[1] - bl[1])
        heading = math.atan2(tr[1] - tl[1], tr[0] - tl[0])
        left_len, right_len = side * math.cos(angle), side * math.sin(angle)
        apex = (
            tl[0] + left_len * math.cos(heading + angle),
            tl[1] + left_len * math.sin(heading + angle),
        )
        recurse(tl, apex, left - 1)
        recurse(apex, tr, left - 1)

    recurse((0.0, 0.0), (1.0, 0.0), depth)
    return Drawing(lines=lines, bounds=_bounds(lines, [], []))


def vicsek_fractal(depth: int) -> Drawing:
    """A square split into a 3x3 grid, keeping only the center cell and its 4 edge neighbors
    (a plus sign) — recursive, filled squares."""
    keep = {(1, 1), (0, 1), (2, 1), (1, 0), (1, 2)}
    squares: list[tuple[float, float, float]] = []

    def subdivide(x: float, y: float, size: float, left: int) -> None:
        if left == 0:
            squares.append((x, y, size))
            return
        step = size / 3
        for i in range(3):
            for j in range(3):
                if (i, j) in keep:
                    subdivide(x + i * step, y + j * step, step, left - 1)

    subdivide(0.0, 0.0, 1.0, depth)
    polygons = [
        [(x, y), (x + size, y), (x + size, y + size), (x, y + size)] for x, y, size in squares
    ]
    return Drawing(polygons=polygons, bounds=_bounds([], polygons, []))


def apollonian_gasket(depth: int, min_radius: float = 0.012) -> Drawing:
    """The Apollonian gasket: start from 3 mutually tangent circles (one enclosing, two filling
    it), then repeatedly find the circle tangent to each trio via the complex Descartes Circle
    Theorem, recursing into the new gaps it creates.

    Curvature-center products (k*z, "Vieta jump") give the second solution of that theorem for
    free once the first is known by square roots — that's what makes the recursion exact instead
    of drifting from accumulated sqrt rounding.
    """

    def seed(k1: float, k2: float, k3: float, z1: complex, z2: complex, z3: complex, sign: float):
        k4 = k1 + k2 + k3 + sign * 2 * cmath.sqrt(k1 * k2 + k2 * k3 + k3 * k1)
        z4 = (
            k1 * z1 + k2 * z2 + k3 * z3
            + sign * 2 * cmath.sqrt(k1 * k2 * z1 * z2 + k2 * k3 * z2 * z3 + k3 * k1 * z3 * z1)
        ) / k4
        return k4, z4

    def other_root(quad: list[tuple[float, complex]], replace_idx: int) -> tuple[float, complex]:
        ks = [k for k, _ in quad]
        ws = [k * z for k, z in quad]
        rest_k = sum(ks) - ks[replace_idx]
        rest_w = sum(ws) - ws[replace_idx]
        new_k = 2 * rest_k - ks[replace_idx]
        new_w = 2 * rest_w - ws[replace_idx]
        return new_k, new_w / new_k

    circles: list[Circle] = []
    k_outer, z_outer = -1.0, complex(0, 0)
    k_left, z_left = 2.0, complex(-0.5, 0)
    k_right, z_right = 2.0, complex(0.5, 0)
    for k, z in ((k_outer, z_outer), (k_left, z_left), (k_right, z_right)):
        circles.append((z.real, z.imag, abs(1 / k)))

    def recurse(quad: list[tuple[float, complex]], skip_idx: int, left: int) -> None:
        if left <= 0:
            return
        for i in range(4):
            if i == skip_idx:
                continue
            new_k, new_z = other_root(quad, i)
            radius = abs(1.0 / new_k)
            if radius < min_radius:
                continue
            circles.append((new_z.real, new_z.imag, radius))
            new_quad = list(quad)
            new_quad[i] = (new_k, new_z)
            recurse(new_quad, i, left - 1)

    for sign in (1.0, -1.0):
        k4, z4 = seed(k_outer, k_left, k_right, z_outer, z_left, z_right, sign)
        circles.append((z4.real, z4.imag, abs(1 / k4)))
        quad = [(k_outer, z_outer), (k_left, z_left), (k_right, z_right), (k4, z4)]
        recurse(quad, 3, depth)

    return Drawing(circles=circles, bounds=_bounds([], [], [], circles))


def barnsley_fern(n_points: int, seed: int = 0) -> Drawing:
    """Barnsley's fern: a chaos game over 4 affine maps, picked by fixed probabilities."""
    rng = random.Random(seed)
    x, y = 0.0, 0.0
    points: list[Point] = []
    for _ in range(n_points):
        r = rng.random()
        if r < 0.01:
            x, y = 0.0, 0.16 * y
        elif r < 0.86:
            x, y = 0.85 * x + 0.04 * y, -0.04 * x + 0.85 * y + 1.6
        elif r < 0.93:
            x, y = 0.2 * x - 0.26 * y, 0.23 * x + 0.22 * y + 1.6
        else:
            x, y = -0.15 * x + 0.28 * y, 0.26 * x + 0.24 * y + 0.44
        points.append((x, y))
    return Drawing(points=points, bounds=_bounds([], [], points))


# ============================================================================================
# Turning an arbitrary complex equation into a fractal raster
#
# The user types z_(n+1) = f(z_n, c) as ordinary math ("z**2 + c", "z**3 - c", "sin(z) + c",
# ...). sympy parses it — it already understands complex numbers and standard functions, and
# `lambdify` turns the parsed expression into a function that runs over whole numpy arrays at
# once, which is what makes a full-page raster fast enough to regenerate on demand.
#
# Julia mode starts every pixel as its own z0 and iterates against one fixed c. Mandelbrot mode
# does the opposite: every pixel is its own c, iterated from a shared z0=0 — the one specific
# case that makes `z**2 + c` *the* Mandelbrot set. A pixel is painted black if the iteration
# count where it escaped (or max_iter, if it never does) is even — that binary decomposition is
# what turns the raw escape times into the banded, contoured look, and it is pure black/white
# with no gradient to begin with, which is what a monochrome laser actually prints well.
# ============================================================================================

Z_SYMBOL, C_SYMBOL = sp.symbols("z c")


class FormulaError(Exception):
    """The text the user typed isn't a formula in z and c."""


@dataclass
class Formula:
    text: str
    fn: Callable


def compile_formula(text: str) -> Formula:
    try:
        expr = sp.sympify(text, locals={"z": Z_SYMBOL, "c": C_SYMBOL})
    except (sp.SympifyError, TypeError, SyntaxError) as problem:
        raise FormulaError(f"não entendi essa fórmula: {problem}") from problem

    extra = expr.free_symbols - {Z_SYMBOL, C_SYMBOL}
    if extra:
        names = ", ".join(sorted(str(s) for s in extra))
        raise FormulaError(f"só z e c são permitidos, não: {names}")

    fn = sp.lambdify((Z_SYMBOL, C_SYMBOL), expr, modules=["numpy"])
    try:
        fn(np.array([1.0 + 1.0j]), np.array([0.0 + 0.0j]))
    except Exception as problem:  # noqa: BLE001 - surfaces any numpy/lambdify failure to the user
        raise FormulaError(f"não consegui calcular essa fórmula: {problem}") from problem
    return Formula(text=text, fn=fn)


def escape_raster(
    formula: Formula,
    c_value: complex,
    width_px: int,
    height_px: int,
    half_width: float,
    max_iter: int,
    escape_radius: float = 2.0,
    mandelbrot: bool = False,
    center: complex = 0j,
) -> np.ndarray:
    """A `height_px x width_px` boolean array, True where the pixel should print black."""
    half_height = half_width * height_px / width_px
    xs = np.linspace(center.real - half_width, center.real + half_width, width_px)
    ys = np.linspace(center.imag - half_height, center.imag + half_height, height_px)
    x_grid, y_grid = np.meshgrid(xs, ys)
    grid = (x_grid + 1j * y_grid).astype(np.complex128)
    if mandelbrot:
        z = np.zeros_like(grid)
        c = grid
    else:
        z = grid.copy()
        c = np.full(grid.shape, c_value, dtype=np.complex128)

    counts = np.full(z.shape, max_iter, dtype=np.int32)
    escaped = np.zeros(z.shape, dtype=bool)
    for i in range(max_iter):
        active = ~escaped
        if not active.any():
            break
        z[active] = formula.fn(z[active], c[active])
        newly = active & (np.abs(z) > escape_radius) & np.isfinite(z)
        counts[newly] = i
        escaped |= newly
        z[~np.isfinite(z)] = escape_radius * 2  # keep NaN/inf from poisoning later iterations

    return (counts % 2) == 0


# ============================================================================================
# The A4 page widget: draws the fractal on screen (white page, contrasting with the Qt chrome
# around it) and renders the exact same geometry to a printer.
#
# Page and margin follow the same architecture as sequencer-score: the page is 210x297mm, full
# white, with nothing ever drawn outside `--print-margin` from its edge. That margin ships here
# at 5mm — the conservative figure sequencer-score settled on for a monochrome laser after not
# finding an official spec for this exact printer (<marca-impressora> <modelo-impressora>, 600x600dpi): small enough
# to use the sheet, safe enough that nothing gets clipped.
# ============================================================================================

PAGE_WIDTH_MM = 210.0
PAGE_HEIGHT_MM = 297.0
PRINT_MARGIN_MM = 5.0
PRINTABLE_WIDTH_MM = PAGE_WIDTH_MM - 2 * PRINT_MARGIN_MM
PRINTABLE_HEIGHT_MM = PAGE_HEIGHT_MM - 2 * PRINT_MARGIN_MM

# Equation fractals are rasters, not vectors: generated once at this resolution (about 10
# pixels/mm), shown shrunk on screen and printed with a small, harmless nearest-neighbor
# upscale to the printer's native resolution — regenerating at full 600dpi on every print would
# take tens of seconds for no visible gain in this kind of banded pattern.
RASTER_WIDTH_PX = 2000
RASTER_HEIGHT_PX = round(RASTER_WIDTH_PX * PRINTABLE_HEIGHT_MM / PRINTABLE_WIDTH_MM)


def _raster_to_qimage(mask: np.ndarray) -> QImage:
    gray = np.where(mask, 0, 255).astype(np.uint8)
    gray = np.ascontiguousarray(gray)
    height, width = gray.shape
    image = QImage(gray.data, width, height, width, QImage.Format_Grayscale8)
    return image.copy()  # detach from `gray` before it goes out of scope


class PageCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.drawing: Drawing | None = None
        self.raster: QImage | None = None
        self.line_width_mm = 0.3
        self.dot_radius_mm = 0.25
        self.setMinimumSize(300, 420)

    def set_drawing(self, drawing: Drawing) -> None:
        self.drawing = drawing
        self.raster = None
        self.update()

    def set_raster(self, mask: np.ndarray) -> None:
        self.raster = _raster_to_qimage(mask)
        self.drawing = None
        self.update()

    def set_line_width_mm(self, value: float) -> None:
        self.line_width_mm = value
        self.update()

    # -- screen

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(60, 60, 60))

        scale = min(self.width() / PAGE_WIDTH_MM, self.height() / PAGE_HEIGHT_MM) * 0.94
        page_w, page_h = PAGE_WIDTH_MM * scale, PAGE_HEIGHT_MM * scale
        ox, oy = (self.width() - page_w) / 2, (self.height() - page_h) / 2

        painter.save()
        painter.translate(ox, oy)
        painter.scale(scale, scale)
        painter.fillRect(QRectF(0, 0, PAGE_WIDTH_MM, PAGE_HEIGHT_MM), Qt.white)
        painter.setPen(QPen(QColor(150, 150, 150), 0.3 / scale))
        painter.drawRect(QRectF(0, 0, PAGE_WIDTH_MM, PAGE_HEIGHT_MM))
        self._paint_page(painter, show_margin_guide=True)
        painter.restore()

    # -- shared page content (screen + print)

    def _paint_page(self, painter: QPainter, show_margin_guide: bool) -> None:
        printable_w = PAGE_WIDTH_MM - 2 * PRINT_MARGIN_MM
        printable_h = PAGE_HEIGHT_MM - 2 * PRINT_MARGIN_MM
        painter.save()
        painter.translate(PRINT_MARGIN_MM, PRINT_MARGIN_MM)
        if show_margin_guide:
            guide = QPen(QColor(200, 200, 200), 0.2)
            guide.setStyle(Qt.DashLine)
            painter.setPen(guide)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(0, 0, printable_w, printable_h))
        self._paint_fractal(painter, printable_w, printable_h)
        painter.restore()

    def _paint_fractal(self, painter: QPainter, width_mm: float, height_mm: float) -> None:
        if self.raster is not None:
            painter.save()
            painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
            painter.drawImage(QRectF(0, 0, width_mm, height_mm), self.raster)
            painter.restore()
            return
        if self.drawing is None:
            return
        minx, miny, maxx, maxy = self.drawing.bounds
        dw, dh = max(maxx - minx, 1e-9), max(maxy - miny, 1e-9)
        scale = min(width_mm / dw, height_mm / dh) * 0.96
        ox = (width_mm - dw * scale) / 2 - minx * scale
        oy = (height_mm - dh * scale) / 2 - miny * scale

        painter.save()
        painter.translate(ox, oy)
        painter.scale(scale, scale)
        painter.setRenderHint(QPainter.Antialiasing)

        pen = QPen(Qt.black, self.line_width_mm / scale)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)

        if self.drawing.lines:
            for x1, y1, x2, y2 in self.drawing.lines:
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        if self.drawing.polygons:
            painter.setPen(Qt.NoPen)
            painter.setBrush(Qt.black)
            for polygon in self.drawing.polygons:
                painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in polygon]))

        if self.drawing.points:
            painter.setPen(Qt.NoPen)
            painter.setBrush(Qt.black)
            r = self.dot_radius_mm / scale
            for x, y in self.drawing.points:
                painter.drawEllipse(QPointF(x, y), r, r)

        if self.drawing.circles:
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for x, y, r in self.drawing.circles:
                painter.drawEllipse(QPointF(x, y), r, r)

        painter.restore()

    # -- print

    def print_to(self, printer: QPrinter) -> None:
        printer.setPageSize(QPageSize(QPageSize.A4))
        printer.setPageOrientation(QPageLayout.Portrait)
        printer.setFullPage(True)
        printer.setPageMargins(QMarginsF(0, 0, 0, 0))
        painter = QPainter(printer)
        try:
            px_per_mm = printer.resolution() / 25.4
            painter.scale(px_per_mm, px_per_mm)
            self._paint_page(painter, show_margin_guide=False)
        finally:
            painter.end()


# ============================================================================================
# The window: an A4 page on the left, controls on the right, and the formula behind whatever
# is on the page always visible between them.
# ============================================================================================

FRACTAL_TYPES = [
    ("tree", "Árvore fractal"),
    ("pythagoras", "Árvore de Pitágoras"),
    ("sierpinski_triangle", "Triângulo de Sierpinski"),
    ("sierpinski_carpet", "Tapete de Sierpinski"),
    ("vicsek", "Fractal de Vicsek"),
    ("koch", "Floco de neve de Koch"),
    ("dragon", "Curva do dragão"),
    ("hilbert", "Curva de Hilbert"),
    ("levy", "Curva C de Lévy"),
    ("fern", "Samambaia de Barnsley"),
    ("apollonian", "Junta de Apolônio"),
    ("equation", "Equação personalizada"),
]

# Every fractal here but the last is geometric construction, not a single formula, so what's
# "visible" for them is the recursive rule that defines them, written out like a textbook would.
FRACTAL_FORMULAS = {
    "tree": (
        "ramo(c, φ) desenha um segmento de comprimento c na direção φ\n"
        "e chama a si mesmo duas vezes a partir da ponta:\n"
        "  ramo(r·c, φ − θ)\n"
        "  ramo(r·c, φ + θ)"
    ),
    "sierpinski_triangle": (
        "Triângulo P₁P₂P₃ dividido pelos pontos médios Mᵢⱼ de cada lado;\n"
        "mantém os 3 triângulos de canto, descarta o do meio —\n"
        "recursivo em cada um dos 3 restantes."
    ),
    "sierpinski_carpet": (
        "Quadrado dividido em grade 3×3;\n"
        "remove a célula central, repete nas 8 restantes — recursivo."
    ),
    "koch": (
        "Cada segmento P₁P₂ é dividido em 3 e o terço do meio\n"
        "vira dois lados de um triângulo equilátero (um bico):\n"
        "  P₁ → A → pico → D → P₂ — recursivo em cada novo segmento."
    ),
    "dragon": (
        "L-system (ângulo 90°):\n"
        "  X → X+YF+\n"
        "  Y → −FX−Y\n"
        "F anda para frente; + / − giram a caneta ±90°."
    ),
    "fern": (
        "4 transformações afins, sorteadas por probabilidade a cada ponto novo:\n"
        "  f₁ (1%):  x' = 0;              y' = 0.16y\n"
        "  f₂ (85%): x' = 0.85x + 0.04y;  y' = −0.04x + 0.85y + 1.6\n"
        "  f₃ (7%):  x' = 0.20x − 0.26y;  y' =  0.23x + 0.22y + 1.6\n"
        "  f₄ (7%):  x' = −0.15x + 0.28y; y' =  0.26x + 0.24y + 0.44"
    ),
    "pythagoras": (
        "Quadrado de lado L; sobre ele, um triângulo retângulo com\n"
        "ângulo θ no vértice gera 2 quadrados menores, de lados\n"
        "L·cosθ e L·senθ — recursivo em cada um dos 2."
    ),
    "vicsek": (
        "Quadrado dividido em grade 3×3; mantém o centro e os\n"
        "4 vizinhos ortogonais (uma cruz), descarta os 4 cantos —\n"
        "recursivo nas 5 células restantes."
    ),
    "hilbert": (
        "L-system (ângulo 90°):\n"
        "  A → −BF+AFA+FB−\n"
        "  B → +AF−BFB−FA+\n"
        "F anda para frente; + / − giram a caneta ±90°."
    ),
    "levy": (
        "L-system (ângulo 45°):\n"
        "  F → +F−−F+\n"
        "F anda para frente; + / − giram a caneta ±45°."
    ),
    "apollonian": (
        "Teorema de Descartes para círculos: 4 círculos mutuamente\n"
        "tangentes, de curvatura k=1/r, satisfazem\n"
        "  (k₁+k₂+k₃+k₄)² = 2(k₁²+k₂²+k₃²+k₄²)\n"
        "Dados 3 círculos, acha-se o 4º (e seu centro) — recursivo\n"
        "em cada novo trio formado com o círculo encontrado."
    ),
}


class Window(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Fractais — folha A4")
        self.resize(1280, 860)
        self.canvas = PageCanvas()
        self.apply_fns: dict[str, callable] = {}
        self.pages: dict[str, QWidget] = {}
        self._build_pages()
        self._build_ui()
        self._regenerate()

    # -- layout

    def _build_ui(self) -> None:
        central = QWidget()
        root = QHBoxLayout(central)
        root.addWidget(self.canvas, 1)
        root.addWidget(self._controls_panel())
        self.setCentralWidget(central)

    def _controls_panel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(340)
        box = QVBoxLayout(panel)

        heading = QLabel("Fractal")
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        box.addWidget(heading)

        self.type_combo = QComboBox()
        for identifier, label in FRACTAL_TYPES:
            self.type_combo.addItem(label, identifier)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        box.addWidget(self.type_combo)

        box.addWidget(QLabel("Fórmula:"))
        self.formula_label = QLabel()
        self.formula_label.setWordWrap(True)
        self.formula_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.formula_label.setFont(mono)
        self.formula_label.setStyleSheet(
            "color: #222; background: #f2f2f2; border: 1px solid #ccc; padding: 6px;"
        )
        box.addWidget(self.formula_label)

        self.stack = QStackedWidget()
        for identifier, _ in FRACTAL_TYPES:
            self.stack.addWidget(self.pages[identifier])
        box.addWidget(self.stack)

        box.addWidget(QLabel("Espessura da linha (mm):"))
        self.line_width = QDoubleSpinBox()
        self.line_width.setRange(0.1, 1.5)
        self.line_width.setSingleStep(0.05)
        self.line_width.setValue(self.canvas.line_width_mm)
        self.line_width.valueChanged.connect(self.canvas.set_line_width_mm)
        box.addWidget(self.line_width)

        box.addStretch(1)

        print_button = QPushButton("Imprimir…")
        print_button.clicked.connect(self._print)
        box.addWidget(print_button)
        return panel

    # -- per-fractal parameter pages

    def _build_pages(self) -> None:
        self._build_tree_page()
        self._build_pythagoras_page()
        self._build_sierpinski_triangle_page()
        self._build_sierpinski_carpet_page()
        self._build_vicsek_page()
        self._build_koch_page()
        self._build_dragon_page()
        self._build_hilbert_page()
        self._build_levy_page()
        self._build_fern_page()
        self._build_apollonian_page()
        self._build_equation_page()

    def _apply_drawing(self, identifier: str, drawing: Drawing) -> None:
        self.canvas.set_drawing(drawing)
        self.formula_label.setText(FRACTAL_FORMULAS[identifier])

    def _build_tree_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 13)
        depth.setValue(9)
        angle = QDoubleSpinBox()
        angle.setRange(5.0, 80.0)
        angle.setValue(28.0)
        angle.setSuffix("°")
        ratio = QDoubleSpinBox()
        ratio.setRange(0.5, 0.85)
        ratio.setSingleStep(0.01)
        ratio.setValue(0.72)
        for spin in (depth, angle, ratio):
            spin.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        form.addRow("Ângulo dos ramos:", angle)
        form.addRow("Redução por ramo:", ratio)
        self.pages["tree"] = widget
        self.apply_fns["tree"] = lambda: self._apply_drawing(
            "tree", fractal_tree(depth.value(), angle.value(), ratio.value())
        )

    def _build_pythagoras_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 13)
        depth.setValue(10)
        angle = QDoubleSpinBox()
        angle.setRange(15.0, 75.0)
        angle.setValue(45.0)
        angle.setSuffix("°")
        for spin in (depth, angle):
            spin.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        form.addRow("Ângulo do ápice:", angle)
        self.pages["pythagoras"] = widget
        self.apply_fns["pythagoras"] = lambda: self._apply_drawing(
            "pythagoras", pythagoras_tree(depth.value(), angle.value())
        )

    def _build_sierpinski_triangle_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 9)
        depth.setValue(6)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        self.pages["sierpinski_triangle"] = widget
        self.apply_fns["sierpinski_triangle"] = lambda: self._apply_drawing(
            "sierpinski_triangle", sierpinski_triangle(depth.value())
        )

    def _build_sierpinski_carpet_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 5)
        depth.setValue(4)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        self.pages["sierpinski_carpet"] = widget
        self.apply_fns["sierpinski_carpet"] = lambda: self._apply_drawing(
            "sierpinski_carpet", sierpinski_carpet(depth.value())
        )

    def _build_vicsek_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 6)
        depth.setValue(5)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        self.pages["vicsek"] = widget
        self.apply_fns["vicsek"] = lambda: self._apply_drawing("vicsek", vicsek_fractal(depth.value()))

    def _build_koch_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(0, 6)
        depth.setValue(4)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        self.pages["koch"] = widget
        self.apply_fns["koch"] = lambda: self._apply_drawing("koch", koch_snowflake(depth.value()))

    def _build_dragon_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 16)
        depth.setValue(12)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Iterações:", depth)
        self.pages["dragon"] = widget
        self.apply_fns["dragon"] = lambda: self._apply_drawing("dragon", dragon_curve(depth.value()))

    def _build_hilbert_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 8)
        depth.setValue(6)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        self.pages["hilbert"] = widget
        self.apply_fns["hilbert"] = lambda: self._apply_drawing("hilbert", hilbert_curve(depth.value()))

    def _build_levy_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 18)
        depth.setValue(13)
        depth.valueChanged.connect(self._regenerate)
        form.addRow("Iterações:", depth)
        self.pages["levy"] = widget
        self.apply_fns["levy"] = lambda: self._apply_drawing("levy", levy_c_curve(depth.value()))

    def _build_fern_page(self) -> None:
        widget = QWidget()
        box = QVBoxLayout(widget)
        form = QFormLayout()
        points = QSpinBox()
        points.setRange(5_000, 300_000)
        points.setSingleStep(5_000)
        points.setValue(80_000)
        points.valueChanged.connect(self._regenerate)
        form.addRow("Pontos:", points)
        box.addLayout(form)
        self.fern_seed = 0
        reroll = QPushButton("Nova aleatoriedade")
        reroll.clicked.connect(lambda: self._reroll_fern())
        box.addWidget(reroll)
        self.pages["fern"] = widget
        self.apply_fns["fern"] = lambda: self._apply_drawing(
            "fern", barnsley_fern(points.value(), self.fern_seed)
        )

    def _reroll_fern(self) -> None:
        self.fern_seed = random.randint(0, 2**31)
        self._regenerate()

    def _build_apollonian_page(self) -> None:
        widget = QWidget()
        form = QFormLayout(widget)
        depth = QSpinBox()
        depth.setRange(1, 20)
        depth.setValue(10)
        min_radius = QDoubleSpinBox()
        min_radius.setRange(0.002, 0.05)
        min_radius.setDecimals(3)
        min_radius.setSingleStep(0.001)
        min_radius.setValue(0.012)
        for spin in (depth, min_radius):
            spin.valueChanged.connect(self._regenerate)
        form.addRow("Profundidade:", depth)
        form.addRow("Raio mínimo:", min_radius)
        self.pages["apollonian"] = widget
        self.apply_fns["apollonian"] = lambda: self._apply_drawing(
            "apollonian", apollonian_gasket(depth.value(), min_radius.value())
        )

    def _build_equation_page(self) -> None:
        widget = QWidget()
        box = QVBoxLayout(widget)
        form = QFormLayout()

        self.eq_formula = QLineEdit("z**2 + c")
        self.eq_formula.setPlaceholderText("uma expressão em z e c, ex.: z**2 + c")
        form.addRow("zₙ₊₁ =", self.eq_formula)

        self.eq_mode = QComboBox()
        self.eq_mode.addItem("Júlia: z₀ = pixel, c fixo", "julia")
        self.eq_mode.addItem("Mandelbrot: z₀ = 0, c = pixel", "mandelbrot")
        self.eq_mode.currentIndexChanged.connect(self._on_equation_mode_changed)
        form.addRow("Convenção:", self.eq_mode)

        self.eq_c_real = QDoubleSpinBox()
        self.eq_c_real.setRange(-2.0, 2.0)
        self.eq_c_real.setDecimals(5)
        self.eq_c_real.setSingleStep(0.001)
        self.eq_c_real.setValue(-0.70176)
        form.addRow("c (parte real):", self.eq_c_real)

        self.eq_c_imag = QDoubleSpinBox()
        self.eq_c_imag.setRange(-2.0, 2.0)
        self.eq_c_imag.setDecimals(5)
        self.eq_c_imag.setSingleStep(0.001)
        self.eq_c_imag.setValue(0.3842)
        form.addRow("c (parte imaginária):", self.eq_c_imag)
        self.eq_c_row = (self.eq_c_real, self.eq_c_imag)

        self.eq_half_width = QDoubleSpinBox()
        self.eq_half_width.setRange(0.05, 4.0)
        self.eq_half_width.setSingleStep(0.1)
        self.eq_half_width.setValue(1.5)
        form.addRow("Janela (semi-largura):", self.eq_half_width)

        self.eq_max_iter = QSpinBox()
        self.eq_max_iter.setRange(2, 200)
        self.eq_max_iter.setSingleStep(2)
        self.eq_max_iter.setValue(40)
        form.addRow("Iterações máx.:", self.eq_max_iter)

        box.addLayout(form)

        generate = QPushButton("Gerar")
        generate.clicked.connect(self._generate_equation)
        box.addWidget(generate)

        self.eq_error = QLabel()
        self.eq_error.setWordWrap(True)
        self.eq_error.setStyleSheet("color: #b00020;")
        box.addWidget(self.eq_error)

        self.eq_form = form
        self.pages["equation"] = widget
        self.apply_fns["equation"] = self._generate_equation

    def _on_equation_mode_changed(self) -> None:
        is_mandelbrot = self.eq_mode.currentData() == "mandelbrot"
        for field_widget in self.eq_c_row:
            field_widget.setVisible(not is_mandelbrot)
            label = self.eq_form.labelForField(field_widget)
            if label:
                label.setVisible(not is_mandelbrot)

    def _generate_equation(self) -> None:
        self.eq_error.setText("")
        text = self.eq_formula.text().strip()
        try:
            formula = compile_formula(text)
        except FormulaError as problem:
            self.eq_error.setText(str(problem))
            return
        is_mandelbrot = self.eq_mode.currentData() == "mandelbrot"
        c_value = complex(self.eq_c_real.value(), self.eq_c_imag.value())
        center = complex(-0.5, 0.0) if is_mandelbrot else 0j
        max_iter = self.eq_max_iter.value()
        mask = escape_raster(
            formula,
            c_value,
            RASTER_WIDTH_PX,
            RASTER_HEIGHT_PX,
            self.eq_half_width.value(),
            max_iter,
            mandelbrot=is_mandelbrot,
            center=center,
        )
        self.canvas.set_raster(mask)
        if is_mandelbrot:
            self.formula_label.setText(
                f"zₙ₊₁ = {text}\n"
                f"z₀ = 0;  c = cada pixel do plano\n"
                f"preto onde o nº de iterações até |z| > 2 (ou {max_iter}) é par"
            )
        else:
            self.formula_label.setText(
                f"zₙ₊₁ = {text}\n"
                f"z₀ = cada pixel do plano;  c = {c_value.real:+.5f} {c_value.imag:+.5f}i\n"
                f"preto onde o nº de iterações até |z| > 2 (ou {max_iter}) é par"
            )

    # -- actions

    def _on_type_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._regenerate()

    def _regenerate(self) -> None:
        identifier = self.type_combo.currentData()
        self.apply_fns[identifier]()

    def _print(self) -> None:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.A4))
        dialog = QPrintDialog(printer, self)
        if dialog.exec() != QPrintDialog.Accepted:
            return
        self.canvas.print_to(printer)


def main() -> None:
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

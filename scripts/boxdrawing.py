# SPDX-License-Identifier: MIT
"""Procedural box drawing and block elements in the Latin grid cell."""

from __future__ import annotations

import math
from pathlib import Path

from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import flagOverlapSimple

CELL_XMIN = 0
CELL_XMAX = 594
CELL_YMIN = -251
CELL_YMAX = 920
CELL_WIDTH = CELL_XMAX - CELL_XMIN
CELL_HEIGHT = CELL_YMAX - CELL_YMIN
CENTER_X = CELL_WIDTH / 2
CENTER_Y = (CELL_YMIN + CELL_YMAX) / 2
LIGHT = 79
HEAVY = 120

NONE, LIGHT_ARM, HEAVY_ARM = 0, 1, 2
LEFT, RIGHT, UP, DOWN = range(4)


def centered_span(center: float, width: int) -> tuple[int, int]:
    lo = math.floor(center - width / 2)
    return lo, lo + width


class GlyphBuilder:
    def __init__(self) -> None:
        self.pen = TTGlyphPen(None)
        self.rects: list[tuple[float, float, float, float]] = []
        self.overlaps = False

    def polygon(self, points: list[tuple[float, float]]) -> None:
        if len(points) < 3:
            return
        points = [(round(x), round(y)) for x, y in points]
        area = sum(
            x * v - y * u
            for (x, y), (u, v) in zip(points, points[1:] + points[:1])
        )
        if area > 0:
            points = points[::-1]
        self.pen.moveTo(points[0])
        for point in points[1:]:
            self.pen.lineTo(point)
        self.pen.closePath()

    def rect(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self.rects.append((x0, y0, x1, y1))

    def draw_rects(self) -> None:
        rectangles = [(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)) for x0, y0, x1, y1 in self.rects]
        if not rectangles:
            return
        xs = sorted({x for rect in rectangles for x in (rect[0], rect[2])})
        for left, right in zip(xs, xs[1:]):
            intervals = sorted((y0, y1) for x0, y0, x1, y1 in rectangles if x0 <= left and x1 >= right)
            merged = []
            for y0, y1 in intervals:
                if merged and y0 <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], y1))
                else:
                    merged.append((y0, y1))
            for y0, y1 in merged:
                self.polygon([(left, y0), (right, y0), (right, y1), (left, y1)])
        self.rects.clear()

    def rounded_rect(self, x0: int, y0: int, x1: int, y1: int, radius: int) -> None:
        radius = max(0, min(radius, (x1 - x0) // 2, (y1 - y0) // 2))
        if radius <= 0:
            self.rect(x0, y0, x1, y1)
            return
        self.pen.moveTo((x0 + radius, y0))
        self.pen.lineTo((x1 - radius, y0))
        self.pen.qCurveTo((x1, y0), (x1, y0 + radius))
        self.pen.lineTo((x1, y1 - radius))
        self.pen.qCurveTo((x1, y1), (x1 - radius, y1))
        self.pen.lineTo((x0 + radius, y1))
        self.pen.qCurveTo((x0, y1), (x0, y1 - radius))
        self.pen.lineTo((x0, y0 + radius))
        self.pen.qCurveTo((x0, y0), (x0 + radius, y0))
        self.pen.closePath()

    def glyph(self):
        self.draw_rects()
        glyph = self.pen.glyph()
        if glyph.numberOfContours and self.overlaps:
            # OVERLAP_SIMPLE is a glyph-level hint and is valid only on the
            # first point flag. Most partitioned rectangles merely touch;
            # U+2573 is the one procedural glyph with intentional overlap.
            glyph.flags[0] |= flagOverlapSimple
        glyph.recalcBounds(None)
        return glyph


def clip_polygon(
    points: list[tuple[float, float]],
    x0: float = CELL_XMIN,
    y0: float = CELL_YMIN,
    x1: float = CELL_XMAX,
    y1: float = CELL_YMAX,
) -> list[tuple[float, float]]:
    """Clip a convex or simple polygon to the grid cell with Sutherland-Hodgman."""

    def clip_edge(
        polygon: list[tuple[float, float]],
        inside,
        intersect,
    ) -> list[tuple[float, float]]:
        if not polygon:
            return []
        output = []
        previous = polygon[-1]
        previous_inside = inside(previous)
        for current in polygon:
            current_inside = inside(current)
            if current_inside:
                if not previous_inside:
                    output.append(intersect(previous, current))
                output.append(current)
            elif previous_inside:
                output.append(intersect(previous, current))
            previous, previous_inside = current, current_inside
        return output

    def intersect_x(xedge):
        def inner(a, b):
            if a[0] == b[0]:
                return (xedge, a[1])
            t = (xedge - a[0]) / (b[0] - a[0])
            return (xedge, a[1] + t * (b[1] - a[1]))
        return inner

    def intersect_y(yedge):
        def inner(a, b):
            if a[1] == b[1]:
                return (a[0], yedge)
            t = (yedge - a[1]) / (b[1] - a[1])
            return (a[0] + t * (b[0] - a[0]), yedge)
        return inner

    result = points
    result = clip_edge(result, lambda p: p[0] >= x0, intersect_x(x0))
    result = clip_edge(result, lambda p: p[0] <= x1, intersect_x(x1))
    result = clip_edge(result, lambda p: p[1] >= y0, intersect_y(y0))
    result = clip_edge(result, lambda p: p[1] <= y1, intersect_y(y1))
    return result


def thick_segment(
    start: tuple[float, float],
    end: tuple[float, float],
    width: float,
    extension: float = 0,
) -> list[tuple[float, float]]:
    x0, y0 = start
    x1, y1 = end
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy * width / 2, ux * width / 2
    x0 -= ux * extension
    y0 -= uy * extension
    x1 += ux * extension
    y1 += uy * extension
    return [
        (x0 + px, y0 + py),
        (x1 + px, y1 + py),
        (x1 - px, y1 - py),
        (x0 - px, y0 - py),
    ]


def polygon_area(points: list[tuple[float, float]]) -> float:
    return sum(
        x * v - y * u
        for (x, y), (u, v) in zip(points, points[1:] + points[:1])
    ) / 2


def convex_intersection(
    subject: list[tuple[float, float]],
    clip: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    output = subject
    orientation = 1 if polygon_area(clip) >= 0 else -1
    for a, b in zip(clip, clip[1:] + clip[:1]):
        def inside(point, a=a, b=b, orientation=orientation):
            cross = (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
            return cross * orientation >= -1e-9

        def intersect(p, q, a=a, b=b):
            px, py = p
            qx, qy = q
            dx, dy = b[0] - a[0], b[1] - a[1]
            denominator = dx * (qy - py) - dy * (qx - px)
            if abs(denominator) < 1e-12:
                return q
            t = (dy * (px - a[0]) - dx * (py - a[1])) / denominator
            return (px + t * (qx - px), py + t * (qy - py))

        input_points = output
        output = []
        if not input_points:
            break
        previous = input_points[-1]
        for current in input_points:
            if inside(current):
                if not inside(previous):
                    output.append(intersect(previous, current))
                output.append(current)
            elif inside(previous):
                output.append(intersect(previous, current))
            previous = current
    return output


def add_single_arm(builder: GlyphBuilder, direction: int, width: int) -> None:
    if direction in (LEFT, RIGHT):
        y0, y1 = centered_span(CENTER_Y, width)
        overlap = width / 2
        x0, x1 = (CELL_XMIN, CENTER_X + overlap) if direction == LEFT else (CENTER_X - overlap, CELL_XMAX)
        builder.rect(x0, y0, x1, y1)
    else:
        x0, x1 = centered_span(CENTER_X, width)
        overlap = width / 2
        y0, y1 = (CELL_YMIN, CENTER_Y + overlap) if direction == DOWN else (CENTER_Y - overlap, CELL_YMAX)
        builder.rect(x0, y0, x1, y1)


def double_line_glyphs(reference_path: Path) -> dict:
    # Each axis has two outer spans and three central lanes. Sampling the
    # source lanes preserves the separate inner and outer turns at junctions.
    x0, x1 = centered_span(CENTER_X, LIGHT)
    y0, y1 = centered_span(CENTER_Y, LIGHT)
    xs = (CELL_XMIN, x0 - LIGHT, x0, x1, x1 + LIGHT, CELL_XMAX)
    ys = (CELL_YMIN, y0 - LIGHT, y0, y1, y1 + LIGHT, CELL_YMAX)
    result = {}
    with TTFont(reference_path, lazy=True) as font:
        cmap = font.getBestCmap()
        glyphs = font.getGlyphSet()
        for cp in range(0x2550, 0x256D):
            source = glyphs[cmap[cp]]
            builder = GlyphBuilder()
            for i, x in enumerate((200, 460, 500, 540, 800)):
                for j, y in enumerate((80, 340, 380, 420, 680)):
                    pen = PointInsidePen(glyphs, (x, y))
                    source.draw(pen)
                    if pen.getResult():
                        builder.rect(xs[i], ys[j], xs[i + 1], ys[j + 1])
            result[cp] = builder.glyph()
    return result


def add_arm(builder: GlyphBuilder, direction: int, kind: int) -> None:
    if kind == LIGHT_ARM:
        add_single_arm(builder, direction, LIGHT)
    elif kind == HEAVY_ARM:
        add_single_arm(builder, direction, HEAVY)


def classify_band(values: list[int]) -> int:
    if not values:
        return NONE
    if max(values) - min(values) <= 50:
        return LIGHT_ARM
    return HEAVY_ARM


def infer_box_arms(reference_path: Path) -> dict[int, tuple[int, int, int, int]]:
    """Infer semantic arm kinds from the pinned Resource Han Rounded source.

    The edge coordinates are stable: light strokes span 40 source units, heavy
    strokes span 120. Double lines are handled separately.
    Only the semantic kind is read; all output geometry is drawn in the target
    Latin cell by this module.
    """
    result = {}
    with TTFont(reference_path, lazy=True) as font:
        cmap = font.getBestCmap()
        glyf = font["glyf"]
        codepoints = [
            *range(0x250C, 0x254C),
            *range(0x2574, 0x2580),
        ]
        for cp in codepoints:
            glyph = glyf[cmap[cp]]
            coords, _end_pts, _flags = glyph.getCoordinates(glyf)
            points = list(coords)
            arms = (
                classify_band([y for x, y in points if x == 0]),
                classify_band([y for x, y in points if x == 1000]),
                classify_band([x for x, y in points if y == 880]),
                classify_band([x for x, y in points if y == -120]),
            )
            result[cp] = arms
    return result


def scale_source_x(x: float) -> int:
    return round(x * CELL_WIDTH / 1000)


def scale_source_y(y: float) -> int:
    return round((y + 120) * CELL_HEIGHT / 1000 + CELL_YMIN)


def add_dashes(builder: GlyphBuilder, cp: int) -> None:
    width = HEAVY if cp in (0x2505, 0x2507, 0x2509, 0x250B, 0x254D, 0x254F) else LIGHT
    horizontal_intervals = {
        3: [(56, 278), (389, 611), (722, 944)],
        4: [(31, 219), (281, 469), (531, 719), (781, 969)],
        2: [(125, 375), (625, 875)],
    }
    vertical_intervals = {
        3: [(-64, 158), (269, 491), (602, 824)],
        4: [(-89, 99), (161, 349), (411, 599), (661, 849)],
        2: [(5, 255), (505, 755)],
    }
    dash_count = {
        **{cp: count for cp in (0x2504, 0x2505, 0x2506, 0x2507) for count in (3,)},
        **{cp: count for cp in (0x2508, 0x2509, 0x250A, 0x250B) for count in (4,)},
        **{cp: count for cp in (0x254C, 0x254D, 0x254E, 0x254F) for count in (2,)},
    }[cp]
    horizontal = cp in (0x2504, 0x2505, 0x2508, 0x2509, 0x254C, 0x254D)
    intervals = horizontal_intervals[dash_count] if horizontal else vertical_intervals[dash_count]
    for start, end in intervals:
        if horizontal:
            x0, x1 = scale_source_x(start), scale_source_x(end)
            y0, y1 = centered_span(CENTER_Y, width)
        else:
            x0, x1 = centered_span(CENTER_X, width)
            y0, y1 = scale_source_y(start), scale_source_y(end)
        builder.rounded_rect(x0, y0, x1, y1, min(width // 2, max(1, (x1 - x0) // 2)))


def add_arc(builder: GlyphBuilder, cp: int) -> None:
    centers = {
        0x256D: (CELL_XMAX, CELL_YMIN, 90, 180),
        0x256E: (CELL_XMIN, CELL_YMIN, 0, 90),
        0x256F: (CELL_XMIN, CELL_YMAX, 270, 360),
        0x2570: (CELL_XMAX, CELL_YMAX, 180, 270),
    }
    cx, cy, start_deg, end_deg = centers[cp]
    rx = CELL_WIDTH / 2
    ry = CELL_HEIGHT / 2
    half = LIGHT / 2
    steps = 24

    def point(radius_x: float, radius_y: float, degrees: float) -> tuple[float, float]:
        angle = math.radians(degrees)
        return (cx + radius_x * math.cos(angle), cy + radius_y * math.sin(angle))

    angles = [start_deg + (end_deg - start_deg) * i / steps for i in range(steps + 1)]
    outer = [point(rx + half, ry + half, angle) for angle in angles]
    inner = [point(rx - half, ry - half, angle) for angle in reversed(angles)]
    builder.polygon(clip_polygon(outer + inner))


def add_block(builder: GlyphBuilder, cp: int) -> None:
    def x_at(fraction: float) -> int:
        return round(CELL_XMIN + CELL_WIDTH * fraction)

    def y_at(fraction: float) -> int:
        return round(CELL_YMIN + CELL_HEIGHT * fraction)

    if cp == 0x2588:
        builder.rect(CELL_XMIN, CELL_YMIN, CELL_XMAX, CELL_YMAX)
        return
    if 0x2581 <= cp <= 0x2587:
        eighths = cp - 0x2580
        builder.rect(CELL_XMIN, CELL_YMIN, CELL_XMAX, y_at(eighths / 8))
        return
    if 0x2589 <= cp <= 0x258F:
        eighths = 8 - (cp - 0x2588)
        builder.rect(CELL_XMIN, CELL_YMIN, x_at(eighths / 8), CELL_YMAX)
        return
    if cp == 0x2580:
        builder.rect(CELL_XMIN, y_at(1 / 2), CELL_XMAX, CELL_YMAX)
        return
    if cp == 0x2590:
        builder.rect(x_at(1 / 2), CELL_YMIN, CELL_XMAX, CELL_YMAX)
        return
    if cp == 0x2594:
        builder.rect(CELL_XMIN, y_at(7 / 8), CELL_XMAX, CELL_YMAX)
        return
    if cp == 0x2595:
        builder.rect(x_at(7 / 8), CELL_YMIN, CELL_XMAX, CELL_YMAX)
        return

    quadrant_masks = {
        0x2596: {"ll"}, 0x2597: {"lr"}, 0x2598: {"ul"},
        0x2599: {"ul", "ll", "lr"}, 0x259A: {"ul", "lr"},
        0x259B: {"ul", "ur", "ll"}, 0x259C: {"ul", "ur", "lr"},
        0x259D: {"ur"}, 0x259E: {"ur", "ll"}, 0x259F: {"ur", "ll", "lr"},
    }
    xmid = x_at(1 / 2)
    ymid = y_at(1 / 2)
    rectangles = {
        "ll": (CELL_XMIN, CELL_YMIN, xmid, ymid),
        "lr": (xmid, CELL_YMIN, CELL_XMAX, ymid),
        "ul": (CELL_XMIN, ymid, xmid, CELL_YMAX),
        "ur": (xmid, ymid, CELL_XMAX, CELL_YMAX),
    }
    for key in sorted(quadrant_masks[cp]):
        builder.rect(*rectangles[key])


def copy_shade_glyphs(reference_path: Path) -> dict[int, object]:
    """Copy the orthogonal checkerboard shades through one source-cell transform."""
    source_width = 1126
    source_y0 = -514
    source_y1 = 1884
    scale_x = CELL_WIDTH / source_width
    scale_y = CELL_HEIGHT / (source_y1 - source_y0)
    translate_y = CELL_YMIN - source_y0 * scale_y
    result = {}
    with TTFont(reference_path, lazy=True) as font:
        cmap = font.getBestCmap()
        glyph_set = font.getGlyphSet()
        for cp in (0x2591, 0x2592, 0x2593):
            glyph_name = cmap.get(cp)
            if glyph_name is None:
                raise RuntimeError(f"shade reference is missing U+{cp:04X}")
            recording = RecordingPen()
            glyph_set[glyph_name].draw(recording)
            operators = {operator for operator, _points in recording.value}
            if not operators <= {"moveTo", "lineTo", "closePath"}:
                raise RuntimeError(f"shade reference U+{cp:04X} is not orthogonal line geometry: {operators}")
            pen = TTGlyphPen(None)
            transform = TransformPen(pen, (scale_x, 0, 0, scale_y, 0, translate_y))
            glyph_set[glyph_name].draw(transform)
            glyph = pen.glyph()
            glyph.recalcBounds(None)
            if not glyph.numberOfContours:
                raise RuntimeError(f"transformed shade U+{cp:04X} is empty")
            result[cp] = glyph
    return result


def draw_grid_glyph(cp: int, arms: dict[int, tuple[int, int, int, int]], shades: dict[int, object] | None = None):
    builder = GlyphBuilder()
    if cp in (0x2500, 0x2501):
        add_arm(builder, LEFT, HEAVY_ARM if cp == 0x2501 else LIGHT_ARM)
        add_arm(builder, RIGHT, HEAVY_ARM if cp == 0x2501 else LIGHT_ARM)
    elif cp in (0x2502, 0x2503):
        add_arm(builder, UP, HEAVY_ARM if cp == 0x2503 else LIGHT_ARM)
        add_arm(builder, DOWN, HEAVY_ARM if cp == 0x2503 else LIGHT_ARM)
    elif cp in (0x2504, 0x2505, 0x2506, 0x2507, 0x2508, 0x2509, 0x250A, 0x250B, 0x254C, 0x254D, 0x254E, 0x254F):
        add_dashes(builder, cp)
    elif cp in arms:
        for direction, kind in enumerate(arms[cp]):
            add_arm(builder, direction, kind)
    elif cp in (0x256D, 0x256E, 0x256F, 0x2570):
        add_arc(builder, cp)
    elif cp in (0x2571, 0x2572, 0x2573):
        polygons = []
        if cp in (0x2571, 0x2573):
            polygons.append(thick_segment((CELL_XMIN, CELL_YMIN), (CELL_XMAX, CELL_YMAX), LIGHT, extension=LIGHT))
        if cp in (0x2572, 0x2573):
            polygons.append(thick_segment((CELL_XMIN, CELL_YMAX), (CELL_XMAX, CELL_YMIN), LIGHT, extension=LIGHT))
        for polygon in polygons:
            builder.polygon(clip_polygon(polygon))
        if len(polygons) == 2:
            builder.overlaps = True
            overlap = convex_intersection(polygons[0], polygons[1])
            builder.polygon(clip_polygon(overlap))
    elif 0x2580 <= cp <= 0x2590 or 0x2594 <= cp <= 0x259F:
        add_block(builder, cp)
    elif cp in (0x2591, 0x2592, 0x2593):
        if shades is None:
            raise ValueError(f"no reference shade glyph for U+{cp:04X}")
        return shades[cp]
    else:
        raise ValueError(f"no procedural grid glyph rule for U+{cp:04X}")
    glyph = builder.glyph()
    if not glyph.numberOfContours:
        raise ValueError(f"procedural grid glyph U+{cp:04X} is empty")
    return glyph


def install_box_drawing(font: TTFont, reference_path: Path, shade_reference_path: Path) -> None:
    """Replace all 160 grid glyphs with aligned outlines in the 594-unit cell."""
    arms = infer_box_arms(reference_path)
    doubles = double_line_glyphs(reference_path)
    shades = copy_shade_glyphs(shade_reference_path)
    cmap = font.getBestCmap()
    for cp in range(0x2500, 0x25A0):
        glyph_name = cmap.get(cp)
        if glyph_name is None:
            raise RuntimeError(f"missing U+{cp:04X} before grid normalization")
        glyph = doubles[cp] if cp in doubles else draw_grid_glyph(cp, arms, shades)
        font["glyf"][glyph_name] = glyph
        font["hmtx"].metrics[glyph_name] = (CELL_WIDTH, glyph.xMin)

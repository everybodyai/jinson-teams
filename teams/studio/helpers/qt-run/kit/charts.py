"""Charts that say one thing each. Colours are given by the thing they stand for, in a fixed order; words are never coloured.

One value a thing: Bars. Parts of a whole: Shares. Over time: Lines, with a dashed line for what was meant to be. In a tile: Spark."""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from .basics import follow
from .theme import contrast, theme


def _nice(top):
    """Steps for an axis from 0 that people count in."""
    if top <= 0:
        return [0, 1]
    raw = top / 4
    size = 10 ** math.floor(math.log10(raw))
    step = next(s * size for s in (1, 2, 5, 10) if s * size >= raw)
    if top >= 4 or float(top).is_integer():
        step = max(1, step)
    return [step * i for i in range(math.ceil(top / step - 1e-9) + 1)]


def _said(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


class _Chart(QWidget):
    def __init__(self, high, name):
        super().__init__()
        self.spots = []  # (where, what it says)
        self.on_it = None
        self.setMouseTracking(True)
        self.setMinimumHeight(high)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAccessibleName(name)
        follow(self, self.update)

    def sizeHint(self):
        return QSize(320, self.minimumHeight())

    def mouseMoveEvent(self, event):
        at = event.position()
        found = next((n for n, (r, _) in enumerate(self.spots) if r.contains(at)), None)
        if found != self.on_it:
            self.on_it = found
            self.update()
        if found is None:
            QToolTip.hideText()
        else:
            QToolTip.showText(event.globalPosition().toPoint(), self.spots[found][1], self)

    def leaveEvent(self, _):
        self.on_it = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.spots = []
        self.draw(p, theme())

    def words(self, p, r, text, side=Qt.AlignLeft, ink=None, role="small"):
        p.setFont(theme().font(role))
        p.setPen(QColor(ink or theme().muted))
        p.drawText(r, side | Qt.AlignVCenter, p.fontMetrics().elidedText(str(text), Qt.ElideRight, int(r.width()) + 1))

    def legend(self, p, names, colours, top=0):
        """Names with their colours, at the top; how much room they took."""
        x, m = 0.0, QFontMetrics(theme().font("small"))
        for n, c in zip(names, colours):
            wide = m.horizontalAdvance(n)
            if x and x + wide + 16 > self.width():
                x, top = 0.0, top + 20
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c))
            p.drawRoundedRect(QRectF(x, top + 4, 10, 10), 3, 3)
            self.words(p, QRectF(x + 16, top, wide + 2, 18), n)
            x += wide + 34
        return top + 28


def _bar(r, round_right=True):
    """A bar with its far end rounded and its near end straight."""
    path, k = QPainterPath(), min(4.0, r.width() if round_right else r.height(), (r.height() if round_right else r.width()) / 2)
    if round_right:
        path.addRoundedRect(r, k, k)
        path.addRect(QRectF(r.left(), r.top(), max(0, r.width() - k), r.height()))
    else:
        path.addRoundedRect(r, k, k)
        path.addRect(QRectF(r.left(), r.top() + k, r.width(), max(0, r.height() - k)))
    path.setFillRule(Qt.WindingFill)
    return path


class Bars(_Chart):
    """How much of each: Bars([("Login", 12), ("Reports", 7)]). In the order given; `tone` value -> a tone, only where it is good or bad."""

    def __init__(self, values, name="", unit="", tone=None, label_width=None):
        super().__init__(max(60, 30 * len(values)), name)
        self.values, self.unit, self.tone, self.label_width = list(values), unit, tone, label_width

    def fill(self, values):
        self.values = list(values)
        self.setMinimumHeight(max(60, 30 * len(self.values)))
        self.update()

    def draw(self, p, t):
        if not self.values:
            return
        m = QFontMetrics(t.font("small"))
        left = self.label_width or min(self.width() * 0.4, max(m.horizontalAdvance(n) for n, _ in self.values) + 14)
        right = max(m.horizontalAdvance(_said(v)) for _, v in self.values) + 12
        top = max(v for _, v in self.values) or 1
        room, high = max(10, self.width() - left - right), min(34.0, self.height() / len(self.values))
        for n, (name, v) in enumerate(self.values):
            y = n * high
            p.setPen(Qt.NoPen)
            c = t.mark(self.tone(v)) if self.tone and self.tone(v) not in (None, "accent") else t.series[0]
            p.setBrush(QColor(c))
            p.setOpacity(1 if self.on_it in (None, n) else 0.55)
            r = QRectF(left, y + (high - 14) / 2, max(2, room * v / top), 14)
            p.drawPath(_bar(r)) if v else None
            p.setOpacity(1)
            self.words(p, QRectF(0, y, left - 10, high), name, ink=t.text)
            self.words(p, QRectF(r.right() + 8 if v else left, y, right, high), _said(v), ink=t.text, role="label")
            self.spots.append((QRectF(0, y, self.width(), high), f"{name}: {_said(v)} {self.unit}".strip()))


class Shares(_Chart):
    """Parts of a whole in one bar: Shares([("Done", 12, "good"), ("Open", 5, "neutral")]). The third: a tone or a series number."""

    def __init__(self, parts, name="", unit=""):
        super().__init__(62, name)
        self.parts, self.unit = list(parts), unit

    def fill(self, parts):
        self.parts = list(parts)
        self.update()

    def draw(self, p, t):
        whole = sum(v for _, v, _ in self.parts) or 1
        colour = lambda c: t.series[c % 8] if isinstance(c, int) else t.mark(c)
        there = [(n, v, colour(c)) for n, v, c in self.parts if v]
        x, room = 0.0, self.width() - 2 * max(0, len(there) - 1)
        for k, (n, v, c) in enumerate(there):
            wide = room * v / whole
            r = QRectF(x, 0, wide, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c))
            p.setOpacity(1 if self.on_it in (None, k) else 0.6)
            p.drawRoundedRect(r, 4, 4)
            p.setOpacity(1)
            if wide > 34:
                self.words(p, r.adjusted(8, 0, -4, 0), _said(v), ink="#ffffff" if contrast("#ffffff", c) >= 3 else "#10131a", role="label")
            self.spots.append((r, f"{n}: {_said(v)} {self.unit}".strip() + f" ({v / whole:.0%})"))
            x += wide + 2
        used = self.legend(p, [n for n, *_ in there], [c for *_, c in there], 40)
        if used > self.minimumHeight():
            self.setMinimumHeight(used)


class Lines(_Chart):
    """Over time: Lines(["1 Mar", …], {"Left to do": [30, 28, None]}, meant={"Meant to be": [30, 20, 10]}). None: not yet known."""

    def __init__(self, days, series, meant=None, name="", unit="", high=200):
        super().__init__(high, name)
        self.days, self.series, self.meant, self.unit = days, series, meant or {}, unit

    def fill(self, days, series, meant=None):
        self.days, self.series, self.meant = days, series, meant or {}
        self.update()

    def draw(self, p, t):
        known = [v for s in (*self.series.values(), *self.meant.values()) for v in s if v is not None]
        if not known:
            return
        steps, m = _nice(max(known)), QFontMetrics(t.font("small"))
        names = [*self.series, *self.meant]
        colours = [t.series[i] for i in range(len(self.series))] + [t.muted] * len(self.meant)
        top = self.legend(p, names, colours) if len(names) > 1 else 8
        left, base = max(m.horizontalAdvance(_said(s)) for s in steps) + 10, self.height() - 24
        right = self.width() - 12
        at = lambda i, v: QPointF(left + (right - left) * (i / max(1, len(self.days) - 1)), base - (base - top) * v / steps[-1])
        for s in steps:
            y = at(0, s).y()
            p.setPen(QPen(QColor(t.line_strong if s == 0 else t.line), 1))
            p.drawLine(QPointF(left, y), QPointF(right, y))
            self.words(p, QRectF(0, y - 9, left - 8, 18), _said(s), Qt.AlignRight)
        wide = max(m.horizontalAdvance(str(d)) for d in self.days) + 18
        each = max(1, math.ceil(wide * len(self.days) / max(1, right - left)))
        for i, d in enumerate(self.days):
            if i % each == 0:
                x = min(max(0, at(i, 0).x() - wide / 2), self.width() - wide)
                self.words(p, QRectF(x, base + 5, wide, 18), d, Qt.AlignHCenter)
        for values in self.meant.values():
            self._line(p, [at(i, v) for i, v in enumerate(values) if v is not None], QPen(QColor(t.muted), 1.5, Qt.DashLine))
        for n, values in enumerate(self.series.values()):
            points, c = [at(i, v) for i, v in enumerate(values) if v is not None], QColor(t.series[n])
            if not points:
                continue
            if len(self.series) == 1:
                under = QColor(c)
                under.setAlpha(26)
                p.setPen(Qt.NoPen)
                p.setBrush(under)
                p.drawPolygon(QPolygonF([QPointF(points[0].x(), base), *points, QPointF(points[-1].x(), base)]))
            self._line(p, points, QPen(c, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            self._dot(p, points[-1], c, t)
        half = (right - left) / max(1, len(self.days) - 1) / 2
        for i, d in enumerate(self.days):
            x = at(i, 0).x()
            said = [f"{n}: {_said(s[i])} {self.unit}".strip() for n, s in (*self.series.items(), *self.meant.items()) if i < len(s) and s[i] is not None]
            self.spots.append((QRectF(x - half, top, 2 * half, base - top + 24), "\n".join([str(d), *said])))
            if self.on_it == i:
                p.setPen(QPen(QColor(t.line_strong), 1))
                p.drawLine(QPointF(x, top), QPointF(x, base))
                for n, s in enumerate(self.series.values()):
                    if i < len(s) and s[i] is not None:
                        self._dot(p, at(i, s[i]), QColor(t.series[n]), t)

    @staticmethod
    def _line(p, points, pen):
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF(points))

    @staticmethod
    def _dot(p, at, c, t):
        p.setPen(QPen(QColor(t.surface), 2))
        p.setBrush(c)
        p.drawEllipse(at, 5, 5)


class Spark(QWidget):
    """How it went lately, in a tile: only the way it goes."""

    def __init__(self, values, wide=84, high=28):
        super().__init__()
        self.values = [v for v in values if v is not None]
        self.setFixedSize(wide, high)
        follow(self, self.update)

    def paintEvent(self, _):
        if len(self.values) < 2:
            return
        p, t = QPainter(self), theme()
        p.setRenderHint(QPainter.Antialiasing)
        low, top = min(self.values), max(self.values)
        at = lambda i, v: QPointF(3 + (self.width() - 8) * i / (len(self.values) - 1), 4 + (self.height() - 8) * (1 - (v - low) / ((top - low) or 1)))
        points = [at(i, v) for i, v in enumerate(self.values)]
        Lines._line(p, points, QPen(QColor(t.line_strong), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.accent))
        p.drawEllipse(points[-1], 3, 3)

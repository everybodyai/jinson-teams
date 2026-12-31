"""The pieces windows are put together from. Each takes its look from the theme, and follows when that changes."""
import difflib
import json
from pathlib import Path

import qtawesome
from PySide6.QtCore import QDate, QEvent, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDateEdit, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLayout,
                               QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from shiboken6 import isValid

from .theme import FOLLOWING, mix, readable, theme


def icon(name, colour=None):
    """An icon of Phosphor's (phosphoricons.com) by its name there: "plus", "bug", "check-circle", "flag-fill", "x-bold"."""
    try:
        return qtawesome.icon("ph." + name, color=colour or theme().muted)
    except Exception:
        near = difflib.get_close_matches(name, icon_names(), 6, 0.5)
        raise ValueError(f"there is no icon {name!r}; near it are {', '.join(near) or 'none'}") from None


def icon_names():
    """All there are."""
    at = Path(qtawesome.__file__).parent / "fonts" / "phosphor-charmap-1.3.0.json"
    return list(json.loads(next(iter([at] if at.exists() else at.parent.glob("phosphor*.json"))).read_text(encoding="utf-8")))


def follow(widget, look):
    """Call `look` now and whenever the theme changes, as long as `widget` is there."""
    look()
    if len(FOLLOWING) > 1000 and len(FOLLOWING) % 500 == 0:
        FOLLOWING[:] = [f for f in FOLLOWING if isValid(f[0])]
    FOLLOWING.append((widget, look))
    return widget


def _lay(layout, things, gap, margins):
    layout.setSpacing(gap)
    m = (margins,) * 4 if isinstance(margins, int) else margins
    layout.setContentsMargins(*m)
    for t in things:
        put(layout, t)
    return layout


def put(layout, thing):
    """Add a widget, a layout, a distance (a number) or `...`, which takes what room is left."""
    if thing is ...:
        layout.addStretch(1)
    elif isinstance(thing, int):
        layout.addSpacing(thing)
    elif isinstance(thing, tuple):  # (widget, share of the room)
        layout.addLayout(*thing) if isinstance(thing[0], QLayout) else layout.addWidget(*thing)
    elif isinstance(thing, QLayout):
        layout.addLayout(thing)
    else:
        layout.addWidget(thing)


def row(*things, gap=8, margins=0):
    """Side by side: row(a, b, ..., c) has c at the right end; row((a, 2), (b, 1)) shares the width two to one."""
    return _lay(QHBoxLayout(), things, gap, margins)


def column(*things, gap=8, margins=0):
    """One under the other."""
    return _lay(QVBoxLayout(), things, gap, margins)


def box(layout, name=""):
    """A widget around a layout."""
    w = QWidget()
    w.setObjectName(name)
    w.setLayout(layout)
    return w


def clear(layout):
    """Take everything out of a layout, to fill it anew."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def scroll(layout, margins=24, gap=16):
    """A page that scrolls when it is taller than the window."""
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(gap)
    a = QScrollArea()
    a.setWidgetResizable(True)
    a.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    a.setWidget(box(layout, "inside"))
    return a


class Text(QLabel):
    """Words. role: title, heading, body, strong, small, label, figure or mono; tone: muted (or good, warn, bad, info, accent)."""

    def __init__(self, text="", role="body", tone=None, wrap=False, short=False):
        super().__init__(str(text))
        self.role, self.tone, self.short = role, tone, short
        self.setWordWrap(wrap)
        self.setTextFormat(Qt.PlainText)
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        if short:  # may be cut with … when there is no room; all of it is in the tip
            self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.setToolTip(str(text))
        follow(self, self._look)

    def _look(self):
        t = theme()
        self.setFont(t.font(self.role))
        c = t.text if not self.tone else t.muted if self.tone == "muted" else t.tone(self.tone)[0]
        self.setStyleSheet(f"color: {c}")

    def say(self, text, tone=...):
        self.setText(str(text))
        if self.short:
            self.setToolTip(str(text))
        if tone is not ...:
            self.tone = tone
            self._look()

    def paintEvent(self, event):
        if not self.short:
            return super().paintEvent(event)
        p = QPainter(self)
        p.setPen(self.palette().windowText().color())
        p.setFont(self.font())
        p.drawText(self.rect(), int(self.alignment() | Qt.AlignVCenter), self.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))


class Button(QPushButton):
    """kind: plain, primary (one on a screen), quiet, danger or icon (give a tip: it is its name)."""

    def __init__(self, text="", icon=None, kind="plain", tip="", on=None, keys=None):
        super().__init__(text)
        self.sign, self.kind = icon, kind
        self.setProperty("kind", kind)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setIconSize(QSize(18, 18))
        shown = f"{tip or text}  ({QKeySequence(keys).toString(QKeySequence.NativeText)})" if keys else tip
        self.setToolTip(shown)
        self.setAccessibleName(text or tip)
        if on:
            self.clicked.connect(lambda *_: on())
        if keys:
            QShortcut(QKeySequence(keys), self, activated=self.click)
        follow(self, self._look)

    def _look(self):
        t = theme()
        c = {"primary": t.on_accent, "danger": t.tone("bad")[0], "nav": t.accent_text if self.isChecked() else t.muted}.get(self.kind, t.muted)
        if self.sign:
            self.setIcon(icon(self.sign, c))


class Chip(QWidget):
    """A state in a word, with a dot in its colour. tone: good, warn, bad, info, accent or neutral."""

    def __init__(self, text, tone="neutral", dot=True):
        super().__init__()
        self.text, self.tone, self.dot = str(text), tone, dot
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        follow(self, self.update)

    def say(self, text, tone=None):
        self.text, self.tone = str(text), tone or self.tone
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        m = QFontMetrics(theme().font("label"))
        return QSize(m.horizontalAdvance(self.text) + (28 if self.dot else 18), 22)

    def paintEvent(self, _):
        p = QPainter(self)
        paint_chip(p, QRectF(self.rect()), self.text, self.tone, self.dot)


def paint_chip(p, r, text, tone, dot=True):
    t = theme()
    ink, soft = t.tone(tone)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(soft))
    p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
    left = 9
    if dot:
        p.setBrush(QColor(ink))
        p.drawEllipse(QRectF(r.left() + 9, r.center().y() - 3, 6, 6))
        left = 19
    p.setPen(QColor(ink))
    p.setFont(t.font("label"))
    room = r.adjusted(left, 0, -8, 0)
    p.drawText(room, Qt.AlignVCenter | Qt.AlignLeft, p.fontMetrics().elidedText(text, Qt.ElideRight, int(room.width()) + 1))


def paint_person(p, r, name):
    """The first letters of a name in a circle, always in the same colour for the same name."""
    t = theme()
    ink = readable_series(name)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(mix(t.surface, ink, 0.2)))
    p.drawEllipse(r)
    f = t.font("label")
    f.setPixelSize(round(r.height() * 0.42))
    p.setFont(f)
    p.setPen(QColor(readable(ink, mix(t.surface, ink, 0.2))))
    p.drawText(r, Qt.AlignCenter, "".join(w[0] for w in name.split()[:2]).upper())


def readable_series(name):
    s = theme().series
    return s[sum(map(ord, name)) % len(s)]


class Person(QWidget):
    """Who: the first letters in a circle, the name in the tip."""

    def __init__(self, name, size=26):
        super().__init__()
        self.name = name
        self.setFixedSize(size, size)
        self.setToolTip(name)
        self.setAccessibleName(name)
        follow(self, self.update)

    def paintEvent(self, _):
        paint_person(QPainter(self), QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.name)


class Line(QFrame):
    """A hairline between two things."""

    def __init__(self):
        super().__init__()
        self.setObjectName("line")


class Card(QFrame):
    """What belongs together. Card("Open work", *things, action=Button(…)); more goes into `card.body`, with put(card.body, …)."""

    def __init__(self, title="", *things, note="", action=None, margins=16, gap=12):
        super().__init__()
        self.setObjectName("card")
        outer = column(gap=gap, margins=margins)
        self.setLayout(outer)
        if title or action:
            words = column(Text(title, "heading"), gap=2)
            if note:
                words.addWidget(Text(note, "small", "muted", wrap=True))
            outer.addLayout(row((words, 1), *([action] if action else [])))
        self.body = column(*things, gap=gap)
        outer.addLayout(self.body, 1)


class Stat(QFrame):
    """One figure and what it says. note: against what; tone: whether that is good. on: what a press opens."""

    def __init__(self, title, value, note="", tone="muted", icon_name=None, trend=None, on=None):
        super().__init__()
        self.setObjectName("card")
        self.on = on
        self.value, self.note = Text(value, "figure"), Text(note, "small", tone, short=True)
        head = [Text(title, "label", "muted"), ...]
        if icon_name:
            sign = QLabel()
            follow(sign, lambda: sign.setPixmap(icon(icon_name).pixmap(QSize(18, 18), 2.0)))
            head.append(sign)
        middle = [self.value, ...]
        if trend:
            from .charts import Spark
            middle.append(Spark(trend))
        self.setLayout(column(row(*head), row(*middle), self.note, gap=4, margins=(16, 14, 16, 14)))
        self.setAccessibleName(f"{title}: {value}")
        if on:
            self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if self.on and self.rect().contains(event.position().toPoint()):
            self.on()


class Meter(QWidget):
    """How much of something is done: 0 to 1."""

    def __init__(self, share=0.0, tone="accent"):
        super().__init__()
        self.share, self.tone = share, tone
        self.setFixedHeight(8)
        self.setMinimumWidth(60)
        follow(self, self.update)

    def set(self, share, tone=None):
        self.share, self.tone = share, tone or self.tone
        self.update()

    def paintEvent(self, _):
        paint_meter(QPainter(self), QRectF(self.rect()), self.share, self.tone)


def paint_meter(p, r, share, tone="accent"):
    t = theme()
    c = t.mark(tone)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(mix(t.surface, c, 0.18)))
    p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
    if share > 0:
        p.setBrush(QColor(c))
        w = max(r.height(), r.width() * min(1, share))
        p.drawRoundedRect(QRectF(r.left(), r.top(), w, r.height()), r.height() / 2, r.height() / 2)


class Parts(QFrame):
    """One of a few, side by side: Parts(["Board", "List"], on=show). `value` is what is chosen."""

    def __init__(self, names, value=None, on=None):
        super().__init__()
        self.setObjectName("parts")
        self.group, self.buttons = QButtonGroup(self), {}
        lay = row(gap=2, margins=3)
        for n in names:
            b = Button(n, kind="part")
            b.setCheckable(True)
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[n] = b
            b.clicked.connect(lambda *_, n=n: on and on(n))
        self.setLayout(lay)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.choose(value or names[0])

    @property
    def value(self):
        return next(n for n, b in self.buttons.items() if b.isChecked())

    def choose(self, name):
        self.buttons[name].setChecked(True)


class Search(QLineEdit):
    """What is typed goes to `on` after a moment. Esc empties it."""

    def __init__(self, hint="Search", on=None, width=260, keys=None):
        super().__init__()
        self.setPlaceholderText(hint)
        self.setAccessibleName(hint)
        self.setClearButtonEnabled(True)
        self.setFixedWidth(width)
        self.sign = self.addAction(icon("magnifying-glass"), QLineEdit.LeadingPosition)
        follow(self, lambda: self.sign.setIcon(icon("magnifying-glass")))
        self.wait = QTimer(self, singleShot=True, interval=120)
        if on:
            self.wait.timeout.connect(lambda: on(self.text().strip()))
            self.textChanged.connect(lambda *_: self.wait.start())
        if keys:
            QShortcut(QKeySequence(keys), self, activated=lambda: (self.setFocus(), self.selectAll()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.text():
            return self.clear()
        super().keyPressEvent(event)


def choice(options, value=None, name="", on=None):
    """A drop-down: options as words, or as (value, words). `.currentData()` is what is chosen."""
    c = QComboBox()
    c.setAccessibleName(name)
    for o in options:
        v, words = o if isinstance(o, tuple) else (o, o)
        c.addItem(str(words), v)
    if value is not None:
        c.setCurrentIndex(max(0, c.findData(value)))
    if on:
        c.currentIndexChanged.connect(lambda *_: on(c.currentData()))
    return c


def day(value, name=""):
    """A date (datetime.date) to change; `.date().toPython()` is what it holds."""
    d = QDateEdit(QDate(value.year, value.month, value.day))
    d.setCalendarPopup(True)
    d.setDisplayFormat("d MMM yyyy")
    d.setAccessibleName(name)
    return d


class Field(QWidget):
    """Something to fill in, with its name above it, a hint below, and what is wrong with it, said there."""

    def __init__(self, name, editor=None, hint="", needed=False):
        super().__init__()
        self.name, self.hint = name, hint
        self.editor = editor or QLineEdit()
        self.editor.setAccessibleName(name)
        self.note = Text(hint, "small", "muted", wrap=True)
        self.note.setVisible(bool(hint))
        self.setLayout(column(Text(name + (" (needed)" if needed else ""), "label"), self.editor, self.note, gap=5))

    @property
    def value(self):
        e = self.editor
        if isinstance(e, QComboBox):
            return e.currentData()
        if isinstance(e, QDateEdit):
            return e.date().toPython()
        if isinstance(e, QPlainTextEdit):
            return e.toPlainText().strip()
        return e.value() if hasattr(e, "value") else e.text().strip()

    def wrong(self, why=""):
        """Say what is wrong; without words it is right again."""
        self.note.say(why or self.hint, "bad" if why else "muted")
        self.note.setVisible(bool(why or self.hint))
        self.editor.setProperty("wrong", "true" if why else "false")
        self.editor.style().unpolish(self.editor)
        self.editor.style().polish(self.editor)


def lines(text="", high=96):
    """A field for several lines."""
    e = QPlainTextEdit(text)
    e.setFixedHeight(high)
    e.setTabChangesFocus(True)
    return e


class Empty(QWidget):
    """What is there while there is nothing: what would be here, and how it gets here."""

    def __init__(self, icon_name, title, text="", action=None):
        super().__init__()
        sign = QLabel(alignment=Qt.AlignCenter)
        follow(sign, lambda: sign.setPixmap(icon(icon_name).pixmap(QSize(40, 40), 2.0)))
        words = Text(text, "body", "muted", wrap=True)
        words.setAlignment(Qt.AlignCenter)
        words.setFixedWidth(400)
        head = Text(title, "heading")
        head.setAlignment(Qt.AlignCenter)
        things = [..., sign, head, row(..., words, ...)]
        if action:
            things.append(row(..., action, ...))
        self.setLayout(column(*things, ..., gap=10, margins=32))


class Banner(QFrame):
    """Something one should know on this screen, until it is no longer so."""

    def __init__(self, text, tone="info", action=None):
        super().__init__()
        self.tone = tone
        self.words = Text(text, wrap=True)
        sign = QLabel()
        signs = {"good": "check-circle", "warn": "warning", "bad": "warning-circle", "info": "info"}
        self.setLayout(row(sign, (self.words, 1), *([action] if action else []), gap=10, margins=(12, 8, 8 if action else 12, 8)))
        self.setObjectName("banner")

        def look():
            t = theme()
            ink, soft = t.tone(self.tone)
            sign.setPixmap(icon(signs.get(self.tone, "info"), ink).pixmap(QSize(20, 20), 2.0))
            self.setStyleSheet(f"QFrame#banner {{ background: {soft}; border: 1px solid {mix(soft, ink, .25)}; border-radius: {t.radius}px; }}")
        follow(self, look)


class Dialog(QDialog):
    """Asks for something over the window, and doesn't stop the program: Dialog(window, "New item", fields, "Add", on_ok).

    `on_ok(dialog)` is called at the button (or Ctrl+Enter); the dialog closes unless that returns False."""

    def __init__(self, window, title, things, ok="Save", on_ok=None, text="", danger=False, width=480, more=None):
        super().__init__(window)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedWidth(width)
        self.on_ok = on_ok
        self.ok = Button(ok, kind="danger" if danger else "primary", on=self._ok)
        self.ok.setDefault(True)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self, activated=self._ok)
        inner = [Text(title, "title")]
        if text:
            inner.append(Text(text, "body", "muted", wrap=True))
        self.setLayout(column(*inner, *things, 4, row(*([more] if more else []), ..., Button("Cancel", on=self.reject), self.ok), gap=14, margins=24))

    def _ok(self):
        if self.on_ok is None or self.on_ok(self) is not False:
            self.accept()

    def open(self):
        super().open()
        first = next((w for w in self.findChildren(QWidget) if isinstance(w, (QLineEdit, QPlainTextEdit, QComboBox)) and w.isVisible()), None)
        if first:
            first.setFocus()
        return self


def confirm(window, title, text, ok, on_ok, danger=True):
    """Ask once more before something that can't be taken back. Prefer to do it, and offer Undo with toast()."""
    return Dialog(window, title, [], ok, lambda _: on_ok(), text=text, danger=danger, width=420).open()


class Toast(QFrame):
    """Says shortly at the bottom that something was done, with a way back: toast(self, "Deleted “Login”", undo=bring_back)."""

    def __init__(self, window, text, undo=None, tone="good", seconds=6):
        super().__init__(window)
        t = theme()
        for old in window.findChildren(Toast):
            if old is not self:
                old.hide()
                old.deleteLater()
        self.setObjectName("toast")
        self.setStyleSheet(f"QFrame#toast {{ background: {t.text}; border-radius: {t.radius}px; }} QFrame#toast QLabel {{ color: {t.surface}; }}"
                           f"QFrame#toast QPushButton {{ background: transparent; border: none; color: {mix(t.surface, t.accent, .35)}; font-weight: 600; padding: 0 8px; }}")
        sign = QLabel()
        sign.setPixmap(icon({"good": "check-circle", "bad": "warning-circle"}.get(tone, "info"), t.surface).pixmap(QSize(18, 18), 2.0))
        words = QLabel(text)
        words.setTextFormat(Qt.PlainText)
        things = [sign, words]
        if undo:
            b = QPushButton("Undo")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda *_: (undo(), self.go()))
            things.append(b)
        self.setLayout(row(*things, gap=10, margins=(14, 8, 10 if undo else 14, 8)))
        shade = QGraphicsDropShadowEffect(self, blurRadius=24, offset=QPoint(0, 4))
        shade.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(shade)
        window.installEventFilter(self)
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        QTimer.singleShot(seconds * 1000, self, self.go)

    def _place(self):
        w = self.parentWidget()
        self.move((w.width() - self.width()) // 2, w.height() - self.height() - 24)

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            self._place()
        return False

    def go(self):
        self.hide()
        self.deleteLater()


def toast(window, text, undo=None, tone="good"):
    return Toast(window.window(), text, undo, tone)

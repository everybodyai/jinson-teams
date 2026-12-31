"""Uses a program's window as a person does, and measures how it looks. For its tests (`from drive import Case`) and for `look`."""
import importlib.util
import os
import shutil
import sys
import tempfile
import traceback
import unittest
from collections import Counter
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QDate, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QAction, QColor, QFontMetrics, QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog,  # noqa: E402
                               QLabel, QLineEdit, QListWidget, QMenu, QPlainTextEdit, QScrollBar, QTabBar, QTableView, QTextEdit, QWidget)

FIELDS = (QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QAbstractSpinBox)
PROJECT = Path(os.environ.get("PROJECT", "/project"))


class Failed(AssertionError):
    pass


def named(w):
    """What a person would call this widget."""
    text = getattr(w, "words", None) or (w.text() if isinstance(w, (QAbstractButton, QLabel)) else getattr(w, "text", None) if isinstance(getattr(w, "text", None), str) else "")
    return (str(text) if text and not callable(text) and not isinstance(text, QWidget) else "") or w.accessibleName() or (w.placeholderText() if hasattr(w, "placeholderText") else "")


class App:
    """The program's window: click, twice, type, choose, set, move, menu, keys; texts, has, value, table, wait, home."""

    def __init__(self, file="src/main.py", home=None, width=1280, height=800, look=None):
        self.home, self.troubles, self.answers = Path(home or tempfile.mkdtemp()), [], []
        os.environ["HOME"] = str(self.home)
        for k in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
            os.environ.pop(k, None)
        sys.excepthook = lambda *e: self.troubles.append("".join(traceback.format_exception(*e)))
        self.app = QApplication.instance() or QApplication(["program"])
        self.app.setQuitOnLastWindowClosed(False)
        for name in [n for n, m in sys.modules.items() if str(getattr(m, "__file__", "") or "").startswith(str(PROJECT / "src"))]:
            del sys.modules[name]
        at = PROJECT / file
        spec = importlib.util.spec_from_file_location("program", at)
        module = importlib.util.module_from_spec(spec)
        sys.path[:0] = [str(at.parent), str(PROJECT / "src")]
        try:
            spec.loader.exec_module(module)
            if not hasattr(module, "window"):
                raise Failed(f"{file} has no function window(), which makes the window and gives it back")
            self.window = module.window()
        finally:
            del sys.path[:2]
        if look:
            self.look(look)
        if width:
            self.window.resize(width, height)
        self.window.show()
        self.wait(60)

    def look(self, which):
        """light or dark, as if the user had chosen it."""
        from kit.theme import apply, other, theme
        if theme().dark != (which == "dark"):
            apply(self.app, theme(), other(), use_dark=True)
            self.wait(20)

    def close(self):
        self.window.close()
        for w in self.app.topLevelWidgets():
            w.close()
            w.deleteLater()
        self.app.sendPostedEvents(None, 52)  # what is to be deleted
        self.app.processEvents()

    def wait(self, ms=30):
        QTest.qWait(ms)
        if self.troubles:
            raise Failed("the program failed:\n" + self.troubles.pop(0))

    # what is there

    def top(self):
        """The window that takes what is done now: a menu, a dialog, or the program's window."""
        shown = [w for w in self.app.topLevelWidgets() if w.isVisible()]
        for kind in (QMenu, QDialog):
            found = [w for w in shown if isinstance(w, kind)]
            if found:
                return found[-1]
        return self.window

    def parts(self, of=None):
        """The visible widgets from top to bottom, those without anything of their own left out."""
        top = of or self.top()
        there = [w for w in top.findChildren(QWidget) if w.isVisible() and not w.visibleRegion().isEmpty() or self._scrolled(w)]
        place = lambda w: (w.mapTo(top, QPoint(0, 0)).y() // 12, w.mapTo(top, QPoint(0, 0)).x())
        return sorted(there, key=place)

    @staticmethod
    def _scrolled(w):
        """Out of sight now, but there when one scrolls."""
        if not w.isVisible():
            return False
        at = w.parentWidget()
        while at and not isinstance(at, QAbstractScrollArea):
            at = at.parentWidget()
        return at is not None and not isinstance(at, (QTableView, QListWidget))

    def seen(self, of=None):
        """[(kind, words, widget)] of all that says something."""
        out = []
        top = of or self.top()
        if isinstance(top, QMenu):
            return [("menu", a.text(), a) for a in top.actions() if a.text()]
        for w in self.parts(top):
            inside = w.parentWidget()
            if isinstance(inside, (QComboBox, QAbstractSpinBox)) or isinstance(w, (QScrollBar, QMenu)) or w.objectName().startswith("qt_"):
                continue
            if isinstance(w, QTableView):
                m = w.model()
                cols = [n for n in range(m.columnCount()) if not w.isColumnHidden(n)]
                out.append(("columns", " | ".join(str(m.headerData(n, Qt.Horizontal) or "") for n in cols), w))
                out += [("row", " | ".join(str(m.index(r, n).data() or "") for n in cols), (w, r)) for r in range(m.rowCount())]
            elif isinstance(w, QListWidget):
                out += [("entry", w.item(n).text(), (w, n)) for n in range(w.count())]
            elif isinstance(w, QTabBar):
                out += [("tab", w.tabText(n), (w, n)) for n in range(w.count())]
            elif isinstance(w, FIELDS):
                out.append(("field", f"{named(w)} = {self.held(w)!r}", w))
            elif isinstance(w, QCheckBox) or isinstance(w, QAbstractButton) and named(w):
                on = " (chosen)" if w.isCheckable() and w.isChecked() else ""
                out.append(("button", named(w) + on + ("" if w.isEnabled() else " (greyed out)"), w))
            elif hasattr(w, "board") and hasattr(w, "item"):
                out.append(("card", named(w), w))
            elif isinstance(w, QLabel) and w.text():
                out.append(("words", w.text(), w))
            elif type(w).__module__.startswith("kit.") and named(w) and type(w).__name__ in ("Chip", "Person", "Bars", "Lines", "Shares", "Stat"):
                out.append((type(w).__name__.lower(), named(w), w))
        return out

    def texts(self):
        """All that is said on the window, and on a dialog over it, from top to bottom."""
        out = [t for _, t, _ in self.seen()]
        return out if self.top() is self.window else out + [t for _, t, _ in self.seen(self.window)]

    def has(self, text):
        return any(text in t for t in self.texts())

    @staticmethod
    def held(w):
        if isinstance(w, QComboBox):
            return w.currentText()
        if isinstance(w, QDateEdit):
            return w.date().toString("yyyy-MM-dd")
        if isinstance(w, (QPlainTextEdit, QTextEdit)):
            return w.toPlainText()
        return w.text()

    def value(self, name):
        """What a field holds."""
        return self.held(self._field(name))

    def table(self, name=None):
        """The rows of a table, as {title of the column: words}, in the order they are in."""
        found = [w for w in self.parts() if isinstance(w, QTableView) and (not name or w.accessibleName() == name)]
        if not found:
            return []  # none there, or it is empty
        m = found[0].model()
        return [{str(m.headerData(c, Qt.Horizontal)): m.index(r, c).data() for c in range(m.columnCount())} for r in range(m.rowCount())]

    # what one does

    def _find(self, words, kinds, after=None):
        seen = self.seen()
        start = 0
        if after:
            start = next((n + 1 for n, (_, t, _) in enumerate(seen) if after in t), None)
            if start is None:
                raise Failed(f"there is no {after!r} on it; there is: {self._short()}")
        strip = lambda t: t.removesuffix(" (chosen)")
        for fits in (lambda t: strip(t) == words, lambda t: words in t):
            for kind, text, w in seen[start:]:
                if kind in kinds and fits(text):
                    if text.endswith("(greyed out)"):
                        raise Failed(f"{words!r} is greyed out")
                    return kind, w
        raise Failed(f"there is no {words!r} to press{f' after {after!r}' if after else ''}; there is: {self._short()}")

    def _short(self):
        return "; ".join(f"{k} {t[:60]!r}" for k, t, _ in self.seen())[:1500]

    def _field(self, name, after=None):
        seen = self.seen()
        start = next((n + 1 for n, (_, t, _) in enumerate(seen) if after in t), 0) if after else 0
        fields = [w for k, _, w in seen[start:] if k == "field"]
        found = next((w for fits in (str.__eq__, str.__contains__) for w in fields if fits(named(w), name)), None)
        if found is None:
            raise Failed(f"there is no field {name!r}; there is: {', '.join(repr(named(w)) for w in fields) or 'none'}")
        if not found.isEnabled():
            raise Failed(f"the field {name!r} is greyed out")
        return found

    def _reach(self, w):
        """Scroll to it, as a person would."""
        at = w.parentWidget()
        while at:
            if hasattr(at, "ensureWidgetVisible"):
                at.ensureWidgetVisible(w)
            at = at.parentWidget()

    def _at(self, w, n=None):
        """A row, an entry or a tab: its view and the middle of it."""
        if isinstance(w, QTabBar):
            return w, w.tabRect(n).center()
        i = w.model().index(n, 0)
        w.scrollTo(i)
        return w.viewport(), w.visualRect(i).center()

    def click(self, words, after=None, twice=False):
        """Press a button, a place at the side, a row, a card, a tab, an entry of a menu or a tile, by its words."""
        kind, w = self._find(words, ("button", "row", "card", "tab", "entry", "menu", "stat"), after)
        if isinstance(w, QAction):
            menu = self.top()
            QTest.mouseClick(menu, Qt.LeftButton, Qt.NoModifier, menu.actionGeometry(w).center())
        elif isinstance(w, tuple):
            view, at = self._at(*w)
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, at)
            if twice:
                QTest.mouseDClick(view, Qt.LeftButton, Qt.NoModifier, at)
        else:
            self._reach(w)
            QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, QPoint(10, w.height() // 2) if isinstance(w, QCheckBox) else w.rect().center())
        self.wait(40)

    def twice(self, words, after=None):
        """Open a row of a table, as pressing it twice does."""
        self.click(words, after, twice=True)

    def menu(self, words, after=None):
        """Open the menu of a row, as the right button does."""
        _, w = self._find(words, ("row", "card"), after)
        view, at = self._at(*w) if isinstance(w, tuple) else (w, w.rect().center())
        (view.parentWidget() if isinstance(w, tuple) else view).customContextMenuRequested.emit(at)
        self.wait(40)

    def type(self, name, text, after=None):
        """Fill in a field; what was in it goes."""
        w = self._field(name, after)
        self._reach(w)
        w.setFocus()
        if isinstance(w, QComboBox):
            if not w.isEditable():
                raise Failed(f"{name!r} is chosen from, not typed: choose(name, words)")
            w = w.lineEdit()
        w.selectAll()
        QTest.keyClick(w, Qt.Key_Delete)
        if isinstance(w, QPlainTextEdit):
            w.insertPlainText(text)
        else:
            QTest.keyClicks(w, text)
        self.wait(170)

    def choose(self, name, words, after=None):
        """Take one of a drop-down."""
        w = self._field(name, after)
        n = w.findText(words) if isinstance(w, QComboBox) else -1
        if n < 0:
            there = [w.itemText(i) for i in range(w.count())] if isinstance(w, QComboBox) else []
            raise Failed(f"{name!r} has no {words!r}; it has: {there}")
        w.setCurrentIndex(n)
        self.wait(40)

    def set(self, name, value, after=None):
        """A number, or a date as 2026-03-01."""
        w = self._field(name, after)
        w.setDate(QDate.fromString(str(value), "yyyy-MM-dd")) if isinstance(w, QDateEdit) else w.setValue(value)
        self.wait(40)

    def move(self, card, column):
        """Draw a card of the board to another column."""
        _, w = self._find(card, ("card",))
        key = next((k for k, title in w.board.columns if title == column), None)
        if key is None:
            raise Failed(f"the board has no column {column!r}; it has: {[t for _, t in w.board.columns]}")
        w.board.moved.emit(w.item["id"], key)
        self.wait(40)

    def keys(self, keys):
        """Press keys: "Ctrl+K", "Enter", "Esc", "Down"."""
        top = self.top()
        names = {"Enter": "Return"}
        QTest.keySequence(top.focusWidget() or top, QKeySequence(names.get(keys, keys)))
        self.wait(60)

    def step(self, s):
        what, *rest = s
        after = None
        if len(rest) > 2 and rest[-2] == "after":
            rest, after = rest[:-2], rest[-1]
        if what in ("keys", "move"):
            return getattr(self, what)(*rest)
        return getattr(self, what)(*rest, after=after)

    # how it looks

    def picture(self):
        """The window as it is, with a dialog or menu over it."""
        whole = self.window.grab()
        top = self.top()
        if top is not self.window:
            from PySide6.QtGui import QPainter
            p = QPainter(whole)
            p.fillRect(whole.rect(), QColor(0, 0, 0, 60))
            over = top.grab()
            size = over.deviceIndependentSize()
            p.drawPixmap(QPoint(int(self.window.width() - size.width()) // 2, int(self.window.height() - size.height()) // 2), over)
            p.end()
        return whole

    def faults(self):
        """What can be measured to be wrong with how it looks."""
        top = self.top()
        if isinstance(top, QMenu):
            return []
        found, shot = [], top.grab().toImage()
        for w in self.parts(top):
            said = named(w)[:50]
            if isinstance(w, QTableView):
                found += self._table_faults(w)
            if isinstance(w.parentWidget(), (QLineEdit, QComboBox, QAbstractSpinBox, QTableView, QListWidget)) or isinstance(w, QScrollBar):
                continue
            if isinstance(w, (QLabel, QAbstractButton)) and said and not getattr(w, "short", False) and not isinstance(w, QCheckBox):
                found += self._cut(w, said) or self._faint(w, said, top, shot)
            if isinstance(w, (QAbstractButton, *FIELDS)):
                if min(w.width(), w.height()) < 24:
                    found.append(f"{said!r} is only {w.width()} by {w.height()} to press: 24 at least")
                if not said:
                    found.append(f"a {type(w).__name__} has no name: give it a label, a tip or an accessible name")
            if not self._scrolled(w) and w.parentWidget() and (said or isinstance(w, FIELDS)):
                out = w.rect() if w.visibleRegion().isEmpty() else w.visibleRegion().boundingRect()
                if out.width() < w.width() - 2 or out.height() < w.height() - 2:
                    found.append(f"{said!r} is partly covered or outside its place ({out.width()} by {out.height()} of {w.width()} by {w.height()})")
        found += self._as_a_whole(top, shot)
        return [f if n == 1 else f"{f} ({n} times)" for f, n in Counter(found).items()]

    def _cut(self, w, said):
        m = QFontMetrics(w.font())
        if isinstance(w, QLabel):
            if w.wordWrap():
                return [f"{said!r} is cut off below"] if w.heightForWidth(w.width()) > w.height() + 2 else []
            need = max(m.horizontalAdvance(line) for line in w.text().split("\n"))
            return [f"{said!r} is cut off: {need} wide, room for {w.contentsRect().width()}"] if need > w.contentsRect().width() + 2 else []
        need = m.horizontalAdvance(w.text()) + (w.iconSize().width() + 4 if not w.icon().isNull() else 0) + 8
        return [f"the button {said!r} is cut off: {need} wide, room for {w.width()}"] if w.text() and need > w.width() else []

    @staticmethod
    def _faint(w, said, top, shot):
        """Words that can't be told from what is behind them."""
        if not w.isEnabled() or not (w.text() if isinstance(w, QLabel) else w.text()):
            return []
        from kit.theme import contrast
        k = shot.devicePixelRatio()
        r = w.rect()
        if isinstance(w, QLabel) and r.width() * r.height() > 40000:  # in a large one, where the words are
            words = QFontMetrics(w.font()).boundingRect(w.contentsRect(), int(w.alignment()) | (Qt.TextWordWrap if w.wordWrap() else 0), w.text())
            r = words.adjusted(-6, -2, 6, 2).intersected(r)
        r = r.translated(w.mapTo(top, QPoint(0, 0))).intersected(top.rect())
        seen = Counter()
        for y in range(int(r.top() * k) + 1, int(r.bottom() * k), 1):
            for x in range(int(r.left() * k) + 2, int(r.right() * k) - 1, 1):
                seen[shot.pixel(x, y)] += 1
            if len(seen) > 4000 or sum(seen.values()) > 60000:
                break
        if len(seen) < 2:
            return []
        behind = QColor(seen.most_common(1)[0][0]).name()
        best = max(contrast(QColor(c).name(), behind) for c, _ in seen.most_common(60))
        least = 3 if w.font().pixelSize() >= 20 else 3.4  # thin strokes come out paler than their colour
        return [f"{said!r} is hard to read: {best:.1f} to 1 against what is behind it, 4.5 is right"] if best < least else []

    @staticmethod
    def _table_faults(v):
        found, m = [], v.model()
        if v.horizontalScrollBar().maximum() > 0:
            found.append(f"the table {v.accessibleName()!r} is {v.horizontalScrollBar().maximum()} too wide: it has to be scrolled sideways")
        rows = min(m.rowCount(), 60)
        for c in range(m.columnCount()):
            if v.isColumnHidden(c):
                continue
            title, wide = str(m.headerData(c, Qt.Horizontal) or ""), v.columnWidth(c)
            if QFontMetrics(v.horizontalHeader().font()).horizontalAdvance(title) * 0.92 > wide - 20:
                found.append(f"the title of the column {title!r} is cut off")
            cut = sum(QFontMetrics(v.font()).horizontalAdvance(str(m.index(r, c).data() or "")) > wide - 22 for r in range(rows))
            if rows and cut > rows * 0.25:
                found.append(f"the column {title!r} is too narrow ({wide}): {cut} of {rows} are cut off")
        return found

    def _as_a_whole(self, top, shot):
        found, k = [], shot.devicePixelRatio()
        first = [named(w) for w in self.parts(top) if isinstance(w, QAbstractButton) and w.property("kind") == "primary"]
        if len(first) > 1:
            found.append(f"{len(first)} buttons call for attention at once ({', '.join(first[:4])}): one a screen")
        if isinstance(top, QDialog):
            return found
        wide, high = shot.width(), shot.height()
        left = int(wide * 0.25) if type(top).__name__ == "Shell" else int(24 * k)  # what is on the side bar does not count
        busy = lambda y: len({shot.pixel(x, y) for x in range(left, wide - int(24 * k), 7)}) > 3
        lowest = max((y for y in range(0, high - int(10 * k), 6) if busy(y)), default=0)
        middle = any(type(w).__name__ == "Empty" for w in self.parts(top))
        if not middle and lowest < high * 0.55:
            found.append(f"the lower {1 - lowest / high:.0%} of the window is empty: show what is of use there, or let what is there take the room")
        return found


class Case(unittest.TestCase):
    """A test with a window. Everything it keeps is in a home of its own."""
    _open = None

    def open(self, home=None, today=None, width=1280, height=800, look=None):
        where = Path(tempfile.mkdtemp(prefix="home-"))
        self.addCleanup(shutil.rmtree, where, True)
        if home:
            shutil.copytree(PROJECT / home, where, dirs_exist_ok=True)
        os.environ.pop("APP_TODAY", None)
        if today:
            os.environ["APP_TODAY"] = str(today)
        return self._start(where, width, height, look)

    def again(self):
        """The program closed and opened again, with what it kept."""
        return self._start(self._open.home)

    def _start(self, home, width=1280, height=800, look=None):
        if self._open:
            self._open.close()
        else:
            self.addCleanup(lambda: self._open and self._open.close())
        self._open = App(home=home, width=width, height=height, look=look)
        return self._open

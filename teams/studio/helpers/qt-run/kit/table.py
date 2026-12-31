"""Lists of things: a table that sorts, filters and is walked with the keys, and a board whose cards are moved between columns."""
from dataclasses import dataclass
from datetime import date
from typing import Callable

from PySide6.QtCore import QAbstractTableModel, QMimeData, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFontMetrics, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QFrame, QHeaderView, QStackedWidget, QStyle, QStyledItemDelegate, QTableView, QWidget

from .basics import Chip, Person, Text, box, clear, column, follow, paint_chip, paint_meter, paint_person, row, scroll
from .theme import theme

ROW = Qt.UserRole + 1


@dataclass
class Column:
    """key: what of a row's dict it shows. kind: strong, text, muted, id, number, date, person, chip or meter (0 to 1).
    width: in pixels; 0 takes what is left. tone: for a chip or meter, value -> good, warn, bad, info, accent, neutral.
    words: value -> how it is written, if not as it is. needs: left out while the table is narrower than this."""
    key: str
    title: str
    kind: str = "text"
    width: int = 0
    tone: Callable = None
    words: Callable = None
    needs: int = 0

    def written(self, value):
        if self.words:
            return str(self.words(value))
        if value is None or value == "":
            return "–"
        if isinstance(value, date):
            return f"{value.day} {value:%b}" + ("" if value.year == date.today().year else f" {value.year}")
        return f"{value:.0%}" if self.kind == "meter" else f"{value:,}" if self.kind == "number" else str(value)


class _Model(QAbstractTableModel):
    def __init__(self, columns):
        super().__init__()
        self.columns, self.rows = columns, []

    def fill(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()

    def rowCount(self, _=QModelIndex()):
        return len(self.rows)

    def columnCount(self, _=QModelIndex()):
        return len(self.columns)

    def data(self, i, role=Qt.DisplayRole):
        c, r = self.columns[i.column()], self.rows[i.row()]
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            return c.written(r.get(c.key))
        if role == Qt.UserRole:  # to sort by
            v = r.get(c.key)
            return ("" if v is None else v.isoformat() if isinstance(v, date) else v)
        return r if role == ROW else None

    def headerData(self, n, way, role=Qt.DisplayRole):
        if way == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[n].title
        if way == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if self.columns[n].kind == "number" else Qt.AlignLeft) | Qt.AlignVCenter)
        return None


class _Sorted(QSortFilterProxyModel):
    """Which rows are there, and in which order."""
    text, keep = "", None

    def filterAcceptsRow(self, n, _):
        m = self.sourceModel()
        r = m.rows[n]
        if self.keep and not self.keep(r):
            return False
        said = " ".join(c.written(r.get(c.key)) for c in m.columns).lower()
        return all(w in said for w in self.text.lower().split())

    def lessThan(self, a, b):
        x, y = a.data(Qt.UserRole), b.data(Qt.UserRole)
        try:
            return x < y
        except TypeError:
            return str(x) < str(y)


class _Paint(QStyledItemDelegate):
    def __init__(self, table):
        super().__init__(table)
        self.table = table

    def sizeHint(self, *_):
        return QSize(60, theme().row)

    def paint(self, p, option, index):
        t = theme()
        c = self.table.columns[index.column()]
        value, r = index.data(ROW).get(c.key), QRectF(option.rect)
        p.save()
        chosen = bool(option.state & QStyle.State_Selected)
        under = index.row() == self.table.view.under
        p.fillRect(option.rect, QColor(t.accent_soft if chosen else t.sunken if under else t.surface))
        p.setPen(QColor(t.line))
        p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        if chosen and index.column() == 0:
            p.fillRect(QRectF(r.left(), r.top(), 3, r.height() - 1), QColor(t.accent))
        said, room = c.written(value), r.adjusted(12, 0, -12, 0)
        if c.kind == "chip" and value not in (None, ""):
            tone = c.tone(value) if c.tone else "neutral"
            wide = min(room.width(), QFontMetrics(t.font("label")).horizontalAdvance(said) + 28)
            paint_chip(p, QRectF(room.left(), r.center().y() - 11, wide, 22), said, tone)
        elif c.kind == "meter" and value is not None:
            words = QFontMetrics(t.font("small")).horizontalAdvance("100%") + 8
            paint_meter(p, QRectF(room.left(), r.center().y() - 3, max(20, room.width() - words), 6), value, c.tone(value) if c.tone else "accent")
            self._words(p, room, said, "small", t.muted, Qt.AlignRight)
        else:
            if c.kind == "person" and value:
                paint_person(p, QRectF(room.left(), r.center().y() - 11, 22, 22), said)
                room = room.adjusted(30, 0, 0, 0)
            ink = t.tone(c.tone(value))[0] if c.tone and value not in (None, "") else t.muted if c.kind in ("muted", "id", "date") or value in (None, "") else t.text
            self._words(p, room, said, {"strong": "strong", "id": "mono"}.get(c.kind, "body"), ink, Qt.AlignRight if c.kind == "number" else Qt.AlignLeft)
        p.restore()

    @staticmethod
    def _words(p, room, said, role, ink, side):
        p.setFont(theme().font(role))
        p.setPen(QColor(ink))
        p.drawText(room, side | Qt.AlignVCenter, p.fontMetrics().elidedText(said, Qt.ElideRight, int(room.width()) + 1))

    def helpEvent(self, event, view, option, index):
        c = self.table.columns[index.column()] if index.isValid() else None
        said = index.data() if c else ""
        wide = QFontMetrics(theme().font("strong")).horizontalAdvance(said or "")
        view.setToolTip(said if c and wide > option.rect.width() - 24 else "")
        return super().helpEvent(event, view, option, index)


class _View(QTableView):
    under = -1

    def mouseMoveEvent(self, event):
        self._over(self.indexAt(event.position().toPoint()).row())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._over(-1)
        super().leaveEvent(event)

    def _over(self, n):
        if n != self.under:
            self.under = n
            self.viewport().update()


class Table(QStackedWidget):
    """Table([Column("id", "ID", "id", 90), Column("title", "Title", "strong"), …], rows, empty=Empty(…)).

    rows are dicts. `chosen` (a signal) gives the row that was chosen, `opened` the one that was pressed twice or with Enter.
    fill(rows) keeps the order, what is chosen (by its "id") and the filter; show_only(text, keep) filters."""
    chosen = Signal(object)
    opened = Signal(object)

    def __init__(self, columns, rows=(), empty=None, none="Nothing matches what you are looking for.", sort=None, name="", menu=None):
        super().__init__()
        self.columns, self.menu, self.quiet = columns, menu, False
        self.model, self.sorted, self.view = _Model(columns), _Sorted(), _View()
        self.sorted.setSourceModel(self.model)
        v = self.view
        v.setModel(self.sorted)
        v.setItemDelegate(_Paint(self))
        v.setAccessibleName(name)
        v.setSelectionBehavior(QAbstractItemView.SelectRows)
        v.setSelectionMode(QAbstractItemView.SingleSelection)
        v.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.setShowGrid(False)
        v.setMouseTracking(True)
        v.setSortingEnabled(True)
        v.setTabKeyNavigation(False)
        v.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        v.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        v.setCornerButtonEnabled(False)
        v.verticalHeader().hide()
        head = v.horizontalHeader()
        head.setHighlightSections(False)
        head.setMinimumSectionSize(48)
        head.setFixedHeight(38)
        for n, c in enumerate(columns):
            if c.width:
                head.setSectionResizeMode(n, QHeaderView.Interactive)
                v.setColumnWidth(n, c.width)
            else:
                head.setSectionResizeMode(n, QHeaderView.Stretch)
        if sort:  # ("due", True): by this, True the other way round
            v.sortByColumn(next(n for n, c in enumerate(columns) if c.key == sort[0]), Qt.DescendingOrder if sort[1] else Qt.AscendingOrder)
        else:
            head.setSortIndicator(-1, Qt.AscendingOrder)
        head.setSortIndicatorClearable(True)
        follow(v, lambda: v.verticalHeader().setDefaultSectionSize(theme().row))
        v.selectionModel().selectionChanged.connect(lambda *_: None if self.quiet else self.chosen.emit(self.current()))
        v.activated.connect(lambda i: self.opened.emit(i.data(ROW)))
        if menu:  # menu(row) gives a QMenu
            v.setContextMenuPolicy(Qt.CustomContextMenu)
            v.customContextMenuRequested.connect(self._menu)
        self.nothing = empty or box(column(..., Text("Nothing here yet.", "body", "muted"), ...))
        none_words = Text(none, "body", "muted")
        none_words.setAlignment(Qt.AlignCenter)
        self.no_match = box(column(..., none_words, ...))
        for w in (v, self.nothing, self.no_match):
            self.addWidget(w)
        self.fill(rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for n, c in enumerate(self.columns):
            self.view.setColumnHidden(n, self.width() < c.needs)

    def _menu(self, at):
        i = self.view.indexAt(at)
        if i.isValid():
            self.menu(i.data(ROW)).popup(self.view.viewport().mapToGlobal(at))

    def fill(self, rows):
        before = (self.current() or {}).get("id")
        self.quiet = True
        self.model.fill(rows)
        if before is not None:
            self.choose(before)
        self.quiet = False
        self._which()

    def show_only(self, text="", keep=None):
        self.sorted.beginFilterChange() if hasattr(self.sorted, "beginFilterChange") else None
        self.sorted.text, self.sorted.keep = text, keep
        self.sorted.endFilterChange() if hasattr(self.sorted, "endFilterChange") else self.sorted.invalidateFilter()
        self._which()

    def _which(self):
        self.setCurrentWidget(self.view if self.sorted.rowCount() else self.no_match if self.model.rows else self.nothing)

    def rows(self):
        """The rows that are there now, in their order."""
        return [self.sorted.index(n, 0).data(ROW) for n in range(self.sorted.rowCount())]

    def current(self):
        chosen = self.view.selectionModel().selectedRows() if self.view.selectionModel() else []
        return chosen[0].data(ROW) if chosen else None

    def choose(self, id):
        """Choose the row with this "id"."""
        for n, r in enumerate(self.rows()):
            if r.get("id") == id:
                self.view.selectRow(n)
                return True
        return False


class _CardOnBoard(QFrame):
    def __init__(self, board, item):
        super().__init__()
        self.board, self.item, self.at = board, item, None
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(item["title"])
        head = [Text(item.get("id", ""), "mono", "muted"), ...]
        if item.get("person"):
            head.append(Person(item["person"], 22))
        things = [row(*head), Text(item["title"], "strong", wrap=True)]
        if item.get("text"):
            things.append(Text(item["text"], "small", "muted", wrap=True))
        chips = [Chip(*c) for c in item.get("chips", ())]
        if chips:
            things.append(row(*chips, ..., gap=6))
        self.setLayout(column(*things, gap=7, margins=(12, 10, 12, 12)))
        follow(self, self._look)

    def _look(self):
        t = theme()
        on = self.hasFocus()
        self.setStyleSheet(f"QFrame#card {{ background: {t.surface}; border: {2 if on else 1}px solid {t.accent if on else t.line}; border-radius: {t.radius}px; }}"
                           f"QFrame#card:hover {{ border-color: {t.accent if on else t.line_strong}; }}")

    def focusInEvent(self, event):
        self._look()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._look()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        self.at = event.position().toPoint()
        self.setFocus()

    def mouseMoveEvent(self, event):
        if self.at is None or (event.position().toPoint() - self.at).manhattanLength() < 10:
            return
        drag, data = QDrag(self), QMimeData()
        data.setText(str(self.item["id"]))
        drag.setMimeData(data)
        shot = QPixmap(self.size() * self.devicePixelRatioF())
        shot.setDevicePixelRatio(self.devicePixelRatioF())
        shot.fill(Qt.transparent)
        self.render(shot)
        drag.setPixmap(shot)
        drag.setHotSpot(self.at)
        self.at = None
        drag.exec(Qt.MoveAction)

    def mouseReleaseEvent(self, event):
        if self.at is not None and self.rect().contains(event.position().toPoint()):
            self.board.opened.emit(self.item)
        self.at = None

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.board.opened.emit(self.item)
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and event.modifiers() & Qt.ControlModifier:
            keys = [k for k, *_ in self.board.columns]
            n = keys.index(self.item["column"]) + (1 if event.key() == Qt.Key_Right else -1)
            if 0 <= n < len(keys):
                self.board.moved.emit(self.item["id"], keys[n])
            return None
        return super().keyPressEvent(event)


class _ColumnOfBoard(QFrame):
    def __init__(self, board, key):
        super().__init__()
        self.board, self.key, self.over = board, key, False
        self.setObjectName("lane")
        self.setAcceptDrops(True)
        follow(self, self._look)

    def _look(self):
        t = theme()
        self.setStyleSheet(f"QFrame#lane {{ background: {t.accent_soft if self.over else t.sunken}; border-radius: {t.radius + 2}px; border: none; }}")

    def _is_over(self, over):
        self.over = over
        self._look()

    def dragEnterEvent(self, event):
        event.acceptProposedAction()
        self._is_over(True)

    def dragLeaveEvent(self, _):
        self._is_over(False)

    def dropEvent(self, event):
        self._is_over(False)
        self.board.moved.emit(event.mimeData().text(), self.key)


class Board(QWidget):
    """Cards in columns: Board([("todo", "To do"), ("done", "Done")], items); an item is a dict with id, title, column, and maybe text,
    person and chips [("High", "bad")]. `moved` (id, column) is asked for with the mouse or Ctrl+arrows: do it, then fill(items)."""
    moved = Signal(str, str)
    opened = Signal(object)

    def __init__(self, columns, items=(), limit=None, none="Nothing here"):
        super().__init__()
        self.columns, self.limit, self.none, self.lanes = columns, limit or {}, none, {}
        lay = row(gap=12)
        for key, title in columns:
            lane, count, cards = _ColumnOfBoard(self, key), Chip("0", dot=False), column(gap=8)
            area = scroll(cards, margins=0, gap=8)
            area.widget().layout().setContentsMargins(0, 0, 4, 0)
            lane.setLayout(column(row(Text(title, "strong"), count, ..., margins=(4, 0, 0, 0)), (area, 1), gap=10, margins=10))
            lane.setMinimumWidth(180)
            lay.addWidget(lane, 1)
            self.lanes[key] = (cards, count)
        self.setLayout(lay)
        self.fill(items)

    def fill(self, items):
        held = next((c.item["id"] for c in self.findChildren(_CardOnBoard) if c.hasFocus()), None)
        for key, _ in self.columns:
            cards, count = self.lanes[key]
            clear(cards)
            here = [i for i in items if i["column"] == key]
            most = self.limit.get(key)
            count.say(f"{len(here)} of {most}" if most else len(here), "bad" if most and len(here) > most else "neutral")
            for i in here:
                c = _CardOnBoard(self, i)
                cards.addWidget(c)
                if i["id"] == held:
                    c.setFocus()
            if not here:
                cards.addWidget(Text(self.none, "small", "muted"))
            cards.addStretch(1)

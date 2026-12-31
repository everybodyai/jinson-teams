"""The window itself: places at the side, a bar at the top with what one can do here, and everything by the keys (Ctrl+K)."""
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QButtonGroup, QDialog, QFrame, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QStackedWidget

from .basics import Button, Text, box, clear, column, follow, icon, row
from .theme import apply, other, theme


class Shell(QMainWindow):
    """Shell("Team desk", icon="kanban"), then place() for each page and go("Board").

    A page is a widget; `title`, `note` and `tools` (a list of widgets for the top bar) on it are shown above it, and
    `refresh()`, if it has one, is called whenever it is shown."""
    NARROW = 1080

    def __init__(self, name, icon="squares-four", width=1280, height=800):
        super().__init__()
        self.setWindowTitle(name)
        self.resize(width, height)
        self.setMinimumSize(900, 600)
        self.pages, self.buttons, self.commands, self.small = {}, {}, [], False
        self.group = QButtonGroup(self)
        self.side = QFrame(objectName="sidebar")
        sign = QLabel()
        follow(sign, lambda: sign.setPixmap(_mark(icon)))
        self.brand = Text(name, "heading")
        self.places, self.below = column(gap=2), column(gap=2)
        self.side.setLayout(column(row(sign, self.brand, ..., gap=10, margins=(6, 0, 0, 0)), 14, self.places, ..., self.below, gap=2, margins=(12, 16, 12, 12)))
        self.title, self.note = Text("", "title"), Text("", "small", "muted")
        self.actions = row(gap=8)
        top = QFrame(objectName="topbar")
        top.setLayout(row(column(self.title, self.note, gap=1), ..., self.actions, margins=(24, 12, 24, 12)))
        top.setFixedHeight(72)
        self.stack = QStackedWidget()
        self.stack.setFocusPolicy(Qt.ClickFocus)
        middle = box(column(top, (self.stack, 1), gap=0), "page")
        self.setCentralWidget(box(row(self.side, (middle, 1), gap=0)))
        self.look_button = Button("", kind="nav", on=self.change_look)
        self.below.addWidget(self.look_button)
        follow(self.look_button, self._name_look)
        self.command("Change between light and dark", self.change_look, "circle-half")
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.palette_of_commands)
        self._fit()

    def _name_look(self):
        self.look_button.sign = "sun" if theme().dark else "moon"
        self.look_button.words = "Light look" if theme().dark else "Dark look"
        self.look_button._look()
        self._words(self.look_button)

    def change_look(self):
        apply(QApplication.instance(), theme(), other(), use_dark=True)

    def section(self, name):
        """A small heading in the sidebar."""
        self.places.addSpacing(12)
        t = Text(name, "label", "muted")
        t.setContentsMargins(10, 0, 0, 4)
        t.setProperty("section", True)
        self.places.addWidget(t)

    def place(self, name, icon_name, page, count=None):
        """A page with its place in the sidebar, reached with Ctrl+1, Ctrl+2 …"""
        b = Button("", icon=icon_name, kind="nav", on=lambda: self.go(name))
        b.setCheckable(True)
        b.words, b.count = name, count
        self.group.addButton(b)
        self.places.addWidget(b)
        self.pages[name], self.buttons[name] = page, b
        self.stack.addWidget(page)
        n = len(self.pages)
        self.command(f"Go to {name}", lambda: self.go(name), icon_name, f"Ctrl+{n}" if n < 10 else None)
        b.toggled.connect(lambda *_: b._look())
        self._words(b)
        return page

    def count(self, name, count):
        """How many wait in a place, beside its name; None or 0: nothing is said."""
        self.buttons[name].count = count
        self._words(self.buttons[name])

    def _words(self, b):
        more = f"   {b.count}" if getattr(b, "count", None) else ""
        b.setText("" if self.small else f"  {b.words}{more}")
        b.setToolTip(b.words if self.small else "")
        b.setAccessibleName(b.words)

    def command(self, name, do, icon_name="arrow-right", keys=None):
        """Something one can do from anywhere: in the list of Ctrl+K, and with its own keys."""
        self.commands.append((name, do, icon_name, keys))
        if keys:
            QShortcut(QKeySequence(keys), self, activated=do)

    def go(self, name):
        page = self.pages[name]
        self.buttons[name].setChecked(True)
        self.stack.setCurrentWidget(page)
        while self.actions.count():
            w = self.actions.takeAt(0).widget()
            if w:
                w.hide()
        for w in getattr(page, "tools", ()):
            self.actions.addWidget(w)
            w.show()
        if hasattr(page, "refresh"):
            page.refresh()
        self.stack.setFocus()
        self.say(getattr(page, "title", name), getattr(page, "note", ""))

    def say(self, title, note=""):
        self.title.say(title)
        self.note.say(note)
        self.note.setVisible(bool(note))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        """In a narrow window the sidebar keeps only its icons."""
        small = self.width() < self.NARROW
        self.side.setFixedWidth(64 if small else 224)
        if small != self.small:
            self.small = small
            self.brand.setVisible(not small)
            for t in self.side.findChildren(Text):
                if t.property("section"):
                    t.setVisible(not small)
            for b in (*self.buttons.values(), self.look_button):
                self._words(b)

    def palette_of_commands(self):
        return Commands(self).open()


def _mark(name):
    """The program's own sign: its icon on the accent colour."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QPainter, QPixmap
    t, m = theme(), QPixmap(56, 56)
    m.setDevicePixelRatio(2)
    m.fill(Qt.transparent)
    p = QPainter(m)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(t.accent))
    p.drawRoundedRect(QRectF(0, 0, 28, 28), 7, 7)
    icon(name, t.on_accent).paint(p, 5, 5, 18, 18)
    p.end()
    return m


class Commands(QDialog):
    """All that can be done, found by typing."""

    def __init__(self, shell):
        super().__init__(shell)
        self.shell = shell
        self.setWindowTitle("Commands")
        self.setModal(True)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(520, 380)
        self.field = QLineEdit(placeholderText="What do you want to do?")
        self.field.setAccessibleName("What do you want to do?")
        self.list = QListWidget()
        self.list.setAccessibleName("Commands")
        self.list.setIconSize(QSize(18, 18))
        self.list.setStyleSheet(f"QListWidget {{ background: transparent; }} QListWidget::item {{ height: 36px; padding: 0 8px; border-radius: {theme().radius}px; }} QListWidget::item:selected {{ background: {theme().accent_soft}; color: {theme().text}; }}")
        self.setLayout(column(self.field, self.list, Text("Enter does it, Esc closes", "small", "muted"), gap=10, margins=16))
        self.field.textChanged.connect(self.fill)
        self.field.returnPressed.connect(self.do)
        self.field.installEventFilter(self)
        self.list.itemClicked.connect(self.do)
        self.fill("")

    def fill(self, text):
        self.list.clear()
        for name, do, sign, keys in self.shell.commands:
            if all(w in name.lower() for w in text.lower().split()):
                item = QListWidgetItem(icon(sign), name + (f"    {keys}" if keys else ""))
                item.setData(Qt.UserRole, do)
                self.list.addItem(item)
        self.list.setCurrentRow(0)

    def do(self, *_):
        item = self.list.currentItem()
        if item:
            self.accept()
            item.data(Qt.UserRole)()

    def eventFilter(self, _, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Down, Qt.Key_Up):
            n = self.list.currentRow() + (1 if event.key() == Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, n)))
            return True
        return False

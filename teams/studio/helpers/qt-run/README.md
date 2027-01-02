# qt-run

Checks, tests, looks at and builds a program with windows, in Python with Qt (PySide6), and gives it a kit for windows of one piece. Before anything else, {"do": "help"} says all of it: how the program's files are laid out, what is in the kit and how it is used, what makes a window good, how a test is written. Input: {"do": "help" | "kit" | "check" | "tests" | "look" | "build", "project": "my-desk"}; for look also "file": "mockups/board.py", "steps": [["click", "Add"], ["type", "Title", "Ada"]], "look": "dark", "tour": true, "width": 1280, "height": 800, "home": "tests/home", "picture": "board". It runs shut away: no network, none of the user's files, no screen. What may be done depends on whose helper it is.

It needs bubblewrap, and a Python of its own with PySide6, QtAwesome and PyInstaller, in the folder `python` beside the projects. It is made once: where it is missing, this helper says the command, for `ask_user` and its `run`.

## The program's files

- `src/main.py`: `def window():` applies the look, makes the window and gives it back, not shown; `def main():` makes the `QApplication`, shows `window()` and ends in `sys.exit(app.exec())`; `if __name__ == "__main__": main()`. The tests and `look` call `window()`.
- The rest is in packages in `src/`, imported as `from core.board import move`: `src/core/` (what is reckoned), `src/data/` (what is kept), `src/ui/` (what is seen). core and data know nothing of Qt, and are tested without it.
- `src/kit/` is the kit, put there with `{"do": "kit"}`, never changed. What the program needs besides is made in `src/ui/`. `src/ui/look.py` holds the program's own look: the two themes, and `tone(state)`.
- Only Python's own library, PySide6 (QtCore, QtGui, QtWidgets, QtSvg, QtPrintSupport) and the kit. No network.
- What it keeps is under `Path.home()`. The day comes from one function, which takes the environment's `APP_TODAY` (`2026-03-01`) if it is set, else the clock's.
- Mock-ups are files such as `mockups/board.py`: a small program each with `window()` in it, made of the kit, with made-up data. So what is chosen is what will be built.

## The kit

`from kit import *`. Every piece takes its look from the theme, and changes with it.

```python
def window():
    look.start()        # in src/ui/look.py: apply(QApplication.instance(), LIGHT, DARK, use_dark=…)
    w = Shell("Team desk", icon="columns")
    w.section("Work")
    w.place("Overview", "gauge", Overview(w))      # name, icon, page; Ctrl+1, Ctrl+2 … go there
    w.place("Items", "list-bullets", Items(w), count=7)
    w.command("New item", w.new_item, "plus", keys="Ctrl+N")   # also in the list of Ctrl+K
    w.go("Overview")
    return w
```

- Look: `make(accent="#3451d1", dark=False, greys="cool"|"warm"|"plain", size=14, radius=8, density="comfortable"|"compact")` gives a theme whose words can always be read; `apply(app, light, dark, use_dark=False)`; `theme()` holds now: `.page .surface .sunken .line .text .muted .accent .accent_text .accent_soft`, `.tone("bad")` (words, behind them), `.mark("bad")` for a bar or dot, `.font("heading")`. Tones: good, warn, bad, info, accent, neutral. `Shell` has the switch between light and dark.
- A page is a `QWidget`; on it `title`, `note`, `tools` (a list of widgets for the top bar, the one primary button last) and `refresh()`, called whenever it is shown. `shell.count(name, n)` puts a number at its place; `shell.say(title, note)` changes the bar.
- Laying out: `row(a, b, ..., c)` and `column(a, 12, b)`: `...` takes the room left, a number is a distance, `(a, 2), (b, 1)` share it. `gap=`, `margins=`. `scroll(layout)` is a page that scrolls. `box(layout)` is a widget of it. `clear(layout)`, `put(layout, thing)` to fill anew. `page.setLayout(column(...))`.
- Words: `Text("…", role, tone, wrap=True)`; role title, heading, body, strong, small, label, figure, mono; tone "muted" or one of the tones; `.say(text)`; `short=True` may be cut with … .
- Pressing: `Button("Add item", "plus", kind="primary", on=f, keys="Ctrl+N")`; kind plain, primary, quiet, danger, icon (then `tip="Delete"` is its name). `Parts(["All", "Mine"], on=f)`: one of a few, `.value`.
- Filling in: `Field("Title", editor, hint="…", needed=True)`; `.value`, `.wrong("Give it a title")`; editors: none (a line), `choice(["Low", "High"], value, on=f)` or `choice([(id, "Words")])`, `lines(text)`, `day(date)`, `QCheckBox`, `QSpinBox`. Outside a Field give `choice(…, name="State")`. `Search("Filter items", on=f, keys="Ctrl+F")`.
- Showing: `Card("Open work", *things, note=, action=Button)`; `Stat("Open bugs", "3", "1 is critical", "bad", "bug", trend=[…], on=f)`; `Chip("In review", "warn")`; `Person("Ada Lovelace")`; `Meter(0.6)`; `Line()`; `Banner("The build failed", "bad", Button)`; `Empty("bug", "No bugs", "What to do", Button)`.
- `Table([Column("id", "ID", "id", 90), Column("title", "Title", "strong"), Column("state", "State", "chip", 130, tone=look.tone), Column("due", "Due", "date", 90, needs=900)], rows, sort=("due", False), empty=Empty(…), name="Items", menu=f)`: rows are dicts with an "id". Kinds: strong, text, muted, id, number, date, person, chip, meter (0 to 1). One column has no width and takes what is left; `needs` leaves a column out of a narrow table. `.chosen` and `.opened` (twice or Enter) are signals with the row; `.fill(rows)`, `.show_only("words", keep=lambda row: …)`, `.rows()`, `.current()`, `.choose(id)`. In a card: `Card("", table, margins=1)`.
- `Board([("todo", "To do"), …], items, limit={"doing": 3})`: items are dicts with id, title, column, and text, person, chips `[("High", "bad")]`; signals `.moved` (id, column) and `.opened` (item); `.fill(items)`.
- Charts: `Bars([("Login", 12), …], unit="bugs", tone=f)`, `Shares([("Done", 9, "good"), …])`, `Lines(["1 Mar", …], {"Left": [30, 28, None]}, meant={"Meant to be": […]}, unit="points")`, `Spark([…])`. `name="…"` says what it shows.
- Over the window: `Dialog(window, "New item", [Field(…)], "Add item", on_ok=f, text="…").open()`: `f(dialog)` returns False to keep it open, after `.wrong(…)`; `confirm(window, title, text, "Delete", f)`; `toast(widget, "Deleted “Login”", undo=f)`. Nothing uses `exec()`.
- Icons are Phosphor's by name: plus, x, check, check-circle, warning, warning-circle, info, bug, flag, gauge, columns, list-bullets, list-dashes, tree-structure, git-branch, git-commit, rocket, rocket-launch, calendar-blank, clock, user, users, chat-circle, note-pencil, pencil-simple, trash, archive, copy, link, arrow-right, caret-down, magnifying-glass, funnel, gear, shield-check, test-tube, flask, package, stack, folder, file-text, chart-bar, chart-line, robot, play, stop, eye, download, upload, star. A wrong name says which are near.
- A piece of its own is a `QWidget` with a `paintEvent` that asks `theme()`, in `src/ui/`; `follow(widget, f)` calls f when the theme changes. Colours and `setStyleSheet` are in look.py and nowhere else.

## What makes a window good

- **It answers first.** The top of each page says what one came for; a figure says against what (“4 fewer than last sprint”), and leads to what is behind it.
- **One primary button a page**, at the top right, named after what it does: “Add item”, never “OK”. Rare things are in a menu, dangerous ones apart.
- **Dense, but calm.** People work in it all day: tables with ten rows and more in sight, not five big cards. Room comes from distances in steps of 8, not from lines and boxes in boxes. What belongs together is close; pages begin at the same left edge.
- **Few sizes and colours.** Title, heading, body, small. Grey does most of the work; the accent only says “press” and “here you are”; green, amber and red only say good, look out and bad, always beside a word.
- **Details beside the list**, not on another page, where one goes through many: table left, what is chosen right (about 380 wide), and the keys up and down go through them.
- **Changing is quick**: with one press where the thing is, saved at once, and Undo in a toast instead of “Are you sure?”. A dialog is for making something new with several fields.
- **Every state is drawn**: nothing yet (say what goes here and give the button), nothing found, much (hundreds of rows, long names), wrong (at the field, in words that say what to do), old or broken data (a banner).
- **Words**: short, in the user's language, sentence case, the same word for the same thing everywhere. Dates like “3 Mar”, numbers with their unit, “1 day”, “2 days”.
- **By the keys**: Tab reaches everything, Enter opens, Esc closes, Ctrl+K finds all, Ctrl+N makes a new one.
- **Real data shows the faults**: 20 to 60 things with real names, long and short, some late, some without an owner.
- It holds at 1280 by 800 and at 1000 by 700, light and dark.

## Input, a JSON object

- `{"do": "help"}`: this text. `{"do": "kit", "project": "my-desk"}`: puts the kit in, or as it is now.
- `{"do": "check", "project": "my-desk"}`: what a look at the files finds, without running them.
- `{"do": "tests", "project": "my-desk", "only": "board"}`: runs `tests/test_*.py`, the files side by side, or those tests with `only` in their name. A file may take 170 seconds: make several rather than one long one.
- `{"do": "look", "project": "my-desk", "file": "mockups/board.py", "steps": [["click", "Items"], ["type", "Filter items", "login"]], "look": "dark", "width": 1280, "height": 800, "home": "tests/home", "today": "2026-03-01", "picture": "board"}`: opens the window (of `src/main.py` if no `file` is given), does the steps, says what is on it, and what can be measured to be wrong: cut off, hard to read, too small to press, without a name, too narrow, half empty. With `picture` it keeps `looks/board.png` and says its whole path, which `see_picture` shows you and `ask_user` takes. `home` is a folder in the project with the files that are to be in the user's home folder.
- The same with `"tour": true`: after the steps, every page light, dark and narrow, with the faults of each, and a picture of each if `picture` is given.
- `{"do": "build", "project": "my-desk"}`: only if the tests pass, makes `dist/my-desk`, one file that runs without Python, with all that is in `src/` (data files, too, beside the code), and opens it, as proof.

Steps: `["click", "Add item"]` a button, place, row, card, tab, tile or entry of a menu by its words; `["twice", "TD-101"]` opens a row; `["menu", "TD-101"]` its menu; `["type", "Title", "Ada"]` a field by its name; `["choose", "State", "Done"]` one of a drop-down; `["set", "Due", "2026-03-04"]` a date or number; `["move", "Login page", "Done"]` a card to a column; `["keys", "Ctrl+K"]`. Where several have the same words, the one after a text: `["click", "Open", "after", "Login page"]`.

## Its tests

```python
from drive import Case

class Items(Case):
    def test_a_new_item_is_in_the_list_and_stays(self):
        app = self.open(today="2026-03-01", home="tests/home")   # both may be left out; also look="dark", width=, height=
        app.keys("Ctrl+N")
        app.type("Title", "Login page")
        app.choose("State", "Doing")
        app.click("Add item")
        self.assertEqual(app.table("Items")[0]["Title"], "Login page")
        app = self.again()          # closed and opened, with what it kept
        self.assertTrue(app.has("Login page"))
        self.assertEqual(app.faults(), [])
```

- `app` does what the steps do: `click`, `twice`, `menu`, `type`, `choose`, `set` (each takes `after="a text"`), `move`, `keys`. It says `texts()` (all that is on the window, and on a dialog over it), `has("part of a text")`, `value("Title")`, `table("Items")` (rows as {column title: words}; empty if there is none), `faults()` (what `look` finds), `home` (the folder that is its home), `window`.
- It is the real window, drawn on no screen; a fault in the program's code fails the test that met it.
- What needs no window is tested without: `from core.board import move`.

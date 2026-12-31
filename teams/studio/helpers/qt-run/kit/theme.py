"""The look of a program in one place: colours by what they mean, sizes, and the style of Qt's own widgets.

    apply(app, make(accent="#3451d1", dark=False))     # once, before the first window; again to change it
    theme().muted                                      # what holds now
"""
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from shiboken6 import isValid

FONTS = ("Inter", "Ubuntu Sans", "Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Cantarell", "Noto Sans", "Ubuntu", "Roboto", "DejaVu Sans")
MONO = ("JetBrains Mono", "Ubuntu Sans Mono", "Ubuntu Mono", "Cascadia Mono", "SF Mono", "Noto Sans Mono", "DejaVu Sans Mono")
#: greys from the page to the words: light, then dark
GREYS = {
    "cool": (("#f5f6f9", "#ffffff", "#eceef3", "#e2e5ec", "#c5cad5", "#171b26", "#535b6e"), ("#0f1116", "#181b22", "#22262f", "#2a2f3a", "#434a59", "#eceef3", "#a2a9b8")),
    "warm": (("#f8f6f3", "#ffffff", "#f0ece6", "#e7e2da", "#cbc4b8", "#221e18", "#645d52"), ("#131210", "#1c1a18", "#272421", "#312e2a", "#4c4842", "#f1eeea", "#aca59b")),
    "plain": (("#f7f7f7", "#ffffff", "#eeeeee", "#e5e5e5", "#c6c6c6", "#1b1b1b", "#5c5c5c"), ("#111111", "#1a1a1a", "#252525", "#2e2e2e", "#484848", "#eeeeee", "#a5a5a5")),
}
#: one for each thing that is told apart in a chart, always in this order
SERIES = (("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"),
          ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"))
#: what tones mean: light, then dark
MEANING = {"good": ("#11723b", "#5fcf8b"), "warn": ("#8a5300", "#f0b44c"), "bad": ("#b4232b", "#ff8a8a"), "info": ("#1f5fb5", "#7db4f8")}


def mix(a, b, share):
    """`share` of the colour b in a: mix("#fff", "#000", 0.1) is a light grey."""
    a, b = QColor(a), QColor(b)
    part = lambda x, y: round(x + (y - x) * share)
    return QColor(part(a.red(), b.red()), part(a.green(), b.green()), part(a.blue(), b.blue())).name()


def contrast(a, b):
    """How well words of the colour a can be read on b: 4.5 or more for words, 3 for signs."""
    def light(c):
        parts = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (QColor(c).redF(), QColor(c).greenF(), QColor(c).blueF())]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def readable(colour, on, least=4.5):
    """`colour`, moved towards black or white until it can be read on `on`."""
    to = "#000000" if contrast("#000000", on) > contrast("#ffffff", on) else "#ffffff"
    for step in range(21):
        c = mix(colour, to, step / 20)
        if contrast(c, on) >= least:
            return c
    return to


@dataclass(frozen=True)
class Theme:
    dark: bool
    page: str          # behind everything
    surface: str       # cards, tables, the sidebar
    sunken: str        # what lies under: tracks, hovered rows
    line: str          # hairlines
    line_strong: str   # the edge of what one can fill in
    text: str
    muted: str         # said beside the main thing; still easy to read
    accent: str        # the one colour that says "press here" and "you are here"
    accent_text: str   # words and icons in it, on a surface
    accent_soft: str   # behind what is chosen
    on_accent: str
    good: str
    warn: str
    bad: str
    info: str
    series: tuple
    size: int = 14     # of ordinary words, in pixels; the others follow from it
    radius: int = 8
    row: int = 40      # how high a row of a table or list is
    gap: int = 8       # distances are multiples of it

    def tone(self, name):
        """(words, behind them) for good, warn, bad, info, accent or neutral."""
        if name == "neutral":
            return self.muted, self.sunken
        if name == "accent":
            return self.accent_text, self.accent_soft
        c = getattr(self, name)
        soft = mix(self.surface, c, 0.16 if self.dark else 0.11)
        return readable(c, soft), soft

    def mark(self, tone):
        """The colour of a bar, a dot or a part of a chart for a tone; words take tone()."""
        return {"good": "#0aac23", "warn": "#fbb315", "bad": "#dc3c3d", "info": self.series[0], "accent": self.accent}.get(tone, self.line_strong)

    def font(self, role="body"):
        """The font of title, heading, body, strong, small, figure or mono."""
        size, weight = {"title": (1.57, 600), "heading": (1.14, 600), "body": (1, 400), "strong": (1, 600), "small": (0.89, 400),
                        "label": (0.89, 600), "figure": (2.0, 600), "mono": (0.93, 400)}[role]
        f = QFont(_family(MONO if role == "mono" else FONTS))
        f.setPixelSize(round(self.size * size))
        f.setWeight(QFont.Weight(weight))
        return f


def make(accent="#3451d1", dark=False, greys="cool", size=14, radius=8, density="comfortable"):
    """A theme. greys: cool, warm or plain; density: comfortable or compact. What can't be read is moved until it can."""
    page, surface, sunken, line, strong, text, muted = GREYS[greys][dark]
    shown = mix(accent, "#ffffff", 0.12) if dark and contrast(accent, surface) < 4 else accent
    on = "#ffffff" if contrast("#ffffff", shown) >= 4.5 or contrast("#ffffff", shown) > contrast("#10131a", shown) else "#10131a"
    shown = shown if contrast(on, shown) >= 4.5 else readable(shown, on)
    soft = mix(surface, shown, 0.22 if dark else 0.1)
    return Theme(dark, page, surface, sunken, line, strong, text, readable(muted, sunken), shown, readable(shown, soft), soft, on,
                 *(MEANING[t][dark] for t in ("good", "warn", "bad", "info")), SERIES[dark], size=size, radius=radius,
                 row=40 if density == "comfortable" else 32, gap=8)


class NOW:
    """What holds now, and the folder of the style sheet's icons."""
    theme = other = made = None


#: (widget, what gives it its look), called again when the theme changes
FOLLOWING = []


def theme():
    return NOW.theme or make()


def other():
    """What holds now, light for dark and dark for light: apply(app, other())."""
    return NOW.other


def apply(app, light, dark=None, use_dark=False):
    """Give the whole program its look. With `dark`, both are known, and other() is the one not in use."""
    NOW.theme, NOW.other = (dark, light) if use_dark and dark else (light, dark or replace(light))
    t = NOW.theme
    app.setStyle("Fusion")
    p = QPalette()
    for role, c in ((QPalette.Window, t.page), (QPalette.Base, t.surface), (QPalette.AlternateBase, t.sunken), (QPalette.Button, t.surface),
                    (QPalette.Text, t.text), (QPalette.WindowText, t.text), (QPalette.ButtonText, t.text), (QPalette.ToolTipBase, t.text),
                    (QPalette.ToolTipText, t.surface), (QPalette.PlaceholderText, t.muted), (QPalette.Highlight, t.accent),
                    (QPalette.HighlightedText, t.on_accent), (QPalette.Link, t.accent_text), (QPalette.Mid, t.line)):
        p.setColor(role, QColor(c))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(mix(t.muted, t.surface, 0.35)))
    app.setPalette(p)
    app.setStyleSheet(_style(t))
    app.setFont(t.font())  # last: a style brings back the fonts the desktop has for buttons, menus and heads
    for widget, look in list(FOLLOWING):
        if isValid(widget):
            look()
    FOLLOWING[:] = [f for f in FOLLOWING if isValid(f[0])]


def _family(names):
    there = set(QFontDatabase.families())
    return next((n for n in names if n in there), "Sans Serif")


def _sign(name, colour, size=16):
    """An icon as a file, for the style sheet."""
    from .basics import icon
    NOW.made = NOW.made or tempfile.TemporaryDirectory(prefix="look-")
    at = Path(NOW.made.name) / f"{name}-{colour[1:]}.png"
    if not at.exists():
        icon(name, colour).pixmap(QSize(size, size), 2.0).save(str(at))
    return at.as_posix()


def _style(t):
    r, small, hover = t.radius, max(4, t.radius - 3), mix(t.surface, t.text, 0.05)
    return f"""
* {{ outline: none; }}
QWidget {{ color: {t.text}; }}
QMainWindow, QDialog, #page {{ background: {t.page}; }}
QToolTip {{ background: {t.text}; color: {t.surface}; border: none; padding: 6px 8px; }}
QLabel {{ background: transparent; }}
QFrame#card {{ background: {t.surface}; border: 1px solid {t.line}; border-radius: {r + 2}px; }}
QFrame#sidebar {{ background: {t.surface}; border: none; border-right: 1px solid {t.line}; }}
QFrame#topbar {{ background: {t.page}; border: none; border-bottom: 1px solid {t.line}; }}
QFrame#line {{ background: {t.line}; border: none; max-height: 1px; min-height: 1px; }}

QPushButton {{ background: {t.surface}; border: 1px solid {t.line_strong}; border-radius: {r}px; padding: 0 14px; min-height: 32px; font-weight: 500; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:pressed {{ background: {t.sunken}; }}
QPushButton:focus {{ border: 2px solid {t.accent}; padding: 0 13px; min-height: 30px; }}
QPushButton:disabled {{ color: {mix(t.muted, t.surface, 0.35)}; border-color: {t.line}; background: {t.surface}; }}
QPushButton[kind="primary"] {{ background: {t.accent}; color: {t.on_accent}; border: 1px solid {t.accent}; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {mix(t.accent, t.text, 0.12)}; }}
QPushButton[kind="primary"]:focus {{ border: 2px solid {mix(t.accent, t.text, 0.5)}; }}
QPushButton[kind="primary"]:disabled {{ background: {t.sunken}; color: {t.muted}; border-color: {t.sunken}; }}
QPushButton[kind="quiet"] {{ background: transparent; border: 1px solid transparent; color: {t.text}; }}
QPushButton[kind="quiet"]:hover {{ background: {t.sunken}; }}
QPushButton[kind="quiet"]:focus {{ border: 2px solid {t.accent}; }}
QPushButton[kind="danger"] {{ color: {t.tone('bad')[0]}; }}
QPushButton[kind="danger"]:hover {{ background: {t.tone('bad')[1]}; border-color: {t.bad}; }}
QPushButton[kind="icon"] {{ background: transparent; border: 1px solid transparent; padding: 0; min-width: 32px; max-width: 32px; }}
QPushButton[kind="icon"]:hover {{ background: {t.sunken}; }}
QPushButton[kind="icon"]:focus {{ border: 2px solid {t.accent}; min-width: 30px; max-width: 30px; }}
QPushButton[kind="nav"] {{ background: transparent; border: none; text-align: left; padding: 0 10px; min-height: 36px; color: {t.muted}; font-weight: 500; }}
QPushButton[kind="nav"]:hover {{ background: {t.sunken}; color: {t.text}; }}
QPushButton[kind="nav"]:checked {{ background: {t.accent_soft}; color: {t.accent_text}; font-weight: 600; }}
QPushButton[kind="nav"]:focus {{ border: 2px solid {t.accent}; padding: 0 8px; min-height: 32px; }}
QPushButton[kind="part"] {{ background: transparent; border: none; border-radius: {small}px; min-height: 26px; padding: 0 12px; color: {t.muted}; }}
QPushButton[kind="part"]:hover {{ color: {t.text}; }}
QPushButton[kind="part"]:checked {{ background: {t.surface}; color: {t.text}; font-weight: 600; }}
QPushButton[kind="part"]:focus {{ border: 2px solid {t.accent}; min-height: 22px; padding: 0 10px; }}
QFrame#parts {{ background: {t.sunken}; border-radius: {r}px; border: none; }}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {{
  background: {t.surface}; border: 1px solid {t.line_strong}; border-radius: {r}px; padding: 0 10px; min-height: 32px;
  selection-background-color: {t.accent}; selection-color: {t.on_accent}; }}
QTextEdit, QPlainTextEdit {{ padding: 6px 8px; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {t.accent}; padding: 0 9px; min-height: 30px; }}
QTextEdit:focus, QPlainTextEdit:focus {{ padding: 5px 7px; }}
QLineEdit[wrong="true"], QComboBox[wrong="true"], QTextEdit[wrong="true"] {{ border-color: {t.bad}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {t.sunken}; color: {t.muted}; border-color: {t.line}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({_sign('caret-down', t.muted)}); width: 14px; height: 14px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ border: none; width: 20px; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_sign('caret-up', t.muted)}); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_sign('caret-down', t.muted)}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.line_strong}; border-radius: {small}px; padding: 4px; selection-background-color: {t.accent_soft}; selection-color: {t.text}; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 0 8px; }}
QCheckBox, QRadioButton {{ spacing: 8px; min-height: 26px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {t.line_strong}; border-radius: 4px; background: {t.surface}; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover, QCheckBox::indicator:focus, QRadioButton::indicator:focus {{ border-color: {t.accent}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; image: url({_sign('check-bold', t.on_accent)}); }}
QRadioButton::indicator:checked {{ background: {t.accent}; border: 1px solid {t.accent}; image: url({_sign('circle-fill', t.on_accent, 8)}); }}

QTableView, QListView, QTreeView {{ background: {t.surface}; border: none; gridline-color: {t.line}; selection-background-color: {t.accent_soft}; selection-color: {t.text}; }}
QHeaderView {{ background: {t.surface}; border: none; }}
QHeaderView::section {{ background: {t.surface}; color: {t.muted}; border: none; border-bottom: 1px solid {t.line}; padding: 0 12px; min-height: 36px; font-weight: 600; font-size: {round(t.size * .89)}px; }}
QHeaderView::section:hover {{ color: {t.text}; }}
QHeaderView::up-arrow {{ image: url({_sign('caret-up', t.muted)}); width: 12px; height: 12px; }}
QHeaderView::down-arrow {{ image: url({_sign('caret-down', t.muted)}); width: 12px; height: 12px; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 8px 2px; margin-right: 20px; border: none; border-bottom: 2px solid transparent; font-weight: 500; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; font-weight: 600; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {t.line}; }}
QMenu {{ background: {t.surface}; border: 1px solid {t.line_strong}; border-radius: {r}px; padding: 5px; }}
QMenu::item {{ padding: 7px 28px 7px 10px; border-radius: {small}px; }}
QMenu::item:selected {{ background: {t.accent_soft}; }}
QMenu::item:disabled {{ color: {t.muted}; }}
QMenu::separator {{ height: 1px; background: {t.line}; margin: 5px 6px; }}
QSplitter::handle {{ background: transparent; }}
QScrollArea, QScrollArea > QWidget > QWidget#inside {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle {{ background: {t.line_strong}; border-radius: 3px; min-height: 32px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: {t.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QCalendarWidget QToolButton {{ background: transparent; border: none; padding: 6px; }}
"""

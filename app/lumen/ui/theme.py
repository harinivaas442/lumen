"""Color palettes, fonts and the global stylesheet."""
from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

PALETTES = {
    "black": {
        "BG": "#000000", "CARD": "#0D0D0F", "TEXT": "#F5F5F7",
        "SUBTLE": "#A1A1A6", "LINE": "#2C2C2E", "BLUE": "#0A84FF",
        "BLUE_HOVER": "#409CFF", "BLUE_PRESSED": "#006EDB",
        "GREEN": "#30D158", "RED": "#FF453A", "DARK": "#0D0D0F",
        "CONTROL": "#1C1C1E", "SEGMENT": "#1C1C1E", "TICK": "#3A3A3C",
        "DISABLED": "#31577E", "DISABLED_TEXT": "#A1A1A6",
    },
    "white": {
        "BG": "#FFFFFF", "CARD": "#FAFAFC", "TEXT": "#1D1D1F",
        "SUBTLE": "#6E6E73", "LINE": "#D2D2D7", "BLUE": "#0071E3",
        "BLUE_HOVER": "#0077ED", "BLUE_PRESSED": "#006EDB",
        "GREEN": "#248A3D", "RED": "#D70015", "DARK": "#FFFFFF",
        "CONTROL": "#F2F2F7", "SEGMENT": "#E9E9EE", "TICK": "#D8D8DE",
        "DISABLED": "#A9CBF2", "DISABLED_TEXT": "#EAF2FC",
    },
    "light": {
        "BG": "#F5F5F7", "CARD": "#FFFFFF", "TEXT": "#1D1D1F",
        "SUBTLE": "#6E6E73", "LINE": "#D2D2D7", "BLUE": "#0071E3",
        "BLUE_HOVER": "#0077ED", "BLUE_PRESSED": "#006EDB",
        "GREEN": "#30D158", "RED": "#FF3B30", "DARK": "#1C1C1E",
        "CONTROL": "#F2F2F7", "SEGMENT": "#E9E9EE", "TICK": "#D8D8DE",
        "DISABLED": "#A9CBF2", "DISABLED_TEXT": "#EAF2FC",
    },
    "dark": {
        "BG": "#111113", "CARD": "#1C1C1E", "TEXT": "#F5F5F7",
        "SUBTLE": "#A1A1A6", "LINE": "#3A3A3C", "BLUE": "#0A84FF",
        "BLUE_HOVER": "#409CFF", "BLUE_PRESSED": "#006EDB",
        "GREEN": "#30D158", "RED": "#FF453A", "DARK": "#1C1C1E",
        "CONTROL": "#2C2C2E", "SEGMENT": "#2C2C2E", "TICK": "#48484A",
        "DISABLED": "#31577E", "DISABLED_TEXT": "#A1A1A6",
    },
    "slate": {
        "BG": "#1B2635", "CARD": "#263548", "TEXT": "#E6EDF5",
        "SUBTLE": "#A7B4C4", "LINE": "#40536B", "BLUE": "#64A8FF",
        "BLUE_HOVER": "#83B9FF", "BLUE_PRESSED": "#438FE8",
        "GREEN": "#55D68B", "RED": "#FF7777", "DARK": "#263548",
        "CONTROL": "#34465B", "SEGMENT": "#34465B", "TICK": "#53677F",
        "DISABLED": "#3B5877", "DISABLED_TEXT": "#A7B4C4",
    },
}

_active = PALETTES["light"]
BG = _active["BG"]
CARD = _active["CARD"]
TEXT = _active["TEXT"]
SUBTLE = _active["SUBTLE"]
LINE = _active["LINE"]
BLUE = _active["BLUE"]
GREEN = _active["GREEN"]
RED = _active["RED"]
DARK = _active["DARK"]
CONTROL = _active["CONTROL"]
TICK = _active["TICK"]

FONT_STACK = ["SF Pro Display", "Segoe UI Variable Display", "Segoe UI Variable Text",
              "Segoe UI", "Helvetica Neue", "Arial"]


def set_mode(mode: str) -> str:
    global _active, BG, CARD, TEXT, SUBTLE, LINE, BLUE, GREEN, RED, DARK, CONTROL, TICK
    mode = mode if mode in PALETTES else "light"
    _active = PALETTES[mode]
    BG, CARD, TEXT = _active["BG"], _active["CARD"], _active["TEXT"]
    SUBTLE, LINE, BLUE = _active["SUBTLE"], _active["LINE"], _active["BLUE"]
    GREEN, RED, DARK = _active["GREEN"], _active["RED"], _active["DARK"]
    CONTROL, TICK = _active["CONTROL"], _active["TICK"]
    return mode


def pick_family() -> str:
    have = set(QFontDatabase.families())
    for f in FONT_STACK:
        if f in have:
            return f
    return QFont().defaultFamily()


def qss(family: str, mode: str = "light") -> str:
    p = PALETTES.get(mode, PALETTES["light"])
    return f"""
    * {{ font-family: "{family}"; color: {p["TEXT"]}; }}
    QMainWindow, QWidget#page, QWidget#root {{ background: {p["BG"]}; }}
    QLabel#brandName {{ font-size: 18px; font-weight: 700; }}
    QLabel#title {{ font-size: 34px; font-weight: 700; letter-spacing: -0.5px; }}
    QLabel#subtitle {{ font-size: 16px; color: {p["SUBTLE"]}; }}
    QLabel#caption {{ font-size: 12px; color: {p["SUBTLE"]}; }}
    QLabel#hint {{ font-size: 20px; font-weight: 600; }}
    QLabel#error {{ font-size: 13px; color: {p["RED"]}; }}
    QLabel#rowtitle {{ font-size: 15px; font-weight: 600; }}
    QLabel#rowdesc {{ font-size: 13px; color: {p["SUBTLE"]}; }}

    QPushButton#primary {{
        background: {p["BLUE"]}; color: white; border: none; border-radius: 14px;
        padding: 0 28px; min-height: 48px; font-size: 16px; font-weight: 600;
    }}
    QPushButton#primary:hover {{ background: {p["BLUE_HOVER"]}; }}
    QPushButton#primary:pressed {{ background: {p["BLUE_PRESSED"]}; }}
    QPushButton#primary:disabled {{
        background: {p["DISABLED"]}; color: {p["DISABLED_TEXT"]};
    }}
    QPushButton#link {{
        background: transparent; color: {p["BLUE"]}; border: none; font-size: 15px;
        padding: 8px 12px;
    }}
    QPushButton#link:hover {{ color: {p["BLUE_HOVER"]}; text-decoration: underline; }}
    QPushButton#tile {{
        background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 16px;
        padding: 14px 18px; text-align: left; font-size: 15px; font-weight: 600;
    }}
    QPushButton#tile:hover {{ border-color: {p["BLUE"]}; }}
    QPushButton#stepper {{
        background: {p["CONTROL"]}; border: none; border-radius: 14px;
        font-size: 18px; font-weight: 600; min-width: 28px; max-width: 28px;
        min-height: 28px; max-height: 28px;
    }}
    QPushButton#stepper:hover {{ background: {p["LINE"]}; }}

    QFrame#card {{ background: {p["CARD"]}; border-radius: 18px;
                   border: 1px solid {p["LINE"]}; }}
    QFrame#sidebar {{
        background: {p["CARD"]}; border-right: 1px solid {p["LINE"]};
    }}
    QWidget#appHeader {{ background: {p["BG"]}; }}
    QLabel#pageHeaderTitle {{ font-size: 17px; font-weight: 650; }}
    QLabel#navSection {{
        color: {p["SUBTLE"]}; font-size: 10px; font-weight: 700;
        letter-spacing: 1px;
    }}
    QLabel#sidebarState {{
        color: {p["SUBTLE"]}; font-size: 10px; font-weight: 600;
        letter-spacing: 0.5px;
    }}
    QPushButton#navItem {{
        background: transparent; border: none; border-radius: 11px;
        text-align: left; padding: 0 12px; min-height: 42px;
        font-size: 14px; font-weight: 500;
    }}
    QPushButton#navItem:hover {{ background: {p["CONTROL"]}; }}
    QPushButton#navItem:checked {{
        background: {p["CONTROL"]}; color: {p["BLUE"]}; font-weight: 650;
    }}
    QPushButton#sidebarToggle, QPushButton#headerToggle {{
        background: {p["CONTROL"]}; border: 1px solid {p["LINE"]};
        border-radius: 10px; padding: 7px 10px; font-size: 13px;
    }}
    QPushButton#sidebarToggle:hover, QPushButton#headerToggle:hover {{
        border-color: {p["BLUE"]};
    }}
    QScrollArea#pageScroll {{ background: transparent; border: none; }}
    QFrame#sidebar {{
        background: {p["CARD"]}; border-right: 1px solid {p["LINE"]};
    }}
    QWidget#appHeader {{ background: {p["BG"]}; }}
    QLabel#pageHeaderTitle {{ font-size: 17px; font-weight: 650; }}
    QLabel#navSection {{
        color: {p["SUBTLE"]}; font-size: 10px; font-weight: 700;
        letter-spacing: 1px;
    }}
    QLabel#sidebarState {{
        color: {p["SUBTLE"]}; font-size: 10px; font-weight: 600;
        letter-spacing: 0.5px;
    }}
    QPushButton#navItem {{
        background: transparent; border: none; border-radius: 11px;
        text-align: left; padding: 0 12px; min-height: 42px;
        font-size: 14px; font-weight: 500;
    }}
    QPushButton#navItem:hover {{ background: {p["CONTROL"]}; }}
    QPushButton#navItem:checked {{
        background: {p["CONTROL"]}; color: {p["BLUE"]}; font-weight: 650;
    }}
    QPushButton#sidebarToggle, QPushButton#headerToggle {{
        background: {p["CONTROL"]}; border: 1px solid {p["LINE"]};
        border-radius: 10px; padding: 7px 10px; font-size: 13px;
    }}
    QPushButton#sidebarToggle:hover, QPushButton#headerToggle:hover {{
        border-color: {p["BLUE"]};
    }}
    QScrollArea#pageScroll {{ background: transparent; border: none; }}
    QFrame#island {{
        background: #111113; border: 1px solid #2C2C2E; border-radius: 21px;
    }}
    QLabel#islandWordmark {{
        color: #F5F5F7; font-size: 10px; font-weight: 700; letter-spacing: 1px;
    }}
    QLabel#islandStatus {{
        color: #D1D1D6; font-size: 10px; font-weight: 600; letter-spacing: 0.3px;
    }}
    QLabel#islandDot {{ color: #30D158; font-size: 10px; }}
    QLabel#islandDot[active="true"] {{ color: #0A84FF; }}
    QFrame#islandSeparator {{ color: #48484A; }}
    QFrame#sep {{ background: {p["LINE"]}; max-height: 1px; min-height: 1px;
                  border: none; }}
    QLineEdit {{
        background: {p["CARD"]}; border: 1px solid {p["LINE"]}; border-radius: 12px;
        padding: 12px 14px; font-size: 16px; selection-background-color: {p["BLUE"]};
    }}
    QLineEdit:focus {{ border: 2px solid {p["BLUE"]}; padding: 11px 13px; }}
    QSpinBox, QComboBox {{
        background: {p["CONTROL"]}; border: none; border-radius: 9px;
        padding: 6px 10px; font-size: 14px; min-width: 70px;
    }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QPushButton#seg {{
        background: transparent; border: none; border-radius: 8px; padding: 6px 14px;
        font-size: 13px; font-weight: 500;
    }}
    QPushButton#seg:checked {{ background: {p["CARD"]}; font-weight: 600; }}
    QFrame#segbar {{ background: {p["SEGMENT"]}; border-radius: 10px; }}
    """


def apply(app, mode: str = "light") -> str:
    mode = set_mode(mode)
    family = pick_family()
    f = QFont(family)
    f.setPixelSize(15)
    app.setFont(f)
    app.setStyleSheet(qss(family, mode))
    return family

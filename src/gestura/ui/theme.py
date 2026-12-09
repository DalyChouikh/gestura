"""Design tokens and the Qt stylesheet. Every colour in the UI comes from here.

Light editorial look (team decision, 2026-12-09): warm off-white paper, ink text, hairline rules between sections
instead of boxed cards, a serif for titles, and one deep colour per mode. Fonts are Windows' own (Segoe UI, Georgia),
so nothing is shipped or downloaded.
"""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType

from PySide6.QtGui import QColor

from gestura.domain.hand import Handedness

FONT_FAMILY = "Segoe UI Variable Text, Segoe UI, Arial"
DISPLAY_FAMILY = "Georgia, Cambria, Times New Roman"  # titles

BG = "#fafaf7"  # paper
SURFACE = "#ffffff"  # raised: popups, the overlay card
SURFACE_HI = "#efede6"  # sunken: the camera area, segmented control tracks
BORDER = "#e4e2da"  # hairlines
BORDER_STRONG = "#cfccc2"  # control outlines
TEXT = "#1c1c1a"  # ink
MUTED = "#6b6960"
INK_HOVER = "#3a3a36"

SUCCESS = "#2f7d4f"  # mouse mode
ACCENT = "#2b5fb8"  # swipe mode
WARNING = "#b06a00"  # a mode-changing pose being held
DANGER = "#c2412d"  # live, stop, errors

SUCCESS_TINT = "#e3efe6"
ACCENT_TINT = "#e4ebf7"
WARNING_TINT = "#f6ead6"
DANGER_TINT = "#f7e3df"

#: Skeleton colour per hand on the camera image, so the user instantly sees which hand is which.
HAND_COLORS = MappingProxyType({Handedness.RIGHT: QColor("#18a999"), Handedness.LEFT: QColor("#e08a00")})

_CHEVRON = (Path(__file__).parent / "assets" / "chevron-down.svg").as_posix()

STYLESHEET = f"""
* {{ font-family: {FONT_FAMILY}; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QToolTip {{ background: {TEXT}; color: {BG}; border: none; padding: 5px 8px; }}

QLabel#title {{ font-family: {DISPLAY_FAMILY}; font-size: 24px; }}
QLabel#subtitle {{ color: {MUTED}; font-size: 12px; }}
QFrame#card {{ background: transparent; border: none; border-top: 1px solid {BORDER}; border-radius: 0; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#detail {{ color: {MUTED}; font-size: 12px; }}
QLabel#settingName {{ font-size: 13px; }}
QLabel#statLine {{ font-size: 12px; font-weight: 600; }}

QPushButton {{
    background: transparent; border: 1px solid {BORDER_STRONG}; border-radius: 18px; padding: 8px 20px;
    font-weight: 600; min-height: 18px;
}}
QPushButton:hover {{ border-color: {TEXT}; }}
QPushButton:focus {{ border-color: {TEXT}; }}
QPushButton#primary {{ background: {TEXT}; border: 1px solid {TEXT}; color: {BG}; }}
QPushButton#primary:hover {{ background: {INK_HOVER}; }}
QPushButton#primary[running="true"] {{ background: {DANGER}; border-color: {DANGER}; }}
QPushButton#gestures:checked {{ background: {SUCCESS_TINT}; border-color: {SUCCESS}; color: {SUCCESS}; }}
QPushButton:disabled {{ color: {MUTED}; border-color: {BORDER}; }}

QComboBox {{
    background: transparent; border: none; border-bottom: 1px solid {BORDER_STRONG}; border-radius: 0;
    padding: 5px 2px; min-height: 20px; font-size: 13px;
}}
QComboBox:hover, QComboBox:focus, QComboBox:on {{ border-bottom-color: {TEXT}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{ image: url("{_CHEVRON}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE}; border: 1px solid {BORDER_STRONG}; padding: 4px; outline: none;
    selection-background-color: {SURFACE_HI}; selection-color: {TEXT};
}}

QLabel#pill {{ border-radius: 12px; padding: 3px 12px; font-size: 12px; font-weight: 600; }}
QLabel#pill[state="idle"] {{ background: {SURFACE_HI}; color: {MUTED}; }}
QLabel#pill[state="busy"] {{ background: {WARNING_TINT}; color: {WARNING}; }}
QLabel#pill[state="live"] {{ background: {SUCCESS_TINT}; color: {SUCCESS}; }}
QLabel#pill[state="error"] {{ background: {DANGER_TINT}; color: {DANGER}; }}
QStatusBar {{ background: {BG}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ color: {MUTED}; }}

QLabel#modeTitle {{ font-family: {DISPLAY_FAMILY}; font-size: 20px; color: {MUTED}; }}
QLabel#modeTitle[mode="mouse"] {{ color: {SUCCESS}; }}
QLabel#modeTitle[mode="swipe"] {{ color: {ACCENT}; }}
QFrame#guideRow {{ border: none; border-bottom: 1px solid {BORDER}; border-radius: 0; background: transparent; }}
QFrame#guideRow[active="true"][mode="mouse"] {{ background: {SUCCESS_TINT}; }}
QFrame#guideRow[active="true"][mode="swipe"] {{ background: {ACCENT_TINT}; }}
QFrame#guideRow[active="true"][mode="sleeping"] {{ background: {SURFACE_HI}; }}
QLabel#guideGesture {{ color: {MUTED}; font-size: 12px; }}
QLabel#guideAction {{ font-size: 12px; font-weight: 600; }}
QFrame#guideRow[active="true"] QLabel#guideGesture {{ color: {TEXT}; }}
QFrame#guideRow[active="true"][mode="mouse"] QLabel#guideAction {{ color: {SUCCESS}; }}
QFrame#guideRow[active="true"][mode="swipe"] QLabel#guideAction {{ color: {ACCENT}; }}

QToolButton#disclosure {{
    background: transparent; border: none; color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 1px;
    padding: 2px 0;
}}
QToolButton#disclosure:hover {{ color: {TEXT}; }}
QLabel#logo {{ background: transparent; }}
QScrollArea#sidePanel, QWidget#sidePanelBody {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px 0; }}
QScrollBar::handle:vertical {{ background: {BORDER_STRONG}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {MUTED}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
"""

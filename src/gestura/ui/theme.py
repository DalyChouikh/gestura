"""Design tokens and the Qt stylesheet. Every colour in the UI comes from here."""

from __future__ import annotations

from types import MappingProxyType

from PySide6.QtGui import QColor

from gestura.domain.hand import Handedness

FONT_FAMILY = "Segoe UI Variable Text, Segoe UI, Inter, Arial"

BG = "#0e1014"
SURFACE = "#161920"
SURFACE_HI = "#1d212b"
BORDER = "#272c38"
TEXT = "#e8eaf0"
MUTED = "#8a92a6"
ACCENT = "#6d8bff"
ACCENT_HI = "#8aa2ff"
SUCCESS = "#3ecf8e"
WARNING = "#f5b547"
DANGER = "#ff5f6d"

#: Skeleton colour per hand, so the user instantly sees which hand is which.
HAND_COLORS = MappingProxyType({Handedness.RIGHT: QColor("#4fd1c5"), Handedness.LEFT: QColor("#f5b547")})

STYLESHEET = f"""
* {{ font-family: {FONT_FAMILY}; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#subtitle {{ color: {MUTED}; font-size: 12px; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#statValue {{ font-size: 26px; font-weight: 600; }}
QLabel#statUnit {{ color: {MUTED}; font-size: 12px; }}
QLabel#detail {{ color: {MUTED}; font-size: 12px; }}
QPushButton {{
    background: {SURFACE_HI}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: #0b0d12; }}
QPushButton#primary:hover {{ background: {ACCENT_HI}; }}
QPushButton#primary[running="true"] {{ background: {DANGER}; }}
QPushButton#mouse:checked {{ background: #173a2c; border-color: {SUCCESS}; color: {SUCCESS}; }}
QPushButton:disabled {{ color: {MUTED}; }}
QSpinBox, QComboBox {{
    background: {SURFACE_HI}; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 8px; min-height: 22px;
}}
QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {SURFACE_HI}; selection-background-color: {ACCENT}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QLabel#pill {{ border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
QLabel#pill[state="idle"] {{ background: {SURFACE_HI}; color: {MUTED}; }}
QLabel#pill[state="busy"] {{ background: #3a3220; color: {WARNING}; }}
QLabel#pill[state="live"] {{ background: #173a2c; color: {SUCCESS}; }}
QLabel#pill[state="error"] {{ background: #3d1d22; color: {DANGER}; }}
QStatusBar {{ background: {SURFACE}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
"""

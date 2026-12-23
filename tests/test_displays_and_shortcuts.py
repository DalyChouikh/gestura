"""What every system's mouse shares: where a position lies on the desktop, and how a shortcut is written."""

import pytest

from gestura.infrastructure.display import Display, around
from gestura.ui.hotkey import KeyCombo, parse_hotkey


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ctrl+Alt+G", KeyCombo(frozenset({"ctrl", "alt"}), "G")),
        ("control + shift + f9", KeyCombo(frozenset({"ctrl", "shift"}), "F9")),
        ("Alt+1", KeyCombo(frozenset({"alt"}), "1")),
    ],
)
def test_parse_hotkey(text, expected):
    assert parse_hotkey(text) == expected


@pytest.mark.parametrize("text", ["G", "Ctrl+", "Hyper+G", "Ctrl+Space", "Ctrl+F13", "Ctrl+é"])
def test_parse_hotkey_rejects(text):
    with pytest.raises(ValueError):
        parse_hotkey(text)


def test_a_position_maps_to_a_pixel_of_the_driven_display():
    second = Display(1920, 0, 2560, 1440, desktop=(0, 0, 4480, 1440))  # right of a 1920x1080 one
    pixel = lambda p: (p[0] * 4480 // 65536, p[1] * 1440 // 65536)  # noqa: E731 - what the system does with it
    assert pixel(second.absolute(0.0, 0.0)) == (1920, 0)
    assert pixel(second.absolute(1.0, 1.0)) == (4479, 1439)
    assert pixel(second.absolute(-1.0, 0.5))[0] == 1920, "never onto the other display"
    assert second.pixel(1.0, 1.0) == (4479, 1439)
    assert second.aspect == pytest.approx(16 / 9)


def test_the_display_under_the_cursor_is_driven():
    displays = [(0, 0, 1920, 1080), (-1280, 100, 1280, 720)]  # the second one stands to the left
    assert around(displays, (-5, 200)) == Display(-1280, 100, 1280, 720, (-1280, 0, 3200, 1080))
    assert around(displays, (5, 5)).left == 0
    assert around(displays, (-5, 5)).left == 0, "in no display: the first one"

import ctypes
import sys

import pytest

from gestura.ui.hotkey import MOD_ALT, MOD_CONTROL, MOD_SHIFT, KeyCombo, parse_hotkey


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ctrl+Alt+G", KeyCombo(MOD_CONTROL | MOD_ALT, ord("G"))),
        ("ctrl + shift + f9", KeyCombo(MOD_CONTROL | MOD_SHIFT, 0x78)),
        ("Alt+1", KeyCombo(MOD_ALT, ord("1"))),
    ],
)
def test_parse_hotkey(text, expected):
    assert parse_hotkey(text) == expected


@pytest.mark.parametrize("text", ["G", "Ctrl+", "Hyper+G", "Ctrl+Space"])
def test_parse_hotkey_rejects(text):
    with pytest.raises(ValueError):
        parse_hotkey(text)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_input_struct_matches_windows_abi():
    from gestura.infrastructure.win_input import INPUT

    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_a_position_maps_to_a_pixel_of_the_driven_display():
    from gestura.infrastructure.win_input import Display

    second = Display(1920, 0, 2560, 1440, desktop=(0, 0, 4480, 1440))  # right of a 1920x1080 one
    pixel = lambda p: (p[0] * 4480 // 65536, p[1] * 1440 // 65536)  # noqa: E731 - what Windows does with it
    assert pixel(second.absolute(0.0, 0.0)) == (1920, 0)
    assert pixel(second.absolute(1.0, 1.0)) == (4479, 1439)
    assert pixel(second.absolute(-1.0, 0.5))[0] == 1920, "never onto the other display"
    assert second.aspect == pytest.approx(16 / 9)

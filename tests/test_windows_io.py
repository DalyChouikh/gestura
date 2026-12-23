import ctypes
import sys

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_input_struct_matches_windows_abi():
    from gestura.infrastructure.win_input import INPUT

    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)

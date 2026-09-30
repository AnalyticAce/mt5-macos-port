"""Live fixtures: need `mt5-macos-port serve` running and the MT5 terminal logged in.

Tests are skipped (not failed) when the bridge is down.
MT5_TEST_SYMBOL picks the symbol; default is the first visible one in Market Watch.
"""

import os

import pytest

from mt5_macos_port import MT5

TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"


@pytest.fixture(scope="session")
def mt5():
    try:
        client = MT5()
    except (ConnectionRefusedError, FileNotFoundError):
        pytest.skip("bridge not running: `uv run mt5-macos-port serve`")
    assert client.initialize(TERMINAL), client.last_error()
    yield client
    # No mt5.shutdown(): the server's MT5 session is shared with every other client (your EA).
    client.close()


@pytest.fixture(scope="session")
def symbol(mt5):
    name = os.environ.get("MT5_TEST_SYMBOL") or next(s.name for s in mt5.symbols_get() if s.visible)
    assert mt5.symbol_select(name, True), mt5.last_error()
    return name


@pytest.fixture(scope="session")
def info(mt5, symbol):
    return mt5.symbol_info(symbol)

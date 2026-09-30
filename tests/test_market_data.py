"""Symbols, ticks and bars: the inputs of every EA signal."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

RATE_FIELDS = ("time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume")
TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN1")


def utc(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc)


@pytest.fixture(scope="module")
def last_bar_time(mt5, symbol):
    """Anchor ranges on the terminal's last bar, not the wall clock: history may lag or the market may be closed."""
    return utc(mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M1, 0, 1)["time"][0])


def test_symbols(mt5, symbol):
    total = mt5.symbols_total()
    assert total > 0 and len(mt5.symbols_get()) == total
    assert all(s.name == symbol for s in mt5.symbols_get(group=symbol))


def test_symbol_info_fields_an_ea_needs(info):
    assert info.digits >= 0 and info.point > 0 and info.trade_tick_size > 0
    assert 0 < info.volume_min <= info.volume_max and info.volume_step > 0
    assert info.trade_stops_level >= 0 and info.filling_mode >= 0
    assert info.ask >= info.bid > 0


def test_symbol_info_tick(mt5, symbol):
    tick = mt5.symbol_info_tick(symbol)
    assert tick.ask >= tick.bid > 0 and tick.time > 0 and tick.time_msc // 1000 == tick.time


def test_unknown_symbol_returns_none(mt5):
    assert mt5.symbol_info("NOT_A_SYMBOL_XYZ") is None
    assert mt5.copy_rates_from_pos("NOT_A_SYMBOL_XYZ", mt5.TIMEFRAME_M1, 0, 10) is None
    assert mt5.last_error()[0] < 0


@pytest.mark.parametrize("tf", TIMEFRAMES)
def test_copy_rates_from_pos_every_timeframe(mt5, symbol, tf):
    rates = mt5.copy_rates_from_pos(symbol, getattr(mt5, f"TIMEFRAME_{tf}"), 0, 10)
    assert rates is not None, mt5.last_error()
    assert rates.dtype.names == RATE_FIELDS and 0 < len(rates) <= 10
    assert np.all(np.diff(rates["time"]) > 0), "bars must be oldest -> newest"
    assert np.all(rates["high"] >= rates["low"])


def test_copy_rates_from(mt5, symbol, last_bar_time):
    rates = mt5.copy_rates_from(symbol, mt5.TIMEFRAME_M1, last_bar_time, 50)
    assert len(rates) == 50 and utc(rates["time"][-1]) <= last_bar_time


def test_copy_rates_range(mt5, symbol, last_bar_time):
    start = last_bar_time - timedelta(hours=2)
    rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M1, start, last_bar_time)
    assert len(rates) > 0
    assert start <= utc(rates["time"][0]) and utc(rates["time"][-1]) <= last_bar_time


def test_copy_ticks_from(mt5, symbol, last_bar_time):
    ticks = mt5.copy_ticks_from(symbol, last_bar_time - timedelta(hours=1), 100, mt5.COPY_TICKS_ALL)
    assert ticks is not None and len(ticks) > 0, mt5.last_error()
    assert {"time", "bid", "ask", "time_msc", "flags"} <= set(ticks.dtype.names)
    assert np.all(np.diff(ticks["time_msc"]) >= 0)


def test_copy_ticks_range(mt5, symbol, last_bar_time):
    ticks = mt5.copy_ticks_range(symbol, last_bar_time - timedelta(minutes=10), last_bar_time, mt5.COPY_TICKS_INFO)
    assert ticks is not None, mt5.last_error()


def test_market_book(mt5, symbol):
    if not mt5.market_book_add(symbol):
        pytest.skip(f"broker has no depth of market for {symbol}")
    try:
        book = mt5.market_book_get(symbol)
        assert book is None or all(b.type in (1, 2, 3, 4) and b.price > 0 for b in book)
    finally:
        assert mt5.market_book_release(symbol)

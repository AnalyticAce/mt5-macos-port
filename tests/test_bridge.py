"""End-to-end check of client <-> server over a real socket, with a fake MetaTrader5 module.

Runs offline: no Wine or terminal needed.
"""

import sys
import threading
import types
from collections import namedtuple

import numpy as np

fake = types.ModuleType("MetaTrader5")
fake.TIMEFRAME_H1 = 16385
Request = namedtuple("TradeRequest", "symbol volume")
Result = namedtuple("OrderSendResult", "retcode request")
fake.order_send = lambda **req: Result(10009, Request(req["symbol"], req["volume"]))  # real lib: kwargs only
fake.positions_get = lambda: (Request("EURUSD", 0.1), Request("GBPUSD", 0.2))
fake.copy_rates_from_pos = lambda s, tf, start, n: np.array([(1, 1.1)] * n, dtype=[("time", "<i8"), ("close", "<f8")])
fake.last_error = lambda: (1, "Success")
sys.modules["MetaTrader5"] = fake

from mt5_macos_port import MT5  # noqa: E402
from mt5_macos_port.server import serve  # noqa: E402

def test_bridge():
    addr, key = ("127.0.0.1", 18899), b"test"
    threading.Thread(target=serve, args=(addr, key), daemon=True).start()
    for _ in range(50):
        try:
            mt5 = MT5(addr, key)
            break
        except ConnectionRefusedError:
            threading.Event().wait(0.05)

    assert mt5.TIMEFRAME_H1 == 16385
    r = mt5.order_send({"symbol": "EURUSD", "volume": 0.1})
    assert r.retcode == 10009 and r.request.symbol == "EURUSD" and r._asdict()["request"].volume == 0.1
    assert [p.symbol for p in mt5.positions_get()] == ["EURUSD", "GBPUSD"]
    rates = mt5.copy_rates_from_pos("EURUSD", mt5.TIMEFRAME_H1, 0, 3)
    assert rates.shape == (3,) and rates["close"][0] == 1.1
    assert mt5.last_error() == (1, "Success")
    try:
        mt5.nope()
        raise AssertionError("expected RuntimeError")
    except RuntimeError as e:
        assert "nope" in str(e)
    try:
        MT5(addr, b"wrong")
        raise AssertionError("bad key accepted")
    except Exception as e:
        assert "digest" in str(e).lower() or "auth" in type(e).__name__.lower()

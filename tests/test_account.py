"""Terminal / account state an EA checks before doing anything."""


def test_version(mt5):
    build, number, date = mt5.version()
    assert build > 0 and number > 0 and date


def test_last_error_after_success(mt5):
    mt5.account_info()
    assert mt5.last_error() == (1, "Success")


def test_terminal_info(mt5):
    t = mt5.terminal_info()
    assert t.connected
    assert isinstance(t.trade_allowed, bool)  # False = "Algo Trading" button is off
    assert t.path and t.data_path
    assert set(t._asdict()) >= {"connected", "trade_allowed", "ping_last", "community_account"}


def test_account_info(mt5):
    a = mt5.account_info()
    assert a.login > 0 and a.server and a.currency
    assert a.trade_mode in (mt5.ACCOUNT_TRADE_MODE_DEMO, mt5.ACCOUNT_TRADE_MODE_CONTEST, mt5.ACCOUNT_TRADE_MODE_REAL)
    for field in ("balance", "equity", "margin", "margin_free"):
        assert isinstance(getattr(a, field), float)


def test_constants_forwarded(mt5):
    assert mt5.TIMEFRAME_M1 == 1 and mt5.TIMEFRAME_H1 == 16385 and mt5.TIMEFRAME_D1 == 16408
    assert mt5.ORDER_TYPE_BUY == 0 and mt5.ORDER_TYPE_SELL == 1
    assert mt5.TRADE_RETCODE_DONE == 10009

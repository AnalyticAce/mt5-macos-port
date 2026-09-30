"""Order maths, checks, and open orders/positions/history.

Everything here is read-only EXCEPT the `TestLiveTrading` class, which sends real orders and runs only when
the logged-in account is a DEMO account AND MT5_ALLOW_TRADING=1 is set.
"""

import os
from datetime import datetime, timedelta, timezone

import pytest

HISTORY_FROM = datetime(2000, 1, 1, tzinfo=timezone.utc)


def history_to():
    return datetime.now(timezone.utc) + timedelta(days=1)  # server time is often ahead of UTC


def filling(mt5, info):
    # symbol_info.filling_mode bits: 1 = FOK allowed, 2 = IOC allowed; neither -> RETURN.
    if info.filling_mode & 1:
        return mt5.ORDER_FILLING_FOK
    if info.filling_mode & 2:
        return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_RETURN


def market_request(mt5, symbol, info, side, **extra):
    tick = mt5.symbol_info_tick(symbol)
    return {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": info.volume_min, "type": side,
        "price": tick.ask if side == mt5.ORDER_TYPE_BUY else tick.bid, "deviation": 20,
        "magic": 424242, "comment": "mt5-macos-port test", "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling(mt5, info), **extra,
    }


def test_order_calc_margin(mt5, symbol, info):
    margin = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, symbol, info.volume_min, info.ask)
    assert isinstance(margin, float) and margin >= 0, mt5.last_error()


def test_order_calc_profit(mt5, symbol, info):
    up = info.ask * 1.01  # N points can round to 0.00 on tiny-point symbols
    buy = mt5.order_calc_profit(mt5.ORDER_TYPE_BUY, symbol, info.volume_min, info.ask, up)
    sell = mt5.order_calc_profit(mt5.ORDER_TYPE_SELL, symbol, info.volume_min, info.ask, up)
    assert buy > 0 > sell, mt5.last_error()


def test_order_check_does_not_trade(mt5, symbol, info):
    positions_before = mt5.positions_total()
    r = mt5.order_check(market_request(mt5, symbol, info, mt5.ORDER_TYPE_BUY))
    assert r is not None, mt5.last_error()
    assert isinstance(r.retcode, int) and r.comment is not None  # retcode 0 = would pass; else why not
    assert r.request.symbol == symbol and r.request.volume == info.volume_min  # nested struct decoded
    assert mt5.positions_total() == positions_before


def test_orders_and_positions_getters(mt5, symbol):
    assert len(mt5.orders_get()) == mt5.orders_total()
    assert len(mt5.positions_get()) == mt5.positions_total()
    assert all(o.symbol == symbol for o in mt5.orders_get(symbol=symbol))
    assert all(p.symbol == symbol for p in mt5.positions_get(symbol=symbol))
    assert all(p.symbol.startswith(symbol[0]) for p in mt5.positions_get(group=f"{symbol[0]}*"))


def test_history_getters(mt5):
    deals = mt5.history_deals_get(HISTORY_FROM, history_to())
    orders = mt5.history_orders_get(HISTORY_FROM, history_to())
    assert deals is not None and orders is not None, mt5.last_error()
    assert mt5.history_deals_total(HISTORY_FROM, history_to()) == len(deals)
    assert mt5.history_orders_total(HISTORY_FROM, history_to()) == len(orders)
    for d in deals[:5]:
        assert mt5.history_deals_get(ticket=d.ticket)[0].ticket == d.ticket


@pytest.fixture(scope="class")
def demo_trading(mt5, symbol):
    if os.environ.get("MT5_ALLOW_TRADING") != "1":
        pytest.skip("sends real orders: set MT5_ALLOW_TRADING=1 to run")
    if mt5.account_info().trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        pytest.skip("refusing to trade on a non-demo account")
    if not mt5.terminal_info().trade_allowed:
        pytest.skip("enable 'Algo Trading' in the terminal")


@pytest.mark.usefixtures("demo_trading")
class TestLiveTrading:
    def test_pending_order_place_modify_remove(self, mt5, symbol, info):
        price = round(info.bid * 0.9, info.digits)  # far below market: never fills
        r = mt5.order_send({
            "action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": info.volume_min,
            "type": mt5.ORDER_TYPE_BUY_LIMIT, "price": price, "magic": 424242,
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_RETURN,
        })
        assert r.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED), r
        try:
            assert mt5.orders_get(ticket=r.order)[0].price_open == price

            new_price = round(info.bid * 0.85, info.digits)
            m = mt5.order_send({"action": mt5.TRADE_ACTION_MODIFY, "order": r.order, "price": new_price})
            assert m.retcode == mt5.TRADE_RETCODE_DONE, m
            assert mt5.orders_get(ticket=r.order)[0].price_open == new_price
        finally:
            d = mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": r.order})
            assert d.retcode == mt5.TRADE_RETCODE_DONE, d
        assert mt5.orders_get(ticket=r.order) == ()

    def test_market_open_set_sltp_close(self, mt5, symbol, info):
        r = mt5.order_send(market_request(mt5, symbol, info, mt5.ORDER_TYPE_BUY))
        assert r.retcode == mt5.TRADE_RETCODE_DONE, r
        ticket = r.order  # for a market order the position ticket == order ticket
        try:
            pos = mt5.positions_get(ticket=ticket)[0]
            assert pos.type == mt5.POSITION_TYPE_BUY and pos.volume == info.volume_min and pos.magic == 424242

            gap = max(info.trade_stops_level, 100) * info.point * 2
            sl, tp = round(pos.price_open - gap, info.digits), round(pos.price_open + gap, info.digits)
            m = mt5.order_send({"action": mt5.TRADE_ACTION_SLTP, "symbol": symbol, "position": ticket, "sl": sl, "tp": tp})
            assert m.retcode == mt5.TRADE_RETCODE_DONE, m
            pos = mt5.positions_get(ticket=ticket)[0]
            assert (pos.sl, pos.tp) == (sl, tp)
        finally:
            c = mt5.order_send(market_request(mt5, symbol, info, mt5.ORDER_TYPE_SELL, position=ticket))
            assert c.retcode == mt5.TRADE_RETCODE_DONE, c
        assert mt5.positions_get(ticket=ticket) == ()
        assert len(mt5.history_deals_get(position=ticket)) >= 2  # in + out

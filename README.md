# mt5-macos-port

Use the `MetaTrader5` Python API from macOS against MetaTrader 5 running under Wine
(the official MetaQuotes `MetaTrader 5.app`). Private package: not on PyPI.

`MetaTrader5` is Windows-only, so a tiny server (`server.py`) runs under Windows Python inside
MT5's Wine prefix, and `MT5()` on macOS forwards every call to it over an authenticated
localhost socket (key in `~/.mt5-bridge-key`).

## Install

Needs access to this private repo (`gh auth login` is enough for HTTPS).

```bash
uv add "mt5-macos-port @ git+https://github.com/AnalyticAce/mt5-macos-port@v0.1.0"
```

## Use

```bash
uv run mt5-macos-port setup   # once: Windows Python 3.12 + MetaTrader5 into the Wine prefix
uv run mt5-macos-port serve   # keep running
```

```python
from mt5_macos_port import MT5

mt5 = MT5()  # instead of `import MetaTrader5 as mt5`
mt5.initialize(r"C:\Program Files\MetaTrader 5\terminal64.exe")
rates = mt5.copy_rates_from_pos("EURUSD", mt5.TIMEFRAME_H1, 0, 100)  # numpy structured array
print(mt5.account_info().balance)
mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": "EURUSD", "volume": 0.1,
                "type": mt5.ORDER_TYPE_BUY, "price": mt5.symbol_info_tick("EURUSD").ask})
```

Every `MetaTrader5` function and constant works; structs come back as namedtuples
(`._asdict()` works). Env overrides: `MT5_WINE`, `WINEPREFIX`, `MT5_BRIDGE_PORT`.

Gotchas handled for you:
- MetaTrader5 5.0.6231 rejects the documented `order_send(dict)`; the server passes the dict as keywords.
- numpy >= 2.2 crashes under MetaQuotes' Wine 10, so `setup` pins `numpy<2` inside Wine.
- One request can't exceed MT5's "Max bars in chart" (Tools > Options > Charts); set it to Unlimited and
  restart the terminal for long M1 history.

## Repo extras (not in the package)

- `scripts/fetch_ohlcv.py SYMBOL TIMEFRAME START END -o out.csv`: OHLCV to CSV, chunked under the bar limit.
- Tests: `uv run pytest` (live tests skip if the bridge is down; order-sending tests need a demo account +
  `MT5_ALLOW_TRADING=1`).

## Release

Bump `version` in `pyproject.toml`, commit, then `git tag vX.Y.Z && git push --tags`.

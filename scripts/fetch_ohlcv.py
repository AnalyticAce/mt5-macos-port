"""Fetch OHLCV bars from MT5 as CSV.

    uv run python scripts/fetch_ohlcv.py "Boom 1000 Index" H1 2026-06-01 2026-06-18 -o boom_h1.csv

Needs `uv run mt5-macos-port serve` running. Dates are UTC; an end date without a time means that whole day.
"""

import argparse
import csv
import sys
from datetime import datetime, time, timedelta, timezone

import numpy as np

from mt5_macos_port import MT5

CHUNK = timedelta(days=30)

TIMEFRAMES = ("M1", "M2", "M3", "M4", "M5", "M6", "M10", "M12", "M15", "M20", "M30",
            "H1", "H2", "H3", "H4", "H6", "H8", "H12", "D1", "W1", "MN1")


def parse_date(s, end=False):
    d = datetime.fromisoformat(s)
    if end and len(s) == 10:  # bare YYYY-MM-DD end date: include the whole day
        d = datetime.combine(d.date(), time.max)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("symbol")
    p.add_argument("timeframe", type=str.upper, choices=TIMEFRAMES)
    p.add_argument("start", help="YYYY-MM-DD or ISO datetime")
    p.add_argument("end", help="YYYY-MM-DD or ISO datetime")
    p.add_argument("-o", "--output", help="CSV file (default: stdout)")
    a = p.parse_args()
    start, end = parse_date(a.start), parse_date(a.end, end=True)
    if start > end:
        p.error("start is after end")

    with MT5() as mt5:
        if not mt5.initialize():
            sys.exit(f"initialize failed: {mt5.last_error()}")
        if not mt5.symbol_select(a.symbol, True):
            sys.exit(f"unknown symbol {a.symbol!r}: {mt5.last_error()}")
        # One request must stay under the terminal's "Max bars in chart" (100k default): 30 days of M1 = 43,200.
        parts, t = [], start
        while t <= end:
            part = mt5.copy_rates_range(a.symbol, getattr(mt5, f"TIMEFRAME_{a.timeframe}"), t, min(t + CHUNK, end))
            if part is None:
                sys.exit(f"copy_rates_range failed at {t:%Y-%m-%d}: {mt5.last_error()}")
            parts.append(part)
            t += CHUNK
    rates = np.concatenate(parts)
    rates = rates[np.unique(rates["time"], return_index=True)[1]]  # chunk edges overlap; also sorts
    # MT5 answers a range older than its history with a stray bar outside it: keep only [start, end].
    rates = rates[(rates["time"] >= start.timestamp()) & (rates["time"] <= end.timestamp())]
    if len(rates):
        first = datetime.fromtimestamp(int(rates["time"][0]), timezone.utc)
        if first - start > timedelta(days=1):
            print(f"warning: history starts at {first:%Y-%m-%d %H:%M}; raise MT5's Tools > Options > Charts > "
                  "'Max bars in chart' for older bars", file=sys.stderr)

    out = open(a.output, "w", newline="") if a.output else sys.stdout
    with out:
        w = csv.writer(out)
        w.writerow(rates.dtype.names)
        for r in rates.tolist():
            w.writerow((datetime.fromtimestamp(r[0], timezone.utc).isoformat(), *r[1:]))
    print(f"{len(rates)} bars {a.symbol} {a.timeframe} {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M}", file=sys.stderr)


if __name__ == "__main__":
    main()

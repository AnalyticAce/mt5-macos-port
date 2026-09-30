"""Bridge server. Runs under *Windows* Python inside the MT5 Wine prefix.

Stdlib + MetaTrader5 only: this file is executed by Wine's python.exe, not imported on macOS.
"""

import os
import threading
from multiprocessing.connection import AuthenticationError, Listener

import MetaTrader5 as mt5

# ponytail: one global lock around every MT5 call; the lib isn't documented thread-safe.
lock = threading.Lock()


def encode(x):
    """MT5 structs (AccountInfo, TradePosition, ...) can't be unpickled on macOS: send them as tagged dicts."""
    if hasattr(x, "_asdict"):
        return {"__struct__": type(x).__name__, "fields": {k: encode(v) for k, v in x._asdict().items()}}
    if isinstance(x, (tuple, list)):
        return tuple(map(encode, x))
    return x  # None, scalars, datetimes, numpy arrays pickle fine


def call(name, args, kwargs):
    if name == "__constants__":
        return {k: v for k, v in vars(mt5).items() if k.isupper() and isinstance(v, int)}
    fn = getattr(mt5, name, None)
    if name.startswith("_") or not callable(fn):
        raise AttributeError(f"MetaTrader5 has no function {name!r}")
    # MetaTrader5 5.0.6231 rejects the documented positional dict ("Unnamed arguments not allowed")
    # and silently ignores request=...; only **fields works.
    if name in ("order_check", "order_send") and len(args) == 1 and isinstance(args[0], dict) and not kwargs:
        args, kwargs = (), args[0]
    with lock:
        return encode(fn(*args, **kwargs))


def handle(conn):
    with conn:
        try:
            while True:
                name, args, kwargs = conn.recv()
                try:
                    reply = (True, call(name, args, kwargs))
                except Exception as e:
                    reply = (False, f"{type(e).__name__}: {e}")
                conn.send(reply)
        except (EOFError, OSError):
            return  # client went away


def serve(address, authkey):
    with Listener(address, authkey=authkey) as listener:
        print(f"MT5 bridge listening on {address[0]}:{address[1]}", flush=True)
        while True:
            try:
                conn = listener.accept()
            except (AuthenticationError, OSError) as e:
                print(f"rejected connection: {e}", flush=True)
                continue
            threading.Thread(target=handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    serve(("127.0.0.1", int(os.environ.get("MT5_BRIDGE_PORT", 18812))), os.environ["MT5_BRIDGE_KEY"].encode())

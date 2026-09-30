"""Use the MetaTrader5 Python API on macOS against MT5 running under Wine.

    from mt5_macos_port import MT5
    mt5 = MT5()                      # instead of `import MetaTrader5 as mt5`
    mt5.initialize()
    rates = mt5.copy_rates_from_pos("EURUSD", mt5.TIMEFRAME_H1, 0, 100)
"""

import os
import secrets
import subprocess
import sys
import urllib.request
import zipfile
from collections import namedtuple
from multiprocessing.connection import Client
from pathlib import Path

WINE = os.environ.get("MT5_WINE", "/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine64")
PREFIX = os.environ.get("WINEPREFIX", str(Path.home() / "Library/Application Support/net.metaquotes.wine.metatrader5"))
WIN_PYTHON = r"C:\Python312\python.exe"
# NuGet package, not the .exe installer: that bootstrapper is 32-bit and MetaQuotes' Wine is 64-bit only.
PYTHON_URL = "https://www.nuget.org/api/v2/package/python/3.12.10"
KEY_FILE = Path.home() / ".mt5-bridge-key"
ADDRESS = ("127.0.0.1", int(os.environ.get("MT5_BRIDGE_PORT", 18812)))


def bridge_key() -> bytes:
    """Shared secret for the localhost socket; created 0600 on first use."""
    try:
        with os.fdopen(os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return KEY_FILE.read_text().strip().encode()


class MT5:
    """Proxy for the MetaTrader5 module: same function names, constants and return shapes."""

    def __init__(self, address=ADDRESS, authkey=None):
        self._conn = Client(address, authkey=authkey or bridge_key())
        self._types = {}
        self.__dict__.update(self._call("__constants__"))

    def _call(self, name, *args, **kwargs):
        self._conn.send((name, args, kwargs))
        ok, value = self._conn.recv()
        if not ok:
            raise RuntimeError(f"mt5.{name}: {value}")
        return self._decode(value)

    def _decode(self, v):
        if isinstance(v, dict) and "__struct__" in v:
            name, fields = v["__struct__"], {k: self._decode(x) for k, x in v["fields"].items()}
            if name not in self._types:
                self._types[name] = namedtuple(name, fields)
            return self._types[name](**fields)
        if isinstance(v, tuple):
            return tuple(map(self._decode, v))
        return v

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *args, **kwargs: self._call(name, *args, **kwargs)

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _wine(*args):
    env = {**os.environ, "WINEPREFIX": PREFIX, "WINEDEBUG": "-all", "MVK_CONFIG_LOG_LEVEL": "0", "MT5_BRIDGE_KEY": bridge_key().decode()}
    subprocess.run([WINE, *args], env=env, check=True)


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "setup":
        # Windows Python + MetaTrader5 inside MT5's own Wine prefix, so the lib finds the terminal.
        pkg = Path(PREFIX, "drive_c/python.nupkg")
        print(f"downloading {PYTHON_URL}")
        urllib.request.urlretrieve(PYTHON_URL, pkg)
        with zipfile.ZipFile(pkg) as z:
            for m in z.namelist():
                if m.startswith("tools/") and not m.endswith("/"):
                    dest = Path(PREFIX, "drive_c/Python312", m.removeprefix("tools/"))
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(m))
        pkg.unlink()
        _wine(WIN_PYTHON, "-m", "ensurepip")
        # numpy>=2.2 calls ucrtbase.crealf, which MetaQuotes' Wine 10 lacks.
        _wine(WIN_PYTHON, "-m", "pip", "install", "--upgrade", "MetaTrader5", "numpy<2")
    elif cmd == "serve":
        _wine(WIN_PYTHON, "Z:" + str(Path(__file__).with_name("server.py")).replace("/", "\\"))
    else:
        sys.exit("usage: mt5-macos-port setup | serve")

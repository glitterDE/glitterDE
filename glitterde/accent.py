"""Handling the selected accent colour"""
import colorsys
import os
import re

from . import config

_REF_L = 0.70
_cache = {"mtime": object(), "hex": None}
_providers = {}
_monitor = None
_pending = None


def current():
    try:
        mtime = os.stat(config.path()).st_mtime_ns
    except OSError:
        mtime = None
    if mtime != _cache["mtime"]:
        _cache.update(mtime=mtime, hex=_read())
    return _cache["hex"]


def _valid(v):
    return isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None


def _read():
    v = config.load().get("accent", {}).get("primary")
    if _valid(v):
        return v.lower()
    try:
        from . import themeeditor, tokens
        th = tokens.active()
        v = th.pal["accent"]["primary"]
        if themeeditor.is_user_theme(th) and _valid(v):
            return v.lower()
    except Exception:
        pass
    return None


def _shift(r, g, b, acc):
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if not (230 <= h * 360 <= 345 and s >= 0.6 and 0.5 <= l <= 0.92):
        return r, g, b
    ah, al, as_ = colorsys.rgb_to_hls(*(int(acc[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return colorsys.hls_to_rgb(ah, min(0.92, max(0.30, al + (l - _REF_L) * 0.6)), as_)


def rgb(col):
    acc = current()
    if not acc:
        return col
    return tuple(_shift(col[0], col[1], col[2], acc)) + tuple(col[3:])


_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_RGBA = re.compile(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*\)")


def css(text):
    acc = current()
    if not acc:
        return text

    def hexed(m):
        v = m.group(0)
        c = tuple(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5))
        n = _shift(*c, acc)
        return v if n == c else "#%02x%02x%02x" % tuple(round(x * 255) for x in n)

    def rgbaed(m):
        c = tuple(int(m.group(i)) / 255 for i in (1, 2, 3))
        n = _shift(*c, acc)
        return m.group(0) if n == c else "rgba(%d,%d,%d,%s)" % (tuple(round(x * 255) for x in n) + (m.group(4),))

    return _RGBA.sub(rgbaed, _HEX.sub(hexed, text))


def _apply(provider, data):
    provider.load_from_data(css(data).encode())


def load(provider, data):
    data = data.decode() if isinstance(data, bytes) else data
    _providers[provider] = data
    _watch()
    _apply(provider, data)


def _watch():
    global _monitor
    if _monitor is not None:
        return
    from gi.repository import Gio, GLib, Gtk
    seen = {"acc": current()}

    def check():
        global _pending
        _pending = None
        if current() != seen["acc"]:
            seen["acc"] = current()
            for provider, data in list(_providers.items()):
                _apply(provider, data)
            for w in Gtk.Window.list_toplevels():
                w.queue_draw()
        return False

    def changed(*_):
        global _pending
        if _pending:
            GLib.source_remove(_pending)
        _pending = GLib.timeout_add(250, check)

    os.makedirs(config.config_dir(), exist_ok=True)
    _monitor = Gio.File.new_for_path(config.path()).monitor_file(Gio.FileMonitorFlags.NONE, None)
    _monitor.connect("changed", changed)

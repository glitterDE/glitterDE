"""Keyboard layouts handler from settings"""
import shutil
import subprocess
import sys

from . import settings_model as prefs

LAYOUTS = [("us", "English (US)"), ("gb", "English (UK)"), ("us:dvorak", "English (Dvorak)"), ("us:colemak", "English (Colemak)"),
           ("de", "German"), ("fr", "French"), ("es", "Spanish"), ("latam", "Spanish (Latin America)"), ("it", "Italian"),
           ("pt", "Portuguese"), ("br", "Portuguese (Brazil)"), ("se", "Swedish"), ("no", "Norwegian"), ("dk", "Danish"),
           ("fi", "Finnish"), ("pl", "Polish"), ("cz", "Czech"), ("tr", "Turkish"), ("ru", "Russian"), ("ua", "Ukrainian"),
           ("gr", "Greek"), ("il", "Hebrew"), ("ara", "Arabic"), ("jp", "Japanese"), ("kr", "Korean"), ("cn", "Chinese"),
           ("in:eng", "English (India)")]
NAMES = dict(LAYOUTS)


def chosen():
    return [c for c in str(prefs.get("input.layouts") or "").split(",") if c]


def current():
    have = chosen()
    cur = prefs.get("input.layout")
    return cur if cur in have else (have[0] if have else "")


def short(code):
    """The panel label: "us:dvorak" -> "US"."""
    return code.split(":")[0][:3].upper()


def command(cur, have):
    order = [cur] + [c for c in have if c != cur]
    pairs = [(c.split(":") + [""])[:2] for c in order[:4]]
    return ["setxkbmap", "-layout", ",".join(p[0] for p in pairs), "-variant", ",".join(p[1] for p in pairs)]


def apply():
    have = chosen()
    if not have or not shutil.which("setxkbmap"):
        return False
    try:
        return subprocess.run(command(current(), have), timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def select(code):
    prefs.set("input.layout", code)
    return apply()


def cycle():
    have = chosen()
    if len(have) > 1:
        select(have[(have.index(current()) + 1) % len(have)])


if __name__ == "__main__":
    if "--apply" in sys.argv:
        apply()
    elif "--next" in sys.argv:
        cycle()

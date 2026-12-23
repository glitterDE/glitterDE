"""UI language translation handler"""
from . import lang
from . import settings_model as prefs


def tr(text):
    return lang.get(prefs.get("general.language")).translate(text)

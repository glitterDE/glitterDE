"""English (US) spellings of the British source strings."""
import re

CODE = "en_US"
NAME = "English (US)"
FLAG = "\U0001F1FA\U0001F1F8"
ORDER = 20

_US = {"colour": "color", "colours": "colors", "centre": "center", "centred": "centered",
       "minimise": "minimize", "minimised": "minimized", "maximise": "maximize", "maximised": "maximized",
       "unmaximise": "unmaximize", "customise": "customize", "personalise": "personalize", "organise": "organize",
       "cancelled": "canceled", "cancelling": "canceling", "grey": "gray"}
_WORDS = re.compile(r"\b(%s)\b" % "|".join(_US), re.IGNORECASE)

def _american(m):
    word = m.group(0)
    new = _US[word.lower()]
    if word.isupper():
        return new.upper()
    return new[0].upper() + new[1:] if word[0].isupper() else new

def translate(text):
    return _WORDS.sub(_american, text)

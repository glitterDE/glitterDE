"""One module per UI language. Each defines:

    CODE    value stored in general.language
    NAME    the language's name, in that language
    FLAG    flag emoji shown beside the name
    ORDER   position in the Settings list
    translate(text)   British English source text -> this language

To add a language, drop a new module in this folder"""

import importlib
import pkgutil

DEFAULT = "en_GB"

_found = [importlib.import_module("." + m.name, __name__) for m in pkgutil.iter_modules(__path__)]
LANGUAGES = {m.CODE: m for m in sorted(_found, key=lambda m: (m.ORDER, m.CODE))}

def get(code):
    return LANGUAGES.get(code) or LANGUAGES[DEFAULT]

def choices():
    return [(m.CODE, "%s  %s" % (m.FLAG, m.NAME)) for m in LANGUAGES.values()]

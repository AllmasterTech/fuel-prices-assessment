import re

_ABBREVIATIONS = {"SAINT": "ST", "SAINTE": "STE", "MOUNT": "MT", "FORT": "FT"}
_PUNCTUATION = re.compile(r"[.'\u2019]")
_SEPARATORS = re.compile(r"[^A-Z0-9]+")


def city_key(name: str) -> str:
    """Spelling-insensitive key, so "De Forest" matches "DeForest" and "St. Louis" matches "Saint Louis"."""
    words = _SEPARATORS.split(_PUNCTUATION.sub("", name.upper()))
    return "".join(_ABBREVIATIONS.get(word, word) for word in words)

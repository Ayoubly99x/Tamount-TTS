"""Expand technical and common abbreviations into spoken forms by language."""

from functools import lru_cache
import json
import os
from pathlib import Path
import re

DATA_PATH = Path(os.path.abspath(__file__)).parent / "data" / "abbreviations.json"

# Abbreviations that are also common lowercase English words must match uppercase in English
_CASE_SENSITIVE_EN = {"PIN", "RAM", "SIM"}


@lru_cache(maxsize=1)
def _default_abbreviations() -> dict[str, dict[str, str]]:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def load_abbreviations(path: str | Path | None = None) -> dict[str, dict[str, str]]:
    """Load default abbreviations or load a custom JSON file."""
    if path is None:
        return json.loads(json.dumps(_default_abbreviations()))
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def expand_abbreviations(
    text: str,
    lang: str = "rif",
    extra: dict | None = None,
    path: str | Path | None = None,
) -> str:
    """Replace standalone known abbreviations with spoken pronunciations for lang."""
    table = load_abbreviations(path)
    if extra:
        for abbr, val in extra.items():
            if isinstance(val, str):
                entry = dict(table.get(abbr, {}))
                entry[lang] = val
                table[abbr] = entry
            elif isinstance(val, dict):
                merged = dict(table.get(abbr, {}))
                merged.update(val)
                table[abbr] = merged

    if not table or not text:
        return text

    keys = sorted(table.keys(), key=len, reverse=True)
    exact_map = dict(table)
    lower_map = {k.casefold(): (k, v) for k, v in table.items()}
    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)",
        re.IGNORECASE,
    )

    def replace(match: re.Match) -> str:
        token = match.group(1)
        if token in exact_map:
            key, entry = token, exact_map[token]
        else:
            key, entry = lower_map[token.casefold()]
            if lang == "en" and key in _CASE_SENSITIVE_EN and token != key:
                return token
        return entry.get(lang) or entry.get("en") or next(iter(entry.values()), token)

    return pattern.sub(replace, text)

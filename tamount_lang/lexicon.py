"""Personal pronunciation lexicon loader and applier preserving punctuation."""

import json
import os
from pathlib import Path
import re
import unicodedata

DATA_PATH = Path(os.path.abspath(__file__)).parent / "data" / "user_lexicon.json"


def load_lexicon(path: str | Path | None = None) -> dict:
    """Load the default user lexicon and optionally merge a custom user_lexicon.json."""
    base = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if path is None:
        return base
    custom = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    merged = {
        "version": custom.get("version", base.get("version", 1)),
        "global": {**base.get("global", {}), **custom.get("global", {})},
    }
    for key in set(base.keys()) | set(custom.keys()):
        if key in ("version", "global"):
            continue
        b_val = base.get(key, {})
        c_val = custom.get(key, {})
        if isinstance(b_val, dict) or isinstance(c_val, dict):
            merged[key] = {**(b_val if isinstance(b_val, dict) else {}), **(c_val if isinstance(c_val, dict) else {})}
        else:
            merged[key] = c_val
    return merged


def apply_lexicon(text: str, dialect: str = "rif", lexicon: dict | None = None) -> str:
    """Apply personal pronunciation rules (global + dialect) while preserving punctuation."""
    if not text:
        return text
    if lexicon is None:
        lexicon = load_lexicon()

    entries = {}
    entries.update(lexicon.get("global", {}))
    entries.update(lexicon.get(dialect, {}))
    if not entries:
        return text

    norm_map = {unicodedata.normalize("NFC", k).casefold(): v for k, v in entries.items() if k.strip()}
    if not norm_map:
        return text

    keys = sorted(entries.keys(), key=len, reverse=True)
    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(unicodedata.normalize("NFC", k)) for k in keys) + r")(?!\w)",
        re.IGNORECASE,
    )
    normalized = unicodedata.normalize("NFC", text)
    return pattern.sub(lambda m: norm_map.get(m.group(1).casefold(), m.group(1)), normalized)

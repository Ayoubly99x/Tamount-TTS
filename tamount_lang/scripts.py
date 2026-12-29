"""Script converters (Tifinagh, Arabic, Latin) to unified Amazigh Latin."""

from functools import lru_cache
import json
import os
from pathlib import Path
import re
import unicodedata

DATA_PATH = Path(os.path.abspath(__file__)).parent / "data" / "script_tables.json"

_TIFINAGH_RUN_RE = re.compile(r"[\u2D30-\u2D7F]+")
_ARABIC_WORD_RE = re.compile(
    r"[\u0621-\u065F\u0670-\u06D3\u0640]+"
)
_LATIN_TOKEN_RE = re.compile(
    r"[A-Za-z0-9\u00C0-\u02AF\u02B7\u02BC\u1E00-\u1EFF\u0300-\u036F\u03B5\u03B3\u0395\u0393]+"
)
_ARABIC_DIACRITICS = {"\u064e", "\u0650", "\u064f", "\u064b", "\u064d", "\u064c"}
_ARABIC_VOWEL_LETTERS = {"ا", "أ", "إ", "آ", "و", "ي", "ى"}
_SHADDA = "\u0651"
_SUKUN = "\u0652"
_TATWEEL = "\u0640"
_VOWELS = set("aeiuoAEIUO")

_ARABIC_CHECK_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_TIFINAGH_CHECK_RE = re.compile(r"[\u2D30-\u2D7F]")


@lru_cache(maxsize=1)
def _load_tables() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _double_consonant(mapped: str) -> str:
    if not mapped:
        return mapped
    if len(mapped) == 1:
        return mapped * 2
    return mapped[0] + mapped


def _is_consonant(ch: str) -> bool:
    return ch.isalpha() and ch not in _VOWELS


def _insert_rifian_schwa(word: str) -> str:
    """Break non-geminate 3+ consonant clusters in Rifian with epenthetic 'e'."""
    if not word:
        return word
    chars = list(word)
    out = []
    i = 0
    n = len(chars)
    while i < n:
        if not _is_consonant(chars[i]):
            out.append(chars[i])
            i += 1
            continue
        j = i
        while j < n and _is_consonant(chars[j]):
            j += 1
        cluster = chars[i:j]
        if len(cluster) < 3:
            out.extend(cluster)
            i = j
            continue

        at_end = j == n
        has_geminate = any(cluster[k] == cluster[k + 1] for k in range(len(cluster) - 1))
        if len(cluster) == 3:
            if cluster[0] == cluster[1]:
                out.extend([cluster[0], cluster[1], "e", cluster[2]])
            elif cluster[1] == cluster[2]:
                out.extend([cluster[0], "e", cluster[1], cluster[2]])
            elif at_end:
                out.extend([cluster[0], cluster[1], "e", cluster[2]])
            else:
                out.extend([cluster[0], "e", cluster[1], cluster[2]])
        elif not has_geminate:
            # Break longer clusters pair-wise while keeping final pair intact if possible
            idx = 0
            while idx < len(cluster):
                rem = len(cluster) - idx
                if rem >= 3:
                    if at_end and rem == 3:
                        out.extend([cluster[idx], cluster[idx + 1], "e", cluster[idx + 2]])
                        break
                    out.extend([cluster[idx], "e"])
                    idx += 1
                else:
                    out.extend(cluster[idx:])
                    break
        else:
            # Cluster with geminate(s): insert 'e' around non-geminate boundaries
            k = 0
            while k < len(cluster):
                if k + 1 < len(cluster) and cluster[k] == cluster[k + 1]:
                    out.extend([cluster[k], cluster[k + 1]])
                    k += 2
                    if k < len(cluster) and len(cluster) - k >= 1:
                        out.append("e")
                else:
                    out.append(cluster[k])
                    k += 1
                    if k + 1 < len(cluster) and cluster[k] == cluster[k + 1]:
                        out.append("e")
        i = j
    return "".join(out)


def _fold_spirants(text: str, tables: dict) -> str:
    fold_map = tables["latin_spirant_fold"]
    return "".join(fold_map.get(ch, ch) for ch in text)


def tifinagh_to_latin(text: str, dialect: str = "rif", preserve_spirants: bool = False) -> str:
    """Convert Tifinagh script text to unified Amazigh Latin."""
    tables = _load_tables()
    tmap = tables["tifinagh_to_latin"]
    labial = tables["tifinagh_labialized"]
    spirants = tables["tifinagh_spirants"]

    def convert_run(match: re.Match) -> str:
        run = match.group(0)
        out = []
        i = 0
        n = len(run)
        while i < n:
            if i + 1 < n and run[i : i + 2] in labial:
                out.append(labial[run[i : i + 2]])
                i += 2
                continue
            ch = run[i]
            if preserve_spirants and ch in spirants:
                out.append(spirants[ch])
            else:
                out.append(tmap.get(ch, ch))
            i += 1
        result = "".join(out)
        if not preserve_spirants:
            result = _fold_spirants(result, tables)
        return result

    return _TIFINAGH_RUN_RE.sub(convert_run, unicodedata.normalize("NFC", text))


def _parse_arabic_units(word: str) -> list[tuple[str, bool, str | None, bool]]:
    """Group Arabic base letters with their shadda, short vowel, and sukun."""
    units = []
    for ch in word:
        if ch == _TATWEEL:
            continue
        if ch == _SHADDA:
            if units:
                b, _, v, sk = units[-1]
                units[-1] = (b, True, v, sk)
            continue
        if ch == _SUKUN:
            if units:
                b, sh, v, _ = units[-1]
                units[-1] = (b, sh, v, True)
            continue
        if ch in _ARABIC_DIACRITICS or ch == "\u0670":
            if units:
                b, sh, _, sk = units[-1]
                units[-1] = (b, sh, ch, sk)
            continue
        units.append((ch, False, None, False))
    return units


def arabic_to_latin(text: str, dialect: str = "rif", preserve_spirants: bool = False) -> str:
    """Convert vocalized or unvocalized Arabic-script Amazigh to unified Latin."""
    tables = _load_tables()
    cmap = tables["arabic_to_latin"]
    spirants = tables["arabic_spirants"]
    vmap = tables["arabic_vowels"]
    exceptions = tables["exceptions"].get(dialect, {})
    spirant_exceptions = tables.get("spirant_exceptions", {}).get(dialect, {})

    def convert_word(match: re.Match) -> str:
        word = match.group(0)
        bare = "".join(
            c
            for c in word
            if c != _TATWEEL and c != _SHADDA and c != _SUKUN and c not in _ARABIC_DIACRITICS and c != "\u0670"
        )
        if not bare:
            return ""
        if preserve_spirants and bare in spirant_exceptions:
            return spirant_exceptions[bare]
        if bare in exceptions:
            res = exceptions[bare]
            return _fold_spirants(res, tables) if not preserve_spirants else res

        units = _parse_arabic_units(word)
        out = []
        last_vowel = None
        i = 0
        n = len(units)
        while i < n:
            ch, shadda, vowel_mark, sukun = units[i]
            vowel = vmap.get(vowel_mark)
            if vowel_mark == "\u0670":
                vowel = "a"
            elif vowel_mark == "\u064b":
                vowel = "an"
            elif vowel_mark == "\u064d":
                vowel = "in"
            elif vowel_mark == "\u064c":
                vowel = "un"

            # Initial hamza / alif handling
            if i == 0 and ch in {"أ", "إ", "آ", "ا"}:
                if ch == "إ":
                    # إ + ي (when ي is unvocalized or vowel-less long i) -> 'i'
                    if i + 1 < n and units[i + 1][0] == "ي" and not units[i + 1][1] and not units[i + 1][2]:
                        out.append("i")
                        last_vowel = "i"
                        i += 2
                        continue
                    out.append("i")
                    last_vowel = "i"
                    i += 1
                    continue
                if ch in {"أ", "ا"}:
                    if vowel == "u":
                        out.append("u")
                        last_vowel = "u"
                        if i + 1 < n and units[i + 1][0] == "و" and not units[i + 1][1] and not units[i + 1][2]:
                            i += 2
                            continue
                    elif vowel == "i":
                        out.append("i")
                        last_vowel = "i"
                        if i + 1 < n and units[i + 1][0] == "ي" and not units[i + 1][1] and not units[i + 1][2]:
                            i += 2
                            continue
                    else:
                        out.append("a")
                        last_vowel = "a"
                    i += 1
                    continue
                if ch == "آ":
                    out.append("a")
                    last_vowel = "a"
                    i += 1
                    continue

            # Medial / final 'ا' (alif as vowel 'a')
            if ch == "ا":
                if last_vowel != "a":
                    out.append("a")
                last_vowel = "a"
                i += 1
                continue

            if ch in {"أ", "إ", "آ"}:
                v = "i" if ch == "إ" else "a"
                if vowel:
                    v = vowel
                if last_vowel != v:
                    out.append(v)
                last_vowel = v
                i += 1
                continue

            # 'و' (w vs u)
            if ch == "و":
                if shadda:
                    out.append("ww")
                    last_vowel = None
                    if vowel:
                        out.append(vowel)
                        last_vowel = vowel[-1]
                elif vowel or sukun or i == 0:
                    out.append("w")
                    last_vowel = None
                    if vowel:
                        out.append(vowel)
                        last_vowel = vowel[-1]
                elif last_vowel == "u":
                    # Long 'u' after damma: absorb 'و' without doubling vowel
                    pass
                elif last_vowel in {"a", "i"} or (
                    i + 1 < n and units[i + 1][0] in _ARABIC_VOWEL_LETTERS
                ):
                    out.append("w")
                    last_vowel = None
                else:
                    out.append("u")
                    last_vowel = "u"
                i += 1
                continue

            # 'ي' / 'ى' (y vs i)
            if ch in {"ي", "ى"}:
                if shadda:
                    out.append("yy")
                    last_vowel = None
                    if vowel:
                        out.append(vowel)
                        last_vowel = vowel[-1]
                elif vowel or sukun or i == 0:
                    out.append("y")
                    last_vowel = None
                    if vowel:
                        out.append(vowel)
                        last_vowel = vowel[-1]
                elif last_vowel == "i":
                    # Long 'i' after kasra: absorb 'ي'
                    pass
                elif last_vowel in {"a", "u"} or (
                    i + 1 < n and units[i + 1][0] in _ARABIC_VOWEL_LETTERS
                ):
                    out.append("y")
                    last_vowel = None
                else:
                    out.append("i")
                    last_vowel = "i"
                i += 1
                continue

            # Regular consonant
            if preserve_spirants and ch in spirants:
                mapped = spirants[ch]
            else:
                mapped = cmap.get(ch, ch)

            if mapped:
                out.append(_double_consonant(mapped) if shadda else mapped)
                last_vowel = None
            if vowel:
                out.append(vowel)
                last_vowel = vowel[-1]
            i += 1

        result = "".join(out)
        if dialect == "rif":
            result = _insert_rifian_schwa(result)
        if not preserve_spirants:
            result = _fold_spirants(result, tables)
        return result

    normalized_text = unicodedata.normalize("NFC", text)
    return _ARABIC_WORD_RE.sub(convert_word, normalized_text)


def _match_case(replacement: str, original: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def normalize_latin(text: str, dialect: str = "rif", preserve_spirants: bool = False) -> str:
    """Normalize Latin-script Amazigh into unified Amazigh Latin."""
    tables = _load_tables()
    aliases = tables["latin_char_aliases"]
    digraphs = tables["latin_digraphs"]
    chat = tables["latin_chat_digits"]

    # Normalize combining underlines (U+0332) and NFC first
    text = text.replace("t\u0332", "ṯ").replace("T\u0332", "Ṯ")
    text = text.replace("d\u0332", "ḏ").replace("D\u0332", "Ḏ")
    text = unicodedata.normalize("NFC", text)

    for src, dst in aliases.items():
        text = text.replace(src, dst)

    digraph_re = re.compile(r"(gh|kh|ch|sh)", re.IGNORECASE)
    unit_token_re = re.compile(
        r"^\d+(?:DH|MAD|USD|EUR|GBP|km|m|cm|mm|kg|g|mg|ml|l|s|ms|hz|khz|mhz|kb|mb|gb|tb|px|fps|wpm|am|pm|h|st|nd|rd|th)$",
        re.IGNORECASE,
    )

    def convert_token(match: re.Match) -> str:
        tok = match.group(0)
        if unit_token_re.fullmatch(tok):
            return tok
        has_letter = any(c.isalpha() for c in tok)
        if has_letter:
            # Convert isolated Arabizi chat digits (3,7,9,5) attached to letters
            chars = list(tok)
            new_chars = []
            for idx, ch in enumerate(chars):
                if ch in chat:
                    prev_is_digit = idx > 0 and chars[idx - 1].isdigit()
                    next_is_digit = idx + 1 < len(chars) and chars[idx + 1].isdigit()
                    prev_is_alpha = idx > 0 and chars[idx - 1].isalpha()
                    next_is_alpha = idx + 1 < len(chars) and chars[idx + 1].isalpha()
                    if not prev_is_digit and not next_is_digit and (prev_is_alpha or next_is_alpha):
                        new_chars.append(chat[ch])
                        continue
                new_chars.append(ch)
            tok = "".join(new_chars)

        tok = digraph_re.sub(lambda m: _match_case(digraphs[m.group(1).lower()], m.group(1)), tok)
        if not preserve_spirants:
            tok = _fold_spirants(tok, tables)
        return tok

    return _LATIN_TOKEN_RE.sub(convert_token, text)


def to_unified_latin(text: str, dialect: str = "rif", preserve_spirants: bool = False) -> str:
    """Convert any Amazigh script (Tifinagh, Arabic, Latin) into unified Amazigh Latin."""
    result = text
    if _TIFINAGH_CHECK_RE.search(result):
        result = tifinagh_to_latin(result, dialect=dialect, preserve_spirants=preserve_spirants)
    if _ARABIC_CHECK_RE.search(result):
        result = arabic_to_latin(result, dialect=dialect, preserve_spirants=preserve_spirants)
    return normalize_latin(result, dialect=dialect, preserve_spirants=preserve_spirants)

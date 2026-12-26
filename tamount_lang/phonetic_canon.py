"""Strict NFC phonetic canonicalizer & validator for OmniVoice Amazigh training/inference.

Verified against k2-fsa/OmniVoice tokenizer on Colab:
- Every Amazigh Latin character (a-z + ɛ ɣ ḥ ṭ ḍ ṣ ẓ ṛ ṯ ḏ č ǧ š ž ř ʼ) encodes
  as a single token with zero UNK, zero base-letter collision, and 100% NFC roundtrip.
- Labialized clusters (kʷ, gʷ, qʷ) encode cleanly as [base, 149220] ONLY under NFC.
- NFKC is strictly FORBIDDEN because it corrupts U+02B7 (ʷ -> w).
- Gemini outputs use ƹ (U+01B9, token 150258) whereas standard Amazigh uses ɛ (U+025B,
  token 145274); this module folds (ƹ, ε, ʕ -> ɛ), (γ -> ɣ), (š/Š -> c/C), and (ž/Ž -> j/J)
  unconditionally while preserving (ṯ, ḏ, ř, č, ǧ, ʼ, kʷ, gʷ, qʷ).
"""

from __future__ import annotations

import re
import unicodedata

DIALECTS = ("rif", "shi", "tzm")

_PRE_NFC_COMBINING_FIXES: tuple[tuple[str, str], ...] = (
    ("t\u0332", "\u1e6f"),  # t + combining low line -> ṯ
    ("T\u0332", "\u1e6e"),  # T + combining low line -> Ṯ
    ("d\u0332", "\u1e0f"),  # d + combining low line -> ḏ
    ("D\u0332", "\u1e0e"),  # D + combining low line -> Ḏ
)

CANONICAL_CHAR_MAP: dict[str, str] = {
    "\u01b9": "\u025b",  # ƹ -> ɛ
    "\u01b8": "\u0190",  # Ƹ -> Ɛ
    "\u03b5": "\u025b",  # ε -> ɛ
    "\u0395": "\u0190",  # Ε -> Ɛ
    "\u0295": "\u025b",  # ʕ -> ɛ
    "\u03b3": "\u0263",  # γ -> ɣ
    "\u0393": "\u0194",  # Γ -> Ɣ
    "\u0161": "c",       # š -> c (standard Amazigh IRCAM Latin, aligned with tamount_lang)
    "\u0160": "C",       # Š -> C
    "\u017e": "j",       # ž -> j (standard Amazigh IRCAM Latin, aligned with tamount_lang)
    "\u017d": "J",       # Ž -> J
    "\u02bb": "\u02bc",  # ʻ -> ʼ
    "\u060c": ",",       # Arabic comma -> ,
    "\u061f": "?",       # Arabic question mark -> ?
    "\u061b": ";",       # Arabic semicolon -> ;
}

_CANONICAL_TRANS = str.maketrans(CANONICAL_CHAR_MAP)

UNFOLDED_VARIANTS = frozenset("\u01b9\u01b8\u03b5\u0395\u0295\u03b3\u0393\u0161\u0160\u017e\u017d")

VERIFIED_OMNIVOICE_EXTRAS = frozenset(
    "ɛɣḥṭḍṣẓṛṯḏčǧřʼʷƐƔḤṬḌṢẒṚṮḎČǦŘ"
)

_ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_TIFINAGH_SCRIPT_RE = re.compile(r"[\u2D30-\u2D7F]")
_LANG_TAG_RE = re.compile(r"\[/?(?:rif|shi|tzm|ary|ar|en|fr)\]", re.IGNORECASE)
_SPACE_BEFORE_PUNCT_RE = re.compile(r" ([.,!?;:])")


def canonicalize_amazigh(
    text: str,
    dialect: str = "rif",
    *,
    strip_tags: bool = False,
) -> str:
    """Canonicalize Amazigh Latin text under strict NFC (NEVER NFKC).

    - Folds (ƹ, ε, ʕ -> ɛ), (γ -> ɣ), (š/Š -> c/C), and (ž/Ž -> j/J) (plus uppercase counterparts).
    - Normalizes combining underlines (t\u0332 -> ṯ, d\u0332 -> ḏ) before NFC.
    - Preserves phonetic distinctions (ṯ, ḏ, ř, č, ǧ, ʼ, kʷ, gʷ, qʷ).
    - Collapses whitespace cleanly without altering punctuation semantics.
    """
    if dialect not in DIALECTS:
        raise ValueError(f"Unsupported dialect: {dialect!r}. Expected one of {DIALECTS}")
    if not text:
        return ""

    out = str(text)
    if strip_tags:
        out = _LANG_TAG_RE.sub("", out)
    for src, dst in _PRE_NFC_COMBINING_FIXES:
        if src in out:
            out = out.replace(src, dst)
    # Strict NFC ONLY — never NFKC (NFKC destroys U+02B7 'ʷ')
    out = unicodedata.normalize("NFC", out)
    out = out.translate(_CANONICAL_TRANS)
    out = " ".join(out.split())
    out = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", out)
    return out.strip()


def validate_for_omnivoice_train(text: str, dialect: str = "rif") -> tuple[bool, list[str]]:
    """Validate canonicalized text against OmniVoice & src/dataset.clean() training gates."""
    if dialect not in DIALECTS:
        raise ValueError(f"Unsupported dialect: {dialect!r}. Expected one of {DIALECTS}")

    reasons: list[str] = []
    if not isinstance(text, str) or not text.strip() or not any(ch.isalpha() for ch in text):
        reasons.append("empty_or_no_letters")
        return False, reasons

    if text != unicodedata.normalize("NFC", text):
        reasons.append("not_nfc")
    if any(tok in text for tok in ("<|", "|>", "[", "]")):
        reasons.append("contains_brackets_or_special_tokens")
    if any(ch.isdigit() for ch in text):
        reasons.append("contains_digits")
    if _ARABIC_SCRIPT_RE.search(text):
        reasons.append("contains_arabic_script")
    if _TIFINAGH_SCRIPT_RE.search(text):
        reasons.append("contains_tifinagh_script")
    if any(ch in UNFOLDED_VARIANTS for ch in text):
        reasons.append("contains_unfolded_variant")
    if "\u02b7" in text:
        for idx, ch in enumerate(text):
            if ch == "\u02b7" and (idx == 0 or not text[idx - 1].isalpha()):
                reasons.append("dangling_labial_modifier")
                break

    return (len(reasons) == 0), reasons


def canonicalize_and_validate(text: str, dialect: str = "rif") -> tuple[str, bool, list[str]]:
    """Canonicalize text under strict NFC and validate it for OmniVoice training."""
    canon = canonicalize_amazigh(text, dialect=dialect)
    ok, reasons = validate_for_omnivoice_train(canon, dialect=dialect)
    return canon, ok, reasons

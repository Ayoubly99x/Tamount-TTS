"""Tamount Language Engine — CPU-only multilingual & 3-script normalizer for Tamount-TTS."""

from tamount_lang.abbreviations import expand_abbreviations, load_abbreviations
from tamount_lang.lexicon import apply_lexicon, load_lexicon
from tamount_lang.numbers import (
    SUPPORTED_LANGS,
    date_to_words,
    number_to_words,
    time_to_words,
    verbalize_numbers,
    year_to_words,
)
from tamount_lang.router import (
    ALL_LANGS,
    AMAZIGH_LANGS,
    Span,
    process_span,
    process_text,
    route_spans,
)
from tamount_lang.scripts import (
    arabic_to_latin,
    normalize_latin,
    tifinagh_to_latin,
    to_unified_latin,
)

__all__ = [
    "ALL_LANGS",
    "AMAZIGH_LANGS",
    "SUPPORTED_LANGS",
    "Span",
    "apply_lexicon",
    "arabic_to_latin",
    "date_to_words",
    "expand_abbreviations",
    "load_abbreviations",
    "load_lexicon",
    "normalize_latin",
    "number_to_words",
    "process_span",
    "process_text",
    "route_spans",
    "tifinagh_to_latin",
    "time_to_words",
    "to_unified_latin",
    "verbalize_numbers",
    "year_to_words",
]

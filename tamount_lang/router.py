"""Span-level language router (auto + explicit tags) enforcing the Golden Rule."""

from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import unicodedata

from tamount_lang.abbreviations import expand_abbreviations, load_abbreviations
from tamount_lang.lexicon import apply_lexicon, load_lexicon
from tamount_lang.numbers import verbalize_numbers
from tamount_lang.scripts import to_unified_latin

AMAZIGH_LANGS = ("rif", "shi", "tzm")
ALL_LANGS = ("rif", "shi", "tzm", "ary", "ar", "en", "fr")

_TAG_RE = re.compile(r"\[(rif|shi|tzm|ary|ar|en|fr)\](.*?)\[/\1\]", re.IGNORECASE | re.DOTALL)
_TIFINAGH_RE = re.compile(r"[\u2D30-\u2D7F]")
_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064A\u0671-\u06D3]")
_ARABIC_FORMS = str.maketrans("أإآٱى", "ااااي")
_AMAZIGH_LATIN_CHAR_RE = re.compile(r"[ɣḥɛṣḍṭẓṛḏṯřčǧšžƹʕʷƔḤƐṢḌṬẒṚḎṮŘČǦŠŽƸ]")
_ARABIZI_WORD_RE = re.compile(
    r"(?:(?<=[A-Za-z])[3579](?!\d)|(?<!\d)[3579](?=[A-Za-z]))"
)
_UNIT_TOKEN_RE = re.compile(
    r"^\d+(?:DH|MAD|USD|EUR|GBP|km|m|cm|mm|kg|g|mg|ml|l|s|ms|hz|khz|mhz|kb|mb|gb|tb|px|fps|wpm|am|pm|h|st|nd|rd|th)$",
    re.IGNORECASE,
)
_CLITIC_AMAZIGH_RE = re.compile(
    r"^(?:[a-zɣḥɛṣḍṭẓṛḏṯřčǧʷ]+-(?:i|iyi|ak|am|as|asen|asent|aɣ|aneɣ|awen|akent|ten|tent|tt|t|id|d|n|inu|nnec|nnem|nnes|nneɣ|nsen)|(?:d|ad|ur|war|ɣer|seg)-[a-zɣḥɛṣḍṭẓṛḏṯřčǧʷ]+)$",
    re.IGNORECASE,
)
_NUMERIC_TOKEN_RE = re.compile(
    r"^(?:[$€£]?\d+(?:[.,:/-]\d+)*(?:[%٪$€£])?|[\u0660-\u0669\u06F0-\u06F9]+(?:[.,:/-][\u0660-\u0669\u06F0-\u06F9]+)*[%٪]?)$"
)

_DATA_TABLES_PATH = Path(os.path.abspath(__file__)).parent / "data" / "script_tables.json"


def _norm_ar(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_ARABIC_FORMS)
    return "".join(c for c in text if c != "ـ" and not unicodedata.combining(c))


@lru_cache(maxsize=1)
def _amazigh_arabic_words() -> set[str]:
    tables = json.loads(_DATA_TABLES_PATH.read_text(encoding="utf-8"))
    words = set()
    for dialect_map in tables.get("exceptions", {}).values():
        for k in dialect_map:
            words.add(_norm_ar(k))
    extra = (
        "ازول اوال امان اخام تافوكت ثافوكت ثامازيغت تمازيغت ثاريفيت تاشلحيت ثوثلايث "
        "ثامورث تمورت ارغاز ثامغارث تامغارت نيش شيك نشنين ماين مين ايغرم ادرار تادارت "
        "وار اد غا مليح شويط غف اينو اينس نغ نخ نك كيين اور ايس ابركان اريفي ايمذانن "
        "تيفاوين ايغزر افوس تاسا اكال تامطوث ماتتا"
    )
    words.update(_norm_ar(w) for w in extra.split())
    return words


_AMAZIGH_ARABIC_SPECIAL_CHARS = set("ڭگݣڒڑپڤڨچ")

_DARIJA_WORDS = {
    _norm_ar(w)
    for w in (
        "غدا عندي عندك عندو عندها عندنا عندهم الخدمة بكري ماشي مشي كاين كاينة كاينين "
        "كايناش مكايناش ماكايناش مكاينش ماكاينش بغيت بغيتي بغينا بغا كنبغي كنقول كنظن "
        "كنهضر كنهدرو كندوي كنمشي تقدر نقدر نقدرش منقدرش مانقدرش تقدروا نشوف تشوف "
        "نمشي تمشي نمشيو نجي تجي يجي دابا البارح امبارح بزاف والو واش علاش علاه اش "
        "شنو شكون فين كيفاش امتى فوقاش حنا احنا نتوما راه راها راهما بلي باللي اللي "
        "باش حيت غادي غاديا خصنا خاصنا خاصني ديال ديالي ديالو ديالها ديالهم معايا "
        "معاك معاه معاها معانا معاهم هاد هادا هادي هادو هادوك هادشي ديك داك ماعرفتش "
        "معرفتش مفهمتش مافهمتش مبغيتش مابغيتش مقدرتش ماقدرتش شفت شفتي فهمت فهمتي "
        "قالو كيقولو كيقول كيهضر وما وماشي"
    ).split()
}

_MSA_WORDS = {
    _norm_ar(w)
    for w in (
        "نريد تريد يريد نتكلم تتكلم نتحدث تتحدث يجب يمكننا يوجد توجد ليس ليست لدينا "
        "سوف لن لم هذا هذه ذلك تلك هؤلاء الذي التي الذين نحن انتم هم هل لماذا كيف "
        "اين متى لكن ولكن لان حيث بينما عام سنة اليوم امس غدا بالعربية العربية السلام "
        "عليكم مرحبا شكرا في على من الى عن مع بدون خلال قبل بعد بين داخل خارج فوق تحت "
        "ان انه انها انهم قد لقد كان كانت كانوا يكون تكون سيذهب ستذهب سنذهب سنتحدث "
        "قال قالت قلت يقول تقول وثيقة الحماية القانون المدينة"
    ).split()
}

_AMAZIGH_LATIN_WORDS = {
    "azul", "awal", "aman", "axxam", "tafukt", "taddart", "tamurt", "tmurt",
    "tamaziɣt", "tarifit", "taclḥit", "tutlayt", "mliḥ", "ad", "ur", "war",
    "nec", "cek", "necnin", "nk", "nek", "nkkni", "kiyyin", "min", "matta",
    "sya", "di", "deg", "g", "seg", "s", "n", "d", "u", "i", "x", "ɣef", "ɣer",
    "bac", "netta", "nettat", "nitni", "yella", "tella", "ttuɣa", "afaylu",
    "nraḥ", "neṭṭef", "nseqdec", "nebdu", "lferḥ", "tmdint", "yidlisen",
    "yikarniten", "tesniwin", "tennaḍ", "nnec", "nnem", "nnes", "nneɣ", "nnɣ",
    "argaz", "tamɣart", "adrar", "akal", "afus", "tasa", "iɣrem", "iɣzer",
    "aberkan", "arifi", "imdanen", "tifawin", "cwayt", "mamec", "mani",
    "melmi", "waxxa", "ar", "da", "la", "is", "inu", "ines", "azen", "yas",
    "xemsa", "setta", "tlata", "rebɛa", "sebɛa", "tmenya", "tesɛa", "ɛecra",
    "tnayen", "ijjen", "yan", "sin", "kraḍ", "kkuẓ", "semmus", "sḍis", "sa",
    "tam", "tẓa", "mraw", "alef", "mya",
}

_ENGLISH_WORDS = {
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "do", "does", "did", "will", "would", "can", "could",
    "should", "may", "might", "must", "at", "in", "on", "of", "to", "for", "with",
    "from", "by", "about", "into", "through", "after", "before", "between", "under",
    "over", "this", "that", "these", "those", "my", "your", "our", "their", "his",
    "her", "its", "it", "we", "they", "you", "he", "she", "me", "us", "them",
    "meeting", "camera", "video", "audio", "voice", "phone", "email", "message",
    "project", "file", "files", "folder", "report", "update", "system", "model",
    "server", "data", "code", "test", "training", "studio", "channel", "stream",
    "episode", "computer", "laptop", "screen", "keyboard", "internet", "online",
    "offline", "website", "link", "download", "upload", "account", "password",
    "battery", "charger", "office", "work", "team", "call", "schedule", "deadline",
    "morning", "today", "tomorrow", "night", "time", "week", "month", "year",
    "please", "thank", "thanks", "sorry", "hello", "welcome", "good", "great",
    "ready", "start", "stop", "check", "send", "open", "close", "save", "share",
    "record", "play", "listen", "watch", "look", "make", "take", "need", "want",
    "know", "think", "come", "go", "get", "see", "new", "next", "first", "last",
    "best", "right", "now", "here", "there", "very", "much", "more", "also",
    "just", "only", "because", "when", "where", "what", "who", "why", "how",
    "yes", "no", "ok", "okay", "fine", "nice", "cool", "problem", "issue",
    "question", "answer", "example", "version", "quality", "review", "batch",
    "script", "language", "speech", "text", "sound", "music", "speaker",
    "microphone", "headphone", "headphones", "clip", "clips", "drive", "cloud",
    "notebook", "session", "browser", "window", "button", "page", "list", "table",
    "chart", "graph", "number", "date", "clock", "hour", "minute", "second",
    "budget", "price", "cost", "plan", "step", "phase", "mode", "status", "error",
    "warning", "success", "done", "failed", "live", "demo", "tool", "tools",
    "app", "apps", "user", "users", "client", "design", "build", "run", "fix",
    "clean", "smart", "fast", "simple", "clear", "full", "free", "local", "remote",
    "auto", "manual", "english", "finish", "machine", "search", "thought", "high",
    "light", "document", "presentation", "recording", "working", "via", "send",
}

_ENGLISH_SUFFIXES = (
    "ing", "tion", "sion", "ment", "ness", "ship", "able", "ible",
    "ful", "less", "ology", "ght",
)

_FRENCH_WORDS = {
    "bonjour", "bonsoir", "merci", "salut", "réunion", "problème", "vidéo",
    "caméra", "téléphone", "numéro", "système", "projet", "dossier", "fichier",
    "message", "voilà", "très", "avec", "pour", "dans", "mais", "donc",
}
_FRENCH_ACCENT_RE = re.compile(r"[éèêëàâùûîïôçœÉÈÊËÀÂÙÛÎÏÔÇŒ]")


@dataclass(frozen=True)
class Span:
    """A contiguous language-tagged text span."""

    text: str
    lang: str
    explicit: bool = False


def _is_darija_verb(word: str) -> bool:
    return bool(re.fullmatch(r"(?:ما?(?:كن|كي|كت|غادي|ن|ت|ي)?[ء-ي]{2,}ش)", word))


def _classify_arabic_clause(clause: str, default_lang: str) -> str:
    """Classify an Arabic-script clause as Amazigh (default_lang), Darija (ary), or MSA (ar)."""
    if any(ch in _AMAZIGH_ARABIC_SPECIAL_CHARS for ch in clause):
        return default_lang

    raw_words = re.findall(r"[\u0621-\u065F\u0670-\u06D3\u0640]+", clause)
    if not raw_words:
        return default_lang

    norm_words = [_norm_ar(w) for w in raw_words if _norm_ar(w)]
    amz_vocab = _amazigh_arabic_words()

    amz_hits = 0
    ary_hits = 0
    ar_hits = 0

    for w in norm_words:
        if w in amz_vocab:
            amz_hits += 2 if len(w) >= 3 else 1
        if w in _DARIJA_WORDS or _is_darija_verb(w):
            ary_hits += 2
        if w in _MSA_WORDS:
            ar_hits += 2
        elif re.fullmatch(r"(?:[وبفك]?ال|لل)[\u0621-\u064A]{3,}", w) and w not in amz_vocab:
            ar_hits += 1

    # Notice Rifian Arabic spelling often uses 'ث' heavily for feminine t-...-t
    if default_lang == "rif" and any(w.startswith("ث") and w.endswith(("ت", "ث")) and len(w) >= 4 for w in raw_words):
        amz_hits += 2

    if amz_hits > 0 and amz_hits >= ary_hits + ar_hits:
        return default_lang
    if ary_hits > 0 and ary_hits >= ar_hits:
        return "ary"
    if ar_hits > 0:
        return "ar"
    # Unrecognized Arabic-script text with definite article defaults to ary/ar rather than corrupting Arabic
    if any(re.fullmatch(r"(?:[وبفك]?ال|لل)[\u0621-\u064A]{2,}", w) for w in norm_words):
        return "ar"
    return default_lang


# Tokenize untagged text preserving every character (whitespace, punctuation, words, dates/times/currencies)
_TOKEN_RE = re.compile(
    r"[\u2D30-\u2D7F]+"                                   # Tifinagh word
    r"|[\u0621-\u065F\u0670-\u06D3\u0640]+"              # Arabic-script word
    r"|[$€£]?\d+(?:[.,:/-]\d+)*(?:[%٪$€£])?"             # Numbers / dates / times / currencies
    r"|[\u0660-\u0669\u06F0-\u06F9]+(?:[.,:/-][\u0660-\u0669\u06F0-\u06F9]+)*[%٪]?"
    r"|[A-Za-z\u00C0-\u02AF\u02B7\u02BC\u1E00-\u1EFF\u0300-\u036F\u03B5\u03B3\u0395\u03930-9]+(?:-[A-Za-z\u00C0-\u02AF\u02B7\u02BC\u1E00-\u1EFF0-9]+)*"
    r"|\s+"                                               # Whitespace
    r"|."                                                 # Any punctuation / symbol
)

_CLAUSE_BREAKS = set(".!?؟؛;\n,،")


def _classify_latin_word(
    word: str,
    default_lang: str,
    abbr_keys_upper: set[str],
    lexicon_words_lower: set[str],
) -> str:
    """Classify a Latin/alphanumeric token as default_lang, 'en', 'fr', or 'NEUTRAL'."""
    if _NUMERIC_TOKEN_RE.fullmatch(word) or _UNIT_TOKEN_RE.fullmatch(word):
        return "NEUTRAL"

    low = word.casefold()
    # Currency suffixes immediately relevant to numbers
    if word.upper() in {"DH", "MAD", "USD", "EUR", "GBP"}:
        return "NEUTRAL"

    # Known abbreviations inherit the context language (unless lowercase English word like 'pin')
    if word.upper() in abbr_keys_upper and (word.isupper() or word == "WiFi" or low in {"pdf", "usb", "api", "url", "html", "json", "tts", "asr", "gpu", "cpu", "gps", "sms", "vip", "wifi", "ircam", "oncf", "cnss"}):
        return "NEUTRAL"

    # Hyphenated code-switch like "n-share" or "d-meeting" where stem is English
    if "-" in word:
        parts = word.split("-")
        if any(p.casefold() in _ENGLISH_WORDS for p in parts if len(p) >= 3):
            return "en"

    # Explicit Amazigh cues always win
    if _AMAZIGH_LATIN_CHAR_RE.search(word):
        return default_lang
    if _ARABIZI_WORD_RE.search(word):
        return default_lang
    if _CLITIC_AMAZIGH_RE.fullmatch(word):
        return default_lang
    if low in _AMAZIGH_LATIN_WORDS:
        return default_lang
    if low in lexicon_words_lower:
        return default_lang

    # English cues
    if low in _ENGLISH_WORDS:
        return "en"
    if len(low) >= 5 and low.isascii() and low.isalpha() and low.endswith(_ENGLISH_SUFFIXES):
        return "en"

    # French cues
    if low in _FRENCH_WORDS or _FRENCH_ACCENT_RE.search(word):
        return "fr"

    return default_lang


def _route_untagged(
    text: str,
    default_lang: str,
    abbr_keys_upper: set[str],
    lexicon_words_lower: set[str],
    multiword_lexicon: list[str],
) -> list[Span]:
    if not text:
        return []

    tokens = _TOKEN_RE.findall(text)
    n = len(tokens)
    labels: list[str | None] = [None] * n

    # 1. Mark multi-word user lexicon entries (e.g., "Al Hoceima") as default_lang first
    if multiword_lexicon:
        joined_lower = text.casefold()
        for phrase in multiword_lexicon:
            if phrase in joined_lower:
                phrase_tokens = [t.casefold() for t in _TOKEN_RE.findall(phrase)]
                plen = len(phrase_tokens)
                for idx in range(n - plen + 1):
                    if [t.casefold() for t in tokens[idx : idx + plen]] == phrase_tokens:
                        for k in range(idx, idx + plen):
                            labels[k] = default_lang

    # 2. Group and classify Arabic-script clauses (split on major punctuation or Latin/Tifinagh words)
    i = 0
    while i < n:
        if labels[i] is not None:
            i += 1
            continue
        tok = tokens[i]
        if _ARABIC_LETTER_RE.search(tok):
            # Extend across an Arabic clause (Arabic words, whitespace, numbers/times/currencies)
            j = i + 1
            while j < n:
                t = tokens[j]
                if labels[j] is not None:
                    break
                if t in _CLAUSE_BREAKS:
                    break
                if _TIFINAGH_RE.search(t):
                    break
                if re.search(r"[A-Za-z]", t) and t.upper() not in {"DH", "MAD", "USD", "EUR", "GBP"}:
                    break
                j += 1
            # Trim trailing whitespace from clause classification so it stays neutral
            end = j
            while end > i and tokens[end - 1].isspace():
                end -= 1
            clause_str = "".join(tokens[i:end])
            clause_lang = _classify_arabic_clause(clause_str, default_lang)
            for k in range(i, end):
                if _ARABIC_LETTER_RE.search(tokens[k]) or _NUMERIC_TOKEN_RE.fullmatch(tokens[k]) or tokens[k].upper() in {"DH", "MAD", "USD", "EUR", "GBP"} or tokens[k].isspace():
                    labels[k] = clause_lang
                else:
                    labels[k] = "NEUTRAL"
            i = j
            continue

        if _TIFINAGH_RE.search(tok):
            labels[i] = default_lang
        elif tok.isspace() or all(not c.isalnum() for c in tok):
            labels[i] = "NEUTRAL"
        else:
            labels[i] = _classify_latin_word(tok, default_lang, abbr_keys_upper, lexicon_words_lower)
        i += 1

    # 3. Resolve NEUTRAL tokens from nearest non-neutral context within the clause
    for idx in range(n):
        if labels[idx] != "NEUTRAL":
            continue
        tok = tokens[idx]
        # Whitespace or punctuation attaches to left neighbor if present, else right neighbor
        left = None
        for l in range(idx - 1, -1, -1):
            if tokens[l] in _CLAUSE_BREAKS and not tok.isspace() and tok not in _CLAUSE_BREAKS:
                break
            if labels[l] not in (None, "NEUTRAL"):
                left = labels[l]
                break
        right = None
        for r in range(idx + 1, n):
            if tokens[r] in _CLAUSE_BREAKS and not tok.isspace() and tok not in _CLAUSE_BREAKS:
                break
            if labels[r] not in (None, "NEUTRAL"):
                right = labels[r]
                break

        if tok in _CLAUSE_BREAKS:
            labels[idx] = left or right or default_lang
        elif tok.isspace():
            labels[idx] = left if left == right else (left or right or default_lang)
        elif left and right and left == right:
            labels[idx] = left
        else:
            labels[idx] = left or right or default_lang

    # 4. Merge adjacent tokens with identical language into clean Spans
    spans: list[Span] = []
    for tok, lang in zip(tokens, labels):
        lang = lang or default_lang
        if spans and spans[-1].lang == lang and not spans[-1].explicit:
            spans[-1] = Span(text=spans[-1].text + tok, lang=lang, explicit=False)
        else:
            spans.append(Span(text=tok, lang=lang, explicit=False))
    return spans


def route_spans(
    text: str,
    default_lang: str = "rif",
    lexicon: dict | None = None,
) -> list[Span]:
    """Segment text into typed language spans (supporting explicit tags and automatic routing)."""
    if default_lang not in AMAZIGH_LANGS:
        raise ValueError(f"default_lang must be one of {AMAZIGH_LANGS}, got {default_lang!r}")
    if not text:
        return []

    lex = lexicon if lexicon is not None else load_lexicon()
    entries = {**lex.get("global", {}), **lex.get(default_lang, {})}
    lexicon_words_lower = {k.casefold() for k in entries if " " not in k.strip()}
    multiword_lexicon = sorted(
        (k.casefold() for k in entries if " " in k.strip()),
        key=len,
        reverse=True,
    )
    abbr_keys_upper = {k.upper() for k in load_abbreviations()}

    spans: list[Span] = []
    pos = 0
    for match in _TAG_RE.finditer(text):
        if match.start() > pos:
            spans.extend(
                _route_untagged(
                    text[pos : match.start()],
                    default_lang,
                    abbr_keys_upper,
                    lexicon_words_lower,
                    multiword_lexicon,
                )
            )
        tag_lang = match.group(1).lower()
        inner = match.group(2)
        if inner:
            spans.append(Span(text=inner, lang=tag_lang, explicit=True))
        pos = match.end()

    if pos < len(text):
        spans.extend(
            _route_untagged(
                text[pos:],
                default_lang,
                abbr_keys_upper,
                lexicon_words_lower,
                multiword_lexicon,
            )
        )

    return spans


_ARABIC_PUNCT_TO_LATIN = str.maketrans({"،": ",", "؟": "?", "؛": ";"})


def process_span(
    span: Span,
    *,
    lexicon: dict | None = None,
    preserve_spirants: bool = False,
    extra_abbreviations: dict | None = None,
) -> str:
    """Process one language span according to the Golden Rule."""
    text = span.text
    if not text or text.isspace():
        return text

    if span.lang in AMAZIGH_LANGS:
        had_arabic_or_tif = bool(_ARABIC_LETTER_RE.search(text) or _TIFINAGH_RE.search(text))
        out = expand_abbreviations(text, lang=span.lang, extra=extra_abbreviations)
        out = apply_lexicon(out, dialect=span.lang, lexicon=lexicon)
        out = to_unified_latin(out, dialect=span.lang, preserve_spirants=preserve_spirants)
        if had_arabic_or_tif:
            out = out.translate(_ARABIC_PUNCT_TO_LATIN)
        out = verbalize_numbers(out, lang=span.lang)
        return out

    # Non-Amazigh span (ary, ar, en, fr): Golden Rule keeps native script/letters intact
    num_lang = "en" if span.lang == "fr" else span.lang
    out = expand_abbreviations(text, lang=num_lang, extra=extra_abbreviations)
    out = verbalize_numbers(out, lang=num_lang)
    return out


def process_text(
    text: str,
    default_lang: str = "rif",
    *,
    lexicon: dict | None = None,
    lexicon_path: str | Path | None = None,
    preserve_spirants: bool = False,
    extra_abbreviations: dict | None = None,
) -> str:
    """Run the full Tamount Language Engine pipeline on mixed-script / multilingual text."""
    if not text or not text.strip():
        return ""
    active_lexicon = lexicon if lexicon is not None else load_lexicon(lexicon_path)
    spans = route_spans(text, default_lang=default_lang, lexicon=active_lexicon)
    rendered = "".join(
        process_span(
            span,
            lexicon=active_lexicon,
            preserve_spirants=preserve_spirants,
            extra_abbreviations=extra_abbreviations,
        )
        for span in spans
    )
    # Strip any accidental stray language tags & tidy whitespace without hurting punctuation
    rendered = re.sub(r"\[/?(?:rif|shi|tzm|ary|ar|en|fr)\]", "", rendered, flags=re.IGNORECASE)
    rendered = unicodedata.normalize("NFC", rendered)
    rendered = re.sub(r"[ \t]{2,}", " ", rendered)
    rendered = re.sub(r" ([.,!?;:،؟؛])", r"\1", rendered)
    return rendered.strip()

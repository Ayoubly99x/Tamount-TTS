"""Verbalize numbers, years, times, dates, percentages, and currencies by language."""

import re

SUPPORTED_LANGS = ("rif", "shi", "tzm", "ary", "ar", "en")

_DIGIT_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# --- English tables ---
_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
_EN_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
]

# --- Rifian (Tarifit) tables ---
_RIF_ONES = [
    "ṣifer", "ijjen", "tnayen", "tlata", "rebɛa", "xemsa", "setta", "sebɛa", "tmenya", "tesɛa",
    "ɛecra", "ḥdaɛc", "tnaɛc", "tletṭaɛc", "rbeɛṭaɛc", "xemsṭaɛc",
    "seṭṭaɛc", "sbeɛṭaɛc", "tmenṭaɛc", "tesɛaṭaɛc",
]
_RIF_TENS = [
    "", "ɛecra", "ɛecrin", "tlatin", "rebɛin", "xemsin", "settin", "sebɛin", "tmanin", "tesɛin",
]
_RIF_HUNDREDS = [
    "", "mya", "mitayen", "teltmya", "rebɛmya", "xemsmya",
    "settmya", "sebɛmya", "tmenmya", "tesɛmya",
]
_RIF_THOUSANDS_PL = {
    3: "teltalaf", 4: "rebɛalaf", 5: "xemsalaf", 6: "settalaf",
    7: "sebɛalaf", 8: "tmenalaf", 9: "tesɛalaf", 10: "ɛecralaf",
}

# --- Tashelhit / Central Atlas Amazigh (shi / tzm) tables ---
_AMZ_ONES = [
    "walu", "yan", "sin", "kraḍ", "kkuẓ", "semmus", "sḍis", "sa", "tam", "tẓa",
]
_AMZ_TENS = [
    "", "mraw", "simraw", "kramraw", "kkumraw", "semmumraw",
    "sḍimraw", "samraw", "tammraw", "tẓamraw",
]
_AMZ_HUNDREDS = [
    "", "tmaḍi", "snat tmaḍ", "kraḍt tmaḍ", "kkuẓt tmaḍ", "semmust tmaḍ",
    "sḍist tmaḍ", "sat tmaḍ", "tamt tmaḍ", "tẓat tmaḍ",
]

# --- Moroccan Darija (ary) tables ---
_ARY_ONES = [
    "صفر", "واحد", "جوج", "تلاتة", "ربعة", "خمسة", "ستة", "سبعة", "تمنية", "تسعود",
    "عشرة", "حداش", "طناش", "تلطاش", "ربعطاش", "خمسطاش",
    "سطاش", "سبعطاش", "تمنطاش", "تسعطاش",
]
_ARY_TENS = [
    "", "عشرة", "عشرين", "تلاتين", "ربعين", "خمسين", "ستين", "سبعين", "تمانين", "تسعين",
]
_ARY_HUNDREDS = [
    "", "مية", "مياتين", "تلتمية", "ربعمية", "خمسمية",
    "ستمية", "سبعمية", "تمنمية", "تسعمية",
]
_ARY_THOUSANDS_PL = {
    3: "تلتالاف", 4: "ربعالاف", 5: "خمسالاف", 6: "ستالاف",
    7: "سبعالاف", 8: "تمنالاف", 9: "تسعالاف", 10: "عشرالاف",
}

# --- MSA (ar) tables ---
_AR_ONES = [
    "صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة",
    "عشرة", "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر",
    "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر",
]
_AR_TENS = [
    "", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون",
]
_AR_HUNDREDS = [
    "", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة",
    "ستمائة", "سبعمائة", "ثمانمائة", "تسعمائة",
]
_AR_ORDINALS_HOUR = {
    0: "الثانية عشرة",
    1: "الواحدة",
    2: "الثانية",
    3: "الثالثة",
    4: "الرابعة",
    5: "الخامسة",
    6: "السادسة",
    7: "السابعة",
    8: "الثامنة",
    9: "التاسعة",
    10: "العاشرة",
    11: "الحادية عشرة",
    12: "الثانية عشرة",
}

_ARY_HOURS = {
    0: "طناش", 1: "الوحدا", 2: "الجوج", 3: "التلاتة", 4: "الربعة", 5: "الخمسة",
    6: "الستة", 7: "السبعة", 8: "التمنية", 9: "التسعود", 10: "العشرة",
    11: "الحداش", 12: "الطناش",
}

_MONTHS = {
    "rif": [
        "", "yennayer", "febrayer", "mares", "ibrir", "mayyu", "yunyu",
        "yulyuz", "ɣuct", "cutanbir", "kṭuber", "nuwanbir", "dujanbir",
    ],
    "shi": [
        "", "innayr", "bṛayṛ", "maṛṣ", "ibrir", "mayyu", "yunyu",
        "yulyuz", "ɣuct", "cutanbir", "kṭubr", "nuwanbir", "dujanbir",
    ],
    "tzm": [
        "", "yennayer", "bṛayer", "maṛṣ", "ibrir", "mayyu", "yunyu",
        "yulyuz", "ɣuct", "cutanbir", "kṭuber", "nuwanbir", "dujanbir",
    ],
    "ary": [
        "", "يناير", "فبراير", "مارس", "أبريل", "ماي", "يونيو",
        "يوليوز", "غشت", "شتنبر", "أكتوبر", "نونبر", "دجنبر",
    ],
    "ar": [
        "", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
        "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
    ],
    "en": [
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ],
}

_CURRENCIES = {
    "DH": {"rif": "derhem", "shi": "derhem", "tzm": "derhem", "ary": "درهم", "ar": "درهم", "en": "dirhams"},
    "MAD": {"rif": "derhem", "shi": "derhem", "tzm": "derhem", "ary": "درهم", "ar": "درهم", "en": "dirhams"},
    "USD": {"rif": "dular", "shi": "dular", "tzm": "dular", "ary": "دولار", "ar": "دولار", "en": "dollars"},
    "$": {"rif": "dular", "shi": "dular", "tzm": "dular", "ary": "دولار", "ar": "دولار", "en": "dollars"},
    "EUR": {"rif": "uru", "shi": "uru", "tzm": "uru", "ary": "أورو", "ar": "أورو", "en": "euros"},
    "€": {"rif": "uru", "shi": "uru", "tzm": "uru", "ary": "أورو", "ar": "أورو", "en": "euros"},
    "GBP": {"rif": "juneyh", "shi": "juneyh", "tzm": "juneyh", "ary": "جنيه", "ar": "جنيه إسترليني", "en": "pounds"},
    "£": {"rif": "juneyh", "shi": "juneyh", "tzm": "juneyh", "ary": "جنيه", "ar": "جنيه إسترليني", "en": "pounds"},
    "درهم": {"rif": "derhem", "shi": "derhem", "tzm": "derhem", "ary": "درهم", "ar": "درهم", "en": "dirhams"},
    "دراهم": {"rif": "derhem", "shi": "derhem", "tzm": "derhem", "ary": "درهم", "ar": "درهم", "en": "dirhams"},
    "دولار": {"rif": "dular", "shi": "dular", "tzm": "dular", "ary": "دولار", "ar": "دولار", "en": "dollars"},
    "أورو": {"rif": "uru", "shi": "uru", "tzm": "uru", "ary": "أورو", "ar": "أورو", "en": "euros"},
    "يورو": {"rif": "uru", "shi": "uru", "tzm": "uru", "ary": "أورو", "ar": "يورو", "en": "euros"},
}

_NEGATIVE_PREFIX = {
    "rif": "naqiṣ",
    "shi": "naqiṣ",
    "tzm": "naqiṣ",
    "ary": "ناقص",
    "ar": "ناقص",
    "en": "minus",
}


def _check_lang(lang: str) -> str:
    if lang not in SUPPORTED_LANGS:
        raise ValueError(f"Unsupported language {lang!r}; expected one of {SUPPORTED_LANGS}")
    return lang


def _en_under_1000(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(_EN_ONES[n // 100] + " hundred")
        n %= 100
    if n >= 20:
        tens = _EN_TENS[n // 10]
        rem = n % 10
        parts.append(f"{tens}-{_EN_ONES[rem]}" if rem else tens)
    elif n > 0:
        parts.append(_EN_ONES[n])
    return " ".join(parts)


def _rif_under_1000(n: int) -> str:
    parts = []
    h = n // 100
    if h:
        parts.append(_RIF_HUNDREDS[h])
    rem = n % 100
    if rem:
        if rem < 20:
            parts.append(_RIF_ONES[rem])
        else:
            ones = rem % 10
            tens = _RIF_TENS[rem // 10]
            if ones == 1:
                parts.append("waḥed u " + tens)
            elif ones:
                parts.append(f"{_RIF_ONES[ones]} u {tens}")
            else:
                parts.append(tens)
    return " u ".join(parts)


def _amz_under_1000(n: int, lang: str) -> str:
    ones_tbl = list(_AMZ_ONES)
    if lang == "tzm":
        ones_tbl[1] = "yun"
    parts = []
    h = n // 100
    if h:
        parts.append(_AMZ_HUNDREDS[h])
    rem = n % 100
    if rem:
        if rem < 10:
            parts.append(ones_tbl[rem])
        else:
            tens = _AMZ_TENS[rem // 10]
            ones = rem % 10
            if ones:
                parts.append(f"{tens} d {ones_tbl[ones]}")
            else:
                parts.append(tens)
    return " d ".join(parts)


def _ary_under_1000(n: int) -> str:
    parts = []
    h = n // 100
    if h:
        parts.append(_ARY_HUNDREDS[h])
    rem = n % 100
    if rem:
        if rem < 20:
            parts.append(_ARY_ONES[rem])
        else:
            ones = rem % 10
            tens = _ARY_TENS[rem // 10]
            if ones == 2:
                parts.append("تنين و" + tens)
            elif ones:
                parts.append(f"{_ARY_ONES[ones]} و{tens}")
            else:
                parts.append(tens)
    return " و".join(parts)


def _ar_under_1000(n: int) -> str:
    parts = []
    h = n // 100
    if h:
        parts.append(_AR_HUNDREDS[h])
    rem = n % 100
    if rem:
        if rem < 20:
            parts.append(_AR_ONES[rem])
        else:
            ones = rem % 10
            tens = _AR_TENS[rem // 10]
            if ones:
                parts.append(f"{_AR_ONES[ones]} و{tens}")
            else:
                parts.append(tens)
    return " و".join(parts)


def number_to_words(n: int, lang: str = "rif") -> str:
    """Convert an integer (0..999,999,999 or negative) into spoken words for lang."""
    _check_lang(lang)
    n = int(n)
    if n < 0:
        return f"{_NEGATIVE_PREFIX[lang]} {number_to_words(-n, lang)}"
    if n > 999_999_999:
        # Fallback group-by-group so no digit ever remains
        return " ".join(number_to_words(int(ch), lang) for ch in str(n))
    if n == 0:
        return {
            "rif": "ṣifer", "shi": "walu", "tzm": "walu",
            "ary": "صفر", "ar": "صفر", "en": "zero",
        }[lang]

    if lang == "en":
        parts = []
        millions, rem = divmod(n, 1_000_000)
        thousands, rem = divmod(rem, 1000)
        if millions:
            parts.append(_en_under_1000(millions) + " million")
        if thousands:
            parts.append(_en_under_1000(thousands) + " thousand")
        if rem:
            parts.append(_en_under_1000(rem))
        return " ".join(parts)

    if lang == "rif":
        parts = []
        millions, rem = divmod(n, 1_000_000)
        thousands, rem = divmod(rem, 1000)
        if millions == 1:
            parts.append("melyun")
        elif millions == 2:
            parts.append("melyunayen")
        elif 3 <= millions <= 10:
            parts.append(_RIF_ONES[millions] + " melayen")
        elif millions > 10:
            parts.append(number_to_words(millions, "rif") + " melyun")
        if thousands == 1:
            parts.append("alef")
        elif thousands == 2:
            parts.append("alfayen")
        elif 3 <= thousands <= 10:
            parts.append(_RIF_THOUSANDS_PL[thousands])
        elif thousands > 10:
            parts.append(_rif_under_1000(thousands) + " alef")
        if rem:
            parts.append(_rif_under_1000(rem))
        return " u ".join(parts)

    if lang in ("shi", "tzm"):
        parts = []
        millions, rem = divmod(n, 1_000_000)
        thousands, rem = divmod(rem, 1000)
        if millions == 1:
            parts.append("melyun")
        elif millions > 1:
            parts.append(_amz_under_1000(millions, lang) + " n melyun")
        if thousands == 1:
            parts.append("afḍ")
        elif thousands > 1:
            parts.append(_amz_under_1000(thousands, lang) + " n yifḍen")
        if rem:
            parts.append(_amz_under_1000(rem, lang))
        return " d ".join(parts)

    if lang == "ary":
        parts = []
        millions, rem = divmod(n, 1_000_000)
        thousands, rem = divmod(rem, 1000)
        if millions == 1:
            parts.append("مليون")
        elif millions == 2:
            parts.append("مليونين")
        elif 3 <= millions <= 10:
            parts.append(_ARY_ONES[millions] + " ملاين")
        elif millions > 10:
            parts.append(number_to_words(millions, "ary") + " مليون")
        if thousands == 1:
            parts.append("ألف")
        elif thousands == 2:
            parts.append("ألفين")
        elif 3 <= thousands <= 10:
            parts.append(_ARY_THOUSANDS_PL[thousands])
        elif thousands > 10:
            parts.append(_ary_under_1000(thousands) + " ألف")
        if rem:
            parts.append(_ary_under_1000(rem))
        return " و".join(parts)

    # lang == "ar"
    parts = []
    millions, rem = divmod(n, 1_000_000)
    thousands, rem = divmod(rem, 1000)
    if millions == 1:
        parts.append("مليون")
    elif millions == 2:
        parts.append("مليونان")
    elif 3 <= millions <= 10:
        parts.append(_AR_ONES[millions] + " ملايين")
    elif millions > 10:
        parts.append(number_to_words(millions, "ar") + " مليون")
    if thousands == 1:
        parts.append("ألف")
    elif thousands == 2:
        parts.append("ألفان")
    elif 3 <= thousands <= 10:
        parts.append(_AR_ONES[thousands] + " آلاف")
    elif thousands > 10:
        parts.append(_ar_under_1000(thousands) + " ألف")
    if rem:
        parts.append(_ar_under_1000(rem))
    return " و".join(parts)


def year_to_words(year: int, lang: str = "rif") -> str:
    """Convert a calendar year (1000..2099) into spoken words for lang."""
    _check_lang(lang)
    year = int(year)
    if not 1000 <= year <= 2099:
        return number_to_words(year, lang)
    if lang == "en":
        century, tail = divmod(year, 100)
        if 2000 <= year <= 2009:
            return number_to_words(year, "en")
        if tail == 0:
            return f"{_en_under_1000(century)} hundred"
        if tail < 10:
            return f"{_en_under_1000(century)} oh {_EN_ONES[tail]}"
        return f"{_en_under_1000(century)} {_en_under_1000(tail)}"
    return number_to_words(year, lang)


def time_to_words(hour: int, minute: int, lang: str = "rif") -> str:
    """Convert hour:minute time expression into spoken words for lang."""
    _check_lang(lang)
    hour = int(hour) % 24
    minute = int(minute)
    if not 0 <= minute < 60:
        raise ValueError(f"Invalid minute {minute}")

    h12 = hour % 12 or 12
    if lang == "rif":
        h_word = "waḥda" if h12 == 1 else number_to_words(h12, "rif")
        if minute == 0:
            return h_word
        if minute == 15:
            return f"{h_word} u rbeɛ"
        if minute == 30:
            return f"{h_word} u neṣṣ"
        if minute == 45:
            nxt = (h12 % 12) + 1
            nxt_word = "waḥda" if nxt == 1 else number_to_words(nxt, "rif")
            return f"{nxt_word} qell rbeɛ"
        return f"{h_word} u {number_to_words(minute, 'rif')}"

    if lang in ("shi", "tzm"):
        h_word = number_to_words(h12, lang)
        if minute == 0:
            return h_word
        if minute == 15:
            return f"{h_word} d urbeɛ"
        if minute == 30:
            return f"{h_word} d uzgen"
        return f"{h_word} d {number_to_words(minute, lang)}"

    if lang == "ary":
        h_word = _ARY_HOURS[h12]
        if minute == 0:
            return f"{h_word} نيشان"
        if minute == 15:
            return f"{h_word} وربع"
        if minute == 30:
            return f"{h_word} ونص"
        if minute == 45:
            nxt = (h12 % 12) + 1
            return f"{_ARY_HOURS[nxt]} قل ربع"
        return f"{h_word} و{number_to_words(minute, 'ary')}"

    if lang == "ar":
        h_word = _AR_ORDINALS_HOUR[h12]
        if minute == 0:
            return f"{h_word} تماما"
        if minute == 15:
            return f"{h_word} والربع"
        if minute == 30:
            return f"{h_word} والنصف"
        return f"{h_word} و{number_to_words(minute, 'ar')} دقيقة"

    # lang == "en"
    h_word = _en_under_1000(h12)
    if minute == 0:
        return f"{h_word} o'clock"
    if minute < 10:
        return f"{h_word} oh {_EN_ONES[minute]}"
    return f"{h_word} {_en_under_1000(minute)}"


def date_to_words(day: int, month: int, year: int, lang: str = "rif") -> str:
    """Convert day, month, year into spoken date expression for lang."""
    _check_lang(lang)
    day, month, year = int(day), int(month), int(year)
    if not 1 <= month <= 12:
        raise ValueError(f"Invalid month {month}")
    if not 1 <= day <= 31:
        raise ValueError(f"Invalid day {day}")
    m_name = _MONTHS[lang][month]
    d_word = number_to_words(day, lang)
    y_word = year_to_words(year, lang)
    if lang == "en":
        return f"{m_name} {d_word}, {y_word}"
    if lang in ("ar", "ary"):
        return f"{d_word} {m_name} {y_word}"
    return f"{d_word} {m_name} {y_word}"


_DATE_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DATE_DMY_RE = re.compile(r"(?<!\d)(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?!\d)")
_TIME_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")
_PERCENT_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*[%٪]")
_CUR_PREFIX_RE = re.compile(r"([$€£])\s*(\d+(?:[.,]\d+)?)")
_CUR_SUFFIX_RE = re.compile(
    r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:(DH|MAD|USD|EUR|GBP|درهم|دراهم|دولار|أورو|يورو)\b|([$€£]))",
    re.IGNORECASE,
)
_GROUPED_INT_RE = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3})+(?!\d)")
_DECIMAL_RE = re.compile(r"(?<!\d)(\d+)[.,](\d+)(?!\d)")
_UNIT_LOOKAHEAD = (
    r"(?!\s*(?:DH|MAD|USD|EUR|GBP|km|m|cm|mm|kg|g|mg|ml|l|s|ms|hz|khz|mhz|kb|mb|gb|tb|px|fps|wpm|"
    r"درهم|دراهم|دولار|أورو|يورو|كيلومتر|متر|سنتيم|غرام|كيلو|لتر|ثانية|دقيقة|ساعة|ريال)\b)"
)
_YEAR_RE = re.compile(
    r"(?<![\d$€£#.])\b(1[89]\d{2}|20\d{2})\b" + _UNIT_LOOKAHEAD + r"(?!\s*[%٪])",
    re.IGNORECASE,
)
_NEG_INT_RE = re.compile(r"(?:^|(?<=\s))-(\d+)\b")
_INT_RE = re.compile(r"\d+")


def _decimal_words(whole_str: str, frac_str: str, lang: str) -> str:
    sep = {
        "rif": "faṣila", "shi": "faṣila", "tzm": "faṣila",
        "ary": "فاصيلا", "ar": "فاصلة", "en": "point",
    }[lang]
    w = number_to_words(int(whole_str), lang)
    f = " ".join(number_to_words(int(d), lang) for d in frac_str)
    return f"{w} {sep} {f}"


def _number_or_decimal(raw: str, lang: str) -> str:
    if "." in raw or "," in raw:
        whole, frac = re.split(r"[.,]", raw, maxsplit=1)
        return _decimal_words(whole, frac, lang)
    return number_to_words(int(raw), lang)


def verbalize_numbers(text: str, lang: str = "rif") -> str:
    """Convert dates, times, percentages, currencies, decimals, standalone years (1800..2099), and integers to words."""
    _check_lang(lang)
    result = text.translate(_DIGIT_TRANS)

    def sub_iso_date(m: re.Match) -> str:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return date_to_words(d, mo, y, lang)
        return m.group(0)

    def sub_dmy_date(m: re.Match) -> str:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= b <= 12 and 1 <= a <= 31:
            return date_to_words(a, b, y, lang)
        if 1 <= a <= 12 and 1 <= b <= 31:
            return date_to_words(b, a, y, lang)
        return m.group(0)

    # 1. Dates
    result = _DATE_ISO_RE.sub(sub_iso_date, result)
    result = _DATE_DMY_RE.sub(sub_dmy_date, result)

    # 2. Times
    result = _TIME_RE.sub(lambda m: time_to_words(int(m.group(1)), int(m.group(2)), lang), result)

    # 3. Percentages
    pct_word = {
        "rif": "f lmya", "shi": "g tmaḍi", "tzm": "g tmaḍi",
        "ary": "فالمية", "ar": "في المائة", "en": "percent",
    }[lang]
    result = _PERCENT_RE.sub(lambda m: f"{_number_or_decimal(m.group(1), lang)} {pct_word}", result)

    # 4. Currencies
    result = _CUR_PREFIX_RE.sub(
        lambda m: f"{_number_or_decimal(m.group(2), lang)} {_CURRENCIES[m.group(1)][lang]}",
        result,
    )
    def sub_cur_suffix(m: re.Match) -> str:
        unit = m.group(2) or m.group(3)
        key = unit.upper() if unit.isascii() else unit
        return f"{_number_or_decimal(m.group(1), lang)} {_CURRENCIES[key][lang]}"

    result = _CUR_SUFFIX_RE.sub(sub_cur_suffix, result)

    # 5. Grouped integers (e.g., 1,500 or 1,832) -> convert directly as integers
    result = _GROUPED_INT_RE.sub(
        lambda m: number_to_words(int(m.group(0).replace(",", "")), lang),
        result,
    )

    # 6. Decimals
    result = _DECIMAL_RE.sub(lambda m: _decimal_words(m.group(1), m.group(2), lang), result)

    # 7. Standalone years strictly in 1800..2099
    result = _YEAR_RE.sub(lambda m: year_to_words(int(m.group(1)), lang), result)

    # 8. Negative & positive integers (separate attached letters cleanly, e.g. mp3 -> mp three)
    result = _NEG_INT_RE.sub(lambda m: number_to_words(-int(m.group(1)), lang), result)

    def sub_int(m: re.Match) -> str:
        word = number_to_words(int(m.group(0)), lang)
        start, end = m.span()
        prefix = " " if start > 0 and result[start - 1].isalpha() else ""
        suffix = " " if end < len(result) and result[end].isalpha() else ""
        return f"{prefix}{word}{suffix}"

    result = _INT_RE.sub(sub_int, result)

    # 9. Guarantee zero remaining Unicode digits (e.g., superscripts ²/³)
    if any(c.isdigit() for c in result):
        cleaned = []
        for ch in result:
            if ch.isdigit():
                cleaned.append(" " + number_to_words(int(ch), lang) + " ")
            else:
                cleaned.append(ch)
        result = " ".join("".join(cleaned).split())

    return result

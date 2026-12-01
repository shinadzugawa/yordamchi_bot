"""
smart_parser.py  -  matndan SUMMA va KATEGORIYA ajratadi.

Tushunadi:
    5000 | 5 000 | 150.000 | 1,5 mln | 5k | 5 ming | 20 ming so'm
    besh ming | yigirma besh ming | ikki yuz ellik ming | bir yarim million
    Kirill:  5 минг | беш минг | ўттиz беш минг | 100 тыс | 2 млн
    Aralash: "taksiga 5 ming sarfladim", "такси 5 минг ва овқат 20 минг"

Tashqi kutubxona kerak emas.
"""
import re

MIN_AMOUNT = 100  # bundan kichik "summa" e'tiborga olinmaydi ("bir marta", "5 ta" kabi so'zlar uchun)

# ------------------------------------------------------------------
#  Kirill -> Lotin
# ------------------------------------------------------------------
_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ь": "", "ы": "i", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}


def normalize(text: str) -> str:
    """Kichik harf, Kirill -> Lotin, apostroflarsiz."""
    t = text.lower()
    t = "".join(_CYR.get(ch, ch) for ch in t)
    for a in ("ʻ", "ʼ", "’", "‘", "`", "´", "'"):
        t = t.replace(a, "")
    return t


# ------------------------------------------------------------------
#  Sonlar
# ------------------------------------------------------------------
_WORDS = {
    "bir": 1, "ikki": 2, "uch": 3, "tort": 4, "besh": 5, "olti": 6,
    "yetti": 7, "etti": 7, "sakkiz": 8, "toqqiz": 9, "on": 10,
    "yigirma": 20, "ottiz": 30, "qirq": 40, "ellik": 50, "oltmish": 60,
    "yetmish": 70, "etmish": 70, "sakson": 80, "toqson": 90, "yuz": 100,
}

_GROUP = re.compile(r"(?<!\d)(\d{1,3})((?:[ \u00a0]\d{3})+)(?!\d)")


def _num(tok: str):
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", tok):      # 150.000 / 1,500,000
        return float(re.sub(r"[.,]", "", tok))
    if re.fullmatch(r"\d+[.,]\d+", tok):                  # 1,5 / 2.5
        return float(tok.replace(",", "."))
    if tok.isdigit():
        return float(tok)
    return None                                           # 30.11.2026 kabilar


def _classify(tok: str):
    if tok[0].isdigit():
        v = _num(tok)
        return ("num", v) if v is not None else None
    if tok in _WORDS:
        return ("word", _WORDS[tok])
    if tok == "yarim":
        return ("half", 0.5)
    if tok == "k":
        return ("k", 1000)
    if tok.startswith(("milliard", "mlrd")):
        return ("mult", 1e9)
    if tok.startswith(("million", "mln")) or tok == "mil":
        return ("mult", 1e6)
    if tok.startswith("ming") or tok == "tis" or tok.startswith("tisyach"):
        return ("mult", 1e3)
    return None


def _runs(tokens):
    runs, cur = [], []
    for tok in tokens:
        c = _classify(tok)
        if c is None:
            if cur:
                runs.append(cur)
                cur = []
            continue
        kind = c[0]
        if kind == "k" and not cur:
            continue
        if kind == "num" and cur and cur[-1][0] == "num":
            runs.append(cur)
            cur = []
        cur.append(c)
    if cur:
        runs.append(cur)
    return runs


def _eval(run) -> int:
    total = cur = 0.0
    for kind, val in run:
        if kind == "num":
            cur += val
        elif kind == "word":
            if val == 100:
                cur = (cur or 1) * 100
            else:
                cur += val
        elif kind == "half":
            cur += 0.5
        elif kind == "k":
            cur *= 1000
        elif kind == "mult":
            total += (cur or 1) * val
            cur = 0.0
    return int(round(total + cur))


def extract_amount(text: str):
    """Matndagi birinchi haqiqiy summani qaytaradi (so'mda) yoki None."""
    t = normalize(text)
    t = _GROUP.sub(lambda m: m.group(1) + re.sub(r"[ \u00a0]", "", m.group(2)), t)
    tokens = re.findall(r"\d+(?:[.,]\d+)*|[a-z]+", t)
    for run in _runs(tokens):
        v = _eval(run)
        if v >= MIN_AMOUNT:
            return v
    return None


# ------------------------------------------------------------------
#  Kategoriya
# ------------------------------------------------------------------
_CATS = [
    ("Transport", ("taksi", "yandex", "avtobus", "metro", "benzin", "yoqilgi",
                   "propan", "metan", "mashina", "avto", "parkovka",
                   "marshrutka", "poyezd")),
    ("Oziq-ovqat", ("ovqat", "oziq", "non", "gosht", "bozor", "market",
                    "restoran", "kafe", "choy", "osh", "lagmon", "shashlik",
                    "tushlik", "nonushta", "kechki", "meva", "sabzavot",
                    "korzinka", "makro", "kofe", "burger", "pitsa",
                    "fastfud", "ichimlik")),
    ("Kommunal/Aloqa", ("svet", "elektr", "gaz", "suv", "internet", "kommunal",
                        "telefon", "tarif", "wifi", "uzmobile", "beeline",
                        "ucell", "mobiuz", "humans")),
    ("Salomatlik", ("dori", "apteka", "shifokor", "doktor", "doctor", "vrach",
                    "kasal", "analiz", "tish", "klinika", "shifoxona")),
    ("Kiyim", ("kiyim", "krossovka", "kurtka", "shim", "koylak", "poyabzal",
               "oyoq", "kostyum")),
    ("Ta'lim", ("kurs", "kitob", "oqish", "dars", "repetitor", "ielts",
                "imtihon", "daftar")),
    ("Ko'ngilochar", ("kino", "oyin", "konsert", "sayohat", "klub",
                      "playstation", "teatr")),
    ("Uy-ro'zg'or", ("ijara", "remont", "mebel", "uy", "maishiy",
                     "tozalash", "sovun")),
    ("Sovg'a", ("sovga", "tugilgan", "gul", "tabrik")),
]
DEFAULT_CATEGORY = "Boshqa"


def detect_category(text: str) -> str:
    tokens = re.findall(r"[a-z]+", normalize(text))
    for tok in tokens:
        for cat, keys in _CATS:
            if tok.startswith(keys):
                return cat
    return DEFAULT_CATEGORY


# ------------------------------------------------------------------
#  Kirim yoki harajat?
# ------------------------------------------------------------------
_INCOME = ("tushdi", "maosh", "oyli", "daromad", "kirim", "foyda", "avans",
           "premiya", "bonus", "zarplat", "doxod", "prishl")


def detect_kind(text: str) -> str:
    """'kirim' (daromad) yoki 'harajat'. Aniqlanmasa - harajat."""
    for tok in re.findall(r"[a-z]+", normalize(text)):
        if tok.startswith(_INCOME):
            return "kirim"
    return "harajat"


# ------------------------------------------------------------------
#  Izohni tozalash (summa so'zlarini olib tashlaydi)
# ------------------------------------------------------------------
_CURRENCY = {"som", "sum", "somga", "sumga", "uzs"}


def _is_amountish(tok: str) -> bool:
    n = normalize(tok).strip(".,;:!?")
    if not n:
        return True
    if re.fullmatch(r"\d[\d.,]*", n) or re.fullmatch(r"\d+k", n):
        return True
    if n in _CURRENCY:
        return True
    return _classify(n) is not None


def clean_note(text: str) -> str:
    """'taksiga 5 ming sarfladim' -> 'taksiga sarfladim'; '50000 tushlik' -> 'tushlik'."""
    toks = text.split()
    flags = [_is_amountish(t) for t in toks]
    i = 0
    while i < len(toks):
        if flags[i]:
            j = i
            while j < len(toks) and flags[j]:
                j += 1
            if extract_amount(" ".join(toks[i:j])) is not None:
                del toks[i:j]
                break
            i = j
        else:
            i += 1
    return " ".join(toks).strip(" ,;:-")


# ------------------------------------------------------------------
#  Asosiy funksiyalar
# ------------------------------------------------------------------
_SPLIT = re.compile(
    r"\s*(?:[;\n]+|,\s+|\s+(?:va|hamda|yana|ва|ҳамда|яна|и)\s+)\s*",
    re.IGNORECASE,
)


def parse_segment(text: str):
    amount = extract_amount(text)
    if amount is None:
        return None
    return {
        "amount": amount,
        "category": detect_category(text),
        "note": clean_note(text) or "-",
    }


def parse_expenses(text: str):
    """
    "taksi 5 ming va ovqat 20 ming" ->
        [{'amount': 5000, 'category': 'Transport', 'note': 'taksi'},
         {'amount': 20000, 'category': 'Oziq-ovqat', 'note': 'ovqat'}]
    Bitta summa bo'lsa butun matn bitta yozuv bo'ladi ("50000, tushlik" -> 50000 / tushlik).
    Summa topilmasa bo'sh ro'yxat.
    """
    text = text.strip()
    found = [p for p in (parse_segment(s) for s in _SPLIT.split(text) if s) if p]
    if len(found) > 1:
        return found
    whole = parse_segment(text)
    return [whole] if whole else []


def format_amount(n: int, lang: str = "uz") -> str:
    cur = {"ru": "сум", "en": "sum"}.get(lang, "so'm")
    return f"{n:,}".replace(",", " ") + " " + cur

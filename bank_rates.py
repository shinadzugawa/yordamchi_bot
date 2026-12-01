"""
bank_rates.py  -  yirik banklarning valyuta kurslari (olish / sotish).

Manba:  allratestoday.com  (bepul kalit, https://allratestoday.com/register)
Kalit:  Railway Variables ->  ALLRATES_API_KEY

Bitta so'rov hamma banklarni qaytaradi va natija 10 daqiqa xotirada saqlanadi
(bepul tarifda limit: 10 so'rov/daqiqa). Xato bo'lsa, oxirgi saqlangan natija
(6 soatgacha) ko'rsatiladi. bank_section() hech qachon xato ko'tarmaydi:
bank kurslari bo'lmasa ham botning Markaziy bank kursi ishlayveradi.
"""
import asyncio
import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger("bank_rates")

API_URL = "https://allratestoday.com/api/v1/bank-rates/uz"
TZ = ZoneInfo(os.getenv("BOT_TZ", "Asia/Tashkent"))

CACHE_TTL = 600            # 10 daqiqa
STALE_MAX = 6 * 3600       # xato bo'lsa eski natijani 6 soatgacha ko'rsatish

# Ko'rsatish tartibi:  (API identifikatori, ekrandagi nomi)
BANKS = [
    ("nbuz", "NBU (Milliy bank)"),
    ("xalqbank", "Xalq Banki"),
    ("asakabank", "Asaka Bank"),
    ("agrobank", "Agrobank"),
    ("ipotekabank", "Ipoteka Bank"),
    ("hamkorbank", "Hamkorbank"),
    ("anorbank", "Anor Bank"),
    ("aloqabank", "Aloqabank"),
    ("trustbank", "Trustbank"),
    ("davrbank", "Davr Bank"),
]

CURRENCIES = [("USD", "🇺🇸"), ("EUR", "🇪🇺"), ("RUB", "🇷🇺"), ("KZT", "🇰🇿")]

TXT = {
    "uz": {
        "head": "🏦 BANKLAR KURSI",
        "sub": "olish / sotish (so'm)",
        "legend": "Olish — bank sizdan sotib oladi\nSotish — bank sizga sotadi",
        "updated": "🕐 Yangilandi",
        "nokey": "ℹ️ Banklar kursi hozircha ulanmagan.",
        "fail": "⚠️ Banklar kursini hozir olib bo'lmadi.",
    },
    "ru": {
        "head": "🏦 КУРСЫ БАНКОВ",
        "sub": "покупка / продажа (сум)",
        "legend": "Покупка — банк покупает у вас\nПродажа — банк продаёт вам",
        "updated": "🕐 Обновлено",
        "nokey": "ℹ️ Курсы банков пока не подключены.",
        "fail": "⚠️ Сейчас не удалось получить курсы банков.",
    },
    "en": {
        "head": "🏦 BANK RATES",
        "sub": "buy / sell (UZS)",
        "legend": "Buy — the bank buys from you\nSell — the bank sells to you",
        "updated": "🕐 Updated",
        "nokey": "ℹ️ Bank rates are not connected yet.",
        "fail": "⚠️ Couldn't get bank rates right now.",
    },
}

_cache = {"ts": 0.0, "data": None}
_lock = None


# ──────────────────────────────────────────────────────────────
#  Ma'lumotni olish va tahlil qilish
# ──────────────────────────────────────────────────────────────
def _num(v):
    """Raqamga aylantiradi; bo'sh yoki noto'g'ri bo'lsa None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(" ", "").replace(",", "."))
    except ValueError:
        return None
    return x if x > 0 else None


def parse_response(payload) -> dict:
    """
    API javobidan  {slug: {"name": str, "USD": (buy, sell), ...}}  yasaydi.
    Kutilgan format:
        {"banks": [{"bank": "nbuz", "name": "...",
                    "rates": [{"ccy": "USD", "buy": 12010, "sell": 12070}, ...]}]}
    """
    out = {}
    banks = payload.get("banks") if isinstance(payload, dict) else None
    for b in banks or []:
        if not isinstance(b, dict) or not b.get("bank"):
            continue
        rates = {}
        for r in b.get("rates") or []:
            if not isinstance(r, dict):
                continue
            ccy = str(r.get("ccy", "")).upper()
            buy, sell = _num(r.get("buy")), _num(r.get("sell"))
            if ccy and (buy or sell):
                rates[ccy] = (buy, sell)
        out[str(b["bank"]).lower()] = {"name": b.get("name", ""), **{"rates": rates}}
    return out


async def _fetch(key: str):
    async with httpx.AsyncClient(timeout=12) as client:
        r = await client.get(API_URL, headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    return parse_response(r.json())


async def get_rates():
    """(data, vaqt) qaytaradi yoki (None, None). Kalit yo'q bo'lsa 'nokey' deb belgilaydi."""
    global _lock
    key = os.getenv("ALLRATES_API_KEY", "").strip()
    if not key:
        return "nokey", None
    if _lock is None:
        _lock = asyncio.Lock()
    async with _lock:
        now = time.time()
        if _cache["data"] and now - _cache["ts"] < CACHE_TTL:
            return _cache["data"], _cache["ts"]
        try:
            data = await _fetch(key)
            if not data:
                raise ValueError("bo'sh javob")
            _cache.update(data=data, ts=now)
            return data, now
        except Exception as e:
            log.warning("Bank kurslarini olishda xato: %s", e)
            if _cache["data"] and now - _cache["ts"] < STALE_MAX:
                return _cache["data"], _cache["ts"]
            return None, None


# ──────────────────────────────────────────────────────────────
#  Chiroyli matn
# ──────────────────────────────────────────────────────────────
def _fmt(v) -> str:
    if v is None:
        return "—"
    if float(v).is_integer():
        return f"{int(v):,}".replace(",", " ")
    return f"{v:,.2f}".replace(",", " ")


def render(data: dict, ts: float, til: str) -> str:
    t = TXT.get(til, TXT["uz"])
    lines = ["━━━━━━━━━━━━━━━━━━━━", t["head"], t["sub"], "━━━━━━━━━━━━━━━━━━━━", ""]
    shown = 0
    for slug, title in BANKS:
        info = data.get(slug)
        if not info or not info["rates"]:
            continue
        block = []
        for ccy, flag in CURRENCIES:
            if ccy in info["rates"]:
                buy, sell = info["rates"][ccy]
                block.append(f"{flag} {ccy}: {_fmt(buy)} / {_fmt(sell)}")
        if not block:
            continue
        lines.append(f"🏛 {title}")
        lines.extend(block)
        lines.append("")
        shown += 1
    if shown == 0:
        return "\n" + t["fail"]
    lines.append(t["legend"])
    lines.append(f"\n{t['updated']}: {datetime.fromtimestamp(ts, TZ).strftime('%H:%M')}")
    return "\n".join(lines)


async def bank_section(til: str) -> str:
    """Markaziy bank kursi ostiga qo'shiladigan matn. Hech qachon xato ko'tarmaydi."""
    try:
        t = TXT.get(til, TXT["uz"])
        data, ts = await get_rates()
        if data == "nokey":
            return "\n\n" + t["nokey"]
        if not data:
            return "\n\n" + t["fail"]
        return "\n\n" + render(data, ts, til)
    except Exception:
        log.exception("bank_section xato")
        return ""

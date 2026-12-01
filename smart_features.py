"""
smart_features.py  -  yordamchi botga qo'shimcha imkoniyatlar (uz / ru / en):

  1) OVOZLI XABAR -> matn -> harajat yoki kirim (tasdiqlash tugmalari bilan)
  2) QARZ ESLATMASI -> muddatdan 2 kun, 1 kun oldin, muddat kuni va kechiksa

Kerak:
    - smart_parser.py (shu papkada)
    - Railway Variables:  GEMINI_API_KEY  (https://aistudio.google.com/apikey)
    - requirements.txt:   tzdata
"""
import base64
import html
import inspect
import logging
import os
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from smart_parser import detect_kind, format_amount, normalize, parse_expenses

log = logging.getLogger("smart_features")

# ═══════════════════════════════════════════════
#  SOZLAMALAR
# ═══════════════════════════════════════════════
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")   # eskirsa Variables orqali almashtiring
TZ = ZoneInfo(os.getenv("BOT_TZ", "Asia/Tashkent"))

REMIND_DAYS = (2, 1, 0)        # muddatdan necha kun oldin eslatsin (0 = muddat kuni)
MAX_OVERDUE_DAYS = 30          # kechikkan qarz haqida necha kun eslatib tursin
REMIND_FROM_HOUR = 9           # eslatmalar faqat shu soatlar oralig'ida yuboriladi
REMIND_TO_HOUR = 21
MAX_VOICE_SECONDS = 60         # bundan uzun ovozli xabar qabul qilinmaydi
VOICE_DAILY_LIMIT = 30         # bir foydalanuvchi uchun kunlik ovozli xabar limiti
STATE_DB = "yordamchi.db"      # schedule_reminders(state_db=...) orqali o'zgaradi

STT_PROMPT = (
    "Bu o'zbek (yoki rus) tilidagi qisqa ovozli xabar. "
    "Aytilganini so'zma-so'z matnga yoz. Faqat matnning o'zini qaytar: "
    "izoh, tarjima yoki qo'shimcha gap yozma. "
    "Summalarni imkon qadar raqam bilan yoz (masalan: 5000 yoki 20 ming)."
)


def _esc(s) -> str:
    """Telegram HTML uchun: faqat < > & ni almashtiradi."""
    return html.escape(str(s), quote=False)


# ═══════════════════════════════════════════════
#  MATNLAR (uz / ru / en)
# ═══════════════════════════════════════════════
LINE = "━━━━━━━━━━━━━━━━━━━━"

TEXTS = {
    "uz": {
        "listening": "🎙 Eshitayapman...",
        "too_long": "⚠️ Ovozli xabar {sec} soniyadan oshmasin.",
        "limit": "⚠️ Bugungi ovozli xabar limiti tugadi. Ertaga urinib ko'ring yoki matn yozing.",
        "no_key": "⚠️ Ovozli xabar hozircha ulanmagan (admin kalitni qo'shmagan).",
        "stt_fail": "⚠️ Ovozni matnga aylantirib bo'lmadi. Matn bilan yozib ko'ring.",
        "stt_unclear": "🎙 Ovoz tushunarsiz chiqdi. Qaytadan, aniqroq ayting.",
        "no_amount": "❓ Summani topa olmadim. Masalan: «taksiga 5 ming».",
        "heard": "Eshitdim",
        "confirm_q": "❓ Shu to'g'rimi? Saqlaymi?",
        "btn_save": "✅ Saqlash",
        "btn_flip": "🔄 Kirim/Harajat",
        "btn_cancel": "❌ Bekor",
        "saved": "✅ SAQLANDI",
        "cancelled": "❌ Bekor qilindi.",
        "expired": "⌛ Bu so'rov eskirgan. Ovozli xabarni qaytadan yuboring.",
        "save_fail": "⚠️ Saqlashda xatolik chiqdi. Keyinroq urinib ko'ring.",
        "income": "Kirim",
        "debt_head": "⚠️ QARZ ESLATMASI",
        "debt_head_owed": "💰 QARZNI QAYTARISH ESLATMASI",
        "debt_head_late": "🚨 QARZ MUDDATI O'TIB KETDI",
        "who_owe": "Kimga",
        "who_owed": "Kim (sizga qarzdor)",
        "amount_l": "Summa",
        "deadline_l": "Muddat",
        "d_in": "{n} kundan keyin",
        "d_tomorrow": "ERTAGA",
        "d_today": "BUGUN",
        "d_late": "{n} kun KECHIKDI",
        "tail_owe": "{p}ga qarzingizni qaytarishni unutmang!",
        "tail_owed": "{p}dan qarzni so'rashni unutmang!",
        "ask_deadline": "📅 Qaytarish muddatini yozing:\nFormat: 05.12.2026\n\nMuddat yo'q bo'lsa: yoq",
        "bad_deadline": "⚠️ Sana noto'g'ri yoki o'tib ketgan!\nFormat: 05.12.2026 (yoki: yoq)",
        "deadline_line": "\n📅 Muddat: {d}",
        "muddat_usage": "Format: /muddat 3 05.12.2026\n(3 — qarz raqami, /qarz ro'yxatidan)",
        "muddat_set": "✅ #{id} qarz muddati: {d}",
        "muddat_notfound": "❌ #{id} raqamli qarz topilmadi.",
    },
    "ru": {
        "listening": "🎙 Слушаю...",
        "too_long": "⚠️ Голосовое сообщение не длиннее {sec} секунд.",
        "limit": "⚠️ Лимит голосовых на сегодня исчерпан. Попробуйте завтра или напишите текстом.",
        "no_key": "⚠️ Голосовой ввод пока не подключён (админ не добавил ключ).",
        "stt_fail": "⚠️ Не удалось распознать голос. Напишите текстом.",
        "stt_unclear": "🎙 Голос неразборчив. Скажите ещё раз, чётче.",
        "no_amount": "❓ Не нашёл сумму. Например: «такси 5 тысяч».",
        "heard": "Услышал",
        "confirm_q": "❓ Всё верно? Сохранить?",
        "btn_save": "✅ Сохранить",
        "btn_flip": "🔄 Доход/Расход",
        "btn_cancel": "❌ Отмена",
        "saved": "✅ СОХРАНЕНО",
        "cancelled": "❌ Отменено.",
        "expired": "⌛ Запрос устарел. Отправьте голосовое ещё раз.",
        "save_fail": "⚠️ Ошибка сохранения. Попробуйте позже.",
        "income": "Доход",
        "debt_head": "⚠️ НАПОМИНАНИЕ О ДОЛГЕ",
        "debt_head_owed": "💰 НАПОМИНАНИЕ О ВОЗВРАТЕ ДОЛГА",
        "debt_head_late": "🚨 СРОК ДОЛГА ИСТЁК",
        "who_owe": "Кому",
        "who_owed": "Кто (должен вам)",
        "amount_l": "Сумма",
        "deadline_l": "Срок",
        "d_in": "через {n} дн.",
        "d_tomorrow": "ЗАВТРА",
        "d_today": "СЕГОДНЯ",
        "d_late": "просрочено на {n} дн.",
        "tail_owe": "Не забудьте вернуть долг: {p}!",
        "tail_owed": "Не забудьте напомнить о долге: {p}!",
        "ask_deadline": "📅 Введите срок возврата:\nФормат: 05.12.2026\n\nЕсли срока нет: нет",
        "bad_deadline": "⚠️ Неверная дата или она уже прошла!\nФормат: 05.12.2026 (или: нет)",
        "deadline_line": "\n📅 Срок: {d}",
        "muddat_usage": "Формат: /muddat 3 05.12.2026\n(3 — номер долга из списка)",
        "muddat_set": "✅ Срок долга #{id}: {d}",
        "muddat_notfound": "❌ Долг #{id} не найден.",
    },
    "en": {
        "listening": "🎙 Listening...",
        "too_long": "⚠️ Voice message must be under {sec} seconds.",
        "limit": "⚠️ Today's voice limit is used up. Try tomorrow or type it.",
        "no_key": "⚠️ Voice input isn't enabled yet (admin hasn't added the key).",
        "stt_fail": "⚠️ Couldn't transcribe the voice. Please type it.",
        "stt_unclear": "🎙 The voice was unclear. Please say it again, more clearly.",
        "no_amount": "❓ I couldn't find an amount. Example: “taxi 5 thousand”.",
        "heard": "Heard",
        "confirm_q": "❓ Is this correct? Save it?",
        "btn_save": "✅ Save",
        "btn_flip": "🔄 Income/Expense",
        "btn_cancel": "❌ Cancel",
        "saved": "✅ SAVED",
        "cancelled": "❌ Cancelled.",
        "expired": "⌛ This request expired. Send the voice message again.",
        "save_fail": "⚠️ Couldn't save. Please try later.",
        "income": "Income",
        "debt_head": "⚠️ DEBT REMINDER",
        "debt_head_owed": "💰 REMINDER TO COLLECT A DEBT",
        "debt_head_late": "🚨 DEBT IS OVERDUE",
        "who_owe": "To",
        "who_owed": "Who (owes you)",
        "amount_l": "Amount",
        "deadline_l": "Due",
        "d_in": "in {n} days",
        "d_tomorrow": "TOMORROW",
        "d_today": "TODAY",
        "d_late": "{n} days OVERDUE",
        "tail_owe": "Don't forget to pay back {p}!",
        "tail_owed": "Don't forget to ask {p} for the money back!",
        "ask_deadline": "📅 Enter the due date:\nFormat: 05.12.2026\n\nNo deadline: no",
        "bad_deadline": "⚠️ Invalid date, or it's already past!\nFormat: 05.12.2026 (or: no)",
        "deadline_line": "\n📅 Due: {d}",
        "muddat_usage": "Format: /muddat 3 05.12.2026\n(3 — debt number from the list)",
        "muddat_set": "✅ Debt #{id} due date: {d}",
        "muddat_notfound": "❌ Debt #{id} not found.",
    },
}

CAT_NAMES = {
    "Transport": {"ru": "Транспорт", "en": "Transport"},
    "Oziq-ovqat": {"ru": "Питание", "en": "Food"},
    "Kommunal/Aloqa": {"ru": "Коммунальные/Связь", "en": "Utilities"},
    "Salomatlik": {"ru": "Здоровье", "en": "Health"},
    "Kiyim": {"ru": "Одежда", "en": "Clothes"},
    "Ta'lim": {"ru": "Образование", "en": "Education"},
    "Ko'ngilochar": {"ru": "Развлечения", "en": "Entertainment"},
    "Uy-ro'zg'or": {"ru": "Дом", "en": "Home"},
    "Sovg'a": {"ru": "Подарки", "en": "Gifts"},
    "Boshqa": {"ru": "Другое", "en": "Other"},
}


def t(til: str, key: str, **kw) -> str:
    s = TEXTS.get(til, TEXTS["uz"]).get(key) or TEXTS["uz"][key]
    return s.format(**kw) if kw else s


def _cat_label(til: str, cat: str) -> str:
    if til == "uz":
        return cat
    return CAT_NAMES.get(cat, {}).get(til, cat)


# ═══════════════════════════════════════════════
#  SANA KIRITISH (qarz muddati uchun)
# ═══════════════════════════════════════════════
_SKIP_WORDS = {"yoq", "net", "no", "none", "skip", "-", "yoq."}


def _to_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        return None


def parse_date_input(text: str):
    """
    "05.12.2026" / "2026-12-05"  -> date
    "yoq" / "нет" / "no" / "-"   -> "skip"
    noto'g'ri yoki o'tib ketgan   -> None
    """
    s = text.strip()
    if normalize(s).strip(" .!") in _SKIP_WORDS:
        return "skip"
    d = _to_date(s)
    if d is None or d < datetime.now(TZ).date():
        return None
    return d


# ═══════════════════════════════════════════════
#  1) OVOZ -> MATN -> HARAJAT / KIRIM
# ═══════════════════════════════════════════════
_voice_counter: dict = {}


async def transcribe(audio: bytes, mime: str = "audio/ogg") -> str:
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError("NO_KEY")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "contents": [{
            "parts": [
                {"text": STT_PROMPT},
                {"inline_data": {"mime_type": mime,
                                 "data": base64.b64encode(audio).decode()}},
            ]
        }]
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(url, json=body, headers={"x-goog-api-key": key})
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts).strip()


def _lang(context, uid: int) -> str:
    getter = context.application.bot_data.get("sf_lang")
    try:
        return getter(uid) if getter else "uz"
    except Exception:
        return "uz"


def _items_block(til: str, items) -> str:
    lines = []
    for i, it in enumerate(items, 1):
        if it["type"] == "kirim":
            icon, sign, label = "💰", "+", t(til, "income")
        else:
            icon, sign, label = "🛒", "−", _cat_label(til, it["category"])
        lines.append(
            f"{i}. {icon} <b>{sign}{_esc(format_amount(it['amount'], til))}</b> · {_esc(label)}\n"
            f"    <i>{_esc(it['note'])}</i>"
        )
    return "\n".join(lines)


def _render(til: str, heard: str, items) -> str:
    return (
        f"{LINE}\n🎙 <b>{t(til, 'heard')}:</b> «{_esc(heard)}»\n{LINE}\n\n"
        + _items_block(til, items)
        + f"\n\n<b>{t(til, 'confirm_q')}</b>"
    )


def _buttons(til: str, key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(t(til, "btn_save"), callback_data=f"sf:ok:{key}"),
            InlineKeyboardButton(t(til, "btn_cancel"), callback_data=f"sf:no:{key}"),
        ],
        [InlineKeyboardButton(t(til, "btn_flip"), callback_data=f"sf:flip:{key}")],
    ])


async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    voice = msg.voice or msg.audio
    if voice is None:
        return
    uid = update.effective_user.id
    til = _lang(context, uid)

    if voice.duration and voice.duration > MAX_VOICE_SECONDS:
        await msg.reply_text(t(til, "too_long", sec=MAX_VOICE_SECONDS))
        return

    day = datetime.now(TZ).date().isoformat()
    used = _voice_counter.get((uid, day), 0)
    if used >= VOICE_DAILY_LIMIT:
        await msg.reply_text(t(til, "limit"))
        return

    status = await msg.reply_text(t(til, "listening"))
    try:
        tg_file = await voice.get_file()
        audio = bytes(await tg_file.download_as_bytearray())
        heard = await transcribe(audio)
    except RuntimeError as e:
        if str(e) == "NO_KEY":
            await status.edit_text(t(til, "no_key"))
        else:
            log.exception("STT xato")
            await status.edit_text(t(til, "stt_fail"))
        return
    except Exception:
        log.exception("Ovozni matnga aylantirishda xato")
        await status.edit_text(t(til, "stt_fail"))
        return

    _voice_counter[(uid, day)] = used + 1
    for k in [k for k in _voice_counter if k[1] != day]:   # eski kunlarni tozalash
        _voice_counter.pop(k, None)

    if not heard:
        await status.edit_text(t(til, "stt_unclear"))
        return

    items = parse_expenses(heard)
    if not items:
        await status.edit_text(
            f"🎙 <b>{t(til, 'heard')}:</b> «{_esc(heard)}»\n\n{t(til, 'no_amount')}",
            parse_mode="HTML",
        )
        return

    for it in items:
        it["type"] = detect_kind(it["note"])

    store = context.user_data.setdefault("sf_pending", {})
    key = uuid.uuid4().hex[:8]
    store[key] = {"heard": heard, "items": items}
    while len(store) > 20:
        store.pop(next(iter(store)))

    await status.edit_text(
        _render(til, heard, items), parse_mode="HTML", reply_markup=_buttons(til, key)
    )


async def _sf_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    try:
        _, action, key = q.data.split(":", 2)
    except ValueError:
        return
    uid = q.from_user.id
    til = _lang(context, uid)
    pend = context.user_data.get("sf_pending", {})
    data = pend.get(key)

    if data is None:
        await q.edit_message_text(t(til, "expired"))
        return

    if action == "no":
        pend.pop(key, None)
        await q.edit_message_text(t(til, "cancelled"))
        return

    if action == "flip":
        for it in data["items"]:
            it["type"] = "harajat" if it["type"] == "kirim" else "kirim"
        await q.edit_message_text(
            _render(til, data["heard"], data["items"]),
            parse_mode="HTML",
            reply_markup=_buttons(til, key),
        )
        return

    if action == "ok":
        pend.pop(key, None)
        saver = context.application.bot_data.get("sf_save")
        try:
            for it in data["items"]:
                res = saver(uid, it["type"], it["amount"], it["note"], it["category"])
                if inspect.isawaitable(res):
                    await res
        except Exception:
            log.exception("Saqlashda xato")
            await q.edit_message_text(t(til, "save_fail"))
            return
        await q.edit_message_text(
            f"{LINE}\n<b>{t(til, 'saved')}</b>\n{LINE}\n\n"
            + _items_block(til, data["items"]),
            parse_mode="HTML",
        )


async def sf_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        await _sf_callback(update, context)
    except Exception:
        log.exception("sf_callback xato")
    # bot.py dagi umumiy handlerlar bizning tugmalarimizga aralashmasin
    raise ApplicationHandlerStop


# ═══════════════════════════════════════════════
#  2) QARZ ESLATMASI
# ═══════════════════════════════════════════════
def _state_db() -> sqlite3.Connection:
    conn = sqlite3.connect(STATE_DB)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS qarz_eslatma_log ("
        "qarz_id TEXT, tur TEXT, kun TEXT, PRIMARY KEY (qarz_id, tur, kun))"
    )
    return conn


def _already_sent(debt_id: str, kind: str, day: str) -> bool:
    conn = _state_db()
    try:
        row = conn.execute(
            "SELECT 1 FROM qarz_eslatma_log WHERE qarz_id=? AND tur=? AND kun=?",
            (debt_id, kind, day),
        ).fetchone()
    finally:
        conn.close()
    return row is not None


def _mark_sent(debt_id: str, kind: str, day: str):
    conn = _state_db()
    try:
        conn.execute("INSERT OR IGNORE INTO qarz_eslatma_log VALUES (?,?,?)", (debt_id, kind, day))
        conn.commit()
    finally:
        conn.close()


def _debt_text(d: dict, left: int, due: date, til: str) -> str:
    person = _esc(d.get("person", "?"))
    amount = _esc(format_amount(int(d.get("amount", 0)), til))
    mine = d.get("direction", "i_owe") == "i_owe"

    if left > 1:
        when = t(til, "d_in", n=left)
    elif left == 1:
        when = t(til, "d_tomorrow")
    elif left == 0:
        when = t(til, "d_today")
    else:
        when = t(til, "d_late", n=-left)

    if left < 0:
        head = t(til, "debt_head_late")
    else:
        head = t(til, "debt_head" if mine else "debt_head_owed")
    who = t(til, "who_owe" if mine else "who_owed")
    tail = t(til, "tail_owe" if mine else "tail_owed", p=person)

    return (
        f"{LINE}\n<b>{head}</b>\n{LINE}\n\n"
        f"👤 {who}: <b>{person}</b>\n"
        f"💵 {t(til, 'amount_l')}: <b>{amount}</b>\n"
        f"📅 {t(til, 'deadline_l')}: <b>{due.strftime('%d.%m.%Y')}</b> ({when})\n\n"
        f"👉 <b>{tail}</b>"
    )


async def debt_reminder_job(bot, get_open_debts, get_lang=None):
    now = datetime.now(TZ)
    if not (REMIND_FROM_HOUR <= now.hour < REMIND_TO_HOUR):
        return
    today = now.date()

    try:
        debts = get_open_debts()
        if inspect.isawaitable(debts):
            debts = await debts
    except Exception:
        log.exception("Qarzlar ro'yxatini olishda xato")
        return

    for d in debts or []:
        due = _to_date(d.get("due"))
        if not due:
            continue
        left = (due - today).days
        if left in REMIND_DAYS:
            kind = f"d{left}"
        elif -MAX_OVERDUE_DAYS <= left < 0:
            kind = "overdue"
        else:
            continue

        debt_id = str(d.get("id"))
        day = today.isoformat()
        if _already_sent(debt_id, kind, day):
            continue
        try:
            til = get_lang(d["user_id"]) if get_lang else "uz"
            await bot.send_message(
                chat_id=d["user_id"],
                text=_debt_text(d, left, due, til),
                parse_mode="HTML",
            )
            _mark_sent(debt_id, kind, day)
            log.info("Qarz eslatmasi yuborildi: #%s (%s)", debt_id, kind)
        except Exception:
            log.exception("Qarz eslatmasini yuborishda xato: #%s", debt_id)


# ═══════════════════════════════════════════════
#  ULASH
# ═══════════════════════════════════════════════
def register_handlers(app, get_lang, save_entry):
    """
    get_lang(uid) -> 'uz' | 'ru' | 'en'
    save_entry(uid, tur, miqdor, izoh, kategoriya)   tur = 'kirim' | 'harajat'
    """
    app.bot_data["sf_lang"] = get_lang
    app.bot_data["sf_save"] = save_entry
    # group=-1: bizning handlerlar bot.py dagilardan (group 0) oldin ishlaydi
    app.add_handler(CallbackQueryHandler(sf_callback, pattern=r"^sf:"), group=-1)
    app.add_handler(MessageHandler(filters.VOICE, voice_handler), group=-1)


def schedule_reminders(scheduler, bot, get_open_debts, get_lang, state_db="yordamchi.db"):
    """
    get_open_debts() -> [{"id", "user_id", "person", "amount", "due", "direction"}]
    direction: 'i_owe' (men qarzdorman) yoki 'owed_to_me' (menga qarz)
    """
    global STATE_DB
    STATE_DB = state_db
    _state_db().close()   # jadval mavjudligini ta'minlaydi
    scheduler.add_job(
        debt_reminder_job, "interval", minutes=30,
        args=[bot, get_open_debts, get_lang],
        id="sf_debt_reminder", replace_existing=True,
        max_instances=1, coalesce=True,
        next_run_time=datetime.now(TZ) + timedelta(seconds=20),
    )
    log.info("Qarz eslatmasi ishga tushdi")

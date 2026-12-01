from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import sqlite3
from datetime import datetime, timedelta
import random
import os
import httpx
from zoneinfo import ZoneInfo

import smart_features
from smart_parser import extract_amount, clean_note, detect_category

# Token endi faqat Railway -> Variables dan olinadi (kod ichida saqlanmaydi)
TOKEN = os.environ.get("TOKEN")
if not TOKEN:
    raise SystemExit("TOKEN topilmadi! Railway -> Variables ga TOKEN qo'shing.")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))

# Railway serveri UTC da ishlaydi; sana va eslatmalar O'zbekiston vaqti bilan bo'lishi uchun
TZ = ZoneInfo(os.environ.get("BOT_TZ", "Asia/Tashkent"))


def now_local():
    return datetime.now(TZ).replace(tzinfo=None)

KIRIL_LOTIN = {
    'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'yo',
    'ж':'j','з':'z','и':'i','й':'y','к':'k','л':'l','м':'m',
    'н':'n','о':'o','п':'p','р':'r','с':'s','т':'t','у':'u',
    'ф':'f','х':'x','ц':'ts','ч':'ch','ш':'sh','щ':'sh',
    'ъ':"'",'ы':'i','ь':"'",'э':'e','ю':'yu','я':'ya',
    'А':'A','Б':'B','В':'V','Г':'G','Д':'D','Е':'E','Ё':'Yo',
    'Ж':'J','З':'Z','И':'I','Й':'Y','К':'K','Л':'L','М':'M',
    'Н':'N','О':'O','П':'P','Р':'R','С':'S','Т':'T','У':'U',
    'Ф':'F','Х':'X','Ц':'Ts','Ч':'Ch','Ш':'Sh','Щ':'Sh',
    'Ъ':"'",'Ы':'I','Ь':"'",'Э':'E','Ю':'Yu','Я':'Ya'
}

def kiril_lotin(text):
    return ''.join(KIRIL_LOTIN.get(c, c) for c in text)

MASLAHATLAR = {
    'uz': [
        "50/30/20 qoidasi:\n50% zaruriy, 30% istaklar, 20% jamgharma",
        "Kuniga 10.000 tejasangiz, oyda 300.000 buladi!",
        "Xarid qilishdan oldin 24 soat kuting!",
        "Talimga qilgan xarajat eng foydali investitsiya!",
        "Har oy hisobingizni tekshiring!",
        "Kichik xarajatlar yigilib katta buladi!",
        "Oylik maqsad quyung va unga ering!"
    ],
    'ru': [
        "Правило 50/30/20:\n50% нужды, 30% желания, 20% накопления",
        "Экономя 10.000 в день — 300.000 в месяц!",
        "Подождите 24 часа перед покупкой!",
        "Инвестиции в обучение — лучшее вложение!",
        "Проверяйте баланс каждый месяц!",
        "Мелкие расходы накапливаются в большие!",
        "Ставьте финансовые цели и достигайте их!"
    ],
    'en': [
        "50/30/20 rule:\n50% needs, 30% wants, 20% savings",
        "Save 10.000 daily — 300.000 monthly!",
        "Wait 24 hours before any purchase!",
        "Investment in education is the best!",
        "Check your balance every month!",
        "Small expenses add up to big ones!",
        "Set financial goals and achieve them!"
    ]
}

TIL_KEYBOARD = ReplyKeyboardMarkup([
    ["🇺🇿 O'zbek", "🇷🇺 Русский", "🇬🇧 English"]
], resize_keyboard=True)

def get_markup(til):
    if til == 'ru':
        keyboard = [
            ["💰 Пришли деньги", "🛒 Потратил"],
            ["💼 Мои деньги", "🔔 Напоминание"],
            ["💱 Курс валют", "💡 Совет"],
            ["👥 Пользователи", "📅 История"],
            ["💳 Долги", "🔄 Новый месяц"]
        ]
    elif til == 'en':
        keyboard = [
            ["💰 Got money", "🛒 Spent money"],
            ["💼 Total money", "🔔 Reminder"],
            ["💱 Exchange rate", "💡 Tip"],
            ["👥 Users", "📅 History"],
            ["💳 Debts", "🔄 New month"]
        ]
    else:
        keyboard = [
            ["💰 Pul tushdi", "🛒 Xarajat qildim"],
            ["💼 Jami pullarim", "🔔 Eslatma"],
            ["💱 Valyuta kursi", "💡 Foydali malumot"],
            ["👥 Foydalanuvchilar", "📅 Tarix"],
            ["💳 Qarzlar", "🔄 Yangi oy"]
        ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

def get_qarz_markup(til):
    if til == 'ru':
        keyboard = [
            ["📤 Я дал в долг", "📥 Я взял в долг"],
            ["📋 Список долгов", "✅ Долг погашен"],
            ["🔙 Назад"]
        ]
    elif til == 'en':
        keyboard = [
            ["📤 I lent money", "📥 I borrowed money"],
            ["📋 Debt list", "✅ Debt paid"],
            ["🔙 Back"]
        ]
    else:
        keyboard = [
            ["📤 Qarz berdim", "📥 Qarz oldim"],
            ["📋 Qarzlar royxati", "✅ Qarz tolandi"],
            ["🔙 Orqaga"]
        ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

def init_db():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS foydalanuvchilar (
        uid INTEGER PRIMARY KEY,
        ism TEXT,
        til TEXT DEFAULT 'uz',
        qoshilgan TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS moliya (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uid INTEGER,
        tur TEXT,
        miqdor REAL,
        izoh TEXT,
        sana TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS eslatmalar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uid INTEGER,
        matn TEXT,
        vaqt TEXT,
        yuborildi INTEGER DEFAULT 0
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS qarzlar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uid INTEGER,
        tur TEXT,
        kim TEXT,
        miqdor REAL,
        sana TEXT,
        tolandi INTEGER DEFAULT 0
    )""")
    # Eski bazaga yangi ustunlar qo'shish (ma'lumotlar saqlanib qoladi)
    for jadval, ustun in (("qarzlar", "muddat"), ("moliya", "kategoriya")):
        cur.execute(f"PRAGMA table_info({jadval})")
        if ustun not in [r[1] for r in cur.fetchall()]:
            cur.execute(f"ALTER TABLE {jadval} ADD COLUMN {ustun} TEXT")
    conn.commit()
    conn.close()

def foydalanuvchi_qoshish(uid, ism):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT uid FROM foydalanuvchilar WHERE uid=?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO foydalanuvchilar (uid, ism, til, qoshilgan) VALUES (?, ?, 'uz', ?)",
                    (uid, ism, now_local().strftime("%Y-%m-%d")))
        conn.commit()
    conn.close()

def get_til(uid):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT til FROM foydalanuvchilar WHERE uid=?", (uid,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else 'uz'

def set_til(uid, til):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("UPDATE foydalanuvchilar SET til=? WHERE uid=?", (til, uid))
    conn.commit()
    conn.close()

def foydalanuvchi_soni():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM foydalanuvchilar")
    soni = cur.fetchone()[0]
    conn.close()
    return soni

def saqlash(uid, tur, miqdor, izoh, kategoriya=None):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO moliya (uid, tur, miqdor, izoh, sana, kategoriya) VALUES (?, ?, ?, ?, ?, ?)",
                (uid, tur, miqdor, izoh, now_local().strftime("%Y-%m-%d %H:%M"), kategoriya))
    conn.commit()
    conn.close()

def qarz_saqlash(uid, tur, kim, miqdor, muddat=None):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO qarzlar (uid, tur, kim, miqdor, sana, tolandi, muddat) VALUES (?, ?, ?, ?, ?, 0, ?)",
                (uid, tur, kim, miqdor, now_local().strftime("%Y-%m-%d"), muddat))
    conn.commit()
    conn.close()


def ajrat(text):
    """
    Matndan (miqdor, izoh) ajratadi.
    '5 ming taksi' -> (5000, 'taksi'); '50000 tushlik' -> (50000, 'tushlik');
    '8 500 000 oylik maosh' -> (8500000, 'oylik maosh'); topilmasa (None, matn).
    """
    miqdor = extract_amount(text)
    if miqdor is not None:
        return float(miqdor), (clean_note(text) or "-")
    # eski usul: birinchi so'z son bo'lsa (masalan "50 non")
    qismlar = text.replace(",", "").replace(".", "").split(maxsplit=1)
    try:
        return float(qismlar[0]), (qismlar[1] if len(qismlar) > 1 else "-")
    except (ValueError, IndexError):
        return None, text


def sf_save_entry(uid, tur, miqdor, izoh, kategoriya):
    """Ovozli xabardan kelgan yozuvni saqlaydi."""
    saqlash(uid, tur, float(miqdor), kiril_lotin(izoh), kategoriya if tur == "harajat" else None)


def get_open_debts_for_reminders():
    """Muddati qo'yilgan, hali to'lanmagan qarzlar (eslatma uchun)."""
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, uid, tur, kim, miqdor, muddat FROM qarzlar "
                "WHERE tolandi=0 AND muddat IS NOT NULL AND muddat != ''")
    rows = cur.fetchall()
    conn.close()
    return [{
        "id": r[0], "user_id": r[1],
        "direction": "owed_to_me" if r[2] == "berdi" else "i_owe",
        "person": r[3], "amount": r[4], "due": r[5],
    } for r in rows]

def qarz_tolash(uid, qarz_id):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("UPDATE qarzlar SET tolandi=1 WHERE id=? AND uid=?", (qarz_id, uid))
    conn.commit()
    conn.close()

def qarzlar_korsatish(uid, til):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, tur, kim, miqdor, "
                "sana || CASE WHEN muddat IS NOT NULL AND muddat != '' THEN ' ⏰ ' || muddat ELSE '' END "
                "FROM qarzlar WHERE uid=? AND tolandi=0 ORDER BY sana DESC", (uid,))
    rows = cur.fetchall()
    conn.close()
    if not rows:
        if til == 'ru':
            return "📭 Долгов нет!"
        elif til == 'en':
            return "📭 No debts!"
        return "📭 Qarzlar yoq!"

    berganlar = [r for r in rows if r[1] == 'berdi']
    olganlar = [r for r in rows if r[1] == 'oldi']
    jami_bergan = sum(r[3] for r in berganlar)
    jami_olgan = sum(r[3] for r in olganlar)

    if til == 'ru':
        matn = "💳 МОИ ДОЛГИ\n━━━━━━━━━━━━━━━━━━━━\n\n"
        matn += "📤 Я ДАЛ В ДОЛГ:\n"
        for r in berganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} сум ({r[4]})\n"
        if not berganlar:
            matn += "  — нет\n"
        matn += f"Итого: {jami_bergan:,.0f} сум\n\n"
        matn += "📥 Я ВЗЯЛ В ДОЛГ:\n"
        for r in olganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} сум ({r[4]})\n"
        if not olganlar:
            matn += "  — нет\n"
        matn += f"Итого: {jami_olgan:,.0f} сум\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += "Погасить: /qarz_tolash 3"
    elif til == 'en':
        matn = "💳 MY DEBTS\n━━━━━━━━━━━━━━━━━━━━\n\n"
        matn += "📤 I LENT:\n"
        for r in berganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} sum ({r[4]})\n"
        if not berganlar:
            matn += "  — none\n"
        matn += f"Total: {jami_bergan:,.0f} sum\n\n"
        matn += "📥 I BORROWED:\n"
        for r in olganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} sum ({r[4]})\n"
        if not olganlar:
            matn += "  — none\n"
        matn += f"Total: {jami_olgan:,.0f} sum\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += "Mark paid: /qarz_tolash 3"
    else:
        matn = "💳 MENING QARZLARIM\n━━━━━━━━━━━━━━━━━━━━\n\n"
        matn += "📤 MEN BERGAN QARZLAR:\n"
        for r in berganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} som ({r[4]})\n"
        if not berganlar:
            matn += "  — yoq\n"
        matn += f"Jami: {jami_bergan:,.0f} som\n\n"
        matn += "📥 MEN OLGAN QARZLAR:\n"
        for r in olganlar:
            matn += f"  #{r[0]} {r[2]} — {r[3]:,.0f} som ({r[4]})\n"
        if not olganlar:
            matn += "  — yoq\n"
        matn += f"Jami: {jami_olgan:,.0f} som\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += "Tolash: /qarz_tolash 3"
    return matn

def eslatma_saqlash(uid, matn, vaqt):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO eslatmalar (uid, matn, vaqt, yuborildi) VALUES (?, ?, ?, 0)",
                (uid, matn, vaqt))
    conn.commit()
    conn.close()

def hisobot(uid, til):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT miqdor, izoh, sana FROM moliya WHERE uid=? AND tur='kirim' ORDER BY id DESC", (uid,))
    kirimlar = cur.fetchall()
    cur.execute("SELECT miqdor, izoh, sana FROM moliya WHERE uid=? AND tur='harajat' ORDER BY id DESC", (uid,))
    harajatlar = cur.fetchall()
    conn.close()
    jami_kirim = sum(r[0] for r in kirimlar)
    jami_harajat = sum(r[0] for r in harajatlar)
    qoldiq = jami_kirim - jami_harajat
    icon = "✅" if qoldiq > 0 else "❌"
    if til == 'ru':
        matn = "📊 МОИ ДЕНЬГИ\n━━━━━━━━━━━━━━━━━━━━\n"
        matn += "💰 ДОХОДЫ:\n"
        for r in kirimlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not kirimlar:
            matn += "  — нет записей\n"
        matn += f"📥 Итого: {jami_kirim:,.0f} сум\n\n"
        matn += "🛒 РАСХОДЫ:\n"
        for r in harajatlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not harajatlar:
            matn += "  — нет записей\n"
        matn += f"📤 Итого: {jami_harajat:,.0f} сум\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += f"{icon} Остаток: {qoldiq:,.0f} сум"
    elif til == 'en':
        matn = "📊 TOTAL MONEY\n━━━━━━━━━━━━━━━━━━━━\n"
        matn += "💰 INCOME:\n"
        for r in kirimlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not kirimlar:
            matn += "  — no records\n"
        matn += f"📥 Total: {jami_kirim:,.0f} sum\n\n"
        matn += "🛒 EXPENSES:\n"
        for r in harajatlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not harajatlar:
            matn += "  — no records\n"
        matn += f"📤 Total: {jami_harajat:,.0f} sum\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += f"{icon} Balance: {qoldiq:,.0f} sum"
    else:
        matn = "📊 JAMI PULLARIM\n━━━━━━━━━━━━━━━━━━━━\n"
        matn += "💰 KIRIMLAR:\n"
        for r in kirimlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not kirimlar:
            matn += "  — yozuv yoq\n"
        matn += f"📥 Jami: {jami_kirim:,.0f} som\n\n"
        matn += "🛒 HARAJATLAR:\n"
        for r in harajatlar:
            matn += f"  • {r[0]:,.0f} — {r[1]} ({r[2][:10]})\n"
        if not harajatlar:
            matn += "  — yozuv yoq\n"
        matn += f"📤 Jami: {jami_harajat:,.0f} som\n"
        matn += "━━━━━━━━━━━━━━━━━━━━\n"
        matn += f"{icon} Qoldiq: {qoldiq:,.0f} som"
    return matn

def tarix(uid, til, sana=None):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    if sana:
        cur.execute("SELECT tur, miqdor, izoh, sana FROM moliya WHERE uid=? AND sana LIKE ? ORDER BY id DESC",
                    (uid, sana + "%"))
    else:
        bugun = now_local().strftime("%Y-%m-%d")
        cur.execute("SELECT tur, miqdor, izoh, sana FROM moliya WHERE uid=? AND sana LIKE ? ORDER BY id DESC",
                    (uid, bugun + "%"))
    rows = cur.fetchall()
    conn.close()
    if not rows:
        if til == 'ru':
            return "📭 За этот день записей нет!"
        elif til == 'en':
            return "📭 No records for this day!"
        return "📭 Bu kun uchun yozuvlar yoq!"
    if til == 'ru':
        matn = f"📅 ИСТОРИЯ ({sana or now_local().strftime('%Y-%m-%d')})\n━━━━━━━━━━━━━━━━━━━━\n\n"
    elif til == 'en':
        matn = f"📅 HISTORY ({sana or now_local().strftime('%Y-%m-%d')})\n━━━━━━━━━━━━━━━━━━━━\n\n"
    else:
        matn = f"📅 TARIX ({sana or now_local().strftime('%Y-%m-%d')})\n━━━━━━━━━━━━━━━━━━━━\n\n"
    icons = {'kirim': '💰', 'harajat': '🛒'}
    for row in rows:
        icon = icons.get(row[0], '📝')
        sign = '+' if row[0] == 'kirim' else '-'
        matn += f"{icon} {sign}{row[1]:,.0f} — {row[2]}\n⏰ {row[3]}\n\n"
    return matn

async def valyuta_kursi(til):
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get("https://cbu.uz/uz/arkhiv-kursov-valyut/json/")
            data = resp.json()
        kurslar = {}
        for item in data:
            if item['Ccy'] in ['USD', 'EUR', 'RUB', 'KZT']:
                kurslar[item['Ccy']] = {
                    'rate': float(item['Rate']),
                    'date': item['Date']
                }
        if til == 'ru':
            matn = "💱 КУРС ВАЛЮТ\n(Центральный банк)\n━━━━━━━━━━━━━━━━━━━━\n\n"
            matn += f"🇺🇸 USD: {kurslar.get('USD', {}).get('rate', 0):,.2f} сум\n"
            matn += f"🇪🇺 EUR: {kurslar.get('EUR', {}).get('rate', 0):,.2f} сум\n"
            matn += f"🇷🇺 RUB: {kurslar.get('RUB', {}).get('rate', 0):,.2f} сум\n"
            matn += f"🇰🇿 KZT: {kurslar.get('KZT', {}).get('rate', 0):,.2f} сум\n"
            matn += f"\n📅 {kurslar.get('USD', {}).get('date', '')}"
        elif til == 'en':
            matn = "💱 EXCHANGE RATE\n(Central Bank)\n━━━━━━━━━━━━━━━━━━━━\n\n"
            matn += f"🇺🇸 USD: {kurslar.get('USD', {}).get('rate', 0):,.2f} sum\n"
            matn += f"🇪🇺 EUR: {kurslar.get('EUR', {}).get('rate', 0):,.2f} sum\n"
            matn += f"🇷🇺 RUB: {kurslar.get('RUB', {}).get('rate', 0):,.2f} sum\n"
            matn += f"🇰🇿 KZT: {kurslar.get('KZT', {}).get('rate', 0):,.2f} sum\n"
            matn += f"\n📅 {kurslar.get('USD', {}).get('date', '')}"
        else:
            matn = "💱 VALYUTA KURSI\n(Markaziy bank)\n━━━━━━━━━━━━━━━━━━━━\n\n"
            matn += f"🇺🇸 USD: {kurslar.get('USD', {}).get('rate', 0):,.2f} som\n"
            matn += f"🇪🇺 EUR: {kurslar.get('EUR', {}).get('rate', 0):,.2f} som\n"
            matn += f"🇷🇺 RUB: {kurslar.get('RUB', {}).get('rate', 0):,.2f} som\n"
            matn += f"🇰🇿 KZT: {kurslar.get('KZT', {}).get('rate', 0):,.2f} som\n"
            matn += f"\n📅 {kurslar.get('USD', {}).get('date', '')}"
        return matn
    except:
        if til == 'ru':
            return "❗ Не удалось получить курс. Попробуйте позже."
        elif til == 'en':
            return "❗ Could not get exchange rate. Try later."
        return "❗ Kurs olishda xato. Keyinroq urining."

def eslatmalar_korsatish(uid, til):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, matn, vaqt FROM eslatmalar WHERE uid=? AND yuborildi=0 ORDER BY vaqt", (uid,))
    rows = cur.fetchall()
    conn.close()
    if not rows:
        if til == 'ru':
            return "📭 Напоминаний нет!"
        elif til == 'en':
            return "📭 No reminders!"
        return "📭 Eslatmalar yoq!"
    if til == 'ru':
        matn = "🔔 МОИ НАПОМИНАНИЯ\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "Удалить: /ochir 3"
    elif til == 'en':
        matn = "🔔 MY REMINDERS\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "Delete: /ochir 3"
    else:
        matn = "🔔 ESLATMALARIM\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "Ochirish: /ochir 3"
    for row in rows:
        matn += f"#{row[0]} — {row[1]}\n⏰ {row[2]}\n\n"
    matn += suffix
    return matn

async def check_eslatmalar(app):
    now = now_local()
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, uid, matn, vaqt FROM eslatmalar WHERE yuborildi=0")
    rows = cur.fetchall()
    for row in rows:
        eid, uid, matn, vaqt = row
        try:
            eslatma_dt = datetime.strptime(vaqt, "%Y-%m-%d %H:%M")
            diff = (eslatma_dt - now).total_seconds()
            if 0 <= diff <= 3600:
                til = get_til(uid)
                if til == 'ru':
                    xabar = f"🔔 НАПОМИНАНИЕ!\n\n📌 {matn}\n⏰ {vaqt}\n\nОсталось 1 час!"
                elif til == 'en':
                    xabar = f"🔔 REMINDER!\n\n📌 {matn}\n⏰ {vaqt}\n\n1 hour left!"
                else:
                    xabar = f"🔔 ESLATMA!\n\n📌 {matn}\n⏰ {vaqt}\n\n1 soat qoldi!"
                await app.bot.send_message(chat_id=uid, text=xabar)
                cur.execute("UPDATE eslatmalar SET yuborildi=1 WHERE id=?", (eid,))
        except:
            pass
    conn.commit()
    conn.close()

user_state = {}
user_reset = set()
user_til_tanlash = set()
user_tarix = set()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    uid = update.message.from_user.id
    ism = update.message.from_user.first_name or "Dostim"
    foydalanuvchi_qoshish(uid, ism)
    soni = foydalanuvchi_soni()
    user_til_tanlash.add(uid)
    await update.message.reply_text(
        f"👋 Salom / Привет / Hello, {ism}!\n\n"
        f"🤖 Men — Shaxsiy Moliyaviy Yordamchiman!\n\n"
        f"📌 Nima qila olaman:\n"
        f"• 💰 Kirim va xarajatlarni kuzatish\n"
        f"• 💼 Qancha pul qolganini hisoblash\n"
        f"• 💱 Valyuta kursini real vaqtda korsatish\n"
        f"• 💳 Qarzlarni kuzatish\n"
        f"• 🔔 Vaqtida eslatmalar yuborish\n"
        f"• 📅 Sana boyicha tarixni korsatish\n"
        f"• 💡 Foydali moliyaviy maslahatlar\n\n"
        f"👥 Hozir {soni} ta kishi foydalanmoqda!\n\n"
        f"🌍 Tilni tanlang / Choose language:",
        reply_markup=TIL_KEYBOARD
    )

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    if uid != ADMIN_ID:
        await update.message.reply_text("Ruxsat yoq!")
        return
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM foydalanuvchilar")
    soni = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM moliya")
    yozuvlar = cur.fetchone()[0]
    cur.execute("SELECT ism, qoshilgan FROM foydalanuvchilar ORDER BY qoshilgan DESC LIMIT 10")
    yangilar = cur.fetchall()
    conn.close()
    matn = "ADMIN PANEL\n━━━━━━━━━━━━━━━━━━━━\n\n"
    matn += f"Jami foydalanuvchilar: {soni}\n"
    matn += f"Jami yozuvlar: {yozuvlar}\n\n"
    matn += "Oxirgi 10 foydalanuvchi:\n"
    for f in yangilar:
        matn += f"  {f[0]} — {f[1]}\n"
    await update.message.reply_text(matn)

async def ochir_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    til = get_til(uid)
    markup = get_markup(til)
    if not context.args:
        await update.message.reply_text("/ochir 3", reply_markup=markup)
        return
    try:
        eid = int(context.args[0])
        conn = sqlite3.connect("yordamchi.db")
        cur = conn.cursor()
        cur.execute("DELETE FROM eslatmalar WHERE id=? AND uid=?", (eid, uid))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"#{eid} ochirildi!", reply_markup=markup)
    except:
        await update.message.reply_text("Raqam kiriting!", reply_markup=markup)

async def qarz_tolash_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    til = get_til(uid)
    markup = get_markup(til)
    if not context.args:
        await update.message.reply_text("/qarz_tolash 3", reply_markup=markup)
        return
    try:
        qid = int(context.args[0])
        qarz_tolash(uid, qid)
        if til == 'ru':
            msg = f"#{qid} долг погашен!"
        elif til == 'en':
            msg = f"#{qid} debt paid!"
        else:
            msg = f"#{qid} qarz tolandi!"
        await update.message.reply_text(msg, reply_markup=markup)
    except:
        await update.message.reply_text("Raqam kiriting!", reply_markup=markup)

async def muddat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/muddat 3 05.12.2026  -> 3-raqamli qarzga qaytarish muddatini qo'yadi."""
    uid = update.message.from_user.id
    til = get_til(uid)
    markup = get_markup(til)
    try:
        qid = int(context.args[0])
        sana = smart_features.parse_date_input(" ".join(context.args[1:]))
        if sana is None or sana == "skip":
            raise ValueError("sana")
    except (ValueError, IndexError):
        await update.message.reply_text(smart_features.t(til, 'muddat_usage'), reply_markup=markup)
        return
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("UPDATE qarzlar SET muddat=? WHERE id=? AND uid=? AND tolandi=0",
                (sana.isoformat(), qid, uid))
    topildi = cur.rowcount
    conn.commit()
    conn.close()
    if topildi:
        msg = smart_features.t(til, 'muddat_set', id=qid, d=sana.strftime('%d.%m.%Y'))
    else:
        msg = smart_features.t(til, 'muddat_notfound', id=qid)
    await update.message.reply_text(msg, reply_markup=markup)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    text = update.message.text
    til = get_til(uid)
    markup = get_markup(til)

    if uid in user_til_tanlash:
        if "O'zbek" in text or "Узбек" in text:
            set_til(uid, 'uz')
            til = 'uz'
        elif "Русский" in text:
            set_til(uid, 'ru')
            til = 'ru'
        elif "English" in text:
            set_til(uid, 'en')
            til = 'en'
        else:
            await update.message.reply_text("Tilni tanlang:", reply_markup=TIL_KEYBOARD)
            return
        user_til_tanlash.discard(uid)
        markup = get_markup(til)
        ism = update.message.from_user.first_name or "Dostim"
        if til == 'ru':
            msg = f"Язык выбран!\n\nПривет, {ism}!\nВыберите раздел:"
        elif til == 'en':
            msg = f"Language selected!\n\nHello, {ism}!\nChoose a section:"
        else:
            msg = f"Til tanlandi!\n\nSalom, {ism}!\nBolimni tanlang:"
        await update.message.reply_text(msg, reply_markup=markup)
        return

    orqaga = ["🔙 Orqaga", "🔙 Назад", "🔙 Back"]
    if text in orqaga:
        if uid in user_state:
            del user_state[uid]
        await update.message.reply_text("Asosiy menyu:", reply_markup=markup)
        return

    if uid in user_tarix:
        user_tarix.discard(uid)
        text_lotin = kiril_lotin(text)
        try:
            datetime.strptime(text_lotin.strip(), "%Y-%m-%d")
            await update.message.reply_text(tarix(uid, til, text_lotin.strip()), reply_markup=markup)
        except:
            await update.message.reply_text(tarix(uid, til), reply_markup=markup)
        return

    if uid in user_reset:
        user_reset.discard(uid)
        text_lotin = kiril_lotin(text).upper()
        if text_lotin in ["HA", "YES", "DA"]:
            conn = sqlite3.connect("yordamchi.db")
            cur = conn.cursor()
            cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='kirim'", (uid,))
            kirim = cur.fetchone()[0] or 0
            cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='harajat'", (uid,))
            harajat = cur.fetchone()[0] or 0
            qoldiq = kirim - harajat
            cur.execute("DELETE FROM moliya WHERE uid=?", (uid,))
            conn.commit()
            conn.close()
            if til == 'ru':
                msg = (f"Новый месяц начат!\n\n"
                       f"Прошлый доход: {kirim:,.0f} сум\n"
                       f"Прошлые расходы: {harajat:,.0f} сум\n"
                       f"━━━━━━━━━━━━━━━━━━━━\n"
                       f"Остаток: {qoldiq:,.0f} сум\n\n"
                       f"Добавить в новый месяц? ДА / НЕТ")
            elif til == 'en':
                msg = (f"New month started!\n\n"
                       f"Last income: {kirim:,.0f} sum\n"
                       f"Last expenses: {harajat:,.0f} sum\n"
                       f"━━━━━━━━━━━━━━━━━━━━\n"
                       f"Balance: {qoldiq:,.0f} sum\n\n"
                       f"Add to new month? YES / NO")
            else:
                msg = (f"Yangi oy boshlandi!\n\n"
                       f"Oldingi kirim: {kirim:,.0f} som\n"
                       f"Oldingi harajat: {harajat:,.0f} som\n"
                       f"━━━━━━━━━━━━━━━━━━━━\n"
                       f"Qoldiq: {qoldiq:,.0f} som\n\n"
                       f"Yangi oyga qoshamizmi? HA / YOQ")
            context.user_data['yangi_oy_qoldiq'] = qoldiq
            user_state[uid] = 'yangi_oy_confirm'
            await update.message.reply_text(msg, reply_markup=markup)
        else:
            if til == 'ru':
                msg = "Отменено!"
            elif til == 'en':
                msg = "Cancelled!"
            else:
                msg = "Bekor qilindi!"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    if uid in user_state and user_state[uid] == 'yangi_oy_confirm':
        del user_state[uid]
        text_lotin = kiril_lotin(text).upper()
        qoldiq = context.user_data.get('yangi_oy_qoldiq', 0)
        if text_lotin in ["HA", "YES", "DA"] and qoldiq > 0:
            saqlash(uid, "kirim", qoldiq, "Oldingi oydan qoldiq")
            if til == 'ru':
                msg = f"{qoldiq:,.0f} сум добавлено в новый месяц!"
            elif til == 'en':
                msg = f"{qoldiq:,.0f} sum added to new month!"
            else:
                msg = f"{qoldiq:,.0f} som yangi oyga qoshildi!"
            await update.message.reply_text(msg, reply_markup=markup)
        else:
            if til == 'ru':
                msg = "Начали с нуля!"
            elif til == 'en':
                msg = "Started fresh!"
            else:
                msg = "Noldan boshladik!"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    if uid in user_state and user_state[uid] == 'eslatma_vaqt':
        matn_data = context.user_data.get('eslatma_matn', '')
        text_lotin = kiril_lotin(text)
        try:
            vaqt = datetime.strptime(text_lotin.strip(), "%Y-%m-%d %H:%M")
            eslatma_saqlash(uid, matn_data, vaqt.strftime("%Y-%m-%d %H:%M"))
            del user_state[uid]
            if til == 'ru':
                msg = f"Напоминание сохранено!\n{matn_data}\n{vaqt.strftime('%Y-%m-%d %H:%M')}\nЗа 1 час придет уведомление!"
            elif til == 'en':
                msg = f"Reminder saved!\n{matn_data}\n{vaqt.strftime('%Y-%m-%d %H:%M')}\nYou get notified 1 hour before!"
            else:
                msg = f"Eslatma saqlandi!\n{matn_data}\n{vaqt.strftime('%Y-%m-%d %H:%M')}\n1 soat oldin xabar keladi!"
            await update.message.reply_text(msg, reply_markup=markup)
        except:
            await update.message.reply_text("Format: 2026-05-25 09:00", reply_markup=markup)
        return

    if uid in user_state and user_state[uid] in ['qarz_berdi_kim', 'qarz_oldi_kim']:
        tur = 'berdi' if user_state[uid] == 'qarz_berdi_kim' else 'oldi'
        context.user_data['qarz_kim'] = kiril_lotin(text)
        user_state[uid] = 'qarz_miqdor'
        context.user_data['qarz_tur'] = tur
        if til == 'ru':
            msg = "Введите сумму:\nНапример: 500000"
        elif til == 'en':
            msg = "Enter amount:\nExample: 500000"
        else:
            msg = "Miqdorni kiriting:\nMasalan: 500000"
        await update.message.reply_text(msg, reply_markup=get_qarz_markup(til))
        return

    if uid in user_state and user_state[uid] == 'qarz_miqdor':
        summa, _izoh = ajrat(text)
        if summa is None:
            await update.message.reply_text("Raqam kiriting!", reply_markup=get_qarz_markup(til))
            return
        context.user_data['qarz_summa'] = summa
        user_state[uid] = 'qarz_muddat'
        await update.message.reply_text(smart_features.t(til, 'ask_deadline'), reply_markup=get_qarz_markup(til))
        return

    if uid in user_state and user_state[uid] == 'qarz_muddat':
        try:
            muddat = smart_features.parse_date_input(text)
            if muddat is None:
                raise ValueError("sana")
            miqdor = context.user_data.get('qarz_summa', 0)
            kim = context.user_data.get('qarz_kim', '')
            tur = context.user_data.get('qarz_tur', 'berdi')
            qarz_saqlash(uid, tur, kim, miqdor, None if muddat == "skip" else muddat.isoformat())
            del user_state[uid]
            if tur == 'berdi':
                if til == 'ru':
                    msg = f"Долг записан!\n{kim} — {miqdor:,.0f} сум\n(Вы дали в долг)"
                elif til == 'en':
                    msg = f"Debt recorded!\n{kim} — {miqdor:,.0f} sum\n(You lent)"
                else:
                    msg = f"Qarz saqlandi!\n{kim} — {miqdor:,.0f} som\n(Siz bergan)"
            else:
                if til == 'ru':
                    msg = f"Долг записан!\n{kim} — {miqdor:,.0f} сум\n(Вы взяли в долг)"
                elif til == 'en':
                    msg = f"Debt recorded!\n{kim} — {miqdor:,.0f} sum\n(You borrowed)"
                else:
                    msg = f"Qarz saqlandi!\n{kim} — {miqdor:,.0f} som\n(Siz olgan)"
            if muddat != "skip":
                msg += smart_features.t(til, 'deadline_line', d=muddat.strftime('%d.%m.%Y'))
            await update.message.reply_text(msg, reply_markup=markup)
        except:
            await update.message.reply_text(smart_features.t(til, 'bad_deadline'), reply_markup=get_qarz_markup(til))
        return

    if uid in user_state:
        holat = user_state[uid]

        if holat == "eslatma":
            context.user_data['eslatma_matn'] = text
            user_state[uid] = 'eslatma_vaqt'
            if til == 'ru':
                msg = "Введите дату и время:\nФормат: 2026-05-25 09:00"
            elif til == 'en':
                msg = "Enter date and time:\nFormat: 2026-05-25 09:00"
            else:
                msg = "Sana va vaqtni kiriting:\nFormat: 2026-05-25 09:00"
            await update.message.reply_text(msg, reply_markup=markup)
            return

        del user_state[uid]
        try:
            miqdor, izoh = ajrat(text)
            if miqdor is None:
                raise ValueError("miqdor")
            izoh = kiril_lotin(izoh)
        except:
            if til == 'ru':
                msg = "Сначала сумму, потом описание!\nНапример: 50000 обед"
            elif til == 'en':
                msg = "First amount, then description!\nExample: 50000 lunch"
            else:
                msg = "Avval miqdor, keyin izoh!\nMasalan: 50000 tushlik"
            await update.message.reply_text(msg, reply_markup=markup)
            return

        sana = now_local().strftime("%d-%m-%Y %H:%M")
        if holat == "kirim":
            saqlash(uid, "kirim", miqdor, izoh)
            if til == 'ru':
                msg = f"Доход добавлен!\n+{miqdor:,.0f} сум\n{izoh}\n{sana}"
            elif til == 'en':
                msg = f"Income added!\n+{miqdor:,.0f} sum\n{izoh}\n{sana}"
            else:
                msg = f"Kirim qoshildi!\n+{miqdor:,.0f} som\n{izoh}\n{sana}"
            await update.message.reply_text(msg, reply_markup=markup)
        elif holat == "harajat":
            saqlash(uid, "harajat", miqdor, izoh, detect_category(text))
            if til == 'ru':
                msg = f"Расход добавлен!\n-{miqdor:,.0f} сум\n{izoh}\n{sana}"
            elif til == 'en':
                msg = f"Expense added!\n-{miqdor:,.0f} sum\n{izoh}\n{sana}"
            else:
                msg = f"Harajat qoshildi!\n-{miqdor:,.0f} som\n{izoh}\n{sana}"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    kirim = ["💰 Pul tushdi", "💰 Пришли деньги", "💰 Got money"]
    harajat = ["🛒 Xarajat qildim", "🛒 Потратил", "🛒 Spent money"]
    balans = ["💼 Jami pullarim", "💼 Мои деньги", "💼 Total money"]
    eslatma = ["🔔 Eslatma", "🔔 Напоминание", "🔔 Reminder"]
    valyuta = ["💱 Valyuta kursi", "💱 Курс валют", "💱 Exchange rate"]
    foydalanuvchi = ["👥 Foydalanuvchilar", "👥 Пользователи", "👥 Users"]
    maslahat = ["💡 Foydali malumot", "💡 Совет", "💡 Tip"]
    tarix_btn = ["📅 Tarix", "📅 История", "📅 History"]
    qarz_btn = ["💳 Qarzlar", "💳 Долги", "💳 Debts"]
    yangioy = ["🔄 Yangi oy", "🔄 Новый месяц", "🔄 New month"]
    qarz_berdi = ["📤 Qarz berdim", "📤 Я дал в долг", "📤 I lent money"]
    qarz_oldi = ["📥 Qarz oldim", "📥 Я взял в долг", "📥 I borrowed money"]
    qarz_royxat = ["📋 Qarzlar royxati", "📋 Список долгов", "📋 Debt list"]
    qarz_tolandi = ["✅ Qarz tolandi", "✅ Долг погашен", "✅ Debt paid"]

    if text in kirim:
        user_state[uid] = "kirim"
        if til == 'ru':
            msg = "Введите сумму и описание:\nНапример: 8500000 зарплата"
        elif til == 'en':
            msg = "Enter amount and description:\nExample: 8500000 salary"
        else:
            msg = "Miqdor va izoh yozing:\nMasalan: 8500000 oylik maosh"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in harajat:
        user_state[uid] = "harajat"
        if til == 'ru':
            msg = "Введите сумму и описание:\nНапример: 35000 обед"
        elif til == 'en':
            msg = "Enter amount and description:\nExample: 35000 lunch"
        else:
            msg = "Miqdor va izoh yozing:\nMasalan: 35000 tushlik"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in balans:
        await update.message.reply_text(hisobot(uid, til), reply_markup=markup)
    elif text in eslatma:
        user_state[uid] = "eslatma"
        if til == 'ru':
            msg = "Введите текст напоминания:"
        elif til == 'en':
            msg = "Enter reminder text:"
        else:
            msg = "Eslatma matnini yozing:"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in valyuta:
        kurs = await valyuta_kursi(til)
        await update.message.reply_text(kurs, reply_markup=markup)
    elif text in foydalanuvchi:
        soni = foydalanuvchi_soni()
        if til == 'ru':
            msg = f"ПОЛЬЗОВАТЕЛИ\n━━━━━━━━━━━━━━━━━━━━\nБотом пользуются {soni} человек!"
        elif til == 'en':
            msg = f"USERS\n━━━━━━━━━━━━━━━━━━━━\n{soni} people using this bot!"
        else:
            msg = f"FOYDALANUVCHILAR\n━━━━━━━━━━━━━━━━━━━━\nHozir {soni} ta kishi botdan foydalanmoqda!"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in maslahat:
        if til == 'ru':
            msg = f"СОВЕТ ДНЯ\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['ru'])}"
        elif til == 'en':
            msg = f"TIP OF THE DAY\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['en'])}"
        else:
            msg = f"BUGUNGI MASLAHAT\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['uz'])}"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in tarix_btn:
        user_tarix.add(uid)
        if til == 'ru':
            msg = "Введите дату:\nФормат: 2026-05-20\n\nИли нажмите любую кнопку для сегодня"
        elif til == 'en':
            msg = "Enter date:\nFormat: 2026-05-20\n\nOr press any button for today"
        else:
            msg = "Sana kiriting:\nFormat: 2026-05-20\n\nYoki bugungi kun uchun istalgan tugma bosing"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in qarz_btn:
        await update.message.reply_text(
            qarzlar_korsatish(uid, til),
            reply_markup=get_qarz_markup(til)
        )
    elif text in qarz_berdi:
        user_state[uid] = 'qarz_berdi_kim'
        if til == 'ru':
            msg = "Кому дали в долг? Напишите имя:"
        elif til == 'en':
            msg = "Who did you lend to? Write name:"
        else:
            msg = "Kimga qarz berdingiz? Ism yozing:"
        await update.message.reply_text(msg, reply_markup=get_qarz_markup(til))
    elif text in qarz_oldi:
        user_state[uid] = 'qarz_oldi_kim'
        if til == 'ru':
            msg = "От кого взяли в долг? Напишите имя:"
        elif til == 'en':
            msg = "Who did you borrow from? Write name:"
        else:
            msg = "Kimdan qarz oldingiz? Ism yozing:"
        await update.message.reply_text(msg, reply_markup=get_qarz_markup(til))
    elif text in qarz_royxat:
        await update.message.reply_text(qarzlar_korsatish(uid, til), reply_markup=get_qarz_markup(til))
    elif text in qarz_tolandi:
        if til == 'ru':
            msg = "Введите номер долга:\nНапример: /qarz_tolash 3"
        elif til == 'en':
            msg = "Enter debt number:\nExample: /qarz_tolash 3"
        else:
            msg = "Qarz raqamini kiriting:\nMasalan: /qarz_tolash 3"
        await update.message.reply_text(msg, reply_markup=get_qarz_markup(til))
    elif text in yangioy:
        user_reset.add(uid)
        if til == 'ru':
            msg = "Начать новый месяц?\nЗаписи будут подсчитаны!\n\nДА / НЕТ"
        elif til == 'en':
            msg = "Start new month?\nRecords will be counted!\n\nYES / NO"
        else:
            msg = "Yangi oy boshlashni xohlaysizmi?\nYozuvlar hisoblanadi!\n\nHA / YOQ"
        await update.message.reply_text(msg, reply_markup=markup)
    else:
        if uid in user_tarix:
            user_tarix.discard(uid)
            await update.message.reply_text(tarix(uid, til), reply_markup=markup)
        else:
            if til == 'ru':
                msg = "Используйте кнопки"
            elif til == 'en':
                msg = "Use the buttons"
            else:
                msg = "Tugmalardan foydalaning"
            await update.message.reply_text(msg, reply_markup=markup)

async def post_init(app):
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_eslatmalar, 'interval', minutes=10, args=[app])
    smart_features.schedule_reminders(
        scheduler, app.bot,
        get_open_debts=get_open_debts_for_reminders,
        get_lang=get_til,
        state_db="yordamchi.db",
    )
    scheduler.start()

def main():
    init_db()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ochir", ochir_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("qarz_tolash", qarz_tolash_cmd))
    app.add_handler(CommandHandler("muddat", muddat_cmd))
    smart_features.register_handlers(app, get_lang=get_til, save_entry=sf_save_entry)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()
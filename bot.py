

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import sqlite3
from datetime import datetime, timedelta
import random
import os

TOKEN = os.environ.get("TOKEN", "8601820988:AAGPkG3QiUbR9gG8-4rXTxVGYU9tkP22Vh0")

MASLAHATLAR = {
    'uz': [
        "50/30/20 qoidasi:\n50% zaruriy, 30% istaklar, 20% jamgharma",
        "Kuniga 10.000 tejasangiz, oyda 300.000 buladi!",
        "Xarid qilishdan oldin 24 soat kuting!",
        "Talimga qilgan xarajat eng foydali investitsiya!",
        "Har oy hisobingizni tekshiring!"
    ],
    'ru': [
        "Правило 50/30/20:\n50% нужды, 30% желания, 20% накопления",
        "Экономя 10.000 в день — 300.000 в месяц!",
        "Подождите 24 часа перед покупкой!",
        "Инвестиции в обучение — лучшее вложение!",
        "Проверяйте баланс каждый месяц!"
    ],
    'en': [
        "50/30/20 rule:\n50% needs, 30% wants, 20% savings",
        "Save 10.000 daily — 300.000 monthly!",
        "Wait 24 hours before any purchase!",
        "Investment in education is the best!",
        "Check your balance every month!"
    ]
}

TIL_KEYBOARD = ReplyKeyboardMarkup([
    ["🇺🇿 O'zbek", "🇷🇺 Русский", "🇬🇧 English"]
], resize_keyboard=True)

def get_markup(til):
    if til == 'ru':
        keyboard = [
            ["💰 Пришли деньги", "🛒 Потратил"],
            ["💼 Сколько осталось", "🔔 Напоминание"],
            ["👥 Пользователи", "💡 Совет"],
            ["🔄 Новый месяц"]
        ]
    elif til == 'en':
        keyboard = [
            ["💰 Got money", "🛒 Spent money"],
            ["💼 How much left", "🔔 Reminder"],
            ["👥 Users", "💡 Tip"],
            ["🔄 New month"]
        ]
    else:
        keyboard = [
            ["💰 Pul tushdi", "🛒 Xarajat qildim"],
            ["💼 Qancha pul qoldi", "🔔 Eslatma"],
            ["👥 Foydalanuvchilar", "💡 Foydali malumot"],
            ["🔄 Yangi oy"]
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
    conn.commit()
    conn.close()

def foydalanuvchi_qoshish(uid, ism):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT uid FROM foydalanuvchilar WHERE uid=?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO foydalanuvchilar (uid, ism, til, qoshilgan) VALUES (?, ?, 'uz', ?)",
                    (uid, ism, datetime.now().strftime("%Y-%m-%d")))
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

def saqlash(uid, tur, miqdor, izoh):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO moliya (uid, tur, miqdor, izoh, sana) VALUES (?, ?, ?, ?, ?)",
                (uid, tur, miqdor, izoh, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def eslatma_saqlash(uid, matn, vaqt):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO eslatmalar (uid, matn, vaqt, yuborildi) VALUES (?, ?, ?, 0)",
                (uid, matn, vaqt))
    conn.commit()
    conn.close()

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
        return "📭 Hozircha eslatmalar yoq!"
    if til == 'ru':
        matn = "🔔 МОИ НАПОМИНАНИЯ\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "\nУдалить: /ochir 3"
    elif til == 'en':
        matn = "🔔 MY REMINDERS\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "\nDelete: /ochir 3"
    else:
        matn = "🔔 ESLATMALARIM\n━━━━━━━━━━━━━━━━━━━━\n\n"
        suffix = "\nOchirish: /ochir 3"
    for row in rows:
        matn += f"#{row[0]} — {row[1]}\n⏰ {row[2]}\n\n"
    matn += suffix
    return matn

def hisobot(uid, til):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='kirim'", (uid,))
    kirim = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='harajat'", (uid,))
    harajat = cur.fetchone()[0] or 0
    conn.close()
    qoldiq = kirim - harajat
    icon = "✅" if qoldiq > 0 else "❌"
    if til == 'ru':
        return (f"📊 ФИНАНСОВЫЙ ОТЧЁТ\n━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Доход:   +{kirim:,.0f} сум\n"
                f"🛒 Расход:  -{harajat:,.0f} сум\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"{icon} Остаток: {qoldiq:,.0f} сум")
    elif til == 'en':
        return (f"📊 FINANCIAL REPORT\n━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 Income:  +{kirim:,.0f} sum\n"
                f"🛒 Expense: -{harajat:,.0f} sum\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"{icon} Balance: {qoldiq:,.0f} sum")
    return (f"📊 OYLIK HISOBOT\n━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 Kirim:   +{kirim:,.0f} som\n"
            f"🛒 Harajat: -{harajat:,.0f} som\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{icon} Qoldiq: {qoldiq:,.0f} som")

user_state = {}
user_reset = set()
user_til_tanlash = set()

async def check_eslatmalar(app):
    now = datetime.now()
    eslatma_vaqt = now + timedelta(hours=1)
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
                    xabar = f"🔔 НАПОМИНАНИЕ!\n\n📌 {matn}\n⏰ Время: {vaqt}\n\n1 час осталось!"
                elif til == 'en':
                    xabar = f"🔔 REMINDER!\n\n📌 {matn}\n⏰ Time: {vaqt}\n\n1 hour left!"
                else:
                    xabar = f"🔔 ESLATMA!\n\n📌 {matn}\n⏰ Vaqt: {vaqt}\n\n1 soat qoldi!"
                await app.bot.send_message(chat_id=uid, text=xabar)
                cur.execute("UPDATE eslatmalar SET yuborildi=1 WHERE id=?", (eid,))
        except:
            pass
    conn.commit()
    conn.close()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    uid = update.message.from_user.id
    ism = update.message.from_user.first_name or "Dostim"
    foydalanuvchi_qoshish(uid, ism)
    soni = foydalanuvchi_soni()
    user_til_tanlash.add(uid)
    await update.message.reply_text(
        f"👋 Salom / Привет / Hello, {ism}!\n\n"
        f"🤖 Shaxsiy Moliyaviy Yordamchi\n"
        f"💼 Personal Finance Assistant\n\n"
        f"👥 Foydalanuvchilar / Users: {soni} ta\n\n"
        f"🌍 Tilni tanlang / Choose language:",
        reply_markup=TIL_KEYBOARD
    )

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
        await update.message.reply_text(f"✅ #{eid} ochirildi!", reply_markup=markup)
    except:
        await update.message.reply_text("Raqam kiriting!", reply_markup=markup)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    text = update.message.text
    til = get_til(uid)
    markup = get_markup(til)

    # Til tanlash
    if uid in user_til_tanlash:
        if "O'zbek" in text:
            set_til(uid, 'uz')
            til = 'uz'
        elif "Русский" in text:
            set_til(uid, 'ru')
            til = 'ru'
        elif "English" in text:
            set_til(uid, 'en')
            til = 'en'
        else:
            await update.message.reply_text("🌍 Tilni tanlang:", reply_markup=TIL_KEYBOARD)
            return
        user_til_tanlash.discard(uid)
        markup = get_markup(til)
        ism = update.message.from_user.first_name or "Dostim"
        if til == 'ru':
            salom = f"✅ Язык выбран!\n\nПривет, {ism}! Выберите раздел:"
        elif til == 'en':
            salom = f"✅ Language selected!\n\nHello, {ism}! Choose a section:"
        else:
            salom = f"✅ Til tanlandi!\n\nSalom, {ism}! Bo'limni tanlang:"
        await update.message.reply_text(salom, reply_markup=markup)
        return

    # Reset tasdiqlash
    if uid in user_reset:
        user_reset.discard(uid)
        if text.upper() in ["HA", "YES", "DA"]:
            conn = sqlite3.connect("yordamchi.db")
            cur = conn.cursor()
            cur.execute("DELETE FROM moliya WHERE uid=?", (uid,))
            conn.commit()
            conn.close()
            if til == 'ru':
                msg = "✅ Новый месяц начат!"
            elif til == 'en':
                msg = "✅ New month started!"
            else:
                msg = "✅ Yangi oy boshlandi!"
            await update.message.reply_text(msg, reply_markup=markup)
        else:
            if til == 'ru':
                msg = "❌ Отменено!"
            elif til == 'en':
                msg = "❌ Cancelled!"
            else:
                msg = "❌ Bekor qilindi!"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    # Eslatma vaqt kiritish
    if uid in user_state and user_state[uid] == 'eslatma_vaqt':
        matn_data = context.user_data.get('eslatma_matn', '')
        try:
            vaqt = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
            eslatma_saqlash(uid, matn_data, vaqt.strftime("%Y-%m-%d %H:%M"))
            del user_state[uid]
            if til == 'ru':
                msg = f"✅ Напоминание сохранено!\n📌 {matn_data}\n⏰ {vaqt.strftime('%Y-%m-%d %H:%M')}\n\nЗа 1 час до этого вы получите уведомление!"
            elif til == 'en':
                msg = f"✅ Reminder saved!\n📌 {matn_data}\n⏰ {vaqt.strftime('%Y-%m-%d %H:%M')}\n\nYou will get a notification 1 hour before!"
            else:
                msg = f"✅ Eslatma saqlandi!\n📌 {matn_data}\n⏰ {vaqt.strftime('%Y-%m-%d %H:%M')}\n\n1 soat oldin xabar keladi!"
            await update.message.reply_text(msg, reply_markup=markup)
        except:
            if til == 'ru':
                msg = "❗ Формат: 2026-05-25 09:00"
            elif til == 'en':
                msg = "❗ Format: 2026-05-25 09:00"
            else:
                msg = "❗ Format: 2026-05-25 09:00"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    # Holat
    if uid in user_state:
        holat = user_state[uid]

        if holat == "eslatma":
            context.user_data['eslatma_matn'] = text
            user_state[uid] = 'eslatma_vaqt'
            if til == 'ru':
                msg = "⏰ Теперь введите дату и время:\nФормат: 2026-05-25 09:00"
            elif til == 'en':
                msg = "⏰ Now enter date and time:\nFormat: 2026-05-25 09:00"
            else:
                msg = "⏰ Endi sana va vaqtni kiriting:\nFormat: 2026-05-25 09:00"
            await update.message.reply_text(msg, reply_markup=markup)
            return

        del user_state[uid]
        qismlar = text.replace(",", "").replace(".", "").split(maxsplit=1)
        try:
            miqdor = float(qismlar[0])
            izoh = qismlar[1] if len(qismlar) > 1 else "-"
        except:
            if til == 'ru':
                msg = "❗ Сначала сумму, потом описание!\nНапример: 50000 обед"
            elif til == 'en':
                msg = "❗ First amount, then description!\nExample: 50000 lunch"
            else:
                msg = "❗ Avval miqdor, keyin izoh!\nMasalan: 50000 tushlik"
            await update.message.reply_text(msg, reply_markup=markup)
            return

        sana = datetime.now().strftime("%d-%m-%Y %H:%M")
        if holat == "kirim":
            saqlash(uid, "kirim", miqdor, izoh)
            if til == 'ru':
                msg = f"✅ Доход сохранён!\n💰 +{miqdor:,.0f} сум\n📝 {izoh}\n📅 {sana}"
            elif til == 'en':
                msg = f"✅ Income saved!\n💰 +{miqdor:,.0f} sum\n📝 {izoh}\n📅 {sana}"
            else:
                msg = f"✅ Kirim saqlandi!\n💰 +{miqdor:,.0f} som\n📝 {izoh}\n📅 {sana}"
            await update.message.reply_text(msg, reply_markup=markup)
        elif holat == "harajat":
            saqlash(uid, "harajat", miqdor, izoh)
            if til == 'ru':
                msg = f"✅ Расход сохранён!\n🛒 -{miqdor:,.0f} сум\n📝 {izoh}\n📅 {sana}"
            elif til == 'en':
                msg = f"✅ Expense saved!\n🛒 -{miqdor:,.0f} sum\n📝 {izoh}\n📅 {sana}"
            else:
                msg = f"✅ Harajat saqlandi!\n🛒 -{miqdor:,.0f} som\n📝 {izoh}\n📅 {sana}"
            await update.message.reply_text(msg, reply_markup=markup)
        return

    # Asosiy tugmalar
    kirim = ["💰 Pul tushdi", "💰 Пришли деньги", "💰 Got money"]
    harajat = ["🛒 Xarajat qildim", "🛒 Потратил", "🛒 Spent money"]
    qoldi = ["💼 Qancha pul qoldi", "💼 Сколько осталось", "💼 How much left"]
    eslatma = ["🔔 Eslatma", "🔔 Напоминание", "🔔 Reminder"]
    foydalanuvchi = ["👥 Foydalanuvchilar", "👥 Пользователи", "👥 Users"]
    maslahat = ["💡 Foydali malumot", "💡 Совет", "💡 Tip"]
    yangioy = ["🔄 Yangi oy", "🔄 Новый месяц", "🔄 New month"]

    if text in kirim:
        user_state[uid] = "kirim"
        if til == 'ru':
            msg = "💰 Введите сумму и описание:\nНапример: 8500000 зарплата"
        elif til == 'en':
            msg = "💰 Enter amount and description:\nExample: 8500000 salary"
        else:
            msg = "💰 Miqdor va izoh yozing:\nMasalan: 8500000 oylik maosh"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in harajat:
        user_state[uid] = "harajat"
        if til == 'ru':
            msg = "🛒 Введите сумму и описание:\nНапример: 35000 обед"
        elif til == 'en':
            msg = "🛒 Enter amount and description:\nExample: 35000 lunch"
        else:
            msg = "🛒 Miqdor va izoh yozing:\nMasalan: 35000 tushlik"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in qoldi:
        await update.message.reply_text(hisobot(uid, til), reply_markup=markup)
    elif text in eslatma:
        user_state[uid] = "eslatma"
        if til == 'ru':
            msg = "🔔 Введите текст напоминания:"
        elif til == 'en':
            msg = "🔔 Enter reminder text:"
        else:
            msg = "🔔 Eslatma matnini yozing:"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in foydalanuvchi:
        soni = foydalanuvchi_soni()
        if til == 'ru':
            msg = f"👥 ПОЛЬЗОВАТЕЛИ\n━━━━━━━━━━━━━━━━━━━━\nСейчас ботом пользуются\n{soni} человек! 🎉"
        elif til == 'en':
            msg = f"👥 USERS\n━━━━━━━━━━━━━━━━━━━━\n{soni} people are using\nthis bot right now! 🎉"
        else:
            msg = f"👥 FOYDALANUVCHILAR\n━━━━━━━━━━━━━━━━━━━━\nHozir {soni} ta kishi\nbotdan foydalanmoqda! 🎉"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in maslahat:
        if til == 'ru':
            msg = f"💡 СОВЕТ ДНЯ\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['ru'])}"
        elif til == 'en':
            msg = f"💡 TIP OF THE DAY\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['en'])}"
        else:
            msg = f"💡 BUGUNGI MASLAHAT\n━━━━━━━━━━━━━━━━━━━━\n\n{random.choice(MASLAHATLAR['uz'])}"
        await update.message.reply_text(msg, reply_markup=markup)
    elif text in yangioy:
        user_reset.add(uid)
        if til == 'ru':
            msg = "⚠️ Начать новый месяц?\nВсе записи удалятся!\n\nДа / Нет"
        elif til == 'en':
            msg = "⚠️ Start new month?\nAll records will be deleted!\n\nYes / No"
        else:
            msg = "⚠️ Yangi oy boshlashni xohlaysizmi?\nBarcha yozuvlar ochiriladi!\n\nHA / YOQ"
        await update.message.reply_text(msg, reply_markup=markup)
    else:
        if til == 'ru':
            msg = "📌 Используйте кнопки 👆"
        elif til == 'en':
            msg = "📌 Use the buttons 👆"
        else:
            msg = "📌 Tugmalardan foydalaning 👆"
        await update.message.reply_text(msg, reply_markup=markup)

async def post_init(app):
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_eslatmalar, 'interval', minutes=10, args=[app])
    scheduler.start()

def main():
    init_db()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ochir", ochir_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()

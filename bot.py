
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import sqlite3
from datetime import datetime
import random
import os

TOKEN = os.environ.get("TOKEN", "8601820988:AAGPkG3QiUbR9gG8-4rXTxVGYU9tkP22Vh0")

MASLAHATLAR = [
    "50/30/20 qoidasi:\n50% zaruriy, 30% istaklar, 20% jamgharma",
    "Kuniga 10.000 tejasangiz, oyda 300.000 buladi!",
    "Xarid qilishdan oldin 24 soat kuting!",
    "Talimga qilgan xarajat eng foydali investitsiya!",
    "Har oy hisobingizni tekshiring!",
    "Kichik xarajatlar yigilib katta buladi!",
    "Oylik maqsad quyung va unga ering!"
]

keyboard = [
    ["💰 Pul tushdi", "🛒 Xarajat qildim"],
    ["💼 Qancha pul qoldi", "🔔 Eslatma"],
    ["👥 Foydalanuvchilar", "💡 Foydali malumot"],
    ["🔄 Yangi oy"]
]
markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

user_state = {}
user_reset = set()

def init_db():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS foydalanuvchilar (
        uid INTEGER PRIMARY KEY,
        ism TEXT,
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
        sana TEXT
    )""")
    conn.commit()
    conn.close()

def foydalanuvchi_qoshish(uid, ism):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT uid FROM foydalanuvchilar WHERE uid=?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO foydalanuvchilar (uid, ism, qoshilgan) VALUES (?, ?, ?)",
                    (uid, ism, datetime.now().strftime("%Y-%m-%d")))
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

def eslatma_saqlash(uid, matn):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO eslatmalar (uid, matn, sana) VALUES (?, ?, ?)",
                (uid, matn, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def hisobot(uid):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='kirim'", (uid,))
    kirim = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE uid=? AND tur='harajat'", (uid,))
    harajat = cur.fetchone()[0] or 0
    conn.close()
    qoldiq = kirim - harajat
    if qoldiq > 0:
        qoldiq_icon = "✅"
    elif qoldiq == 0:
        qoldiq_icon = "⚠️"
    else:
        qoldiq_icon = "❌"
    return (
        f"📊 OYLIK HISOBOT\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Jami kirim:    +{kirim:,.0f} som\n"
        f"🛒 Jami harajat:  -{harajat:,.0f} som\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{qoldiq_icon} Qoldiq: {qoldiq:,.0f} som"
    )

def eslatmalar(uid):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, matn, sana FROM eslatmalar WHERE uid=? ORDER BY id DESC", (uid,))
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return "📭 Hozircha eslatmalar yoq!"
    matn = "🔔 ESLATMALARIM\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for row in rows:
        matn += f"#{row[0]} — {row[1]}\n📅 {row[2]}\n\n"
    matn += "Ochirish: /ochir 3"
    return matn

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    uid = update.message.from_user.id
    ism = update.message.from_user.first_name or "Do'stim"
    foydalanuvchi_qoshish(uid, ism)
    soni = foydalanuvchi_soni()
    await update.message.reply_text(
        f"👋 Salom, {ism}!\n\n"
        f"🤖 Men — Shaxsiy Moliyaviy Yordamchingizman!\n\n"
        f"📌 Nima qila olaman:\n"
        f"• 💰 Kirim va xarajatlaringizni kuzatish\n"
        f"• 💼 Qancha pul qolganini hisoblash\n"
        f"• 🔔 Eslatmalar yuborish\n"
        f"• 💡 Foydali moliyaviy maslahatlar\n\n"
        f"👥 Hozir botdan {soni} ta kishi foydalanmoqda!\n\n"
        f"👇 Quyidagi tugmalardan birini tanlang:",
        reply_markup=markup
    )

async def ochir_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    if not context.args:
        await update.message.reply_text("Masalan: /ochir 3", reply_markup=markup)
        return
    try:
        eid = int(context.args[0])
        conn = sqlite3.connect("yordamchi.db")
        cur = conn.cursor()
        cur.execute("DELETE FROM eslatmalar WHERE id=? AND uid=?", (eid, uid))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ #{eid} eslatma ochirildi!", reply_markup=markup)
    except:
        await update.message.reply_text("Raqam kiriting! Masalan: /ochir 3", reply_markup=markup)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    text = update.message.text

    if uid in user_reset:
        user_reset.discard(uid)
        if text.upper() in ["HA", "YES", "ДА"]:
            conn = sqlite3.connect("yordamchi.db")
            cur = conn.cursor()
            cur.execute("DELETE FROM moliya WHERE uid=?", (uid,))
            conn.commit()
            conn.close()
            await update.message.reply_text(
                "✅ Yangi oy boshlandi!\nBarcha yozuvlar tozalandi. Omad! 🚀",
                reply_markup=markup
            )
        else:
            await update.message.reply_text("❌ Bekor qilindi!", reply_markup=markup)
        return

    if uid in user_state:
        holat = user_state[uid]
        del user_state[uid]

        if holat == "eslatma":
            eslatma_saqlash(uid, text)
            await update.message.reply_text(
                f"✅ Eslatma saqlandi!\n📌 {text}",
                reply_markup=markup
            )
            return

        qismlar = text.replace(",", "").replace(".", "").split(maxsplit=1)
        try:
            miqdor = float(qismlar[0])
            izoh = qismlar[1] if len(qismlar) > 1 else "-"
        except:
            await update.message.reply_text(
                "❗ Avval miqdor, keyin izoh yozing!\nMasalan: 50000 tushlik",
                reply_markup=markup
            )
            return

        sana = datetime.now().strftime("%d-%m-%Y %H:%M")
        if holat == "kirim":
            saqlash(uid, "kirim", miqdor, izoh)
            await update.message.reply_text(
                f"✅ Kirim saqlandi!\n\n"
                f"💰 Miqdor: +{miqdor:,.0f} som\n"
                f"📝 Izoh: {izoh}\n"
                f"📅 Sana: {sana}",
                reply_markup=markup
            )
        elif holat == "harajat":
            saqlash(uid, "harajat", miqdor, izoh)
            await update.message.reply_text(
                f"✅ Harajat saqlandi!\n\n"
                f"🛒 Miqdor: -{miqdor:,.0f} som\n"
                f"📝 Izoh: {izoh}\n"
                f"📅 Sana: {sana}",
                reply_markup=markup
            )
        return

    if text == "💰 Pul tushdi":
        user_state[uid] = "kirim"
        await update.message.reply_text(
            "💰 Qancha pul tushdi?\n\n"
            "Miqdor va izoh yozing:\n"
            "Masalan: 8500000 oylik maosh",
            reply_markup=markup
        )
    elif text == "🛒 Xarajat qildim":
        user_state[uid] = "harajat"
        await update.message.reply_text(
            "🛒 Qancha xarajat qildingiz?\n\n"
            "Miqdor va izoh yozing:\n"
            "Masalan: 35000 tushlik",
            reply_markup=markup
        )
    elif text == "💼 Qancha pul qoldi":
        await update.message.reply_text(hisobot(uid), reply_markup=markup)
    elif text == "🔔 Eslatma":
        user_state[uid] = "eslatma"
        await update.message.reply_text(
            "🔔 Eslatma matnini yozing:\n\n"
            "Masalan: Ertaga soat 9 da shifokor",
            reply_markup=markup
        )
    elif text == "📋 Eslatmalarim":
        await update.message.reply_text(eslatmalar(uid), reply_markup=markup)
    elif text == "👥 Foydalanuvchilar":
        soni = foydalanuvchi_soni()
        await update.message.reply_text(
            f"👥 FOYDALANUVCHILAR\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Hozir botdan {soni} ta kishi\n"
            f"foydalanmoqda! 🎉",
            reply_markup=markup
        )
    elif text == "💡 Foydali malumot":
        await update.message.reply_text(
            f"💡 BUGUNGI MASLAHAT\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"{random.choice(MASLAHATLAR)}",
            reply_markup=markup
        )
    elif text == "🔄 Yangi oy":
        user_reset.add(uid)
        await update.message.reply_text(
            "⚠️ YANGI OY\n\n"
            "Barcha moliyaviy yozuvlar\n"
            "o'chiriladi!\n\n"
            "Davom etish uchun: HA\n"
            "Bekor qilish uchun: YOQ",
            reply_markup=markup
        )
    else:
        await update.message.reply_text(
            "📌 Tugmalardan foydalaning 👆",
            reply_markup=markup
        )

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ochir", ochir_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()

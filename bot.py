



from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import sqlite3
from datetime import datetime
import random

TOKEN = "8601820988:AAGPkG3QiUbR9gG8-4rXTxVGYU9tkP22Vh0"

MASLAHATLAR = [
    "50/30/20 qoidasi:\n• 50% zaruriy xarajatlar\n• 30% istaklar\n• 20% jamgharma",
    "Har oy oxirida hisobingizni tekshiring — kichik xarajatlar yigilib katta buladi!",
    "Biror narsa sotib olishdan oldin 24 soat kuting — kerak bulsa keyin olasiz.",
    "Kuniga 10.000 so'm tejasangiz, oyda 300.000 so'm buladi!",
    "Talimga qilgan xarajat — eng foydali investitsiya!",
    "Oziq-ovqatga rejali xarid qiling — royxat tuzib boring!",
    "Internet va obunalarni tekshiring — keraksiz tuluvlar kup buladi.",
    "Maqsad quyung: 3 oyda qancha tejashni rejalashtiring!",
    "Kichik mablag tejash odatini shakllantiring — har kuni 5.000 so'm ham yilda 1.825.000 so'm!",
    "Kredit kartadan ehtiyotkorlik bilan foydalaning — foizlar sezilmay yigiladi."
]

def init_db():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS moliya (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tur TEXT,
        miqdor REAL,
        izoh TEXT,
        sana TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS eslatmalar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        matn TEXT,
        sana TEXT
    )""")
    conn.commit()
    conn.close()

def saqlash(tur, miqdor, izoh):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO moliya (tur, miqdor, izoh, sana) VALUES (?, ?, ?, ?)",
                (tur, miqdor, izoh, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def eslatma_saqlash(matn):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO eslatmalar (matn, sana) VALUES (?, ?)",
                (matn, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

def eslatma_ochirish(eslatma_id):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id FROM eslatmalar WHERE id=?", (eslatma_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return False
    cur.execute("DELETE FROM eslatmalar WHERE id=?", (eslatma_id,))
    conn.commit()
    conn.close()
    return True

def yozuv_ochirish(yozuv_id):
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id FROM moliya WHERE id=?", (yozuv_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return False
    cur.execute("DELETE FROM moliya WHERE id=?", (yozuv_id,))
    conn.commit()
    conn.close()
    return True

def oylik_reset():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM moliya")
    conn.commit()
    conn.close()

def eslatmalar_korsatish():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, matn, sana FROM eslatmalar ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return "Hozircha eslatmalar yoq!"
    matn = "ESLATMALAR ROYXATI\n\n"
    for row in rows:
        matn += f"#{row[0]} {row[1]}\n{row[2]}\n\n"
    matn += "Ochirish uchun: /ochir 3"
    return matn

def oxirgi_korsatish():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT id, tur, miqdor, izoh, sana FROM moliya ORDER BY id DESC LIMIT 5")
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return "Hozircha yozuvlar yoq!"
    matn = "OXIRGI 5 TA YOZUV\n\n"
    for row in rows:
        if row[1] == "kirim":
            icon = "💰"
            sign = "+"
        elif row[1] == "harajat":
            icon = "🛒"
            sign = "-"
        elif row[1] == "majburiy":
            icon = "🔒"
            sign = "-"
        else:
            icon = "📚"
            sign = "-"
        matn += f"#{row[0]} {icon} {sign}{row[2]:,.0f} som — {row[3]}\n{row[4]}\n\n"
    matn += "Yozuvni ochirish uchun: /oyozuv 3"
    return matn

def bugungi_hisobot():
    bugun = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='kirim' AND sana LIKE ?", (bugun+"%",))
    kirim = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='harajat' AND sana LIKE ?", (bugun+"%",))
    harajat = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='majburiy' AND sana LIKE ?", (bugun+"%",))
    majburiy = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='dars' AND sana LIKE ?", (bugun+"%",))
    dars = cur.fetchone()[0] or 0
    conn.close()
    qoldiq = kirim - harajat - majburiy - dars
    return (f"BUGUNGI HISOBOT\n"
            f"{bugun}\n\n"
            f"💰 Kirim: +{kirim:,.0f} som\n"
            f"🛒 Harajat: -{harajat:,.0f} som\n"
            f"🔒 Majburiy: -{majburiy:,.0f} som\n"
            f"📚 Darslar: -{dars:,.0f} som\n"
            f"━━━━━━━━━━━━━━\n"
            f"💼 Qoldiq: {qoldiq:,.0f} som")

def oylik_hisobot():
    conn = sqlite3.connect("yordamchi.db")
    cur = conn.cursor()
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='kirim'")
    kirim = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='harajat'")
    harajat = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='majburiy'")
    majburiy = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(miqdor) FROM moliya WHERE tur='dars'")
    dars = cur.fetchone()[0] or 0
    conn.close()
    qoldiq = kirim - harajat - majburiy - dars
    return (f"OYLIK HISOBOT\n\n"
            f"💰 Kirim: +{kirim:,.0f} som\n"
            f"🛒 Harajat: -{harajat:,.0f} som\n"
            f"🔒 Majburiy: -{majburiy:,.0f} som\n"
            f"📚 Darslar: -{dars:,.0f} som\n"
            f"━━━━━━━━━━━━━━\n"
            f"💼 Qoldiq: {qoldiq:,.0f} som")

keyboard = [
    ["💰 Oylik kirim", "🛒 Kunlik harajat"],
    ["🔒 Majburiy tolov", "📚 Online darslar"],
    ["🔔 Eslatma", "💡 Foydali malumot"],
    ["📊 Oylik hisobot", "📅 Bugungi hisobot"],
    ["🕐 Oxirgi yozuvlar", "📋 Eslatmalar royxati"],
    ["🔄 Yangi oy"]
]
markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

user_state = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    await update.message.reply_text(
        "Salom! Men sizning shaxsiy yordamchingizman!\n\n"
        "Quyidagi bolimlardan birini tanlang:",
        reply_markup=markup
    )

async def ochir_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Eslatma raqamini yozing!\nMasalan: /ochir 3")
        return
    try:
        eslatma_id = int(context.args[0])
        if eslatma_ochirish(eslatma_id):
            await update.message.reply_text(f"#{eslatma_id} eslatma ochirildi!")
        else:
            await update.message.reply_text(f"#{eslatma_id} eslatma topilmadi!")
    except:
        await update.message.reply_text("Raqam kiriting!\nMasalan: /ochir 3")

async def oyozuv_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Yozuv raqamini yozing!\nMasalan: /oyozuv 3")
        return
    try:
        yozuv_id = int(context.args[0])
        if yozuv_ochirish(yozuv_id):
            await update.message.reply_text(f"#{yozuv_id} yozuv ochirildi!")
        else:
            await update.message.reply_text(f"#{yozuv_id} yozuv topilmadi!")
    except:
        await update.message.reply_text("Raqam kiriting!\nMasalan: /oyozuv 3")

async def eslatmalar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(eslatmalar_korsatish(), reply_markup=markup)

user_reset_confirm = set()

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    uid = update.message.from_user.id

    if uid in user_reset_confirm:
        user_reset_confirm.discard(uid)
        if text == "HA":
            oylik_reset()
            await update.message.reply_text(
                "Oylik hisobot noldan boshlandi!",
                reply_markup=markup
            )
        else:
            await update.message.reply_text("Bekor qilindi!", reply_markup=markup)
        return

    if uid in user_state:
        holat = user_state[uid]
        del user_state[uid]

        if holat == "eslatma":
            eslatma_saqlash(text)
            await update.message.reply_text(
                f"Eslatma saqlandi!\n{text}",
                reply_markup=markup
            )
            return

        qismlar = text.split(maxsplit=1)
        try:
            miqdor = float(qismlar[0].replace(".", "").replace(",", ""))
            izoh = qismlar[1] if len(qismlar) > 1 else "-"
        except:
            await update.message.reply_text(
                "Avval miqdor, keyin izoh yozing!\nMasalan: 50.000 tushlik",
                reply_markup=markup
            )
            return

        if holat == "kirim":
            saqlash("kirim", miqdor, izoh)
            await update.message.reply_text(
                f"Kirim saqlandi!\n\n"
                f"💰 Miqdor: +{miqdor:,.0f} som\n"
                f"Izoh: {izoh}\n"
                f"Sana: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
                reply_markup=markup
            )
        elif holat == "harajat":
            saqlash("harajat", miqdor, izoh)
            await update.message.reply_text(
                f"Harajat saqlandi!\n\n"
                f"🛒 Miqdor: -{miqdor:,.0f} som\n"
                f"Izoh: {izoh}\n"
                f"Sana: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
                reply_markup=markup
            )
        elif holat == "majburiy":
            saqlash("majburiy", miqdor, izoh)
            await update.message.reply_text(
                f"Majburiy tolov saqlandi!\n\n"
                f"🔒 Miqdor: -{miqdor:,.0f} som\n"
                f"Izoh: {izoh}\n"
                f"Sana: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
                reply_markup=markup
            )
        elif holat == "dars":
            saqlash("dars", miqdor, izoh)
            await update.message.reply_text(
                f"Dars tulovi saqlandi!\n\n"
                f"📚 Miqdor: -{miqdor:,.0f} som\n"
                f"Izoh: {izoh}\n"
                f"Sana: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
                reply_markup=markup
            )
        return

    if text == "💰 Oylik kirim":
        user_state[uid] = "kirim"
        await update.message.reply_text("💰 Miqdor va izoh yozing:\nMasalan: 8.500.000 maosh")
    elif text == "🛒 Kunlik harajat":
        user_state[uid] = "harajat"
        await update.message.reply_text("🛒 Miqdor va izoh yozing:\nMasalan: 35.000 tushlik")
    elif text == "🔒 Majburiy tolov":
        user_state[uid] = "majburiy"
        await update.message.reply_text("🔒 Miqdor va izoh yozing:\nMasalan: 1.800.000 ijara")
    elif text == "📚 Online darslar":
        user_state[uid] = "dars"
        await update.message.reply_text("📚 Miqdor va izoh yozing:\nMasalan: 180.000 udemy")
    elif text == "🔔 Eslatma":
        user_state[uid] = "eslatma"
        await update.message.reply_text("🔔 Eslatma matnini yozing:\nMasalan: Ertaga soat 9 da shifokor")
    elif text == "💡 Foydali malumot":
        maslahat = random.choice(MASLAHATLAR)
        await update.message.reply_text(
            f"💡 BUGUNGI MASLAHAT\n\n{maslahat}",
            reply_markup=markup
        )
    elif text == "📊 Oylik hisobot":
        await update.message.reply_text(oylik_hisobot(), reply_markup=markup)
    elif text == "📅 Bugungi hisobot":
        await update.message.reply_text(bugungi_hisobot(), reply_markup=markup)
    elif text == "🕐 Oxirgi yozuvlar":
        await update.message.reply_text(oxirgi_korsatish(), reply_markup=markup)
    elif text == "📋 Eslatmalar royxati":
        await update.message.reply_text(eslatmalar_korsatish(), reply_markup=markup)
    elif text == "🔄 Yangi oy":
        user_reset_confirm.add(uid)
        await update.message.reply_text(
            "Yangi oy boshlashni xohlaysizmi?\n"
            "Barcha moliyaviy yozuvlar uchirilib ketadi!\n\n"
            "Tasdiqlash uchun: HA\n"
            "Bekor qilish uchun: boshqa tugma bosing"
        )
    else:
        await update.message.reply_text("Tugmalardan foydalaning", reply_markup=markup)

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ochir", ochir_cmd))
    app.add_handler(CommandHandler("oyozuv", oyozuv_cmd))
    app.add_handler(CommandHandler("eslatmalar", eslatmalar_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()
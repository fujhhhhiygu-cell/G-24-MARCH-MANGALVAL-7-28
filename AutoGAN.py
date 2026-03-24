import sqlite3
import requests
import json
import sqlite3
import requests
import json
import io
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler

# --- CONFIGURATION ---
TOKEN = '8730822354:AAGIxbK7A-qXGJxTxaty7RPK113vBZbaWKw'
ADMIN_ID = 6328650912 
API_URL = "https://ffgestapisrc.vercel.app/gen"
CHANNELS = ["@tufan95aura"] 

# States
REGION, NAME, COUNT, REDEEM_INP, BCAST, ADD_ID, ADD_AMT, PROMO_CODE, PROMO_VAL, PROMO_LIMIT = range(10)

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# --- DATABASE ---
def init_db():
    conn = sqlite3.connect('kamod_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 20)''')
    c.execute('''CREATE TABLE IF NOT EXISTS promo_codes (code TEXT PRIMARY KEY, value INTEGER, uses_left INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS redeemed_history (user_id INTEGER, code TEXT, PRIMARY KEY (user_id, code))''')
    conn.commit()
    conn.close()

def get_balance(user_id):
    conn = sqlite3.connect('kamod_bot.db')
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    res = c.fetchone()
    conn.close()
    if res: return res[0]
    return 0

def update_balance(user_id, amount):
    conn = sqlite3.connect('kamod_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

# --- KEYBOARD ---
def get_main_keyboard(user_id):
    keyboard = [
        ["🔥 GENERATE ACCOUNTS"],
        ["💰 BALANCE", "🎁 REDEEM"],
        ["👤 OWNER", "👥 REFER"]
    ]
    if user_id == ADMIN_ID:
        keyboard.append(["📊 STATS", "📢 BROADCAST"])
        keyboard.append(["➕ ADD COINS", "🎟 CREATE PROMO"])
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# --- START ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    conn = sqlite3.connect('kamod_bot.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (user_id, 20))
    conn.commit(); conn.close()
    
    await update.message.reply_text(
        f"👋 Welcome! Your Balance: {get_balance(user_id)} Coins",
        reply_markup=get_main_keyboard(user_id)
    )
    return ConversationHandler.END

# --- SIMPLE ACTIONS (Single Click) ---
async def simple_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id

    if text == "💰 BALANCE":
        await update.message.reply_text(f"💰 Your Balance: {get_balance(user_id)} Coins")
    elif text == "👤 OWNER":
        await update.message.reply_text("👤 Owner: @kamod90")
    elif text == "👥 REFER":
        bot_username = (await context.bot.get_me()).username
        await update.message.reply_text(f"🔗 Refer Link: https://t.me/{bot_username}?start={user_id}")
    elif text == "📊 STATS" and user_id == ADMIN_ID:
        conn = sqlite3.connect('kamod_bot.db')
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.close()
        await update.message.reply_text(f"📊 Total Users: {count}")

# --- GENERATION PROCESS ---
async def start_gen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if get_balance(update.effective_user.id) <= 0:
        await update.message.reply_text("❌ Low Balance!")
        return ConversationHandler.END
    await update.message.reply_text("🌍 Enter Region (IND, BRA, ID):")
    return REGION

async def get_region(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['region'] = update.message.text
    await update.message.reply_text("👤 Enter Name:")
    return NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['name'] = update.message.text
    await update.message.reply_text("🔢 How many accounts?")
    return COUNT

async def get_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        count = int(update.message.text)
        user_id = update.effective_user.id
        if count > get_balance(user_id) or count <= 0:
            await update.message.reply_text("❌ Invalid count or low balance.")
            return ConversationHandler.END
        
        msg = await update.message.reply_text(f"🚀 Initializing: 0/{count}...")
        results = []
        for i in range(1, count + 1):
            try:
                r = requests.get(API_URL, params={'name': context.user_data['name'], 'region': context.user_data['region'], 'count': 1}, timeout=10)
                if r.status_code == 200: results.append(r.json())
                await msg.edit_text(f"🚀 Generating: {i}/{count} Accounts...")
                await asyncio.sleep(0.5)
            except: continue
        
        update_balance(user_id, -count)
        f = io.BytesIO(json.dumps(results, indent=4).encode()); f.name = "accounts.json"
        await update.message.reply_document(document=f, caption=f"✅ Done! Generated {len(results)} accounts.")
    except: await update.message.reply_text("❌ Error occurred.")
    return ConversationHandler.END

# --- ADMIN PROCESSES ---
async def start_bcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return ConversationHandler.END
    await update.message.reply_text("Enter message for Broadcast:")
    return BCAST

async def do_bcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message.text
    conn = sqlite3.connect('kamod_bot.db'); users = conn.execute("SELECT user_id FROM users").fetchall(); conn.close()
    await update.message.reply_text("📢 Sending...")
    for u in users:
        try: await context.bot.send_message(chat_id=u[0], text=f"📢 Notification:\n\n{msg}")
        except: continue
    await update.message.reply_text("✅ Broadcast Finished.")
    return ConversationHandler.END

async def start_add_coins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return ConversationHandler.END
    await update.message.reply_text("Enter User ID:")
    return ADD_ID

async def get_add_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['target_id'] = update.message.text
    await update.message.reply_text("Enter Amount:")
    return ADD_AMT

async def do_add_coins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        update_balance(int(context.user_data['target_id']), int(update.message.text))
        await update.message.reply_text("✅ Coins Added.")
    except: await update.message.reply_text("❌ Failed.")
    return ConversationHandler.END

# --- REDEEM ---
async def start_redeem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🎁 Enter Promo Code:")
    return REDEEM_INP

async def do_redeem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    code, uid = update.message.text.strip(), update.effective_user.id
    conn = sqlite3.connect('kamod_bot.db'); c = conn.cursor()
    c.execute("SELECT value, uses_left FROM promo_codes WHERE code = ?", (code,))
    res = c.fetchone()
    if res and res[1] > 0:
        c.execute("UPDATE promo_codes SET uses_left = uses_left - 1 WHERE code = ?", (code,))
        conn.commit(); update_balance(uid, res[0])
        await update.message.reply_text(f"✅ Success! +{res[0]} coins.")
    else: await update.message.reply_text("❌ Invalid code.")
    conn.close(); return ConversationHandler.END

# --- ERROR HANDLER ---
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Error: {context.error}")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    # Conversation Handler for steps
    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex('^🔥 GENERATE ACCOUNTS$'), start_gen),
            MessageHandler(filters.Regex('^🎁 REDEEM$'), start_redeem),
            MessageHandler(filters.Regex('^📢 BROADCAST$'), start_bcast),
            MessageHandler(filters.Regex('^➕ ADD COINS$'), start_add_coins),
        ],
        states={
            REGION: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_region)],
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            COUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_count)],
            REDEEM_INP: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_redeem)],
            BCAST: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_bcast)],
            ADD_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_add_id)],
            ADD_AMT: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_coins)],
        },
        fallbacks=[CommandHandler('start', start)],
        allow_reentry=True
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    # Simple buttons that don't need steps
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, simple_actions))
    
    app.add_error_handler(error_handler)
    
    print("Bot is running...")
    app.run_polling()

if __name__ == '__main__':
    main()
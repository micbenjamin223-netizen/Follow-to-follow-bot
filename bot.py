from flask import Flask
import threading
import os

flask_app = Flask(__name__)

@flask_app.route('/')
def home():
    return "Bot is alive!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    flask_app.run(host="0.0.0.0", port=port)

import asyncio
import json
import os
import random
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

BOT_TOKEN = os.getenv("BOT_TOKEN")
FACEBOOK_GROUP_LINK = "https://www.facebook.com/share/g/1GrnGqhVff/"
INACTIVITY_LIMIT = 30 * 60
DATA_FILE = "users.json"

users = {}
counter = 1

def save():
    try:
        data = {}
        for k, v in users.items():
            vv = v.copy()
            vv['last_activity'] = vv['last_activity'].isoformat() if isinstance(vv.get('last_activity'), datetime) else str(vv.get('last_activity'))
            data[str(k)] = vv
        with open(DATA_FILE, 'w') as f:
            json.dump({'users': data, 'counter': counter}, f)
    except:
        pass

def load():
    global counter
    if not os.path.exists(DATA_FILE):
        return
    try:
        with open(DATA_FILE) as f:
            d = json.load(f)
        counter = d.get('counter', 1)
        for k, v in d.get('users', {}).items():
            try:
                v['last_activity'] = datetime.fromisoformat(v['last_activity'])
            except:
                v['last_activity'] = datetime.now()
            if 'history' not in v:
                v['history'] = []
            users[int(k)] = v
    except:
        pass

def get_user(uid):
    return users.get(uid)

def is_frozen(u):
    return len(u.get('debts', [])) > 0

def touch(u):
    u['last_activity'] = datetime.now()
    save()

def clean_link(link):
    return link.strip().strip('[]()<>').strip()

def post_button(post_link):
    return InlineKeyboardMarkup([[InlineKeyboardButton("Open Post on Facebook", url=clean_link(post_link))]])

def find_partner(uid, u):
    pool = []
    for oid, o in users.items():
        if oid == uid:
            continue
        if not o.get('post_link'):
            continue
        if not o.get('active'):
            continue
        if o.get('kicked'):
            continue
        if len(o.get('debts', [])) > 0:
            continue
        if oid in u.get('history', [])[-10:]:
            continue
        pool.append((oid, o))
    if not pool:
        for oid, o in users.items():
            if oid == uid:
                continue
            if not o.get('post_link'):
                continue
            if not o.get('active'):
                continue
            if o.get('kicked'):
                continue
            if len(o.get('debts', [])) > 0:
                continue
            pool.append((oid, o))
    if not pool:
        return None, None
    random.shuffle(pool)
    return pool[0]

async def send_partner(bot, uid, u, is_auto=False):
    target_id, target = find_partner(uid, u)
    if not target:
        await bot.send_message(chat_id=uid, text="No partner right now - everyone is frozen or offline. Stay active, I will push you one the second someone joins.")
        return False
    u['current_task'] = target_id
    u['current_task_type'] = 'new'
    u.setdefault('history', []).append(target_id)
    touch(u)
    prefix = "AUTO-NEXT - Keep going! New partner:" if is_auto else "YOUR PARTNER:"
    await bot.send_message(chat_id=uid, text=f"{prefix}\n\n{target['fb_name']} ({target['creator_id']})\n\nTap the button below to open their post on Facebook:\n\nLike + Comment + Follow, then send SCREENSHOT here.\n\nScreenshot MUST show: 1. Following 2. Liked", reply_markup=post_button(target['post_link']))
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in users:
        u = users[uid]
        await update.message.reply_text(f"Welcome back {u['fb_name']}! ID: {u['creator_id']}\n/share to put post\n/next to get partner\n/status\n/mydebts")
        return
    context.user_data['step'] = 'awaiting_name'
    await update.message.reply_text("Welcome to Follow to Follow Bot!\n\nWhat is your Facebook name?")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global counter
    uid = update.effective_user.id
    text = update.message.text.strip()
    if context.user_data.get('step') == 'awaiting_name':
        context.user_data['fb_name'] = text
        context.user_data['step'] = 'awaiting_link'
        await update.message.reply_text("Nice! Now send your Facebook profile link:")
        return
    if context.user_data.get('step') == 'awaiting_link':
        cid = f"CC-{counter:03d}"
        counter += 1
        users[uid] = {'creator_id': cid, 'fb_name': context.user_data['fb_name'], 'fb_link': clean_link(text), 'post_link': '', 'active': True, 'kicked': False, 'debts': [], 'current_task': None, 'current_task_type': None, 'swaps_done': 0, 'swaps_received': 0, 'last_activity': datetime.now(), 'history': []}
        context.user_data['step'] = None
        save()
        await update.message.reply_text(f"Registered!\nID: {cid}\nName: {context.user_data['fb_name']}\n\nJoin Group:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Join Facebook Group", url=FACEBOOK_GROUP_LINK)]]))
        await update.message.reply_text("Now: /share https://your-post-link - WITHOUT brackets")
        return
    await update.message.reply_text("Use /share, /next, /status, /mydebts, /reactivate")

async def share(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    if u.get('kicked'):
        await update.message.reply_text("You are kicked. /reactivate first.")
        return
    if not context.args:
        await update.message.reply_text("Use: /share https://your-post-link")
        return
    u['post_link'] = clean_link(context.args[0])
    u['active'] = True
    touch(u)
    await update.message.reply_text("Post in queue!\n\nTap to test your link:", reply_markup=post_button(u['post_link']))
    await update.message.reply_text("You are now ACTIVE. I will keep you busy.\nScreenshot MUST show: 1. Following 2. Liked")
    if is_frozen(u):
        await update.message.reply_text(f"BUT FROZEN - you owe {len(u['debts'])} debt(s). Pay first.")
    else:
        await send_partner(context.bot, uid, u)

async def next_partner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    if u.get('kicked'):
        await update.message.reply_text("Kicked for 30 mins inactivity. /reactivate")
        return
    if not u['post_link']:
        await update.message.reply_text("Share first: /share https://post-link")
        return
    if len(u['debts']) > 0:
        creditor_id = u['debts'][0]
        creditor = get_user(creditor_id)
        if not creditor:
            u['debts'].pop(0)
            save()
            await update.message.reply_text("Old debt cleared. Send /next again.")
            return
        u['current_task'] = creditor_id
        u['current_task_type'] = 'debt'
        touch(u)
        await update.message.reply_text(f"YOU ARE LOCKED - YOU OWE {len(u['debts'])}\n\nPAY THIS DEBT FIRST:\n{creditor['fb_name']} ({creditor['creator_id']})\n\nTap to open their post:", reply_markup=post_button(creditor['post_link']))
        await update.message.reply_text("Like + Comment + Follow, then send SCREENSHOT.")
        return
    await send_partner(context.bot, uid, u)

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    if u.get('kicked'):
        await update.message.reply_text("Kicked. /reactivate first.")
        return
    if not u.get('current_task'):
        await update.message.reply_text("Send /next first.")
        return
    target_id = u['current_task']
    task_type = u['current_task_type']
    target = get_user(target_id)
    if not target:
        u['current_task'] = None
        save()
        await update.message.reply_text("Partner left. Sending you a new one...")
        await send_partner(context.bot, uid, u, is_auto=True)
        return
    touch(u)
    if task_type == 'debt':
        if target_id in u['debts']:
            u['debts'].remove(target_id)
        u['swaps_done'] += 1
        target['swaps_received'] += 1
        u['current_task'] = None
        u['current_task_type'] = None
        save()
        if len(u['debts']) == 0:
            await update.message.reply_text(f"Proof Approved! Debt to {target['fb_name']} CLEARED! You are UNLOCKED.")
        else:
            await update.message.reply_text(f"Proof Approved! Debt cleared. You still owe {len(u['debts'])}. Sending next debt...")
            await next_partner(update, context)
            return
        try:
            await context.bot.send_message(chat_id=target_id, text=f"{u['fb_name']} just paid you back! Debt cleared.")
        except:
            pass
        touch(target)
        await send_partner(context.bot, uid, u, is_auto=True)
    else:
        if uid not in target['debts']:
            target['debts'].append(uid)
        u['swaps_done'] += 1
        target['swaps_received'] += 1
        u['current_task'] = None
        u['current_task_type'] = None
        save()
        await update.message.reply_text(f"Proof Approved! You engaged {target['fb_name']}\nSwaps done: {u['swaps_done']}\n\n{target['fb_name']} now OWES you 1 and is LOCKED until he pays you.")
        try:
            await context.bot.send_message(chat_id=target_id, text=f"{u['fb_name']} just engaged your post!\n\nYou now OWE {u['fb_name']} 1 swap. You are LOCKED, post FROZEN.\n\nTap to open their post and pay back:", reply_markup=post_button(u['post_link']))
            await context.bot.send_message(chat_id=target_id, text="Send /next now to pay debt. If you stop for 30 mins, you will be kicked, debt STAYS.")
        except:
            pass
        await send_partner(context.bot, uid, u, is_auto=True)

async def mydebts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    touch(u)
    if len(u['debts']) == 0:
        await update.message.reply_text("0 debts. You are FREE. Send /next to keep working!")
        return
    msg = f"You owe {len(u['debts'])}:\n\n"
    for did in u['debts']:
        d = get_user(did)
        if d:
            msg += f"- {d['fb_name']} ({d['creator_id']})\n"
    msg += "\nPost FROZEN until you pay all. Send /next to pay first debt (button will appear)."
    await update.message.reply_text(msg)

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    touch(u)
    frozen = "FROZEN" if is_frozen(u) else "ACTIVE"
    await update.message.reply_text(f"STATUS\nID: {u['creator_id']}\nName: {u['fb_name']}\nStatus: {frozen}\nDebts: {len(u['debts'])}\nDone: {u['swaps_done']} Received: {u['swaps_received']}")
    if u['post_link']:
        await update.message.reply_text("Your post link:", reply_markup=post_button(u['post_link']))

async def reactivate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    if not u:
        await update.message.reply_text("Send /start first.")
        return
    if not u.get('kicked'):
        await update.message.reply_text("You are not kicked. /share and /next")
        return
    old_post = u['post_link']
    u['post_link'] = ""
    u['active'] = False
    u['kicked'] = False
    u['current_task'] = None
    u['current_task_type'] = None
    touch(u)
    await update.message.reply_text(f"Welcome back {u['fb_name']}!\nOld post removed.\nYou still owe {len(u['debts'])} debt(s).\n\n/share https://your-post-link (old or new)\nThen /next to pay debts first.")

async def background_loop(app):
    while True:
        await asyncio.sleep(60)
        now = datetime.now()
        for uid, u in list(users.items()):
            if u.get('kicked'):
                continue
            if not u['post_link'] and not u['debts']:
                continue
            last = u.get('last_activity', now)
            if (now - last).total_seconds() > INACTIVITY_LIMIT:
                old = u['post_link']
                u['kicked'] = True
                u['active'] = False
                u['post_link'] = ""
                u['current_task'] = None
                u['current_task_type'] = None
                save()
                try:
                    await app.bot.send_message(chat_id=uid, text=f"Kicked for 30 mins inactivity. Post removed.\nDebts STAY: {len(u['debts'])}.\n/reactivate then /share again.")
                except:
                    pass
        for uid, u in list(users.items()):
            if u.get('kicked'):
                continue
            if not u.get('post_link'):
                continue
            if u.get('current_task'):
                continue
            if len(u.get('debts', [])) > 0:
                continue
            if not u.get('active'):
                continue
            last = u.get('last_activity', now)
            if (now - last).total_seconds() > 120:
                try:
                    await send_partner(app.bot, uid, u, is_auto=True)
                except:
                    pass

async def post_init(app):
    asyncio.create_task(background_loop(app))
import asyncio
async def main_async():
    load()
    threading.Thread(target=run_web, daemon=True).start()
    application = ApplicationBuilder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("share", share))
    application.add_handler(CommandHandler("next", next_partner))
    application.add_handler(CommandHandler("mydebts", mydebts))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CommandHandler("reactivate", reactivate))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    await application.initialize()
    await application.start()
    print("Bot running...", flush=True)
    await application.updater.start_polling()
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main_async())

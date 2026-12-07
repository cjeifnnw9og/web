import os
import re
import json
import time
import asyncio
import logging
import aiohttp
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# ================= CONFIG =================
BOT_TOKEN = "9237694536:AAHkLZP6w9hUS0tWOAVTFmmlYmirsmpfQRs"  # Apna token daal
ADMIN_IDS = [1392753527]            # Apni ID daal
FB_FILE = "global_firebases.json"
DEVICE_FILE = "global_devices_cache.json"
# ==========================================

logging.basicConfig(format="%(asctime)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

def load_json(filename, default):
    if os.path.exists(filename):
        with open(filename, "r") as f: return json.load(f)
    return default

def save_json(filename, data):
    with open(filename, "w") as f: json.dump(data, f, indent=2)

async def fetch_devices(fb_url, tag):
    devices = {}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{fb_url}/.json") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    clients = data.get("clients") or data.get("devices") or {}
                    for cid, info in clients.items():
                        if isinstance(info, dict):
                            status = info.get("status") is True
                            phone = info.get("mobNo") or info.get("mobile") or info.get("phone") or ""
                            if phone:
                                devices[f"{tag}|{cid}"] = {
                                    "online": status,
                                    "phone": phone,
                                    "fb_url": fb_url,
                                    "fb_tag": tag,
                                    "real_cid": cid,
                                    "raw": info
                                }
    except Exception as e:
        logger.error(f"Error fetching {tag}: {e}")
    return devices

async def scan_all():
    fbs = load_json(FB_FILE, [])
    all_devices = {}
    online_count = 0
    offline_count = 0
    dead_count = 0
    
    if not fbs: return 0,0,0,0

    for fb in fbs:
        tag = fb.get("tag")
        url = fb.get("url")
        if not url: continue
        
        devices = await fetch_devices(url, tag)
        if not devices:
            dead_count += 1
            
        for dev_id, info in devices.items():
            all_devices[dev_id] = info
            if info["online"]: online_count += 1
            else: offline_count += 1

    cache = {
        "devices": {k: v for k, v in all_devices.items() if v["online"]},
        "offline_devices": {k: v for k, v in all_devices.items() if not v["online"]},
        "online_count": online_count,
        "offline_count": offline_count,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    save_json(DEVICE_FILE, cache)
    return len(fbs), online_count, offline_count, dead_count

async def auto_scan_loop():
    while True:
        await scan_all()
        await asyncio.sleep(60) # Har 1 minute me scan

# ================= UI =================
def get_admin_panel():
    kb = [
        [InlineKeyboardButton("➕ ADD FIREBASE", callback_data="add_fb")],
        [InlineKeyboardButton("📦 BULK ADD", callback_data="bulk_add_fb")],
        [InlineKeyboardButton("📊 STATS & SCAN", callback_data="stats_scan")]
    ]
    return InlineKeyboardMarkup(kb)

# ================= COMMANDS =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤖 **Bot Active**\n\nUse /admin to manage firebases.")

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    await update.message.reply_text("🛠 **Admin Panel**\n\nSelect an action:", reply_markup=get_admin_panel(), parse_mode="Markdown")

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    uid = q.from_user.id
    if uid not in ADMIN_IDS: return

    if data == "add_fb":
        context.user_data["admin_state"] = "waiting_single_fb"
        await q.edit_message_text("➕ **Add Firebase**\n\nSend the Firebase URL:", parse_mode="Markdown")
        
    elif data == "bulk_add_fb":
        context.user_data["admin_state"] = "waiting_bulk_fb"
        await q.edit_message_text("📦 **Bulk Add Firebase**\n\nSend multiple URLs (one per line):", parse_mode="Markdown")

    elif data == "stats_scan":
        await q.edit_message_text("⏳ Scanning all firebases, please wait...")
        total, on, off, dead = await scan_all()
        msg = (
            f"✅ **Scan Complete**\n\n"
            f"🌐 **Total Firebases:** `{total}`\n"
            f"🔴 **Dead/Invalid:** `{dead}`\n\n"
            f"🟢 **Online Devices:** `{on}`\n"
            f"🔴 **Offline Devices:** `{off}`"
        )
        kb = [[InlineKeyboardButton("🔙 BACK TO PANEL", callback_data="back_panel")]]
        await q.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")

    elif data == "back_panel":
        context.user_data["admin_state"] = None
        await q.edit_message_text("🛠 **Admin Panel**\n\nSelect an action:", reply_markup=get_admin_panel(), parse_mode="Markdown")

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMIN_IDS: return
    state = context.user_data.get("admin_state")
    if not state: return
    text = update.message.text.strip()

    if state == "waiting_single_fb":
        context.user_data["admin_state"] = None
        url = text.rstrip("/")
        if "firebaseio.com" not in url and "firebasedatabase.app" not in url:
            return await update.message.reply_text("❌ Invalid URL format.", reply_markup=get_admin_panel())
            
        fbs = load_json(FB_FILE, [])
        if any(f["url"] == url for f in fbs):
            return await update.message.reply_text("⚠️ Already added.", reply_markup=get_admin_panel())
            
        tag = f"FB{len(fbs) + 1}"
        fbs.append({"url": url, "tag": tag})
        save_json(FB_FILE, fbs)
        msg = await update.message.reply_text(f"✅ Added `{tag}`. Validating...", parse_mode="Markdown")
        await scan_all()
        await msg.edit_text(f"✅ `{tag}` Added & Scanned successfully!", reply_markup=get_admin_panel(), parse_mode="Markdown")

    elif state == "waiting_bulk_fb":
        context.user_data["admin_state"] = None
        lines = [l.strip().rstrip("/") for l in text.split("\n") if l.strip()]
        fbs = load_json(FB_FILE, [])
        added = 0
        skipped = 0
        
        msg = await update.message.reply_text(f"⏳ Processing {len(lines)} URLs...")
        
        for url in lines:
            if "firebaseio.com" not in url and "firebasedatabase.app" not in url:
                skipped += 1
                continue
            if any(f["url"] == url for f in fbs):
                skipped += 1
                continue
            
            tag = f"FB{len(fbs) + 1}"
            fbs.append({"url": url, "tag": tag})
            added += 1
            
        save_json(FB_FILE, fbs)
        await msg.edit_text(f"✅ Added: `{added}`\n⚠️ Skipped (Invalid/Dupe): `{skipped}`\n\nScanning started in background...", reply_markup=get_admin_panel(), parse_mode="Markdown")

async def post_init(app: Application):
    asyncio.create_task(auto_scan_loop())

def main():
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CallbackQueryHandler(admin_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    
    logger.info("Bot started.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
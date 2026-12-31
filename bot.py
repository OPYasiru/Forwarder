import os
import re
import json
import base64
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from aiohttp import web, ClientSession
from motor.motor_asyncio import AsyncIOMotorClient
from telethon import TelegramClient, events, Button, functions, types
from telethon.errors import (
    UserIsBlockedError,
    InputUserDeactivatedError,
    PeerIdInvalidError,
    FloodWaitError,
    MessageNotModifiedError
)

# ---------------- LOGGING ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ---------------- ENVIRONMENT VARIABLES ----------------
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
DB_CHANNEL_ID = int(os.environ.get("DB_CHANNEL_ID", 0))
VIP_CHANNEL_ID = int(os.environ.get("VIP_CHANNEL_ID", -1004316350899))
ADMIN_ID = int(os.environ.get("ADMIN_ID", 0))
ADMIN_GROUP_ID = int(os.environ.get("ADMIN_GROUP_ID", 0))
MONGO_URI = os.environ.get("MONGO_URI", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PORT = int(os.environ.get("PORT", 10000))

# Sri Lanka Timezone (UTC +5:30)
SL_TZ = timezone(timedelta(hours=5, minutes=30))
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

# ==============================================================================
# ---------------- CHANNELS 7 + HUB CHANNEL CONFIGURATION ----------------------
# ==============================================================================
HUB_CHANNEL_ID = -1006091934145  # Full Pack Owners
HUB_CHANNEL_LINK = "https://t.me/+GH2LFKmB3PUzOTll"  # Fallback only

VIP_CHANNELS = {
    "vip_main": ("VIP Main", -1005951918944),
    "hidden_cam": ("Hidden Camera", -1005801099815),
    "live_show": ("SL Live Show", -1006034818881),
    "spa_vip": ("SPA VIP", -1005994051600),
    "anty_vip": ("Anty VIP", -1005744018508),
    "couple_share": ("SL Couple Share", -1006014239231),
    "hot_lanka": ("Hot Lanka VIP", -1004316350899),
}

ALL_VIP_CHANNEL_IDS = [cid for _, cid in VIP_CHANNELS.values()]
CHANNEL_NAME_BY_ID = {cid: name for name, cid in VIP_CHANNELS.values()}

# ==============================================================================
# ---------------- CUSTOMIZABLE MESSAGES & BUTTONS (EDIT HERE) -----------------
# ==============================================================================

# 1. /start Welcome Message
WELCOME_TEXT = (
    "**Choose an option below to get started.**\n\n"
    "**Admin එක්ක Chat කරන්න msg එකක් දාන්න**"
)

# 2. User Button Labels
BTN_VIP_DETAILS = "💎 VIP Details"
BTN_CHANNEL_SAMPLES = "🖼 Channel Samples"
BTN_PAYMENT_PROOFS = "✅ Payment Proofs"
BTN_REQUEST_BANK = "💳 Request Bank Details"
BTN_BACK = "🔙 Back"

# 3. Admin Inline Button Labels
BTN_ADMIN_SEND_BANK = "✅ Send Payment Details"
BTN_ADMIN_IGNORE = "❌ Ignore"
BTN_ADMIN_SEND_VIP = "💎 Send VIP Invite Link"
BTN_CANCEL_INLINE = "❌ Cancel"
BTN_DONE_INLINE = "✅ Done"

# 4. Default VIP Details (7-Channel Full Package)
DEFAULT_VIP_TEXT = (
    "💎 **VIP Full Package (Channels 7)**\n"
    "✅ VIP Main 6500+ Video (ශ්‍රි ලංකන් ලීක් වීඩියෝ පමණි)\n"
    "✅ Hidden Camera 1000+ Video (හොරෙන් රෙකෝඩ් කරපුවා, ගවුම් අස්සෙන්, නාන විඩියෝ)\n"
    "✅ SL Live Show 1500+ Video\n"
    "✅ SPA VIP 100+ Video\n"
    "✅ Anty VIP 1000+ Video (ඇන්ටි සීන්)\n"
    "✅ SL Couple Share 900+ Video\n"
    "✅ Hot Lanka VIP 2500+ Video\n\n"
    "🚫 Direct videos & photos (no link ads)\n"
    "📥 Daily new uploads \n♾️ Lifetime access\n\n"
    "💰 **Fixed Price: Rs. 1,000/-**\n\n"
    "**මිල: රු. 1,000/- (Channels 7 ටම)**"
)

# Promo Mode ON වෙද්දී auto පෙන්නන Rs. 500 Offer VIP Details
PROMO_VIP_TEXT = (
    "🔥 **LIMITED OFFER — VIP Full Package (Channels 7)**\n"
    "✅ VIP Main 6500+ Video (ශ්‍රි ලංකන් ලීක් වීඩියෝ පමණි)\n"
    "✅ Hidden Camera 1000+ Video (හොරෙන් රෙකෝඩ් කරපුවා, ගවුම් අස්සෙන්, නාන විඩියෝ)\n"
    "✅ SL Live Show 1500+ Video\n"
    "✅ SPA VIP 100+ Video\n"
    "✅ Anty VIP 1000+ Video (ඇන්ටි සීන්)\n"
    "✅ SL Couple Share 900+ Video\n"
    "✅ Hot Lanka VIP 2500+ Video\n\n"
    "🚫 Direct videos & photos (no link ads)\n"
    "📥 Daily new uploads \n♾️ Lifetime access\n\n"
    "💰 ~~Rs. 1,000/-~~ → **Offer Price: Rs. 500/-**\n\n"
    "**මිල: රු. 500/- (Offer — Channels 7 ටම)**"
)

# 5. Default Bank Details
DEFAULT_BANK_TEXT = (
    "**Payment Details (People's Bank)**\n"
    "Bank: People's Bank\n"
    "Acc No: XXXXXXXX\n"
    "Name: XXXX"
)

DEFAULT_BOC_TEXT = (
    "**Payment Details (BOC Bank)**\n"
    "Bank: BOC Bank\n"
    "Acc No: XXXXXXXX\n"
    "Name: XXXX"
)

BANK_EXPIRED_NOTICE = "⏳ **Payment details expired.**\n ආයෙත් ඕනෙ නම් msg එකක් දාන්න."

BANK_SELECT_TEXT = "🏦 **පහසු Bank එකක් select කරන්න:**"
BANK_SELECT_BUTTONS = [
    [
        Button.inline("🏦 People's Bank", b"select_bank_peoples"),
        Button.inline("🏦 BOC Bank", b"select_bank_boc")
    ]
]

# 6. Default AI Rules / Channel Info
DEFAULT_AI_RULES = (
    "You are the friendly AI assistant for a Sri Lankan private adult (18+ NSFW) VIP Telegram network. "
    "Reply naturally, briefly (1-2 short lines), and without long paragraphs.\n\n"
    "Third-Person Tone Rule:\n"
    "- Whenever something requires the admin to check or act (payment without slip, unclear slip, link issue), "
    "speak in natural third person like 'admin balala reply karawi' / 'admin check karala reply karawi' — NOT hardcoded word-for-word, adapt naturally to the user's message and script!\n"
    "- For normal questions (price, channels, samples, bank details), answer directly without saying 'admin balala reply karawi'.\n\n"
    "How to Think & Reply:\n"
    "1. Read the full real-time chat history first. Handle Sri Lankan typos/shorthand naturally without mocking.\n"
    "2. NEVER pretend to check the bank or send links in text.\n"
    "3. If a user says they paid WITHOUT a slip Photo/PDF, set needs_manual_check=true and briefly explain that without a slip it won't auto-approve so the admin will check and reply.\n"
    "4. If a user asks for a discount or a single channel (e.g., Rs. 500), set needs_discount_alert=true.\n"
    "5. Match the user's exact script: Singlish -> clean Singlish (English letters ONLY), Sinhala Unicode -> Sinhala Unicode, English -> English.\n"
    "6. When closing the chat ('hari', 'ok', 'thanks'), close briefly ('Ela mchn.' / 'Hari mchn.').\n\n"
    "Package & Payment Facts:\n"
    "- Full Package: 7 private VIP channels (VIP Main, Hidden Camera, SL Live Show, SPA VIP, Anty VIP, SL Couple Share, Hot Lanka VIP).\n"
    "- Accepted Payment Method: Local Bank Transfer ONLY (People's Bank primary, BOC Bank secondary). No Telegram Stars, no eZ Cash, no crypto."
)

# 7. User-Facing Texts & Confirmations
BANK_SLIP_INSTRUCTION = "Payment එක කරලා slip එක (Photo/PDF) එවන්න. ⭕"
PROOFS_FOOTER_TEXT = "මෙතන Proofs ටිකයි තියෙන්නෙ...\nවැඩි විස්තර දැනගන්න msg එකක් දාන්න..💌 "
SAMPLES_FOOTER_TEXT = "මෙතන Channel Samples ටිකයි තියෙන්නෙ...\nFull Package (Channels 7) ගන්න payment request කරන්න."
NO_PROOFS_ALERT_TEXT = "No payment proofs available right now."
NO_SAMPLES_ALERT_TEXT = "No channel samples available right now."

BUY_Q1_TEXT = "VIP buy කරනවද bro?"
BUY_Q2_TEXT = "දැන් payment එක කරනවද?"

REQUEST_SENT_TEXT = (
    "**Request sent!** ⏳\n"
    "Admin ඉක්මනට Payment details දාවි.."
)

FIRST_MSG_AUTO_REPLY = (
    "**Message received!** 🙋\n"
    "Admin ඉක්මනින්ම ඔයාව සම්බන්ධ කරගනීවි."
)

SLIP_RECEIVED_AUTO_REPLY = (
    "**Slip received!** ✅\n"
    "Admin check කරලා reply කරාවි."
)

SOFT_REVIEW_SLIP_REPLY = (
    "Slip eka poddak pahadili madi bro, admin balala reply karawi. "
    "Nathnam pahadili slip ekak aye danna."
)

# Night Mode (10:00 PM – 6:00 AM SL Time) failed/unclear slip message
NIGHT_SLIP_FAIL_TEXT = (
    "Admin දැන් offline bro. Clear photo එකක් හරි PDF එකක් හරි දැම්මොත් "
    "Auto-Approve වෙයි. නැත්නම් Admin Online ආවාම Check කරලා Link එක එවාවි."
)

ALREADY_VIP_REPLY = "ඔයා දැනටමත් VIP Channel එකේ ඉන්නවා bro 👑 Telegram chat list එකේ VIP Channels ටික check කරන්න."
VIP_LINK_CONFIRMED_TEXT = "**Payment confirmed!** 💵\n“Too many attempts” ආවොත් ආයෙ click නොකර පැය කීපයක් ඉඳලා try කරන්න."
PAYMENT_REMINDER_6H_TEXT = "Payment එක කරනවද.."

# Single Channel (Rs. 500) Messages
SINGLE_CH_INTRO_TEXT = "එක channel එකක් විතරක් Rs. 500 ට ගන්න පුළුවන් mchn, කැමති එකක් තෝරගන්න:"
SINGLE_CH_HEADER_TEXT = "🎯 **පහළින් Channel එක තෝරන්න:**"
SINGLE_CH_PROMO_ALERT_TEXT = "🔥 Offer ON! Rs. 500 ට Channels 7 ම ලැබෙනවා — වෙනම තෝරන්න ඕනෙ නැහැ!"
SINGLE_CH_SELECTED_TEMPLATE = (
    "🎯 **තෝරාගත් Channel එක: {cname}** (Rs. 500)\n"
    "වෙන එකක් ඕනෙ නම් පහළින් මාරු කරගන්න.\n"
    "ඊළඟට Bank එක තෝරලා payment එක කරලා slip එක එවන්න."
)
SINGLE_CH_CONFIRM_TEMPLATE = (
    "**Payment confirmed!** 💵\n"
    "ඔයා තෝරපු **{cname}** channel එකට පහළ link එකෙන් join request දාන්න:\n{link}"
)

# 8. Admin Notifications & Warnings
ADMIN_BANK_SENT_TEXT = "✅ **Bank Details Sent** •"
ADMIN_IGNORED_TEXT = "❌ **Request Ignored** •"
ADMIN_VIP_SENT_TEXT = "✅ **VIP Hub Link Sent** •"
ADMIN_USER_BLOCKED_TEXT = "🚫 **User Blocked:**"
ADMIN_USER_UNBLOCKED_TEXT = "✅ **User Unblocked:**"

ADMIN_NO_REPLY_WARNING = "⚠️ Message not sent! Open a user's Topic (or reply to a user's message) to send."
ADMIN_REPLY_CMD_WARNING = "⚠️ Use this command inside a user's Topic or reply to a user's message."
ADMIN_DELIVERY_FAILED = "⚠️ Could not deliver message:"
ADMIN_LINK_ERROR = "⚠️ Error creating VIP link:"

# ==============================================================================

# ---------------- MONGODB SETUP ----------------
mongo_client = AsyncIOMotorClient(MONGO_URI, maxPoolSize=20, minPoolSize=5)
db = mongo_client["vip_bot_db"]
users_col = db["users"]
settings_col = db["settings"]
msg_map_col = db["msg_map"]
del_queue_col = db["delete_queue"]
reminder_col = db["payment_reminders"]
topic_map_col = db["topic_map"]

MAIN_BUTTONS = [
    [Button.inline(BTN_VIP_DETAILS, b"vip_details")],
    [Button.inline(BTN_CHANNEL_SAMPLES, b"channel_samples")],
    [Button.inline(BTN_PAYMENT_PROOFS, b"payment_proofs")],
    [Button.inline(BTN_REQUEST_BANK, b"req_pay")]
]

CANCEL_INPUT_BUTTONS = [[Button.inline(BTN_CANCEL_INLINE, b"admin_cancel_input")]]
MEDIA_COLLECT_BUTTONS = [[
    Button.inline(BTN_DONE_INLINE, b"admin_done_media"),
    Button.inline(BTN_CANCEL_INLINE, b"admin_cancel_input")
]]

# ---------------- TELETHON CLIENT ----------------
bot = TelegramClient("bot_session", API_ID, API_HASH)

# Buffers & Admin Input State
db_album_buffer = {}
db_album_tasks = {}

user_album_buffer = {}
user_album_tasks = {}

admin_album_buffer = {}
admin_album_tasks = {}

ai_msg_buffer = {}
ai_msg_tasks = {}
ai_in_flight = set()

admin_input_mode = None  # None | "vip" | "bank" | "boc" | "rules" | "proofs" | "samples" | "broadcast"
media_collect_list = []
topic_creation_locks = {}
vip_link_locks = {}
spam_tracker = {}


def get_sl_now() -> datetime:
    return datetime.now(SL_TZ)


def is_night_time_sl() -> bool:
    """Returns True if Sri Lanka time is between 10:00 PM (22:00) and 6:00 AM (05:59)."""
    hour = get_sl_now().hour
    return hour >= 22 or hour < 6


# ---------------- DATABASE INDEXES ----------------
async def setup_indexes():
    try:
        await msg_map_col.create_index("admin_msg_id", sparse=True)
        await msg_map_col.create_index("created_at", expireAfterSeconds=5184000)
        await users_col.create_index([("started_bot", 1), ("is_vip", 1), ("is_blocked", 1)])
        await del_queue_col.create_index("delete_at")
        await reminder_col.create_index([("remind_at", 1), ("sent", 1)])
        try:
            await topic_map_col.drop_index("user_id_1")
        except Exception:
            pass
        await topic_map_col.create_index("user_id")
        logger.info("MongoDB indexes configured successfully.")
    except Exception as e:
        logger.warning(f"Index setup warning: {e}")


# ---------------- SETTINGS HELPERS ----------------
async def get_setting(key, default=None):
    doc = await settings_col.find_one({"_id": key})
    return doc["value"] if doc and "value" in doc else default


async def set_setting(key, value):
    await settings_col.update_one({"_id": key}, {"$set": {"value": value}}, upsert=True)


async def is_auto_pilot_enabled() -> bool:
    val = await get_setting("auto_pilot", None)
    if val is not None:
        return bool(val)
    legacy = await get_setting("ai_enabled", True)
    await set_setting("auto_pilot", bool(legacy))
    return bool(legacy)


async def is_promo_mode() -> bool:
    return bool(await get_setting("promo_mode", False))


async def get_active_vip_text() -> str:
    """Returns Rs. 500 Offer VIP text when Promo Mode is ON, else normal VIP text."""
    if await is_promo_mode():
        return await get_setting("promo_vip_text", PROMO_VIP_TEXT)
    return await get_setting("vip_text", DEFAULT_VIP_TEXT)


# ---------------- FORUM TOPIC ADMIN INBOX HELPERS ----------------
def get_admin_inbox_chat_id() -> int:
    return ADMIN_GROUP_ID if ADMIN_GROUP_ID else ADMIN_ID


def is_admin_authorized_chat(chat_id: int, sender_id: int) -> bool:
    if not sender_id or int(sender_id) != int(ADMIN_ID):
        return False
    if chat_id == ADMIN_ID:
        return True
    if ADMIN_GROUP_ID and chat_id == ADMIN_GROUP_ID:
        return True
    return False


def get_event_topic_id(event):
    msg = getattr(event, "message", event)
    reply_to = getattr(msg, "reply_to", None)
    if not reply_to:
        return None
    top_id = getattr(reply_to, "reply_to_top_id", None)
    msg_ref_id = getattr(reply_to, "reply_to_msg_id", None)
    if top_id:
        return int(top_id)
    if getattr(reply_to, "forum_topic", False) and msg_ref_id:
        return int(msg_ref_id)
    return None


async def get_or_create_user_topic(user_id: int, user_entity=None):
    if not ADMIN_GROUP_ID:
        return None

    lock = topic_creation_locks.setdefault(user_id, asyncio.Lock())
    async with lock:
        doc = await users_col.find_one({"_id": user_id}, {"topic_id": 1, "name": 1, "is_vip": 1}) or {}
        existing_tid = doc.get("topic_id")
        if existing_tid:
            return int(existing_tid)

        if not user_entity:
            try:
                user_entity = await bot.get_entity(user_id)
            except Exception:
                user_entity = None

        raw_name = ""
        if user_entity:
            raw_name = " ".join(filter(None, [
                getattr(user_entity, "first_name", ""),
                getattr(user_entity, "last_name", "")
            ])).strip()
        if not raw_name:
            raw_name = doc.get("name") or "User"

        topic_title = raw_name[:120]
        initial_icon_id = "5235579393115438657" if doc.get("is_vip") else "5417915203100613993"

        try:
            topic_id = None
            api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/createForumTopic"
            async with ClientSession() as session:
                async with session.post(
                    api_url,
                    json={
                        "chat_id": ADMIN_GROUP_ID,
                        "name": topic_title,
                        "icon_custom_emoji_id": initial_icon_id
                    },
                    timeout=15
                ) as resp:
                    res_json = await resp.json()
                    if res_json.get("ok") and res_json.get("result"):
                        topic_id = res_json["result"].get("message_thread_id")
                    else:
                        logger.error(f"Bot API createForumTopic failed for {user_id}: {res_json}")

            if topic_id:
                await topic_map_col.delete_many({"user_id": user_id})
                await users_col.update_one(
                    {"_id": user_id},
                    {"$set": {"topic_id": topic_id, "name": raw_name}},
                    upsert=True
                )
                await topic_map_col.update_one(
                    {"_id": topic_id},
                    {"$set": {"user_id": user_id, "updated_at": datetime.now(timezone.utc)}},
                    upsert=True
                )
                try:
                    is_vip_now = bool(doc.get("is_vip", False))
                    panel_txt = (
                        f"⚡ **Quick Actions** • `{user_id}`\n"
                        f"• **Status:** {'👑 VIP' if is_vip_now else '🆓 Free'}"
                    )
                    panel_btns = [
                        [
                            Button.inline("🏦 Bank", f"qa_bank_{user_id}".encode()),
                            Button.inline("🖼 Samples", f"qa_samples_{user_id}".encode())
                        ],
                        [
                            Button.inline("🔗 VIP Link", f"qa_link_{user_id}".encode()),
                            Button.inline("👤 Info", f"qa_info_{user_id}".encode())
                        ],
                        [
                            Button.inline("✅ Proofs", f"qa_proofs_{user_id}".encode()),
                            Button.inline("🎯 Allow 1 Ch", f"qa_allowmenu_{user_id}".encode())
                        ]
                    ]
                    p_msg = await bot.send_message(
                        ADMIN_GROUP_ID,
                        panel_txt,
                        buttons=panel_btns,
                        reply_to=int(topic_id),
                        parse_mode="md"
                    )
                    try:
                        await bot.pin_message(ADMIN_GROUP_ID, p_msg.id, notify=False)
                    except Exception:
                        pass
                except Exception as pe:
                    logger.warning(f"Quick Action panel warning for {user_id}: {pe}")
                return int(topic_id)
        except Exception as e:
            logger.error(f"Failed to create forum topic for {user_id}: {e}")
        return None


async def send_to_admin_inbox(
    user_id,
    text: str,
    buttons=None,
    reply_to=None,
    parse_mode: str = "md",
    _forced_topic_id=None
):
    target_chat = get_admin_inbox_chat_id()
    if not ADMIN_GROUP_ID or not user_id:
        return await bot.send_message(target_chat, text, buttons=buttons, reply_to=reply_to, parse_mode=parse_mode)

    topic_id = _forced_topic_id or await get_or_create_user_topic(user_id)
    effective_reply_to = reply_to if reply_to else topic_id

    try:
        return await bot.send_message(ADMIN_GROUP_ID, text, buttons=buttons, reply_to=effective_reply_to, parse_mode=parse_mode)
    except Exception as e:
        err_str = str(e).upper()
        if any(k in err_str for k in ("TOPIC", "THREAD", "REPLY_MESSAGE_ID", "MESSAGE_ID_INVALID", "CLOSED", "DELETED")):
            await users_col.update_one({"_id": user_id}, {"$unset": {"topic_id": ""}})
            await topic_map_col.delete_many({"user_id": user_id})
            new_tid = await get_or_create_user_topic(user_id)
            return await bot.send_message(ADMIN_GROUP_ID, text, buttons=buttons, reply_to=new_tid, parse_mode=parse_mode)
        raise


async def forward_to_admin_inbox(user_id: int, messages, sender=None):
    msg_list = messages if isinstance(messages, list) else [messages]
    msg_ids = [m.id for m in msg_list]
    now = datetime.now(timezone.utc)

    if not ADMIN_GROUP_ID:
        try:
            fwd = await bot.forward_messages(ADMIN_ID, msg_ids, from_peer=user_id)
            fwd_list = fwd if isinstance(fwd, list) else [fwd]
            docs = [{"admin_msg_id": fm.id, "user_id": user_id, "created_at": now} for fm in fwd_list if fm]
            if docs:
                await msg_map_col.insert_many(docs)
            return fwd_list
        except Exception:
            user_link = format_user_link(sender)
            sent_list = []
            for m in msg_list:
                if has_real_media(m):
                    sm = await bot.send_file(ADMIN_ID, m.media, caption=f"📩 **From {user_link}**\n{m.text or ''}", parse_mode="md")
                else:
                    sm = await bot.send_message(ADMIN_ID, f"📩 **From {user_link}:**\n{m.text or ''}", parse_mode="md")
                sent_list.append(sm)
            docs = [{"admin_msg_id": sm.id, "user_id": user_id, "created_at": now} for sm in sent_list if sm]
            if docs:
                await msg_map_col.insert_many(docs)
            return sent_list

    topic_id = await get_or_create_user_topic(user_id, user_entity=sender)
    if topic_id:
        try:
            chk_url = f"https://api.telegram.org/bot{BOT_TOKEN}/reopenForumTopic"
            async with ClientSession() as session:
                async with session.post(
                    chk_url,
                    json={"chat_id": ADMIN_GROUP_ID, "message_thread_id": int(topic_id)},
                    timeout=8
                ) as chk_resp:
                    chk_json = await chk_resp.json()
                    err_desc = str(chk_json.get("description", "")).upper()
                    if not chk_json.get("ok") and "NOT_MODIFIED" not in err_desc:
                        await users_col.update_one({"_id": user_id}, {"$unset": {"topic_id": ""}})
                        await topic_map_col.delete_many({"user_id": user_id})
                        topic_id = await get_or_create_user_topic(user_id, user_entity=sender)
        except Exception:
            pass
    for attempt in range(2):
        try:
            res = await bot(functions.messages.ForwardMessagesRequest(
                from_peer=user_id,
                id=msg_ids,
                to_peer=ADMIN_GROUP_ID,
                top_msg_id=topic_id,
                random_id=[int.from_bytes(os.urandom(8), "big", signed=True) for _ in msg_ids]
            ))
            fwd_ids = []
            for upd in getattr(res, "updates", []):
                if isinstance(upd, (types.UpdateNewChannelMessage, types.UpdateNewMessage)):
                    fwd_ids.append(upd.message.id)
                elif isinstance(upd, types.UpdateMessageID):
                    fwd_ids.append(upd.id)
            if fwd_ids:
                docs = [{"admin_msg_id": fid, "user_id": user_id, "created_at": now} for fid in fwd_ids]
                await msg_map_col.insert_many(docs)
                return [types.Message(id=fid, peer_id=types.PeerChannel(ADMIN_GROUP_ID), date=now, message="") for fid in fwd_ids]
            break
        except Exception as e:
            err_str = str(e).upper()
            if attempt == 0 and any(k in err_str for k in ("TOPIC", "THREAD", "TOP_MSG_ID", "CLOSED", "DELETED")):
                await users_col.update_one({"_id": user_id}, {"$unset": {"topic_id": ""}})
                await topic_map_col.delete_many({"user_id": user_id})
                topic_id = await get_or_create_user_topic(user_id, user_entity=sender)
                continue
            break

    user_link = format_user_link(sender)
    sent_list = []
    for m in msg_list:
        if has_real_media(m):
            sm = await bot.send_file(ADMIN_GROUP_ID, m.media, caption=f"📩 **From {user_link}**\n{m.text or ''}".strip(), reply_to=topic_id, parse_mode="md")
        else:
            sm = await bot.send_message(ADMIN_GROUP_ID, f"📩 **From {user_link}:**\n{m.text or ''}".strip(), reply_to=topic_id, parse_mode="md")
        sent_list.append(sm)
    docs = [{"admin_msg_id": sm.id, "user_id": user_id, "created_at": now} for sm in sent_list if sm]
    if docs:
        await msg_map_col.insert_many(docs)
    return sent_list


async def resolve_target_user_from_admin_event(event):
    topic_id = get_event_topic_id(event) if (ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID) else None
    if topic_id and topic_id != 1:
        tmap = await topic_map_col.find_one({"_id": topic_id})
        if tmap and tmap.get("user_id"):
            return int(tmap["user_id"])
        udoc = await users_col.find_one({"topic_id": topic_id}, {"_id": 1})
        if udoc:
            return int(udoc["_id"])

    if event.is_reply:
        replied = await event.get_reply_message()
        if replied:
            mapping = await msg_map_col.find_one({"admin_msg_id": replied.id})
            if mapping and mapping.get("user_id"):
                return int(mapping["user_id"])
    return None


# ---------------- HELPER FUNCTIONS ----------------
def has_real_media(msg) -> bool:
    return bool(msg and msg.media and not isinstance(msg.media, types.MessageMediaWebPage))


def is_spamming(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return False
    now = datetime.now(timezone.utc).timestamp()
    timestamps = spam_tracker.get(user_id, [])
    timestamps = [t for t in timestamps if now - t < 5.0]
    timestamps.append(now)
    spam_tracker[user_id] = timestamps
    return len(timestamps) > 8


async def is_user_blocked(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return False
    doc = await users_col.find_one({"_id": user_id}, {"is_blocked": 1})
    return bool(doc and doc.get("is_blocked", False))


async def append_chat_history(user_id: int, role: str, text: str):
    if not text:
        return
    clean_txt = text.strip()[:450]
    await users_col.update_one(
        {"_id": user_id},
        {"$push": {"chat_history": {"$each": [{"role": role, "text": clean_txt}], "$slice": -30}}},
        upsert=True
    )


async def send_typing_safely(user_id: int):
    try:
        await bot(functions.messages.SetTypingRequest(peer=user_id, action=types.SendMessageTypingAction()))
    except Exception:
        pass


async def send_human_buy_questions(user_id: int):
    try:
        await send_typing_safely(user_id)
        await asyncio.sleep(1.3)
        await bot.send_message(user_id, BUY_Q1_TEXT)
        await asyncio.sleep(0.6)
        await send_typing_safely(user_id)
        await asyncio.sleep(1.4)
        await bot.send_message(user_id, BUY_Q2_TEXT)
    except Exception as e:
        logger.error(f"Error sending buy questions to {user_id}: {e}")


async def build_control_panel():
    auto_pilot_on = await is_auto_pilot_enabled()
    reminder_on = await get_setting("reminder_enabled", True)
    promo_on = await is_promo_mode()
    proof_ids = await get_setting("proof_msg_ids", [])
    sample_ids = await get_setting("sample_msg_ids", [])

    active_users_count = await users_col.count_documents({"started_bot": True, "is_blocked": {"$ne": True}})
    vip_count = await users_col.count_documents({"is_vip": True})
    blocked_count = await users_col.count_documents({"is_blocked": True})

    pilot_badge = "🟢 ON" if auto_pilot_on else "🔴 OFF"
    rem_badge = "🟢 ON" if reminder_on else "🔴 OFF"
    promo_badge = "🟢 ON" if promo_on else "🔴 OFF"
    sl_time_str = get_sl_now().strftime("%I:%M %p")

    text = (
        f"⚙️ **Bot Control Panel**\n"
        f"🕒 **SL Time:** {sl_time_str}\n\n"
        f"🤖 **Active Users:** {active_users_count}\n"
        f"👑 **VIP Members:** {vip_count}\n"
        f"🚫 **Blocked Users:** {blocked_count}\n"
        f"🖼 **Saved Proofs:** {len(proof_ids)} | **Samples:** {len(sample_ids)}\n\n"
        f"• **Auto Pilot:** {pilot_badge}\n"
        f"• **6h Reminder:** {rem_badge}\n"
        f"• **Promo Mode (Rs.500 Offer):** {promo_badge}"
    )

    buttons = [
        [
            Button.inline(f"Auto Pilot: {pilot_badge}", b"toggle_autopilot"),
            Button.inline(f"⏰ 6h Reminder: {rem_badge}", b"toggle_reminder")
        ],
        [
            Button.inline(f"🏷 Promo (500): {promo_badge}", b"toggle_promo")
        ],
        [
            Button.inline("🧠 AI Rules", b"panel_ai_rules"),
            Button.inline("💎 VIP Details", b"panel_vip_details")
        ],
        [
            Button.inline("🏦 Bank Details", b"panel_bank_details"),
            Button.inline("📸 Update Proofs", b"panel_update_proofs")
        ],
        [
            Button.inline("🖼 Samples", b"panel_update_samples"),
            Button.inline("📢 Broadcast", b"panel_broadcast")
        ],
        [
            Button.inline("🔄 Refresh", b"refresh_panel")
        ]
    ]
    return text, buttons


async def schedule_delete(chat_id: int, message_ids: list, hours: int, unlock_bank_user_id: int = None):
    delete_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    doc = {"chat_id": chat_id, "message_ids": message_ids, "delete_at": delete_at}
    if unlock_bank_user_id:
        doc["unlock_bank_user_id"] = int(unlock_bank_user_id)
    await del_queue_col.insert_one(doc)


async def schedule_payment_reminder(user_id: int, hours: int = 6):
    if not await get_setting("reminder_enabled", True):
        return
    remind_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    await reminder_col.update_one({"_id": user_id}, {"$set": {"remind_at": remind_at, "sent": False}}, upsert=True)


async def cancel_payment_reminder(user_id: int):
    await reminder_col.delete_one({"_id": user_id})


def format_user_link(user):
    if not user:
        return "User"
    name = " ".join(filter(None, [getattr(user, "first_name", ""), getattr(user, "last_name", "")])).strip() or "User"
    return f"[{name.replace('[', '').replace(']', '')}](tg://user?id={user.id})"


def clean_plain_text(text: str) -> str:
    return text.replace("__", "").replace("**", "").replace("`", "'").strip() if text else ""


def extract_json_object(raw_text: str):
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except Exception:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
    return None


def detect_script_hint(text: str) -> str:
    if not text:
        return "SINGLISH"
    if re.search(r"[\u0D80-\u0DFF]", text):
        return "SINHALA_UNICODE"
    singlish_markers = (
        "mchn", "machan", "mn", "man", "mama", "oya", "oyata", "eka", "ekak",
        "danna", "dannam", "danagamn", "danawa", "ewanna", "denna", "barida",
        "puluwanda", "thiyenawada", "tiyenawada", "mokakda", "kohomada", "hari",
        "ela", "ow", "na", "nadda", "ganna", "karanawa", "krnw", "salli", "awlak"
    )
    low = text.lower()
    if any(re.search(rf"\b{w}\b", low) for w in singlish_markers):
        return "SINGLISH"
    return "ENGLISH_OR_SINGLISH"


def format_history_summary(user_doc: dict) -> str:
    hist = user_doc.get("chat_history", []) or []
    if not hist:
        return "No prior conversation history."
    lines = []
    for turn in hist[-25:]:
        who = "Admin/Bot" if turn.get("role") == "model" else "User"
        txt = (turn.get("text") or "").strip().replace("\n", " ")
        if txt:
            lines.append(f"- [{who}]: {txt[:260]}")
    return "\n".join(lines) if lines else "No prior conversation history."


def is_closing_message(text: str) -> bool:
    if not text:
        return False
    low = text.lower().strip()
    closing_tokens = (
        "than hode", "ehenm than", "ehenam than", "hri mchn", "hari mchn", "hari machan",
        "passe balamu", "heta balamu", "passe krnm", "heta krnm", "bye", "good bye",
        "tc bro", "take care", "thanks bro", "tnx bro", "thank you", "ela machan bye",
        "ahh hari", "ah hari"
    )
    if any(tok in low for tok in closing_tokens):
        return True
    return low in {"ok", "okay", "ok bro", "ok mchn", "hari", "hri", "ela", "ela bro", "thanks", "tnx", "hm", "hmm"}


def is_explicit_bank_re_request(text: str) -> bool:
    if not text:
        return False
    low = text.lower().strip()
    bank_phrases = (
        "acc no", "ac no", "account no", "account number", "ac number", "acc number",
        "account details", "account detail", "ac details", "acc details",
        "bank detail", "bank details", "payment detail", "payment details",
        "acc eka", "ac eka", "account eka", "bank eka", "slip eka danna acc",
        "details danna", "details ewanna", "details denna", "details tika",
        "deteiis", "detalis", "koo details", "koo acc", "bank acc",
        "acc no denn", "acc no dann", "ac number dnn", "penne na", "awe nha", "awe na",
        "peoples", "people's", "peoples bank", "people's bank", "peoples eka", "peoples acc",
        "peopls", "piples"
    )
    return any(p in low for p in bank_phrases) or low in ("ko", "koo", "ko?", "koo?", "ko details", "koo details")


def is_explicit_boc_request(text: str) -> bool:
    if not text:
        return False
    low = text.lower().strip()
    return any(p in low for p in (
        "boc", "bank of ceylon", "wena bank", "wena acc", "wena account",
        "anith bank", "another bank", "other bank", "boc eka", "boc acc",
        "boc account", "boc number", "boc details", "boc nadda", "වෙන බැංකු"
    ))


def is_discount_or_single_ch_request(text: str) -> bool:
    if not text:
        return False
    low = text.lower().strip()
    keywords = (
        "discount", "adu karanna", "adu karaganna", "aduwata", "podi aduwak",
        "ekak witharai", "ekak vitrai", "1k witharai", "single channel",
        "eka channel", "500 ta", "500ta", "රු.500", "500 ට"
    )
    return any(k in low for k in keywords)


def is_explicit_payment_yes_or_bank_req(text: str, awaiting_buy: bool, link_already_sent: bool) -> bool:
    if not text or link_already_sent:
        return False
    low = text.lower().strip()
    if is_explicit_bank_re_request(low):
        return True
    if awaiting_buy:
        negatives = ("passe", "heta", "epaa", "epa", "ba", "baha", "na", "naha", "no", "later", "පස්සෙ", "හෙට", "එපා", "බෑ", "නෑ")
        if any(n in low for n in negatives):
            return False
        yes_phrases = (
            "ow", "oww", "owww", "yes", "yep", "yeah", "hari", "ela",
            "dan dannam", "dan karanawa", "dan krnw", "ow krnw", "ow karanawa",
            "gannawa", "join wenna", "pay karanawa", "pay krnw", "karannam", "karanawa",
            "meka ona", "meka oen", "ඔව්", "ඔව්ව්", "හරි", "එල", "දැන් දාන්නම්", "දැන් කරන්නම්", "කරන්නම්", "ගන්නවා"
        )
        return any(y in low for y in yes_phrases)
    return False


async def is_user_currently_vip(user_id: int) -> bool:
    doc = await users_col.find_one({"_id": user_id}, {"is_vip": 1}) or {}
    if doc.get("is_vip", False):
        return True
    for cid in ALL_VIP_CHANNEL_IDS:
        try:
            participant = await bot(functions.channels.GetParticipantRequest(channel=cid, participant=user_id))
            if participant and getattr(participant, "participant", None):
                if not isinstance(participant.participant, (types.ChannelParticipantLeft, types.ChannelParticipantBanned)):
                    await users_col.update_one({"_id": user_id}, {"$set": {"is_vip": True}}, upsert=True)
                    return True
        except Exception:
            pass
    return False


async def send_bank_details_to_user(target_id: int, force_resend: bool = False, bank_type: str = "peoples") -> bool:
    now = datetime.now(timezone.utc)
    user_doc = await users_col.find_one({"_id": target_id}, {"last_bank_sent": 1, "bank_msg_visible": 1}) or {}

    if not force_resend:
        last_bank = user_doc.get("last_bank_sent")
        if last_bank and last_bank.tzinfo is None:
            last_bank = last_bank.replace(tzinfo=timezone.utc)
        if user_doc.get("bank_msg_visible", False) and last_bank and (now - last_bank) < timedelta(hours=1):
            return False

    if bank_type == "boc":
        bank_text = await get_setting("boc_bank_text", DEFAULT_BOC_TEXT)
        hist_label = "(Sent BOC Bank Account Details Block to User)"
    else:
        bank_text = await get_setting("bank_text", DEFAULT_BANK_TEXT)
        hist_label = "(Sent People's Bank Account Details Block to User)"

    sent_bank = await bot.send_message(target_id, f"{bank_text}\n\n{BANK_SLIP_INSTRUCTION}", parse_mode="md", noforwards=True)
    await schedule_delete(target_id, [sent_bank.id], hours=1, unlock_bank_user_id=target_id)
    await schedule_payment_reminder(target_id, hours=6)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {
            "awaiting_buy_confirm": False,
            "awaiting_slip": True,
            "bank_msg_visible": True,
            "slip_confirmed": False,
            "last_bank_sent": now
        }},
        upsert=True
    )
    await append_chat_history(target_id, "model", hist_label)
    return True


async def send_bank_select_to_user(target_id: int) -> bool:
    await bot.send_message(target_id, BANK_SELECT_TEXT, buttons=BANK_SELECT_BUTTONS, parse_mode="md")
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"awaiting_buy_confirm": False, "last_bank_select_sent": datetime.now(timezone.utc)}},
        upsert=True
    )
    await append_chat_history(target_id, "model", "(Sent Bank Selection Buttons: People's Bank / BOC Bank)")
    return True


async def send_vip_invite_to_user(target_id: int):
    """
    If Promo Mode is OFF and user selected a single channel (Rs. 500), generates a Join Request
    invite link ONLY for that channel and grants access only to that channel.
    Otherwise (including whenever Promo Mode is ON), approves user for all 7 VIP channels
    and sends HUB_CHANNEL_LINK.
    """
    lock = vip_link_locks.setdefault(target_id, asyncio.Lock())
    async with lock:
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
        user_doc = await users_col.find_one({"_id": target_id}) or {}
        pending_cid = user_doc.get("pending_single_channel")
        pending_cname = user_doc.get("pending_single_channel_name")
        promo_on = await is_promo_mode()

        if pending_cid and not promo_on:
            allowed_now = list(user_doc.get("allowed_channels", []) or [])
            if pending_cid not in allowed_now:
                allowed_now.append(pending_cid)

            raw_name = " ".join(filter(None, [
                getattr(target_entity, "first_name", ""),
                getattr(target_entity, "last_name", "")
            ])).strip()
            link_title = (raw_name or f"User_{target_id}")[:32]

            invite = await bot(functions.messages.ExportChatInviteRequest(
                peer=pending_cid,
                request_needed=True,
                title=link_title
            ))
            single_link = invite.link

            await bot.send_message(
                target_id,
                SINGLE_CH_CONFIRM_TEMPLATE.format(cname=pending_cname, link=single_link),
                link_preview=False
            )
            await cancel_payment_reminder(target_id)
            await users_col.update_one(
                {"_id": target_id},
                {
                    "$set": {
                        "awaiting_buy_confirm": False,
                        "awaiting_slip": False,
                        "allowed_channels": allowed_now,
                        "vip_link_sent": True,
                        "active_vip_link": single_link
                    },
                    "$unset": {
                        "pending_single_channel": "",
                        "pending_single_channel_name": "",
                        "night_hold": "",
                        "night_msg_sent": ""
                    }
                },
                upsert=True
            )
            await append_chat_history(target_id, "model", f"(Generated & sent single channel link for {pending_cname})")
            return target_link, f"single_{pending_cname}"

        raw_name = " ".join(filter(None, [
            getattr(target_entity, "first_name", ""),
            getattr(target_entity, "last_name", "")
        ])).strip()
        link_title = (raw_name or f"User_{target_id}")[:32]

        hub_link = HUB_CHANNEL_LINK
        if HUB_CHANNEL_ID:
            try:
                invite = await bot(functions.messages.ExportChatInviteRequest(
                    peer=HUB_CHANNEL_ID,
                    request_needed=False,
                    title=link_title
                ))
                hub_link = invite.link
            except Exception as e:
                logger.warning(f"Unique hub link generation failed, using fallback: {e}")

        await bot.send_message(
            target_id,
            f"{VIP_LINK_CONFIRMED_TEXT}\n{hub_link}",
            link_preview=False
        )
        await cancel_payment_reminder(target_id)
        await users_col.update_one(
            {"_id": target_id},
            {
                "$set": {
                    "awaiting_buy_confirm": False,
                    "awaiting_slip": False,
                    "approved_for_vip": True,
                    "vip_link_sent": True,
                    "active_vip_link": hub_link
                },
                "$unset": {
                    "pending_single_channel": "",
                    "pending_single_channel_name": "",
                    "night_hold": "",
                    "night_msg_sent": ""
                }
            },
            upsert=True
        )
        await append_chat_history(target_id, "model", "(Sent unique VIP Hub Channel Link after payment confirmation)")
        return target_link, "hub_sent"


async def delete_stored_album_ids(user_id: int, field_name: str):
    doc = await users_col.find_one({"_id": user_id}, {field_name: 1}) or {}
    album_ids = doc.get(field_name, []) or []
    if not album_ids:
        return
    try:
        await bot.delete_messages(user_id, album_ids)
    except Exception as e:
        logger.warning(f"Could not delete stored album ({field_name}) for {user_id}: {e}")
    await users_col.update_one({"_id": user_id}, {"$unset": {field_name: ""}})


async def send_protected_media_group(user_id: int, msg_ids: list, keep_captions: bool = True, source_chat_key: str = "media_source_chat_id"):
    media_source_chat = await get_setting(source_chat_key, ADMIN_ID)
    stored_msgs = await bot.get_messages(media_source_chat, ids=msg_ids)
    valid_msgs = [m for m in stored_msgs if has_real_media(m)]
    if not valid_msgs:
        return []

    groups = []
    cur_gid = None
    cur_group = []
    for m in sorted(valid_msgs, key=lambda x: x.id):
        gid = getattr(m, "grouped_id", None)
        if gid and gid == cur_gid:
            cur_group.append(m)
        else:
            if cur_group:
                groups.append(cur_group)
            cur_gid = gid
            cur_group = [m]
    if cur_group:
        groups.append(cur_group)

    sent_ids = []
    for grp in groups:
        if len(grp) == 1:
            m = grp[0]
            cap = (m.text or "") if keep_captions else ""
            sent_msg = await bot.send_file(user_id, m.media, caption=cap, noforwards=True, parse_mode="md")
            sent_ids.append(sent_msg.id)
            continue

        for i in range(0, len(grp), 10):
            chunk = grp[i:i + 10]
            multi_media = []
            for m in chunk:
                cap = (m.text or "") if keep_captions else ""
                if getattr(m, "photo", None):
                    im = types.InputMediaPhoto(id=types.InputPhoto(id=m.photo.id, access_hash=m.photo.access_hash, file_reference=m.photo.file_reference))
                    multi_media.append(types.InputSingleMedia(media=im, message=cap))
                elif getattr(m, "document", None):
                    im = types.InputMediaDocument(id=types.InputDocument(id=m.document.id, access_hash=m.document.access_hash, file_reference=m.document.file_reference))
                    multi_media.append(types.InputSingleMedia(media=im, message=cap))
            if len(multi_media) > 1:
                try:
                    res = await bot(functions.messages.SendMultiMediaRequest(peer=user_id, multi_media=multi_media, noforwards=True))
                    sent_ids.extend([u.id for u in res.updates if isinstance(u, types.UpdateMessageID)])
                    continue
                except Exception as e:
                    logger.warning(f"SendMultiMediaRequest fallback: {e}")
            for m in chunk:
                cap = (m.text or "") if keep_captions else ""
                sent_msg = await bot.send_file(user_id, m.media, caption=cap, noforwards=True, parse_mode="md")
                sent_ids.append(sent_msg.id)
        await asyncio.sleep(0.25)

    return sent_ids


async def send_payment_proofs_to_user(user_id: int, alert_event=None, include_footer: bool = True) -> bool:
    proof_ids = await get_setting("proof_msg_ids", [])
    if not proof_ids:
        if alert_event:
            await alert_event.answer(NO_PROOFS_ALERT_TEXT, alert=True)
        return False
    if alert_event:
        await alert_event.answer()
    try:
        sent_ids = await send_protected_media_group(user_id, proof_ids, keep_captions=False)
        if not sent_ids:
            return False

        all_to_delete = list(sent_ids)
        if include_footer:
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"last_proof_sent_ids": sent_ids}},
                upsert=True
            )
            footer_btns = [
                [Button.inline(BTN_REQUEST_BANK, b"req_pay_proofs")],
                [Button.inline(BTN_BACK, b"back_proofs")]
            ]
            footer_msg = await bot.send_message(user_id, PROOFS_FOOTER_TEXT, buttons=footer_btns, parse_mode="md")
            all_to_delete.append(footer_msg.id)

        if alert_event:
            try:
                await alert_event.delete()
            except Exception:
                pass

        await schedule_delete(user_id, all_to_delete, hours=3)
        await append_chat_history(user_id, "model", "(Sent Payment Proofs Album to User)")
        return True
    except Exception as e:
        logger.error(f"Error sending payment proofs: {e}", exc_info=True)
        return False


async def send_samples_to_user(user_id: int, alert_event=None, include_footer: bool = True) -> bool:
    sample_ids = await get_setting("sample_msg_ids", [])
    if not sample_ids:
        if alert_event:
            await alert_event.answer(NO_SAMPLES_ALERT_TEXT, alert=True)
        return False
    if alert_event:
        await alert_event.answer()
    try:
        sent_ids = await send_protected_media_group(user_id, sample_ids, keep_captions=True, source_chat_key="sample_source_chat_id")
        if not sent_ids:
            return False

        all_to_delete = list(sent_ids)
        if include_footer:
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"last_sample_sent_ids": sent_ids}},
                upsert=True
            )
            footer_btns = [
                [Button.inline(BTN_REQUEST_BANK, b"req_pay_samples")],
                [Button.inline(BTN_BACK, b"back_samples")]
            ]
            footer_msg = await bot.send_message(user_id, SAMPLES_FOOTER_TEXT, buttons=footer_btns, parse_mode="md")
            all_to_delete.append(footer_msg.id)

        if alert_event:
            try:
                await alert_event.delete()
            except Exception:
                pass

        await schedule_delete(user_id, all_to_delete, hours=3)
        await append_chat_history(user_id, "model", "(Sent Channel Sample Albums with Captions to User)")
        return True
    except Exception as e:
        logger.error(f"Error sending samples: {e}", exc_info=True)
        return False


# ---------------- GEMINI VISION: SLIP CLASSIFIER (>= LKR 500) ----------------
async def classify_uploaded_image(msg) -> dict:
    if not GEMINI_API_KEY or not msg or not msg.photo:
        return {"category": "unclear_slip", "summary": ""}

    try:
        img_bytes = await bot.download_media(msg, file=bytes)
        if not img_bytes:
            return {"category": "unclear_slip", "summary": ""}
        b64_img = base64.b64encode(img_bytes).decode("utf-8")

        prompt = (
            "You are a strict payment verification inspector. Classify this image into ONE category:\n"
            "1. 'payment_slip': Clear, genuine bank deposit receipt, ATM/CDM slip, Sri Lankan mobile banking/e-wallet screenshot "
            "(Commercial, Peoples, BOC, Sampath, HNB, Seylan, NDB, Frimi, Solo, iPay, Genie, eZ Cash, mCash), OR international remittance receipt "
            "clearly showing a COMPLETED transaction with a positive paid amount of at least LKR 500 (covers both Rs. 500 promo/single and Rs. 1,000 normal package).\n"
            "2. 'unclear_slip': Looks like a bank/payment screen, but blurry, cropped, shows 0.00/pending, or under LKR 500.\n"
            "3. 'not_a_slip': Not a payment receipt (screenshot, selfie, meme, notes, etc.). Add a short 'summary'.\n"
            'Respond ONLY with valid JSON: {"category": "payment_slip" | "unclear_slip" | "not_a_slip", "summary": "..."}'
        )

        models = ["gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemma-3-27b-it"]
        async with ClientSession() as session:
            for model_name in models:
                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
                gen_config = {"temperature": 0.1, "maxOutputTokens": 120}
                if not model_name.startswith("gemma"):
                    gen_config["responseMimeType"] = "application/json"
                payload = {
                    "contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": "image/jpeg", "data": b64_img}}]}],
                    "generationConfig": gen_config
                }
                try:
                    async with session.post(url, json=payload, timeout=20) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json()
                    raw_text = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    parsed = extract_json_object(raw_text)
                    if isinstance(parsed, dict) and parsed.get("category") in ("payment_slip", "unclear_slip", "not_a_slip"):
                        return {"category": parsed["category"], "summary": str(parsed.get("summary", "")).strip()}
                except Exception:
                    pass
    except Exception as e:
        logger.warning(f"Slip download/vision error: {e}")
    return {"category": "unclear_slip", "summary": ""}


# ---------------- GEMINI AI ENGINE ----------------
async def generate_gemini_reply(user_message: str, user_doc: dict):
    if not GEMINI_API_KEY or not user_message:
        return None

    now = datetime.now(timezone.utc)
    promo_on = await is_promo_mode()
    vip_text = await get_active_vip_text()
    ai_rules = await get_setting("ai_rules", DEFAULT_AI_RULES)
    auto_pilot_on = await is_auto_pilot_enabled()
    awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
    awaiting_slip = bool(user_doc.get("awaiting_slip", False))
    link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
    is_vip = bool(user_doc.get("is_vip", False))

    last_bank = user_doc.get("last_bank_sent")
    if last_bank and last_bank.tzinfo is None:
        last_bank = last_bank.replace(tzinfo=timezone.utc)
    bank_currently_visible = bool(user_doc.get("bank_msg_visible", False) and last_bank and (now - last_bank) < timedelta(hours=1))
    script_hint = detect_script_hint(user_message)
    history_summary = format_history_summary(user_doc)

    if promo_on:
        active_price_note = "PROMO/OFFER ACTIVE: Rs. 500/- for ALL 7 VIP channels together! ALWAYS quote Rs. 500/- when asked for price. NEVER set needs_discount_alert=true."
    else:
        active_price_note = "NORMAL FIXED PRICE: Rs. 1,000/- for all 7 VIP channels. Single channel option: Rs. 500/- if user asks for only 1 channel or a discount."

    system_prompt = (
        "You are a concise, natural Sri Lankan assistant chatting on Telegram.\n"
        f"- Detected user script: {script_hint}. Strictly match script (Singlish -> English letters ONLY; Sinhala -> Sinhala Unicode; English -> English).\n"
        "- Keep replies VERY short (1-2 lines max, no essays/paragraphs).\n"
        "- When an admin needs to check/act (unclear slip, no slip, link issue), use natural third-person phrasing like 'admin balala reply karawi' adapted to the context — NOT a fixed template.\n"
        "- NEVER write bank account numbers or URLs/links inside your text reply.\n"
        f"- CURRENT PRICE: {active_price_note}\n"
        f"- bank_currently_visible={bank_currently_visible}\n"
        "- If bank_currently_visible=True: do NOT set send_bank=true for status updates; only if user explicitly asks to see it again.\n"
        + ("- PROMO MODE IS ON: NEVER set needs_discount_alert=true! Price is already Rs. 500/- for all 7 channels.\n" if promo_on else "- If user asks for discount or Rs. 500 single channel: set needs_discount_alert=true.\n")
        + "- If user says they paid WITHOUT a slip: set needs_manual_check=true and tell them briefly without a slip it won't auto-approve so admin will check and reply.\n"
        "- If user closes chat ('hari', 'ok', 'thanks'), reply in 2-3 words ('Ela mchn.' / 'Hari mchn.') with all flags false.\n\n"
        f"VIP DETAILS:\n{vip_text}\n\n"
        f"ADMIN AI RULES:\n{ai_rules}\n\n"
        f"LIVE STATE: promo_mode={promo_on}, auto_pilot={auto_pilot_on}, is_vip={is_vip}, awaiting_buy_confirm={awaiting_buy}, bank_currently_visible={bank_currently_visible}, awaiting_slip={awaiting_slip}, link_already_sent={link_already_sent}\n"
        f"TIMELINE:\n{history_summary}\n\n"
        'Respond ONLY with valid JSON: {"reply": "short natural message", "send_bank": false, "send_boc_bank": false, "ask_buy_confirm": false, "send_samples": false, "send_proofs": false, "needs_link_help": false, "needs_manual_check": false, "needs_discount_alert": false}'
    )

    raw_history = list(user_doc.get("chat_history", [])[-25:])
    if not raw_history or raw_history[-1].get("role") != "user" or raw_history[-1].get("text") != user_message:
        raw_history.append({"role": "user", "text": user_message})

    contents = []
    for turn in raw_history:
        role = "model" if turn.get("role") == "model" else "user"
        txt = turn.get("text", "").strip()
        if not txt:
            continue
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"][0]["text"] += f"\n{txt}"
        else:
            contents.append({"role": role, "parts": [{"text": txt}]})
    if contents and contents[0]["role"] == "model":
        contents.pop(0)

    models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemma-4-31b-it"]
    async with ClientSession() as session:
        for attempt in range(2):
            if attempt == 1:
                await asyncio.sleep(3.0)
            for model_name in models:
                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
                gen_config = {"temperature": 0.4, "maxOutputTokens": 200}
                if not model_name.startswith("gemma"):
                    gen_config["responseMimeType"] = "application/json"
                payload = {"systemInstruction": {"parts": [{"text": system_prompt}]}, "contents": contents, "generationConfig": gen_config}
                try:
                    async with session.post(url, json=payload, timeout=20) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json()
                    raw_text = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    parsed = extract_json_object(raw_text)
                    if isinstance(parsed, dict) and parsed.get("reply"):
                        return {
                            "reply": str(parsed.get("reply", "")).strip(),
                            "send_bank": bool(parsed.get("send_bank", False)),
                            "send_boc_bank": bool(parsed.get("send_boc_bank", False)),
                            "ask_buy_confirm": bool(parsed.get("ask_buy_confirm", False)),
                            "send_samples": bool(parsed.get("send_samples", False)),
                            "send_proofs": bool(parsed.get("send_proofs", False)),
                            "needs_link_help": bool(parsed.get("needs_link_help", False)),
                            "needs_manual_check": bool(parsed.get("needs_manual_check", False)),
                            "needs_discount_alert": False if promo_on else bool(parsed.get("needs_discount_alert", False))
                        }
                except Exception:
                    pass
    return None


# ---------------- 1. DB -> VIP AUTO-FORWARDER ----------------
async def process_db_album(grouped_id):
    await asyncio.sleep(2.0)
    messages = db_album_buffer.pop(grouped_id, [])
    db_album_tasks.pop(grouped_id, None)
    if not messages:
        return
    messages.sort(key=lambda m: m.id)
    try:
        files = [m.media for m in messages if has_real_media(m)]
        captions = [m.text or "" for m in messages if has_real_media(m)]
        if files:
            await bot.send_file(VIP_CHANNEL_ID, files, caption=captions, parse_mode="md")
            logger.info(f"Forwarded album ({len(files)} items) to VIP Channel.")
    except Exception as e:
        logger.error(f"Error forwarding album: {e}")


@bot.on(events.NewMessage(chats=DB_CHANNEL_ID))
async def db_channel_handler(event):
    msg = event.message
    if msg.grouped_id:
        gid = msg.grouped_id
        db_album_buffer.setdefault(gid, []).append(msg)
        if gid in db_album_tasks:
            db_album_tasks[gid].cancel()
        db_album_tasks[gid] = asyncio.create_task(process_db_album(gid))
        return
    try:
        if has_real_media(msg):
            await bot.send_file(VIP_CHANNEL_ID, msg.media, caption=msg.text or "", parse_mode="md")
        elif msg.text:
            await bot.send_message(VIP_CHANNEL_ID, msg.text, parse_mode="md")
    except Exception as e:
        logger.error(f"Error copying post {msg.id}: {e}")


# ---------------- 2. MULTI-CHANNEL JOIN REQUEST & SYNC ----------------
@bot.on(events.Raw(types.UpdateBotChatInviteRequester))
async def vip_join_request_handler(update):
    try:
        peer = getattr(update, "peer", None)
        peer_id = int(f"-100{peer.channel_id}") if isinstance(peer, types.PeerChannel) else None
        if peer_id not in ALL_VIP_CHANNEL_IDS:
            return

        req_user_id = int(update.user_id)
        if req_user_id == ADMIN_ID:
            return

        doc = await users_col.find_one(
            {"_id": req_user_id},
            {"approved_for_vip": 1, "is_vip": 1, "vip_link_sent": 1, "is_blocked": 1, "allowed_channels": 1}
        ) or {}

        allowed_single = doc.get("allowed_channels", []) or []
        is_allowed = (
            not doc.get("is_blocked", False)
            and (
                doc.get("approved_for_vip", False)
                or doc.get("is_vip", False)
                or doc.get("vip_link_sent", False)
                or peer_id in allowed_single
            )
        )

        ch_name = CHANNEL_NAME_BY_ID.get(peer_id, str(peer_id))
        if is_allowed:
            await bot(functions.messages.HideChatJoinRequestRequest(peer=peer_id, user_id=req_user_id, approved=True))
            await cancel_payment_reminder(req_user_id)
            update_fields = {"is_vip": True, "awaiting_buy_confirm": False, "awaiting_slip": False}
            if peer_id not in allowed_single:
                update_fields["approved_for_vip"] = True
            await users_col.update_one({"_id": req_user_id}, {"$set": update_fields}, upsert=True)
            await append_chat_history(req_user_id, "model", f"(Auto-approved Join Request for {ch_name})")
            logger.info(f"Auto-approved Join Request for {req_user_id} in {ch_name}")
        else:
            await bot(functions.messages.HideChatJoinRequestRequest(peer=peer_id, user_id=req_user_id, approved=False))
            logger.info(f"Auto-rejected unauthorized Join Request for {req_user_id} in {ch_name}")
    except Exception as e:
        logger.error(f"Join request handler error: {e}")


@bot.on(events.ChatAction(chats=ALL_VIP_CHANNEL_IDS))
async def vip_member_action(event):
    try:
        user_id = event.user_id
        if not user_id and getattr(event, "user_ids", None):
            user_id = event.user_ids[0]
        if not user_id or user_id == ADMIN_ID:
            return

        if event.user_joined or event.user_added:
            await cancel_payment_reminder(user_id)
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"is_vip": True, "awaiting_buy_confirm": False, "awaiting_slip": False}},
                upsert=True
            )
            if ADMIN_GROUP_ID:
                udoc = await users_col.find_one({"_id": user_id}, {"topic_id": 1, "name": 1}) or {}
                tid = udoc.get("topic_id")
                if tid:
                    try:
                        raw_nm = (udoc.get("name") or "User").lstrip("👤👑 ").strip() or "User"
                        edit_url = f"https://api.telegram.org/bot{BOT_TOKEN}/editForumTopic"
                        async with ClientSession() as session:
                            await session.post(edit_url, json={"chat_id": ADMIN_GROUP_ID, "message_thread_id": int(tid), "name": raw_nm[:120], "icon_custom_emoji_id": "5235579393115438657"}, timeout=10)
                    except Exception:
                        pass
    except Exception as e:
        logger.error(f"ChatAction sync error: {e}")


async def initial_vip_sync():
    """Additive-only sync: adds new members from all 7 VIP channels without wiping existing VIPs."""
    added_count = 0
    for name, cid in VIP_CHANNELS.values():
        try:
            async for member in bot.iter_participants(cid):
                if not member.bot and member.id != ADMIN_ID:
                    existing = await users_col.find_one({"_id": member.id}, {"is_vip": 1})
                    if not existing or not existing.get("is_vip", False):
                        await users_col.update_one(
                            {"_id": member.id},
                            {"$set": {
                                "is_vip": True,
                                "name": getattr(member, "first_name", "User"),
                                "username": getattr(member, "username", None)
                            }},
                            upsert=True
                        )
                        added_count += 1
        except Exception as e:
            logger.warning(f"Initial VIP sync skipped for {name} ({cid}): {e}")
    logger.info(f"Additive multi-channel VIP sync complete: {added_count} new VIP members added.")


# ---------------- 3. ADMIN COMMANDS & MEDIA COLLECTOR ----------------
async def save_collected_media(mode: str, status_msg=None):
    global admin_input_mode, media_collect_list
    admin_input_mode = None

    if not media_collect_list:
        msg = "⚠️ No media received. Cancelled."
        await (status_msg.edit(msg) if status_msg else bot.send_message(ADMIN_ID, msg))
        return

    media_collect_list.sort(key=lambda m: m.id)
    selected_msgs = media_collect_list[:10] if mode == "proofs" else list(media_collect_list)
    msg_ids = [m.id for m in selected_msgs]
    src_chat = selected_msgs[0].chat_id if selected_msgs else get_admin_inbox_chat_id()
    media_collect_list = []

    if mode == "proofs":
        await set_setting("media_source_chat_id", src_chat)
        await set_setting("proof_msg_ids", msg_ids)
        done_txt = f"✅ Payment proof media saved! ({len(msg_ids)} items)"
    else:
        await set_setting("sample_source_chat_id", src_chat)
        await set_setting("sample_msg_ids", msg_ids)
        done_txt = f"✅ Channel Sample albums saved with captions! ({len(msg_ids)} items total)"

    await (status_msg.edit(done_txt) if status_msg else bot.send_message(ADMIN_ID, done_txt))


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/cancel(?:@\w+)?$"))
async def cmd_cancel(event):
    global admin_input_mode, media_collect_list
    if admin_input_mode:
        admin_input_mode = None
        media_collect_list = []
        await event.reply("✅ Cancelled active input mode.")
    else:
        await event.reply("ℹ️ Nothing active to cancel.")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^(?:/del(?:@\w+)?|\.)$"))
async def cmd_del(event):
    if not event.is_reply:
        warn = await event.reply("⚠️ Delete කරන්න ඕන message එකට reply කරලා `/del` ගහන්න.", parse_mode="md")
        await asyncio.sleep(4)
        try:
            await bot.delete_messages(event.chat_id, [event.id, warn.id])
        except Exception:
            pass
        return

    replied = await event.get_reply_message()
    if not replied:
        return

    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id})
    user_deleted_ok = False
    user_err_reason = None

    if mapping and mapping.get("user_id") and mapping.get("user_msg_ids"):
        target_uid = int(mapping["user_id"])
        u_msg_ids = [int(x) for x in mapping["user_msg_ids"] if str(x).isdigit()]
        if u_msg_ids:
            try:
                await bot.delete_messages(target_uid, u_msg_ids)
                user_deleted_ok = True
            except Exception as e:
                user_err_reason = str(e)

    admin_ids_to_del = [event.id, replied.id]
    if mapping and mapping.get("admin_msg_ids"):
        for aid in mapping["admin_msg_ids"]:
            if int(aid) not in admin_ids_to_del:
                admin_ids_to_del.append(int(aid))

    try:
        await bot.delete_messages(event.chat_id, admin_ids_to_del)
    except Exception:
        pass

    tid = get_event_topic_id(event) if (ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID) else None
    if mapping and mapping.get("user_msg_ids"):
        txt = "🗑️ **Deleted from both User Chat & Topic!**" if user_deleted_ok else f"⚠️ **Topic message deleted**, user chat error (`{user_err_reason or 'older than 48h'}`)."
    else:
        txt = "🗑️ **Deleted from Topic** (User message cannot be deleted from private chat)."
    notice = await bot.send_message(event.chat_id, txt, reply_to=tid, parse_mode="md")
    await asyncio.sleep(3.5)
    try:
        await bot.delete_messages(event.chat_id, [notice.id])
    except Exception:
        pass


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/settings(?:@\w+)?$"))
async def cmd_settings(event):
    text, buttons = await build_control_panel()
    await event.reply(text, buttons=buttons, parse_mode="md")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/sendbank(?:@\w+)?$"))
async def cmd_sendbank(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    try:
        await send_bank_select_to_user(target_id)
        target_link = format_user_link(await bot.get_entity(target_id))
        await event.reply(f"🏦 **Bank Select Buttons Sent** • {target_link}", parse_mode="md")
    except Exception as e:
        await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/sendsamples(?:@\w+)?$"))
async def cmd_sendsamples(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    try:
        if await send_samples_to_user(target_id, include_footer=True):
            target_link = format_user_link(await bot.get_entity(target_id))
            await event.reply(f"🖼 **Samples Sent** • {target_link}", parse_mode="md")
        else:
            await event.reply("⚠️ No saved samples found! Add samples using `/settings` → `🖼 Samples` first.", parse_mode="md")
    except Exception as e:
        await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/sendlink(?:@\w+)?$"))
async def cmd_sendlink(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    try:
        target_link, status = await send_vip_invite_to_user(target_id)
        await event.reply(f"{ADMIN_VIP_SENT_TEXT} {target_link} (`{status}`)", parse_mode="md")
    except Exception as e:
        await event.reply(f"{ADMIN_LINK_ERROR} {e}")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/info(?:@\w+)?$"))
async def cmd_info(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    doc = await users_col.find_one({"_id": target_id}) or {}
    try:
        entity = await bot.get_entity(target_id)
        user_link = format_user_link(entity)
        username = f"@{entity.username}" if getattr(entity, "username", None) else "None"
    except Exception:
        user_link = doc.get("name", "User")
        username = f"@{doc['username']}" if doc.get("username") else "None"

    allowed_chs = doc.get("allowed_channels", []) or []
    allowed_names = ", ".join(CHANNEL_NAME_BY_ID.get(c, str(c)) for c in allowed_chs) if allowed_chs else "None"
    joined_dt = doc.get("joined_at")
    info_text = (
        f"👤 **User Profile Info**\n\n"
        f"• **Name:** {user_link}\n"
        f"• **User ID:** `{target_id}`\n"
        f"• **Username:** {username}\n"
        f"• **VIP Status:** {'👑 Active VIP' if doc.get('is_vip') else '🆓 Free User'}\n"
        f"• **Full Access:** {'✅ Yes' if doc.get('approved_for_vip') else 'No'}\n"
        f"• **Single Channels:** {allowed_names}\n"
        f"• **Awaiting Slip:** {'⏳ Yes' if doc.get('awaiting_slip') else 'No'}\n"
        f"• **Night Hold:** {'🌙 Yes' if doc.get('night_hold') else 'No'}\n"
        f"• **Blocked:** {'🚫 Yes' if doc.get('is_blocked') else 'No'}\n"
        f"• **First Seen:** {joined_dt.strftime('%Y-%m-%d') if joined_dt else 'Unknown'}"
    )
    await event.reply(info_text, parse_mode="md")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/block(?:@\w+)?$"))
async def cmd_block(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    await cancel_payment_reminder(target_id)
    await users_col.update_one({"_id": target_id}, {"$set": {"is_blocked": True, "awaiting_slip": False, "awaiting_buy_confirm": False}}, upsert=True)
    await event.reply(f"{ADMIN_USER_BLOCKED_TEXT} `{target_id}`", parse_mode="md")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/unblock(?:@\w+)?$"))
async def cmd_unblock(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    await users_col.update_one({"_id": target_id}, {"$set": {"is_blocked": False}}, upsert=True)
    await event.reply(f"{ADMIN_USER_UNBLOCKED_TEXT} `{target_id}`", parse_mode="md")


async def execute_broadcast(status_msg, query: dict, text: str, media, remove_blocked: bool, title: str):
    sent = blocked_removed = other_failed = 0
    async for user_doc in users_col.find(query):
        uid = user_doc["_id"]
        if uid == ADMIN_ID:
            continue
        while True:
            try:
                if media:
                    await bot.send_file(uid, media, caption=text or "", parse_mode="md")
                else:
                    await bot.send_message(uid, text, parse_mode="md")
                sent += 1
                await asyncio.sleep(0.05)
                break
            except FloodWaitError as fw:
                await asyncio.sleep(fw.seconds + 1)
            except (UserIsBlockedError, InputUserDeactivatedError, PeerIdInvalidError):
                if remove_blocked:
                    await users_col.delete_one({"_id": uid})
                    await cancel_payment_reminder(uid)
                blocked_removed += 1
                break
            except Exception:
                other_failed += 1
                break
    await status_msg.edit(
        f"✅ **{title}**\n• Success: {sent}\n• Bot Blocked: {blocked_removed}\n• Failed: {other_failed}",
        parse_mode="md"
    )


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/broadcast(?:@\w+)?(?:\s+([\s\S]+))?$"))
async def cmd_broadcast(event):
    text = event.pattern_match.group(1)
    media = None
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        if reply_msg:
            if has_real_media(reply_msg):
                media = reply_msg.media
            if not text:
                text = reply_msg.text
    if not text and not media:
        await event.reply("⚠️ Reply to a message/media with `/broadcast` or type `/broadcast Your text`")
        return
    status_msg = await event.reply("⏳ Sending broadcast to active users...")
    await execute_broadcast(status_msg, {"started_bot": True, "is_vip": {"$ne": True}, "is_blocked": {"$ne": True}}, text.strip() if text else "", media, True, "Broadcast Report")


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/vipbroadcast(?:@\w+)?(?:\s+([\s\S]+))?$"))
async def cmd_vipbroadcast(event):
    text = event.pattern_match.group(1)
    media = None
    if event.is_reply:
        reply_msg = await event.get_reply_message()
        if reply_msg:
            if has_real_media(reply_msg):
                media = reply_msg.media
            if not text:
                text = reply_msg.text
    if not text and not media:
        await event.reply("⚠️ Reply to a message/media with `/vipbroadcast` or type `/vipbroadcast Your text`")
        return
    status_msg = await event.reply("⏳ Sending broadcast to VIP members...")
    await execute_broadcast(status_msg, {"is_vip": True, "is_blocked": {"$ne": True}}, text.strip() if text else "", media, False, "VIP Broadcast Report")


# ---------------- 4. USER /start & INLINE CALLBACKS ----------------
@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def start_command_check(event):
    if not event.text:
        return
    parts = event.text.strip().split()
    if parts[0] != "/start":
        return

    sender = await event.get_sender()
    if sender and await is_user_blocked(sender.id):
        raise events.StopPropagation

    if sender and sender.id != ADMIN_ID:
        await users_col.update_one(
            {"_id": sender.id},
            {"$set": {"started_bot": True, "name": getattr(sender, "first_name", "User"), "username": getattr(sender, "username", None)}, "$setOnInsert": {"joined_at": datetime.now(timezone.utc)}},
            upsert=True
        )

    param = parts[1].lower() if len(parts) > 1 else ""

    if param == "proofs":
        await send_payment_proofs_to_user(sender.id, include_footer=True)
    elif param == "samples":
        await send_samples_to_user(sender.id, include_footer=True)
    elif param == "vip":
        vip_text = await get_active_vip_text()
        await event.respond(vip_text, buttons=[[Button.inline(BTN_REQUEST_BANK, b"req_pay")], [Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")
    else:
        await event.respond(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")
    raise events.StopPropagation


@bot.on(events.CallbackQuery)
async def callback_handler(event):
    global admin_input_mode, media_collect_list
    data = event.data.decode("utf-8")
    user_id = event.sender_id
    sender = await event.get_sender()

    if await is_user_blocked(user_id):
        return

    # ---- USER BUTTONS ----
    if data == "main_menu":
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data == "vip_details":
        vip_text = await get_active_vip_text()
        await event.edit(vip_text, buttons=[[Button.inline(BTN_REQUEST_BANK, b"req_pay")], [Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")

    elif data == "channel_samples":
        await send_samples_to_user(user_id, alert_event=event, include_footer=True)

    elif data == "payment_proofs":
        await send_payment_proofs_to_user(user_id, alert_event=event, include_footer=True)

    elif data == "back_proofs":
        await delete_stored_album_ids(user_id, "last_proof_sent_ids")
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data == "back_samples":
        await delete_stored_album_ids(user_id, "last_sample_sent_ids")
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data in ("req_pay", "req_pay_proofs", "req_pay_samples"):
        if data == "req_pay_proofs":
            await delete_stored_album_ids(user_id, "last_proof_sent_ids")
        elif data == "req_pay_samples":
            await delete_stored_album_ids(user_id, "last_sample_sent_ids")

        if await is_user_currently_vip(user_id):
            await event.answer("👑 ඔයා දැනටමත් VIP member කෙනෙක්!", alert=True)
            return

        now = datetime.now(timezone.utc)
        u_doc = await users_col.find_one({"_id": user_id}, {"last_req_pay_at": 1, "last_bank_sent": 1, "bank_msg_visible": 1, "buy_q_asked": 1, "chat_history": 1}) or {}
        last_req = u_doc.get("last_req_pay_at")
        if last_req and last_req.tzinfo is None:
            last_req = last_req.replace(tzinfo=timezone.utc)
        last_bank = u_doc.get("last_bank_sent")
        if last_bank and last_bank.tzinfo is None:
            last_bank = last_bank.replace(tzinfo=timezone.utc)

        if (last_req and (now - last_req) < timedelta(hours=1)) or (u_doc.get("bank_msg_visible", False) and last_bank and (now - last_bank) < timedelta(hours=1)):
            await event.answer("⏳ ඔයා දැනටමත් request කරලා තියෙන්නේ! Bank details chat එකේ බලන්න..", alert=True)
            return

        auto_pilot_on = await is_auto_pilot_enabled()
        user_link = format_user_link(sender)
        already_asked_before = bool(u_doc.get("buy_q_asked", False) or any(BUY_Q1_TEXT in (t.get("text") or "") for t in (u_doc.get("chat_history") or [])) or last_bank is not None)

        await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")
        if auto_pilot_on:
            if already_asked_before:
                await users_col.update_one({"_id": user_id}, {"$set": {"last_req_pay_at": now, "buy_q_asked": True}}, upsert=True)
                await send_bank_select_to_user(user_id)
                admin_msg = await send_to_admin_inbox(user_id, f"🏦 **Bank Select Sent (Returning)** • {user_link}", parse_mode="md")
                await msg_map_col.insert_one({"admin_msg_id": admin_msg.id, "user_id": user_id, "created_at": now})
            else:
                await users_col.update_one({"_id": user_id}, {"$set": {"awaiting_buy_confirm": True, "last_req_pay_at": now, "buy_q_asked": True}}, upsert=True)
                await append_chat_history(user_id, "model", f"{BUY_Q1_TEXT} {BUY_Q2_TEXT}")
                admin_msg = await send_to_admin_inbox(user_id, f"🔔 **New Payment Request** • {user_link}\n├ 🤖 Q1: {BUY_Q1_TEXT}\n└ 🤖 Q2: {BUY_Q2_TEXT}", parse_mode="md")
                await msg_map_col.insert_one({"admin_msg_id": admin_msg.id, "user_id": user_id, "created_at": now})
                asyncio.create_task(send_human_buy_questions(user_id))
        else:
            await users_col.update_one({"_id": user_id}, {"$set": {"last_req_pay_at": now}}, upsert=True)
            admin_btns = [[Button.inline(BTN_ADMIN_SEND_BANK, f"approve_pay_{user_id}".encode()), Button.inline(BTN_ADMIN_IGNORE, f"ignore_pay_{user_id}".encode())]]
            admin_msg = await send_to_admin_inbox(user_id, f"🔔 **New Payment Request** • {user_link}\n└ ⏳ Waiting for Bank Details", buttons=admin_btns, parse_mode="md")
            await msg_map_col.insert_one({"admin_msg_id": admin_msg.id, "user_id": user_id, "created_at": now})

    elif data in ("select_bank_peoples", "select_bank_boc"):
        bank_type = "boc" if data == "select_bank_boc" else "peoples"
        bank_label = "BOC Bank" if bank_type == "boc" else "People's Bank"
        await event.answer(f"{bank_label} selected ✅")
        try:
            await event.edit(f"✅ **{bank_label} selected.**", parse_mode="md")
        except Exception:
            pass
        if await send_bank_details_to_user(user_id, force_resend=True, bank_type=bank_type):
            user_link = format_user_link(sender)
            admin_msg = await send_to_admin_inbox(user_id, f"🏦 **Bank Details Sent ({bank_label})** • {user_link}", parse_mode="md")
            await msg_map_col.insert_one({"admin_msg_id": admin_msg.id, "user_id": user_id, "created_at": datetime.now(timezone.utc)})

    elif data.startswith("pickch_"):
        if await is_promo_mode():
            await event.answer(SINGLE_CH_PROMO_ALERT_TEXT, alert=True)
            return

        ch_key = data.replace("pickch_", "", 1)
        if ch_key in VIP_CHANNELS:
            u_doc = await users_col.find_one({"_id": user_id}, {"pending_single_channel": 1}) or {}
            prev_cid = u_doc.get("pending_single_channel")
            cname, cid = VIP_CHANNELS[ch_key]

            if prev_cid == cid:
                await event.answer(f"✅ දැනටමත් {cname} තෝරලා තියෙන්නේ!")
                return

            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"pending_single_channel": cid, "pending_single_channel_name": cname}},
                upsert=True
            )

            ch_btns = [
                [Button.inline(f"{'✅' if c == cid else '📺'} {n}", f"pickch_{k}".encode())]
                for k, (n, c) in VIP_CHANNELS.items()
            ]
            await event.edit(
                SINGLE_CH_SELECTED_TEMPLATE.format(cname=cname),
                buttons=ch_btns,
                parse_mode="md"
            )

            user_link = format_user_link(sender)
            if not prev_cid:
                await send_bank_select_to_user(user_id)
                await send_to_admin_inbox(
                    user_id,
                    f"🎯 **User Selected Single Channel** • {user_link}\n└ 📺 **{cname}** (Rs. 500) — waiting for slip",
                    parse_mode="md"
                )
            else:
                await send_to_admin_inbox(
                    user_id,
                    f"🔄 **User Changed Single Channel** • {user_link}\n└ 📺 **{cname}** (Rs. 500)",
                    parse_mode="md"
                )

            await event.answer(f"Selected: {cname} ✅")

    # ---- ADMIN PANEL & SUB-MENUS ----
    elif user_id == ADMIN_ID and data == "admin_cancel_input":
        admin_input_mode = None
        media_collect_list = []
        await event.edit("✅ Cancelled active input.")

    elif user_id == ADMIN_ID and data == "admin_done_media":
        await save_collected_media(admin_input_mode or "samples", status_msg=event)

    elif user_id == ADMIN_ID and data in ("toggle_autopilot", "toggle_reminder", "toggle_promo", "refresh_panel"):
        if data == "toggle_autopilot":
            await set_setting("auto_pilot", not await is_auto_pilot_enabled())
        elif data == "toggle_reminder":
            await set_setting("reminder_enabled", not await get_setting("reminder_enabled", True))
        elif data == "toggle_promo":
            await set_setting("promo_mode", not await is_promo_mode())
        text, buttons = await build_control_panel()
        try:
            await event.edit(text, buttons=buttons, parse_mode="md")
            await event.answer("Updated ✅")
        except MessageNotModifiedError:
            await event.answer("Already up to date ✅")

    elif user_id == ADMIN_ID and data == "panel_vip_details":
        admin_input_mode = "vip"
        curr = await get_setting("vip_text", DEFAULT_VIP_TEXT)
        await event.answer()
        await event.respond(f"💎 **Current VIP Details (Normal Rs. 1,000):**\n{curr}\n\n✏️ Send the new **VIP Details** text now:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")

    elif user_id == ADMIN_ID and data == "panel_bank_details":
        await event.answer()
        bank_menu_btns = [[Button.inline("🏦 People's Bank (Primary)", b"edit_bank_peoples")], [Button.inline("🏦 BOC Bank (Secondary)", b"edit_bank_boc")], [Button.inline("🔙 Back", b"refresh_panel")]]
        await event.edit("🏦 **Bank Details Settings**\n\nවෙනස් කරන්න ඕනෙ bank එක තෝරන්න:", buttons=bank_menu_btns, parse_mode="md")

    elif user_id == ADMIN_ID and data == "edit_bank_peoples":
        admin_input_mode = "bank"
        curr = await get_setting("bank_text", DEFAULT_BANK_TEXT)
        await event.answer()
        await event.respond(f"🏦 **Current People's Bank:**\n{curr}\n\n✏️ Send new text:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")

    elif user_id == ADMIN_ID and data == "edit_bank_boc":
        admin_input_mode = "boc"
        curr = await get_setting("boc_bank_text", DEFAULT_BOC_TEXT)
        await event.answer()
        await event.respond(f"🏦 **Current BOC Bank:**\n{curr}\n\n✏️ Send new text:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")

    elif user_id == ADMIN_ID and data == "panel_ai_rules":
        admin_input_mode = "rules"
        curr = await get_setting("ai_rules", DEFAULT_AI_RULES)
        await event.answer()
        await event.respond(f"🧠 **Current AI Rules:**\n{curr}\n\n✏️ Send new **AI Rules**:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")

    elif user_id == ADMIN_ID and data == "panel_update_proofs":
        media_collect_list = []
        admin_input_mode = "proofs"
        await event.answer()
        await event.respond("📸 Send up to 10 **Payment Proof** photos/videos now, then tap **✅ Done**:", buttons=MEDIA_COLLECT_BUTTONS, parse_mode="md")

    elif user_id == ADMIN_ID and data == "panel_update_samples":
        media_collect_list = []
        admin_input_mode = "samples"
        await event.answer()
        await event.respond(
            "🖼 Send your **Channel Sample albums** (with captions) one group after another.\n"
            "No 10-item limit! When all albums are sent, tap **✅ Done**:",
            buttons=MEDIA_COLLECT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_broadcast":
        admin_input_mode = "broadcast"
        await event.answer()
        await event.respond("📢 Send the **Broadcast** text or photo/video now:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")

    # ---- QUICK ACTION PANEL BUTTONS ----
    elif data.startswith("qa_") and user_id == ADMIN_ID:
        parts = data.split("_")
        if len(parts) < 3:
            await event.answer()
            return
        action, target_id = parts[1], int(parts[2])
        try:
            target_entity = await bot.get_entity(target_id)
            target_link = format_user_link(target_entity)
        except Exception:
            target_entity = None
            target_link = f"`{target_id}`"

        if action == "bank":
            await event.answer("Sending Bank Select...")
            await send_bank_select_to_user(target_id)
            await send_to_admin_inbox(target_id, f"🏦 **Bank Select Buttons Sent** • {target_link}", parse_mode="md")

        elif action == "samples":
            await event.answer("Sending Samples...")
            if await send_samples_to_user(target_id, include_footer=True):
                await send_to_admin_inbox(target_id, f"🖼 **Samples Sent** • {target_link}", parse_mode="md")
            else:
                await event.answer("⚠️ No saved samples found!", alert=True)

        elif action == "link":
            await event.answer("Sending VIP Link...")
            t_link, status = await send_vip_invite_to_user(target_id)
            await send_to_admin_inbox(target_id, f"{ADMIN_VIP_SENT_TEXT} {t_link} (`{status}`)", parse_mode="md")

        elif action == "proofs":
            await event.answer("Sending Proofs...")
            if await send_payment_proofs_to_user(target_id, include_footer=True):
                await send_to_admin_inbox(target_id, f"✅ **Proofs Sent** • {target_link}", parse_mode="md")
            else:
                await event.answer("⚠️ No saved proofs found!", alert=True)

        elif action == "allowmenu":
            await event.answer()
            doc = await users_col.find_one({"_id": target_id}, {"allowed_channels": 1}) or {}
            allowed_now = doc.get("allowed_channels", []) or []
            ch_btns = []
            for key, (cname, cid) in VIP_CHANNELS.items():
                mark = "✅" if cid in allowed_now else "➕"
                ch_btns.append([Button.inline(f"{mark} {cname}", f"allowch_{key}_{target_id}".encode())])
            await send_to_admin_inbox(target_id, f"🎯 **Allow Single Channel (Rs. 500)** • {target_link}\nTap a channel to toggle auto-approve access:", buttons=ch_btns, parse_mode="md")

        elif action == "info":
            await event.answer()
            doc = await users_col.find_one({"_id": target_id}) or {}
            allowed_chs = doc.get("allowed_channels", []) or []
            allowed_names = ", ".join(CHANNEL_NAME_BY_ID.get(c, str(c)) for c in allowed_chs) if allowed_chs else "None"
            info_text = (
                f"👤 **User Profile Info**\n"
                f"• **Name:** {target_link} (`{target_id}`)\n"
                f"• **VIP Status:** {'👑 Active VIP' if doc.get('is_vip') else '🆓 Free'}\n"
                f"• **Full Access:** {'✅ Yes' if doc.get('approved_for_vip') else 'No'}\n"
                f"• **Single Channels:** {allowed_names}\n"
                f"• **Night Hold:** {'🌙 Yes' if doc.get('night_hold') else 'No'}"
            )
            await send_to_admin_inbox(target_id, info_text, parse_mode="md")

    elif data.startswith("allowch_") and user_id == ADMIN_ID:
        parts = data.split("_")
        target_id = int(parts[-1])
        ch_key = "_".join(parts[1:-1])
        if ch_key in VIP_CHANNELS:
            cname, cid = VIP_CHANNELS[ch_key]
            doc = await users_col.find_one({"_id": target_id}, {"allowed_channels": 1}) or {}
            allowed_now = list(doc.get("allowed_channels", []) or [])
            if cid in allowed_now:
                allowed_now.remove(cid)
                await event.answer(f"Removed {cname}")
            else:
                allowed_now.append(cid)
                await event.answer(f"Allowed {cname} ✅")
            await users_col.update_one({"_id": target_id}, {"$set": {"allowed_channels": allowed_now}}, upsert=True)
            ch_btns = [[Button.inline(f"{'✅' if c in allowed_now else '➕'} {n}", f"allowch_{k}_{target_id}".encode())] for k, (n, c) in VIP_CHANNELS.items()]
            await event.edit(f"🎯 **Allow Single Channel (Rs. 500)** • `{target_id}`\nTap a channel to toggle auto-approve access:", buttons=ch_btns, parse_mode="md")

    # ---- ADMIN APPROVAL BUTTONS ----
    elif data.startswith("approve_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        await send_bank_details_to_user(target_id, force_resend=True)
        await event.edit(f"{ADMIN_BANK_SENT_TEXT} `{target_id}`", parse_mode="md")

    elif data.startswith("ignore_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        await event.edit(f"{ADMIN_IGNORED_TEXT} `{target_id}`", parse_mode="md")

    elif data.startswith("send_vip_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        target_link, status = await send_vip_invite_to_user(target_id)
        await event.edit(f"{ADMIN_VIP_SENT_TEXT} {target_link} (`{status}`)", parse_mode="md")


# ---------------- 5. MESSAGE, AI, SLIP & ALBUM ROUTING ----------------
async def process_admin_album(key):
    await asyncio.sleep(1.5)
    items = admin_album_buffer.pop(key, [])
    admin_album_tasks.pop(key, None)
    if not items:
        return
    items.sort(key=lambda x: x[0].id)
    target_uid = items[0][1]
    messages = [x[0] for x in items]
    try:
        files = [m.media for m in messages if has_real_media(m)]
        captions = [m.text or "" for m in messages if has_real_media(m)]
        if files:
            sent_res = await bot.send_file(target_uid, files, caption=captions, parse_mode="md")
            sent_list = sent_res if isinstance(sent_res, list) else [sent_res]
            u_ids = [sm.id for sm in sent_list if sm]
            a_ids = [m.id for m in messages]
            now_dt = datetime.now(timezone.utc)
            if u_ids and a_ids:
                await msg_map_col.insert_many([{"admin_msg_id": aid, "admin_msg_ids": a_ids, "user_id": target_uid, "user_msg_ids": u_ids, "created_at": now_dt} for aid in a_ids])
            await users_col.update_one(
                {"_id": target_uid},
                {"$set": {"last_admin_reply": now_dt}, "$unset": {"night_hold": "", "night_msg_sent": ""}},
                upsert=True
            )
            await append_chat_history(target_uid, "model", "(Admin manually sent media album)")
    except Exception as e:
        await bot.send_message(ADMIN_ID, f"{ADMIN_DELIVERY_FAILED} {e}")


async def handle_slip_received(user_id: int, sender, user_doc: dict, slip_msg=None, reply_event=None, fwd_admin_id=None):
    user_link = format_user_link(sender)
    auto_pilot_on = await is_auto_pilot_enabled()
    if user_id in ai_msg_tasks:
        ai_msg_tasks[user_id].cancel()
        ai_msg_tasks.pop(user_id, None)
    ai_msg_buffer.pop(user_id, None)

    if slip_msg and slip_msg.photo:
        await send_typing_safely(user_id)
        vision_res = await classify_uploaded_image(slip_msg)
        category = vision_res.get("category", "unclear_slip")
        img_summary = vision_res.get("summary", "")

        if category == "not_a_slip":
            caption_txt = (getattr(slip_msg, "text", "") or "").strip()
            await append_chat_history(user_id, "user", f"(Sent non-slip image: {img_summary})")
            night_hold_active = bool(user_doc.get("night_hold", False) and is_night_time_sl())
            if auto_pilot_on and GEMINI_API_KEY and not await is_user_currently_vip(user_id) and not night_hold_active:
                ai_msg_buffer.setdefault(user_id, []).append({"text": caption_txt or f"[Sent image: {img_summary or 'photo'}]", "fwd_id": fwd_admin_id, "sender": sender})
                if user_id not in ai_in_flight:
                    ai_msg_tasks[user_id] = asyncio.create_task(process_merged_ai_messages(user_id))
            return

        if category == "unclear_slip":
            await append_chat_history(user_id, "user", "(Uploaded Unclear/Low-Amount Slip Photo)")

            if is_night_time_sl():
                # 10:00 PM – 6:00 AM SL Time: Send NIGHT_SLIP_FAIL_TEXT only once, then stay silent
                if not user_doc.get("night_msg_sent", False):
                    await bot.send_message(user_id, NIGHT_SLIP_FAIL_TEXT, parse_mode="md")
                    await append_chat_history(user_id, "model", NIGHT_SLIP_FAIL_TEXT)
                    await users_col.update_one(
                        {"_id": user_id},
                        {"$set": {"night_hold": True, "night_msg_sent": True}},
                        upsert=True
                    )
            else:
                await bot.send_message(user_id, SOFT_REVIEW_SLIP_REPLY, parse_mode="md")
                await append_chat_history(user_id, "model", SOFT_REVIEW_SLIP_REPLY)

            review_msg = await send_to_admin_inbox(
                user_id,
                f"⚠️ **Slip Needs Manual Check** • {user_link}\n└ ❓ Unclear / <Rs.500 / unverified — check photo above",
                buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                parse_mode="md"
            )
            await msg_map_col.insert_one({"admin_msg_id": review_msg.id, "user_id": user_id, "created_at": datetime.now(timezone.utc)})
            return

    await append_chat_history(user_id, "user", "(Uploaded Valid Payment Slip Photo/PDF)")

    if auto_pilot_on:
        await cancel_payment_reminder(user_id)
        try:
            await send_typing_safely(user_id)
            await asyncio.sleep(2.0)
            _, status = await send_vip_invite_to_user(user_id)
            auto_notif = await send_to_admin_inbox(
                user_id,
                f"💎 **VIP Access Granted** • {user_link}\n└ ✅ Sent (`{status}`)",
                parse_mode="md"
            )
            await msg_map_col.insert_one({"admin_msg_id": auto_notif.id, "user_id": user_id, "created_at": datetime.now(timezone.utc)})
        except Exception as e:
            logger.error(f"Auto VIP link error: {e}")
            slip_action = await send_to_admin_inbox(
                user_id,
                f"🧾 **Payment Slip Received** • {user_link}\n└ ⏳ Waiting for VIP Invite Link",
                buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                parse_mode="md"
            )
            await msg_map_col.insert_one({"admin_msg_id": slip_action.id, "user_id": user_id, "created_at": datetime.now(timezone.utc)})
    else:
        await cancel_payment_reminder(user_id)
        slip_action = await send_to_admin_inbox(
            user_id,
            f"🧾 **Payment Slip Received** • {user_link}\n└ ⏳ Waiting for VIP Invite Link",
            buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
            parse_mode="md"
        )
        await msg_map_col.insert_one({"admin_msg_id": slip_action.id, "user_id": user_id, "created_at": datetime.now(timezone.utc)})
        if not user_doc.get("slip_confirmed", False):
            await (reply_event.respond(SLIP_RECEIVED_AUTO_REPLY, parse_mode="md") if reply_event else bot.send_message(user_id, SLIP_RECEIVED_AUTO_REPLY, parse_mode="md"))
            await append_chat_history(user_id, "model", SLIP_RECEIVED_AUTO_REPLY)
            await users_col.update_one({"_id": user_id}, {"$set": {"slip_confirmed": True}}, upsert=True)


async def process_user_album(key):
    await asyncio.sleep(1.5)
    messages = user_album_buffer.pop(key, [])
    user_album_tasks.pop(key, None)
    if not messages:
        return
    messages.sort(key=lambda m: m.id)
    user_id = key[0]
    sender = await messages[0].get_sender()
    user_doc = await users_col.find_one({"_id": user_id}) or {}
    await forward_to_admin_inbox(user_id, messages, sender=sender)

    slip_candidates = [m for m in messages if m.photo or (m.document and "pdf" in (getattr(m.document, "mime_type", "") or "").lower())]
    if user_doc.get("awaiting_slip", False) and slip_candidates:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=slip_candidates[0])
        return

    if await is_user_currently_vip(user_id):
        return

    if user_doc.get("night_hold", False):
        if is_night_time_sl():
            return
        await users_col.update_one({"_id": user_id}, {"$unset": {"night_hold": "", "night_msg_sent": ""}})

    now = datetime.now(timezone.utc)
    last_reply = user_doc.get("last_auto_reply")
    if last_reply and last_reply.tzinfo is None:
        last_reply = last_reply.replace(tzinfo=timezone.utc)
    if not last_reply or (now - last_reply) > timedelta(hours=12):
        await bot.send_message(user_id, FIRST_MSG_AUTO_REPLY, parse_mode="md")
        await users_col.update_one({"_id": user_id}, {"$set": {"last_auto_reply": now}}, upsert=True)


async def process_merged_ai_messages(user_id: int):
    try:
        await asyncio.sleep(1.2)
        if user_id in ai_in_flight:
            return
        items = ai_msg_buffer.pop(user_id, [])
        ai_msg_tasks.pop(user_id, None)
        if not items:
            return

        combined_text = "\n".join(x["text"] for x in items if x["text"]).strip()
        last_fwd_id = items[-1]["fwd_id"]
        sender = items[-1]["sender"]
        if not combined_text:
            return

        now = datetime.now(timezone.utc)
        user_doc = await users_col.find_one({"_id": user_id}) or {}

        # Double-check night hold before calling AI
        if user_doc.get("night_hold", False):
            if is_night_time_sl():
                return
            await users_col.update_one({"_id": user_id}, {"$unset": {"night_hold": "", "night_msg_sent": ""}})

        last_admin_reply = user_doc.get("last_admin_reply")
        if last_admin_reply and last_admin_reply.tzinfo is None:
            last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)
        if last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15):
            return

        ai_in_flight.add(user_id)
        try:
            await send_typing_safely(user_id)
            promo_on = await is_promo_mode()
            ai_result = await generate_gemini_reply(combined_text, user_doc)
            user_link = format_user_link(sender)

            if not ai_result or not ai_result.get("reply"):
                silent_note = await send_to_admin_inbox(user_id, f"⏳ **AI Rate-Limited (Silent)** • {user_link}", reply_to=last_fwd_id, parse_mode="md")
                await msg_map_col.insert_one({"admin_msg_id": silent_note.id, "user_id": user_id, "created_at": now})
                return

            reply_text = ai_result["reply"]
            low_user = combined_text.lower().strip()
            low_reply = reply_text.lower()
            auto_pilot_on = await is_auto_pilot_enabled()
            awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
            link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
            is_vip = bool(user_doc.get("is_vip", False))
            closing_chat = is_closing_message(combined_text)

            actions_taken = []

            # Discount / Rs. 500 single-channel request (ONLY when Promo Mode is OFF)
            needs_discount = bool(
                not promo_on
                and (ai_result.get("needs_discount_alert", False) or is_discount_or_single_ch_request(combined_text))
            )
            if needs_discount and not is_vip and not link_already_sent:
                last_disc = user_doc.get("last_discount_alert")
                if last_disc and last_disc.tzinfo is None:
                    last_disc = last_disc.replace(tzinfo=timezone.utc)
                if not last_disc or (now - last_disc) > timedelta(minutes=10):
                    await bot.send_message(user_id, SINGLE_CH_INTRO_TEXT, parse_mode="md")
                    await asyncio.sleep(0.5)
                    ch_btns = [[Button.inline(f"📺 {cname}", f"pickch_{key}".encode())] for key, (cname, _) in VIP_CHANNELS.items()]
                    await bot.send_message(
                        user_id,
                        SINGLE_CH_HEADER_TEXT,
                        buttons=ch_btns,
                        parse_mode="md"
                    )
                    await users_col.update_one({"_id": user_id}, {"$set": {"last_discount_alert": now}}, upsert=True)
                    await append_chat_history(user_id, "model", "(Auto-sent Single Channel Selection Buttons - Rs. 500)")
                    actions_taken.append("🎯 Auto-sent Channel List (Rs. 500)")
                    reply_text = ""

            wants_bank = False if (link_already_sent or is_vip or closing_chat or needs_discount) else ai_result.get("send_bank", False)
            wants_boc = bool(ai_result.get("send_boc_bank", False) or is_explicit_boc_request(combined_text))
            wants_peoples = any(k in low_user for k in ("peoples", "people's", "peopls", "piples"))
            bank_visible_now = bool(user_doc.get("bank_msg_visible", False))

            if auto_pilot_on and not link_already_sent and not is_vip and not needs_discount:
                if wants_boc:
                    if await send_bank_details_to_user(user_id, force_resend=True, bank_type="boc"):
                        actions_taken.append("🏦 BOC Bank Details")
                elif wants_peoples:
                    if await send_bank_details_to_user(user_id, force_resend=True, bank_type="peoples"):
                        actions_taken.append("🏦 People's Bank Details")
                elif wants_bank or is_explicit_payment_yes_or_bank_req(combined_text, awaiting_buy, link_already_sent):
                    if not bank_visible_now:
                        await send_bank_select_to_user(user_id)
                        actions_taken.append("🏦 Sent Bank Select Buttons")
                        reply_text = ""

            ai_sent_user_msg_ids = []
            if reply_text:
                sent_ai = await bot.send_message(user_id, reply_text, parse_mode="md")
                ai_sent_user_msg_ids = [sent_ai.id] if sent_ai else []
                await append_chat_history(user_id, "model", reply_text)

            ai_promised_samples = (
                "sample" in low_reply
                or "sample" in low_user
                or "smpl" in low_user
                or "ss" in low_user.split()
                or "screenshot" in low_user
                or "screen shot" in low_user
                or "mnwd tiyenne" in low_user
                or "monawada thiyenne" in low_user
            )
            if ai_result.get("send_samples", False) or ai_promised_samples:
                last_s = user_doc.get("last_samples_sent")
                if last_s and last_s.tzinfo is None:
                    last_s = last_s.replace(tzinfo=timezone.utc)
                if not last_s or (now - last_s) > timedelta(minutes=15):
                    if await send_samples_to_user(user_id, include_footer=True):
                        await users_col.update_one({"_id": user_id}, {"$set": {"last_samples_sent": now}}, upsert=True)
                        actions_taken.append("🖼 Samples")

            if ai_result.get("send_proofs", False) or "proof" in low_user:
                last_p = user_doc.get("last_proofs_sent")
                if last_p and last_p.tzinfo is None:
                    last_p = last_p.replace(tzinfo=timezone.utc)
                if not last_p or (now - last_p) > timedelta(minutes=15):
                    if await send_payment_proofs_to_user(user_id, include_footer=True):
                        await users_col.update_one({"_id": user_id}, {"$set": {"last_proofs_sent": now}}, upsert=True)
                        actions_taken.append("✅ Proofs")

            if ai_result.get("needs_manual_check", False) and not link_already_sent and not is_vip:
                m_msg = await send_to_admin_inbox(
                    user_id,
                    f"⚠️ **Manual Payment Check Needed** • {user_link}\n└ 📝 Msg: `{combined_text[:120]}`",
                    buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                    parse_mode="md"
                )
                await msg_map_col.insert_one({"admin_msg_id": m_msg.id, "user_id": user_id, "created_at": now})
                actions_taken.append("⚠️ Alerted Admin (Manual Check)")

            safe_reply = clean_plain_text(reply_text)
            act_line = f"\n└ ⚡ **Actions:** {', '.join(actions_taken)}" if actions_taken else ""
            log_text = f"🤖 **AI Auto-Reply** • {user_link}\n├ 💬 {safe_reply}{act_line}" if safe_reply else f"🤖 **AI Auto-Reply** • {user_link}{act_line}"
            log_msg = await send_to_admin_inbox(user_id, log_text, reply_to=last_fwd_id, parse_mode="md")
            await msg_map_col.insert_one({"admin_msg_id": log_msg.id, "admin_msg_ids": [log_msg.id], "user_id": user_id, "user_msg_ids": ai_sent_user_msg_ids, "created_at": now})
        finally:
            ai_in_flight.discard(user_id)
            if ai_msg_buffer.get(user_id):
                ai_msg_tasks[user_id] = asyncio.create_task(process_merged_ai_messages(user_id))
    except asyncio.CancelledError:
        pass
    except Exception as e:
        ai_in_flight.discard(user_id)
        logger.error(f"process_merged_ai_messages error for {user_id}: {e}", exc_info=True)


@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private or (ADMIN_GROUP_ID and e.chat_id == ADMIN_GROUP_ID)))
async def private_message_router(event):
    global admin_input_mode, media_collect_list
    sender = await event.get_sender()
    if not sender or getattr(sender, "bot", False):
        return
    if ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID and sender.id != ADMIN_ID:
        return

    # ---- A. ADMIN INPUTS & REPLIES ----
    if sender.id == ADMIN_ID:
        if event.text and (re.match(r"^/[a-zA-Z0-9_]+(?:@\w+)?(?:\s|$)", event.text.strip()) or event.text.strip() == "."):
            return
        if getattr(event.message, "action", None):
            return

        if admin_input_mode:
            mode = admin_input_mode
            if mode in ("proofs", "samples"):
                if has_real_media(event):
                    media_collect_list.append(event.message)
                    count = len(media_collect_list)
                    if mode == "proofs" and count >= 10:
                        await save_collected_media(mode)
                    elif count == 1 or not event.message.grouped_id:
                        await event.reply(f"📥 Added ({count} items). Send next album or tap **✅ Done**:", buttons=MEDIA_COLLECT_BUTTONS, parse_mode="md")
                else:
                    await event.reply("⚠️ Send photo/video media, or tap **❌ Cancel**:", buttons=CANCEL_INPUT_BUTTONS, parse_mode="md")
                return

            if mode == "vip" and event.text:
                await set_setting("vip_text", event.text.strip())
                admin_input_mode = None
                await event.reply("✅ VIP Details updated!")
                return
            if mode == "bank" and event.text:
                await set_setting("bank_text", event.text.strip())
                admin_input_mode = None
                await event.reply("✅ People's Bank Details updated!")
                return
            if mode == "boc" and event.text:
                await set_setting("boc_bank_text", event.text.strip())
                admin_input_mode = None
                await event.reply("✅ BOC Bank Details updated!")
                return
            if mode == "rules" and event.text:
                await set_setting("ai_rules", event.text.strip())
                admin_input_mode = None
                await event.reply("✅ AI Rules updated!")
                return
            if mode == "broadcast":
                media = event.media if has_real_media(event) else None
                b_text = event.text.strip() if event.text else ""
                if b_text or media:
                    admin_input_mode = None
                    status_msg = await event.reply("⏳ Sending broadcast...")
                    await execute_broadcast(status_msg, {"started_bot": True, "is_vip": {"$ne": True}, "is_blocked": {"$ne": True}}, b_text, media, True, "Broadcast Report")
                return

        target_uid = await resolve_target_user_from_admin_event(event)
        if target_uid:
            if event.message.grouped_id:
                key = (event.message.grouped_id, target_uid)
                admin_album_buffer.setdefault(key, []).append((event.message, target_uid))
                if key in admin_album_tasks:
                    admin_album_tasks[key].cancel()
                admin_album_tasks[key] = asyncio.create_task(process_admin_album(key))
                return
            try:
                sent_u_msg = None
                if has_real_media(event):
                    sent_u_msg = await bot.send_file(target_uid, event.media, caption=event.text or "", parse_mode="md")
                elif event.text:
                    sent_u_msg = await bot.send_message(target_uid, event.text, parse_mode="md")
                now_dt = datetime.now(timezone.utc)
                if sent_u_msg:
                    await msg_map_col.insert_one({"admin_msg_id": event.id, "admin_msg_ids": [event.id], "user_id": target_uid, "user_msg_ids": [sent_u_msg.id], "created_at": now_dt})
                await users_col.update_one(
                    {"_id": target_uid},
                    {"$set": {"last_admin_reply": now_dt}, "$unset": {"night_hold": "", "night_msg_sent": ""}},
                    upsert=True
                )
            except Exception as e:
                await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")
        elif event.chat_id == ADMIN_ID or event.is_reply:
            await event.reply(ADMIN_NO_REPLY_WARNING)
        return

    # ---- B. USER MESSAGES ----
    user_id = sender.id
    if is_spamming(user_id):
        return
    user_doc = await users_col.find_one({"_id": user_id}) or {}
    if user_doc.get("is_blocked", False):
        return

    if event.message.grouped_id:
        key = (user_id, event.message.grouped_id)
        user_album_buffer.setdefault(key, []).append(event.message)
        if key in user_album_tasks:
            user_album_tasks[key].cancel()
        user_album_tasks[key] = asyncio.create_task(process_user_album(key))
        return

    is_pdf = bool(event.document and "pdf" in (getattr(event.document, "mime_type", "") or "").lower())
    is_slip_file = bool(user_doc.get("awaiting_slip", False) and (event.photo or is_pdf))
    fwd_list = await forward_to_admin_inbox(user_id, event.message, sender=sender)
    fwd_admin_id = fwd_list[0].id if fwd_list else None

    if event.text:
        await append_chat_history(user_id, "user", event.text)
    if is_slip_file:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=event.message, reply_event=event, fwd_admin_id=fwd_admin_id)
        return
    if await is_user_currently_vip(user_id):
        return

    # Night Hold check: suppress AI & auto-replies for normal messages until 6:00 AM (or admin reply/link)
    if user_doc.get("night_hold", False):
        if is_night_time_sl():
            return
        await users_col.update_one({"_id": user_id}, {"$unset": {"night_hold": "", "night_msg_sent": ""}})

    now = datetime.now(timezone.utc)
    last_admin_reply = user_doc.get("last_admin_reply")
    if last_admin_reply and last_admin_reply.tzinfo is None:
        last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)
    admin_active_recently = bool(last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15))

    if await is_auto_pilot_enabled() and GEMINI_API_KEY and event.text and not admin_active_recently:
        ai_msg_buffer.setdefault(user_id, []).append({"text": event.text.strip(), "fwd_id": fwd_admin_id, "sender": sender})
        if user_id not in ai_in_flight:
            if user_id in ai_msg_tasks:
                ai_msg_tasks[user_id].cancel()
            ai_msg_tasks[user_id] = asyncio.create_task(process_merged_ai_messages(user_id))
        return

    last_reply = user_doc.get("last_auto_reply")
    if last_reply and last_reply.tzinfo is None:
        last_reply = last_reply.replace(tzinfo=timezone.utc)
    if not last_reply or (now - last_reply) > timedelta(hours=12):
        await event.respond(FIRST_MSG_AUTO_REPLY, parse_mode="md")
        await users_col.update_one({"_id": user_id}, {"$set": {"last_auto_reply": now}}, upsert=True)


# ---------------- 6. BACKGROUND WORKERS ----------------
async def auto_delete_worker():
    while True:
        try:
            now = datetime.now(timezone.utc)
            async for task in del_queue_col.find({"delete_at": {"$lte": now}}):
                chat_id, msg_ids, unlock_uid = task["chat_id"], task["message_ids"], task.get("unlock_bank_user_id")
                if unlock_uid:
                    for mid in msg_ids:
                        try:
                            await bot.edit_message(chat_id, mid, BANK_EXPIRED_NOTICE, parse_mode="md")
                        except Exception:
                            try:
                                await bot.delete_messages(chat_id, [mid])
                            except Exception:
                                pass
                    await users_col.update_one({"_id": int(unlock_uid)}, {"$set": {"bank_msg_visible": False}, "$unset": {"last_req_pay_at": ""}})
                else:
                    try:
                        await bot.delete_messages(chat_id, msg_ids)
                    except Exception:
                        pass
                await del_queue_col.delete_one({"_id": task["_id"]})
                await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Auto-delete worker error: {e}")
        await asyncio.sleep(30)


async def payment_reminder_worker():
    while True:
        try:
            now = datetime.now(timezone.utc)
            reminder_on = await get_setting("reminder_enabled", True)
            async for task in reminder_col.find({"remind_at": {"$lte": now}, "sent": False}):
                user_id = task["_id"]
                if reminder_on:
                    user_doc = await users_col.find_one({"_id": user_id}) or {}
                    if user_doc.get("awaiting_slip", False) and not user_doc.get("is_vip", False) and not user_doc.get("is_blocked", False):
                        try:
                            await bot.send_message(user_id, PAYMENT_REMINDER_6H_TEXT, parse_mode="md")
                            await append_chat_history(user_id, "model", PAYMENT_REMINDER_6H_TEXT)
                        except Exception:
                            pass
                await reminder_col.delete_one({"_id": user_id})
                await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Payment reminder worker error: {e}")
        await asyncio.sleep(60)


# ---------------- 7. BOT COMMAND MENUS & WEB SERVER ----------------
async def setup_bot_commands():
    try:
        await bot(functions.bots.SetBotCommandsRequest(scope=types.BotCommandScopeDefault(), lang_code="", commands=[types.BotCommand(command="start", description="Open Main Menu")]))
        admin_cmds = [
            types.BotCommand(command="start", description="Open Main Menu"),
            types.BotCommand(command="del", description="Delete Replied Message"),
            types.BotCommand(command="settings", description="Bot Control Panel"),
            types.BotCommand(command="sendbank", description="Send Bank Select Buttons"),
            types.BotCommand(command="sendsamples", description="Send Saved Samples"),
            types.BotCommand(command="sendlink", description="Send VIP Hub Link"),
            types.BotCommand(command="info", description="View User Info"),
            types.BotCommand(command="block", description="Block User"),
            types.BotCommand(command="unblock", description="Unblock User"),
            types.BotCommand(command="broadcast", description="Broadcast to Active Users"),
            types.BotCommand(command="vipbroadcast", description="Broadcast to VIP Members")
        ]
        await bot(functions.bots.SetBotCommandsRequest(scope=types.BotCommandScopePeer(peer=await bot.get_input_entity(ADMIN_ID)), lang_code="", commands=admin_cmds))
    except Exception as e:
        logger.warning(f"Command menu setup warning: {e}")


async def health_check(request):
    return web.Response(text="Bot is running 24/7!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logger.info(f"Health check server listening on port {PORT}")


async def main():
    await start_web_server()
    await bot.start(bot_token=BOT_TOKEN)
    await setup_indexes()
    await setup_bot_commands()
    await initial_vip_sync()
    asyncio.create_task(auto_delete_worker())
    asyncio.create_task(payment_reminder_worker())
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

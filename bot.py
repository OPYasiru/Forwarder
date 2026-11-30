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
VIP_CHANNEL_ID = int(os.environ.get("VIP_CHANNEL_ID", 0))
ADMIN_ID = int(os.environ.get("ADMIN_ID", 0))
MONGO_URI = os.environ.get("MONGO_URI", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PORT = int(os.environ.get("PORT", 10000))

# Sri Lanka Timezone (UTC +5:30)
SL_TZ = timezone(timedelta(hours=5, minutes=30))
NIGHT_START_HOUR = 20  # 8:00 PM SL Time -> Auto ON
NIGHT_END_HOUR = 6     # 6:00 AM SL Time -> Auto OFF

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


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
BTN_PAYMENT_PROOFS = "✅ Payment Proofs"
BTN_REQUEST_BANK = "💳 Request Bank Details"
BTN_BACK = "🔙 Back"

# 3. Admin Inline Button Labels
BTN_ADMIN_SEND_BANK = "✅ Send Payment Details"
BTN_ADMIN_IGNORE = "❌ Ignore"
BTN_ADMIN_SEND_VIP = "💎 Send VIP Invite Link"

# 4. Default VIP Details
DEFAULT_VIP_TEXT = (
    "**VIP Membership**\n"
    "• Full access to all exclusive videos & photos\n"
    "• Daily new uploads without ads\n"
    "• Price: Rs. 500\n\n"
    "**VIP සාමාජිකත්වය**\n"
    "• සියලුම වීඩියෝ සහ ෆොටෝ සඳහා පූර්ණ ප්‍රවේශය\n"
    "• දිනපතා අලුත් වීඩියෝ ඇතුළත් කෙරේ\n"
    "• මිල: රු. 500"
)

# 5. Default Bank Details
DEFAULT_BANK_TEXT = (
    "**Payment Details**\n"
    "Bank: XXXX\n"
    "Acc No: XXXXXXXX\n"
    "Name: XXXX"
)

# 6. Default AI Rules / Channel Info (Adult 18+ Private VIP Channel)
DEFAULT_AI_RULES = (
    "You are a real, casual Sri Lankan 18+ private VIP channel admin chatting directly with users.\n"
    "Rules:\n"
    "- Read previous messages and current user state carefully before replying. Never repeat yourself or ask unrelated questions.\n"
    "- Reply short (1-2 lines), natural, and match the user's language (Sinhala, Singlish, or English).\n"
    "- Never put bank account numbers or VIP links in your reply text.\n"
    "- Only send bank details if the user asks for bank/account details OR says yes after being asked if they are paying now.\n"
    "- Check recent chat history before sending bank details: if bank details were just sent and the user is asking for account number or bank details again, set send_bank=true so they get the bank details message cleanly.\n"
    "- If a VIP link was already sent, never ask for payment or a slip again; tell them to join using the link sent.\n"
    "- For unexpected/random questions, reply naturally without making up fake info. If the user says ok/bye/thanks to end the chat, close politely without pushing payment questions."
)

# 7. Text appended below Bank Details when sent to user
BANK_SLIP_INSTRUCTION = "Payment එක කරලා slip එක (Photo/PDF) එවන්න. ⭕"

# 8. Payment Proofs Section Texts
PROOFS_FOOTER_TEXT = "මෙතන Proofs ටිකයි තියෙන්නෙ...\nවැඩි විස්තර දැනගන්න msg එකක් දාන්න..💌 "
NO_PROOFS_ALERT_TEXT = "No payment proofs available right now."

# 9. Auto-Mode Two-Message Buy Confirmation Questions
BUY_Q1_TEXT = "VIP buy කරනවද bro?"
BUY_Q2_TEXT = "දැන් payment එක කරනවද?"

# 10. User Auto-Replies & Confirmations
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
    "Check කරපු ගමන් VIP link එක එවන්නම්."
)

SOFT_REVIEW_SLIP_REPLY = (
    "Slip eka poddak pahadili madi wage bro. "
    "Admin check karala ikmaninma VIP link eka ewannam, nathnam pahadili slip ekak aye danna."
)
ALREADY_VIP_REPLY = "ඔයා දැනටමත් VIP Channel එකේ ඉන්නවා bro 👑 Telegram chat list එකේ VIP Channel එක check කරන්න."
LINK_ALREADY_SENT_REPLY = "Link eka kalin ewala thiyenne bro, uda thiyena link eken VIP channel ekata join wenna."

VIP_LINK_CONFIRMED_TEXT = "**Payment confirmed!** 💵"
PAYMENT_REMINDER_24H_TEXT = "Payment එක කරනවද.."

# 11. Admin Notifications & Warnings
ADMIN_BANK_SENT_TEXT = "✅ **Bank Details Sent** •"
ADMIN_IGNORED_TEXT = "❌ **Request Ignored** •"
ADMIN_VIP_SENT_TEXT = "✅ **VIP Invite Link Sent** •"
ADMIN_USER_BLOCKED_TEXT = "🚫 **User Blocked:**"
ADMIN_USER_UNBLOCKED_TEXT = "✅ **User Unblocked:**"

ADMIN_NO_REPLY_WARNING = "⚠️ Message not sent! Please reply to a user's message to send."
ADMIN_REPLY_CMD_WARNING = "⚠️ Please reply to a user's message first."
ADMIN_USER_NOT_FOUND = "⚠️ User not found. Reply directly to a user's message."
ADMIN_DELIVERY_FAILED = "⚠️ Could not deliver message:"
ADMIN_LINK_ERROR = "⚠️ Error creating VIP link:"

# ==============================================================================


# ---------------- MONGODB SETUP (WITH CONNECTION POOLING) ----------------
mongo_client = AsyncIOMotorClient(MONGO_URI, maxPoolSize=20, minPoolSize=5)
db = mongo_client["vip_bot_db"]
users_col = db["users"]
settings_col = db["settings"]
msg_map_col = db["msg_map"]
del_queue_col = db["delete_queue"]
reminder_col = db["payment_reminders"]

MAIN_BUTTONS = [
    [Button.inline(BTN_VIP_DETAILS, b"vip_details")],
    [Button.inline(BTN_PAYMENT_PROOFS, b"payment_proofs")],
    [Button.inline(BTN_REQUEST_BANK, b"req_pay")]
]

# ---------------- TELETHON CLIENT ----------------
bot = TelegramClient("bot_session", API_ID, API_HASH)

# Buffers & Admin Input State
db_album_buffer = {}
db_album_tasks = {}

user_album_buffer = {}
user_album_tasks = {}

admin_album_buffer = {}
admin_album_tasks = {}

# AI Message Merging Buffers & In-Flight Lock
ai_msg_buffer = {}
ai_msg_tasks = {}
ai_in_flight = set()

admin_input_mode = None  # None | "vip" | "bank" | "rules" | "proofs" | "samples" | "broadcast"
media_collect_list = []
media_collect_task = None

spam_tracker = {}


# ---------------- SRI LANKA TIME HELPERS ----------------
def get_sl_now() -> datetime:
    return datetime.now(SL_TZ)


def is_sl_night_window(sl_dt: datetime = None) -> bool:
    """Returns True between 8:00 PM (20:00) and 6:00 AM (06:00) Sri Lanka Time."""
    if sl_dt is None:
        sl_dt = get_sl_now()
    return sl_dt.hour >= NIGHT_START_HOUR or sl_dt.hour < NIGHT_END_HOUR


def get_current_schedule_period(sl_dt: datetime = None) -> str:
    """Returns a unique period key so manual overrides remain respected until the next 8PM/6AM boundary."""
    if sl_dt is None:
        sl_dt = get_sl_now()
    if sl_dt.hour >= NIGHT_START_HOUR:
        return f"NIGHT_{sl_dt.strftime('%Y-%m-%d')}"
    elif sl_dt.hour < NIGHT_END_HOUR:
        prev_day = (sl_dt - timedelta(days=1)).strftime("%Y-%m-%d")
        return f"NIGHT_{prev_day}"
    else:
        return f"DAY_{sl_dt.strftime('%Y-%m-%d')}"


# ---------------- DATABASE INDEXES ----------------
async def setup_indexes():
    try:
        await msg_map_col.create_index("admin_msg_id", sparse=True)
        await msg_map_col.create_index("created_at", expireAfterSeconds=5184000)

        await users_col.create_index([("started_bot", 1), ("is_vip", 1), ("is_blocked", 1)])
        await del_queue_col.create_index("delete_at")
        await reminder_col.create_index([("remind_at", 1), ("sent", 1)])

        logger.info("MongoDB indexes configured successfully.")
    except Exception as e:
        logger.warning(f"Index setup warning: {e}")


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


async def get_setting(key, default=None):
    doc = await settings_col.find_one({"_id": key})
    return doc["value"] if doc and "value" in doc else default


async def set_setting(key, value):
    await settings_col.update_one(
        {"_id": key},
        {"$set": {"value": value}},
        upsert=True
    )


async def append_chat_history(user_id: int, role: str, text: str):
    """Keeps the last 10 conversation turns in MongoDB so AI remembers context across day/night."""
    if not text:
        return
    clean_txt = text.strip()[:400]
    await users_col.update_one(
        {"_id": user_id},
        {
            "$push": {
                "chat_history": {
                    "$each": [{"role": role, "text": clean_txt}],
                    "$slice": -10
                }
            }
        },
        upsert=True
    )


async def send_typing_safely(user_id: int):
    """Sends typing indicator without raising errors if Telegram rejects peer action."""
    try:
        await bot(functions.messages.SetTypingRequest(
            peer=user_id,
            action=types.SendMessageTypingAction()
        ))
    except Exception:
        pass


async def send_human_buy_questions(user_id: int):
    """Sends the two buy confirmation questions with realistic human typing delays."""
    try:
        await send_typing_safely(user_id)
        await asyncio.sleep(2.0)
        await bot.send_message(user_id, BUY_Q1_TEXT)

        await asyncio.sleep(0.6)
        await send_typing_safely(user_id)
        await asyncio.sleep(2.2)
        await bot.send_message(user_id, BUY_Q2_TEXT)
    except Exception as e:
        logger.error(f"Error sending buy questions to {user_id}: {e}")


async def sync_schedule_on_startup():
    """Ensures AI Reply & Auto Send match SL time (8PM-6AM ON, 6AM-8PM OFF) if period changed while offline."""
    sl_now = get_sl_now()
    current_period = get_current_schedule_period(sl_now)
    last_period = await get_setting("last_schedule_period", None)

    if last_period != current_period:
        night_active = is_sl_night_window(sl_now)
        await set_setting("ai_enabled", night_active)
        await set_setting("auto_send_enabled", night_active)
        await set_setting("last_schedule_period", current_period)
        logger.info(f"Startup schedule synced ({current_period}): AI & Auto-Send = {night_active}")


async def build_control_panel():
    default_state = is_sl_night_window()
    ai_on = await get_setting("ai_enabled", default_state)
    auto_send_on = await get_setting("auto_send_enabled", default_state)
    reminder_on = await get_setting("reminder_enabled", True)
    proof_ids = await get_setting("proof_msg_ids", [])
    sample_ids = await get_setting("sample_msg_ids", [])

    active_users_count = await users_col.count_documents({
        "started_bot": True,
        "is_blocked": {"$ne": True}
    })
    vip_count = await users_col.count_documents({"is_vip": True})
    blocked_count = await users_col.count_documents({"is_blocked": True})

    ai_badge = "🟢 ON" if ai_on else "🔴 OFF"
    auto_badge = "🟢 ON" if auto_send_on else "🔴 OFF"
    rem_badge = "🟢 ON" if reminder_on else "🔴 OFF"
    sl_time_str = get_sl_now().strftime("%I:%M %p")

    text = (
        f"⚙️ **Bot Control Panel**\n"
        f"🕒 **SL Time:** {sl_time_str} (Auto: 8 PM – 6 AM)\n\n"
        f"🤖 **Active Users:** {active_users_count}\n"
        f"👑 **VIP Members:** {vip_count}\n"
        f"🚫 **Blocked Users:** {blocked_count}\n"
        f"🖼 **Saved Proofs:** {len(proof_ids)} | **Samples:** {len(sample_ids)}\n\n"
        f"• **AI Reply:** {ai_badge}\n"
        f"• **Auto Send:** {auto_badge}\n"
        f"• **24h Reminder:** {rem_badge}"
    )

    buttons = [
        [
            Button.inline(f"🤖 AI Reply: {ai_badge}", b"toggle_ai"),
            Button.inline(f"⚡ Auto Send: {auto_badge}", b"toggle_autosend")
        ],
        [
            Button.inline(f"⏰ 24h Reminder: {rem_badge}", b"toggle_reminder"),
            Button.inline("🧠 AI Rules", b"panel_ai_rules")
        ],
        [
            Button.inline("💎 VIP Details", b"panel_vip_details"),
            Button.inline("🏦 Bank Details", b"panel_bank_details")
        ],
        [
            Button.inline("📸 Update Proofs", b"panel_update_proofs"),
            Button.inline("🖼 Samples", b"panel_update_samples")
        ],
        [
            Button.inline("📢 Broadcast", b"panel_broadcast"),
            Button.inline("🔄 Refresh", b"refresh_panel")
        ]
    ]
    return text, buttons


async def schedule_delete(chat_id: int, message_ids: list, hours: int):
    delete_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    await del_queue_col.insert_one({
        "chat_id": chat_id,
        "message_ids": message_ids,
        "delete_at": delete_at
    })


async def schedule_payment_reminder(user_id: int, hours: int = 24):
    reminder_on = await get_setting("reminder_enabled", True)
    if not reminder_on:
        return
    remind_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    await reminder_col.update_one(
        {"_id": user_id},
        {"$set": {"remind_at": remind_at, "sent": False}},
        upsert=True
    )


async def cancel_payment_reminder(user_id: int):
    await reminder_col.delete_one({"_id": user_id})


def format_user_link(user):
    if not user:
        return "User"
    name = " ".join(filter(None, [getattr(user, "first_name", ""), getattr(user, "last_name", "")])).strip()
    if not name:
        name = "User"
    safe_name = name.replace("[", "").replace("]", "")
    return f"[{safe_name}](tg://user?id={user.id})"


def clean_plain_text(text: str) -> str:
    """Strips markdown symbols so plain text renders cleanly without broken formatting."""
    if not text:
        return ""
    return text.replace("__", "").replace("**", "").replace("`", "'").strip()


def extract_json_object(raw_text: str):
    """Safely extracts JSON even if a model wraps it in markdown fences or extra text."""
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


def format_history_summary(user_doc: dict) -> str:
    """Formats recent conversation turns into a clear summary for context & duplicate checks."""
    hist = user_doc.get("chat_history", []) or []
    if not hist:
        return "No prior conversation history."
    lines = []
    for turn in hist[-10:]:
        who = "Bot/Admin" if turn.get("role") == "model" else "User"
        txt = (turn.get("text") or "").strip().replace("\n", " ")
        if txt:
            lines.append(f"- {who}: {txt[:220]}")
    return "\n".join(lines) if lines else "No prior conversation history."


def bank_already_sent_recently(user_doc: dict, minutes: int = 5) -> bool:
    """Checks whether bank details were already sent within the given recent window."""
    last_bank = user_doc.get("last_bank_sent")
    if not last_bank:
        return False
    if last_bank.tzinfo is None:
        last_bank = last_bank.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - last_bank) < timedelta(minutes=minutes)


def is_closing_message(text: str) -> bool:
    """Detects when a user is politely wrapping up or closing the conversation."""
    if not text:
        return False
    low = text.lower().strip()
    closing_tokens = (
        "than hode", "ehenm than", "ehenam than", "hri mchn", "hari mchn", "hari machan",
        "passe balamu", "heta balamu", "passe krnm", "heta krnm", "bye", "good bye",
        "tc bro", "take care", "thanks bro", "tnx bro", "thank you", "ela machan bye"
    )
    if any(tok in low for tok in closing_tokens):
        return True
    exact_closings = {"ok", "okay", "ok bro", "ok mchn", "hari", "hri", "ela", "ela bro", "thanks", "tnx", "hm", "hmm"}
    return low in exact_closings


def is_explicit_payment_yes_or_bank_req(text: str, awaiting_buy: bool, link_already_sent: bool) -> bool:
    """
    Returns True ONLY when the user has NOT already been given a VIP invite link,
    and either explicitly asks for bank/account details (including common typos/variants)
    OR says YES to a buy confirmation prompt.
    """
    if not text or link_already_sent:
        return False
    low = text.lower().strip()

    bank_phrases = (
        "acc no", "account no", "account number", "account details", "account detail",
        "bank detail", "bank details", "payment detail", "payment details",
        "acc eka", "account eka", "bank eka", "slip eka danna acc", "details danna",
        "details ewanna", "details denna", "deteiis", "detalis", "koo details",
        "koo acc", "bank acc", "acc number"
    )
    if any(p in low for p in bank_phrases):
        return True

    if awaiting_buy:
        negatives = ("passe", "heta", "epaa", "epa", "ba", "baha", "na", "naha", "no", "later", "පස්සෙ", "හෙට", "එපා", "බෑ", "නෑ")
        if any(n in low for n in negatives):
            return False

        yes_phrases = (
            "ow", "oww", "owww", "yes", "yep", "yeah", "hari", "ela",
            "dan dannam", "dan karanawa", "dan krnw", "ow krnw", "ow karanawa",
            "gannawa", "join wenna", "pay karanawa", "pay krnw", "karannam", "karanawa",
            "ඔව්", "ඔව්ව්", "හරි", "එල", "දැන් දාන්නම්", "දැන් කරන්නම්", "කරන්නම්", "ගන්නවා"
        )
        if any(y in low for y in yes_phrases):
            return True

    return False


async def is_user_currently_vip(user_id: int) -> bool:
    """Checks DB and live VIP channel membership to prevent generating links for existing VIPs."""
    doc = await users_col.find_one({"_id": user_id}, {"is_vip": 1}) or {}
    if doc.get("is_vip", False):
        return True
    try:
        participant = await bot(functions.channels.GetParticipantRequest(
            channel=VIP_CHANNEL_ID,
            participant=user_id
        ))
        if participant and getattr(participant, "participant", None):
            p = participant.participant
            if not isinstance(p, (types.ChannelParticipantLeft, types.ChannelParticipantBanned)):
                await users_col.update_one({"_id": user_id}, {"$set": {"is_vip": True}}, upsert=True)
                return True
    except Exception:
        pass
    return False


async def send_bank_details_to_user(target_id: int, force_resend: bool = False) -> bool:
    """
    Sends bank details safely. Uses a short 5-second burst guard unless force_resend=True,
    so re-requests after earlier messages are never silently dropped.
    """
    now = datetime.now(timezone.utc)
    if not force_resend:
        user_doc = await users_col.find_one({"_id": target_id}, {"last_bank_sent": 1}) or {}
        last_bank = user_doc.get("last_bank_sent")
        if last_bank and last_bank.tzinfo is None:
            last_bank = last_bank.replace(tzinfo=timezone.utc)
        if last_bank and (now - last_bank) < timedelta(seconds=5):
            return False

    bank_text = await get_setting("bank_text", DEFAULT_BANK_TEXT)
    full_bank_msg = f"{bank_text}\n\n{BANK_SLIP_INSTRUCTION}"
    sent_bank = await bot.send_message(
        target_id,
        full_bank_msg,
        parse_mode="md",
        noforwards=True
    )
    await schedule_delete(target_id, [sent_bank.id], hours=24)
    await schedule_payment_reminder(target_id, hours=24)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {
            "awaiting_buy_confirm": False,
            "awaiting_slip": True,
            "slip_confirmed": False,
            "last_bank_sent": now
        }},
        upsert=True
    )
    return True


async def send_vip_invite_to_user(target_id: int):
    """
    Reuses existing active invite link if user hasn't joined yet.
    Creates a new 1-time link ONLY if no valid link exists.
    Returns (target_link, status) where status is 'already_vip' | 'reused' | 'created'.
    """
    target_entity = await bot.get_entity(target_id)
    target_link = format_user_link(target_entity)

    if await is_user_currently_vip(target_id):
        await bot.send_message(target_id, ALREADY_VIP_REPLY, parse_mode="md")
        return target_link, "already_vip"

    now = datetime.now(timezone.utc)
    user_doc = await users_col.find_one({"_id": target_id}) or {}
    existing_link = user_doc.get("active_vip_link")
    link_expires_at = user_doc.get("vip_link_expires_at")
    if link_expires_at and link_expires_at.tzinfo is None:
        link_expires_at = link_expires_at.replace(tzinfo=timezone.utc)

    if existing_link and link_expires_at and link_expires_at > (now + timedelta(minutes=10)):
        await bot.send_message(
            target_id,
            f"{VIP_LINK_CONFIRMED_TEXT}\n{existing_link}",
            link_preview=False
        )
        return target_link, "reused"

    raw_name = " ".join(
        filter(None, [getattr(target_entity, "first_name", ""), getattr(target_entity, "last_name", "")])
    ).strip()
    link_title = (raw_name or f"User_{target_id}")[:32]

    expire_dt = now + timedelta(hours=24)
    invite = await bot(functions.messages.ExportChatInviteRequest(
        peer=VIP_CHANNEL_ID,
        expire_date=int(expire_dt.timestamp()),
        usage_limit=1,
        title=link_title
    ))
    invite_link = invite.link

    await bot.send_message(
        target_id,
        f"{VIP_LINK_CONFIRMED_TEXT}\n{invite_link}",
        link_preview=False
    )
    await cancel_payment_reminder(target_id)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {
            "awaiting_buy_confirm": False,
            "awaiting_slip": False,
            "vip_link_sent": True,
            "active_vip_link": invite_link,
            "vip_link_expires_at": expire_dt
        }},
        upsert=True
    )
    return target_link, "created"


async def delete_proof_album_ids(user_id: int, ids_part: str):
    if not ids_part:
        return
    try:
        album_ids = [int(x) for x in ids_part.split(",") if x.isdigit()]
        if album_ids:
            await bot.delete_messages(user_id, album_ids)
    except Exception as e:
        logger.warning(f"Could not delete proof album messages: {e}")


async def send_protected_media_group(user_id: int, msg_ids: list):
    """Sends stored admin media IDs as a protected album/media list and returns sent IDs."""
    stored_msgs = await bot.get_messages(ADMIN_ID, ids=msg_ids)
    valid_msgs = [m for m in stored_msgs if has_real_media(m)]
    if not valid_msgs:
        return []

    sent_ids = []
    photo_msgs = [m for m in valid_msgs if getattr(m, "photo", None)]

    if len(valid_msgs) == 1 or len(photo_msgs) != len(valid_msgs):
        for m in valid_msgs:
            sent_msg = await bot.send_file(user_id, m.media, noforwards=True)
            sent_ids.append(sent_msg.id)
    else:
        multi_media = []
        for m in photo_msgs:
            input_media = types.InputMediaPhoto(
                id=types.InputPhoto(
                    id=m.photo.id,
                    access_hash=m.photo.access_hash,
                    file_reference=m.photo.file_reference
                )
            )
            multi_media.append(
                types.InputSingleMedia(
                    media=input_media,
                    message=""
                )
            )

        res = await bot(functions.messages.SendMultiMediaRequest(
            peer=user_id,
            multi_media=multi_media,
            noforwards=True
        ))
        sent_ids = [
            u.id for u in res.updates
            if isinstance(u, types.UpdateMessageID)
        ]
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
        sent_ids = await send_protected_media_group(user_id, proof_ids)
        if not sent_ids:
            return False

        if alert_event:
            try:
                await alert_event.delete()
            except Exception:
                pass

        all_to_delete = list(sent_ids)
        if include_footer:
            ids_str = ",".join(map(str, sent_ids))
            footer_btns = [
                [Button.inline(BTN_REQUEST_BANK, f"req_pay_proofs_{ids_str}".encode())],
                [Button.inline(BTN_BACK, f"back_proofs_{ids_str}".encode())]
            ]
            footer_msg = await bot.send_message(
                user_id,
                PROOFS_FOOTER_TEXT,
                buttons=footer_btns
            )
            all_to_delete.append(footer_msg.id)

        await schedule_delete(user_id, all_to_delete, hours=3)
        return True
    except Exception as e:
        logger.error(f"Error sending payment proofs: {e}")
        return False


async def send_samples_to_user(user_id: int) -> bool:
    sample_ids = await get_setting("sample_msg_ids", [])
    if not sample_ids:
        return False
    try:
        sent_ids = await send_protected_media_group(user_id, sample_ids)
        if sent_ids:
            await schedule_delete(user_id, sent_ids, hours=3)
            return True
    except Exception as e:
        logger.error(f"Error sending samples: {e}")
    return False


# ---------------- GEMINI VISION: REAL PAYMENT SLIP VERIFIER ----------------
async def verify_payment_slip_image(msg) -> bool:
    """
    Uses Gemini Vision to check whether an uploaded photo is an actual bank receipt / online transfer slip.
    Falls back to True only if API is unreachable so genuine customers aren't blocked.
    """
    if not GEMINI_API_KEY or not msg or not msg.photo:
        return True

    try:
        img_bytes = await bot.download_media(msg, file=bytes)
        if not img_bytes:
            return True
        b64_img = base64.b64encode(img_bytes).decode("utf-8")

        prompt = (
            "Look at this image carefully. Is this a bank deposit receipt, ATM slip, "
            "or mobile banking / online fund transfer confirmation screenshot showing a payment transaction? "
            'Respond ONLY with valid JSON: {"is_slip": true} or {"is_slip": false}'
        )

        models = ["gemini-3.5-flash-lite", "gemini-3-flash-preview"]
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "image/jpeg", "data": b64_img}}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 60,
                "responseMimeType": "application/json"
            }
        }

        async with ClientSession() as session:
            for model_name in models:
                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
                try:
                    async with session.post(url, json=payload, timeout=20) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json()

                    raw_text = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "")
                        .strip()
                    )
                    parsed = extract_json_object(raw_text)
                    if isinstance(parsed, dict):
                        return bool(parsed.get("is_slip", False))
                except Exception as e:
                    logger.warning(f"Slip vision ({model_name}) error: {e}")
    except Exception as e:
        logger.warning(f"Slip download/vision error: {e}")

    return True


# ---------------- FREE GEMINI AI ENGINE (HISTORY-AWARE + STRICT BANK GATE) ----------------
async def generate_gemini_reply(user_message: str, user_doc: dict):
    """
    Calls Google Gemini Free API with full recent chat history inspection,
    user state awareness, and instant failover across 2026 models.
    """
    if not GEMINI_API_KEY or not user_message:
        return None

    vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
    ai_rules = await get_setting("ai_rules", DEFAULT_AI_RULES)
    auto_send_on = await get_setting("auto_send_enabled", is_sl_night_window())
    awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
    awaiting_slip = bool(user_doc.get("awaiting_slip", False))
    link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
    is_vip = bool(user_doc.get("is_vip", False))
    recent_bank_sent = bank_already_sent_recently(user_doc, minutes=5)
    history_summary = format_history_summary(user_doc)

    system_prompt = (
        "You are a friendly, natural Sri Lankan 18+ private VIP channel admin chatting directly with a customer.\n"
        "PERSONALITY & STYLE:\n"
        "- Act like a real human admin: smart, adaptive, casual, warm, concise (1 to 2 short sentences max).\n"
        "- Match the user's exact language/script (Sinhala Unicode, Singlish, or English).\n"
        "- Check CONVERSATION SUMMARY and CURRENT STATE before deciding actions and writing your reply.\n"
        "- NEVER write bank account numbers or VIP invite links inside your reply text.\n\n"
        "HISTORY & BANK DETAILS RULES:\n"
        "- Before sending bank details, inspect CONVERSATION SUMMARY and recent_bank_sent.\n"
        "- If bank details were ALREADY sent earlier in this chat AND the user is asking for the account number / bank details AGAIN (e.g., 'koo acc no', 'acc no eka danna', 'details danna'), set send_bank=true so the account details message is sent again clearly, while acknowledging in your reply that you already sent it above.\n"
        "- If link_already_sent=true or is_vip=true: The user ALREADY submitted their slip and received their VIP invite link! NEVER ask for payment or a slip again, and NEVER set send_bank=true. Tell them to open the VIP invite link already sent above and join.\n"
        "- If user says bye/ok/thanks/closing words ('hri mchn ehenm than hode bn', 'ok bro', 'passe balamu'): Close politely in 1 short line and do NOT ask payment or buy questions.\n"
        "- send_bank=true ONLY IF link_already_sent=false AND is_vip=false AND ((a) user explicitly asks for bank/account details, OR (b) awaiting_buy_confirm=true AND user clearly says YES).\n"
        "- If user wants to join/pay for the FIRST time without confirming payment yet, keep send_bank=false, set ask_buy_confirm=true, and ask if they are ready to make the payment now.\n"
        "- send_samples=true IF user asks what content is inside or asks for samples/previews.\n"
        "- send_proofs=true IF user asks for payment proofs.\n"
        "- send_vip_link=true IF user already paid / has an active link and asks for the VIP link again or says link isn't working.\n\n"
        f"VIP DETAILS:\n{vip_text}\n\n"
        f"ADMIN AI RULES:\n{ai_rules}\n\n"
        f"CURRENT STATE: auto_send_enabled={auto_send_on}, is_vip={is_vip}, awaiting_buy_confirm={awaiting_buy}, awaiting_slip={awaiting_slip}, link_already_sent={link_already_sent}, recent_bank_sent={recent_bank_sent}\n"
        f"CONVERSATION SUMMARY:\n{history_summary}\n\n"
        'Respond ONLY with valid JSON: {"reply": "short natural message", "send_bank": false, "ask_buy_confirm": false, "send_samples": false, "send_proofs": false, "send_vip_link": false}'
    )

    raw_history = list(user_doc.get("chat_history", [])[-10:])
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

    models = [
        "gemini-3.5-flash-lite",
        "gemini-3-flash-preview",
        "gemma-3-27b-it"
    ]

    async with ClientSession() as session:
        for model_name in models:
            url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
            gen_config = {
                "temperature": 0.45,
                "maxOutputTokens": 200
            }
            if not model_name.startswith("gemma"):
                gen_config["responseMimeType"] = "application/json"

            payload = {
                "systemInstruction": {
                    "parts": [{"text": system_prompt}]
                },
                "contents": contents,
                "generationConfig": gen_config
            }

            try:
                async with session.post(url, json=payload, timeout=20) as resp:
                    if resp.status == 429:
                        logger.warning(f"Gemini ({model_name}) 429 Rate Limit - switching model...")
                        continue
                    if resp.status != 200:
                        err_txt = await resp.text()
                        logger.warning(f"Gemini ({model_name}) HTTP {resp.status}: {err_txt[:150]}")
                        continue
                    data = await resp.json()

                raw_text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                parsed = extract_json_object(raw_text)
                if isinstance(parsed, dict) and parsed.get("reply"):
                    return {
                        "reply": str(parsed.get("reply", "")).strip(),
                        "send_bank": bool(parsed.get("send_bank", False)),
                        "ask_buy_confirm": bool(parsed.get("ask_buy_confirm", False)),
                        "send_samples": bool(parsed.get("send_samples", False)),
                        "send_proofs": bool(parsed.get("send_proofs", False)),
                        "send_vip_link": bool(parsed.get("send_vip_link", False))
                    }
            except Exception as e:
                logger.warning(f"Gemini ({model_name}) error: {e}")

    return None


# ---------------- 1. DB -> VIP AUTO-FORWARDER (NO FORWARD TAG) ----------------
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
            await bot.send_file(
                VIP_CHANNEL_ID,
                files,
                caption=captions,
                parse_mode="md"
            )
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
            await bot.send_file(
                VIP_CHANNEL_ID,
                msg.media,
                caption=msg.text or "",
                parse_mode="md"
            )
        elif msg.text:
            await bot.send_message(
                VIP_CHANNEL_ID,
                msg.text,
                parse_mode="md"
            )
        logger.info(f"Copied single post {msg.id} to VIP Channel.")
    except Exception as e:
        logger.error(f"Error copying post {msg.id}: {e}")


# ---------------- 2. VIP CHANNEL MEMBER SYNC ----------------
@bot.on(events.ChatAction(chats=VIP_CHANNEL_ID))
async def vip_member_action(event):
    try:
        user_id = event.user_id
        if not user_id or user_id == ADMIN_ID:
            return

        if event.user_joined or event.user_added:
            await cancel_payment_reminder(user_id)
            await users_col.update_one(
                {"_id": user_id},
                {
                    "$set": {
                        "is_vip": True,
                        "awaiting_buy_confirm": False,
                        "awaiting_slip": False,
                        "vip_link_sent": False
                    },
                    "$unset": {
                        "active_vip_link": "",
                        "vip_link_expires_at": ""
                    }
                },
                upsert=True
            )
            logger.info(f"User {user_id} joined VIP Channel -> is_vip=True & cleared active link.")
        elif event.user_left or event.user_kicked:
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"is_vip": False}},
                upsert=True
            )
            logger.info(f"User {user_id} left VIP Channel -> is_vip=False.")
    except Exception as e:
        logger.error(f"ChatAction sync error: {e}")


async def initial_vip_sync():
    try:
        current_vip_ids = []
        async for member in bot.iter_participants(VIP_CHANNEL_ID):
            if not member.bot and member.id != ADMIN_ID:
                current_vip_ids.append(member.id)
                await users_col.update_one(
                    {"_id": member.id},
                    {"$set": {
                        "is_vip": True,
                        "name": getattr(member, "first_name", "User"),
                        "username": getattr(member, "username", None)
                    }},
                    upsert=True
                )

        await users_col.update_many(
            {"_id": {"$nin": current_vip_ids}},
            {"$set": {"is_vip": False}}
        )
        logger.info(f"Initial VIP sync complete: {len(current_vip_ids)} VIP members synced.")
    except Exception as e:
        logger.warning(f"Initial VIP sync skipped/warning: {e}")


# ---------------- 3. ADMIN COMMANDS & PANEL MEDIA COLLECTOR ----------------
async def finalize_media_collection(mode: str):
    global admin_input_mode, media_collect_list, media_collect_task
    await asyncio.sleep(2.5)
    admin_input_mode = None
    media_collect_task = None

    if not media_collect_list:
        return

    media_collect_list.sort(key=lambda m: m.id)
    selected_msgs = media_collect_list[:10]
    msg_ids = [m.id for m in selected_msgs]
    media_collect_list = []

    if mode == "proofs":
        await set_setting("proof_msg_ids", msg_ids)
        await bot.send_message(ADMIN_ID, f"✅ Payment proof images saved! ({len(msg_ids)})")
    elif mode == "samples":
        await set_setting("sample_msg_ids", msg_ids)
        await bot.send_message(ADMIN_ID, f"✅ Sample media saved! ({len(msg_ids)})")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/cancel$"))
async def cmd_cancel(event):
    global admin_input_mode, media_collect_list, media_collect_task
    if admin_input_mode:
        admin_input_mode = None
        media_collect_list = []
        if media_collect_task:
            media_collect_task.cancel()
            media_collect_task = None
        await event.reply("✅ Cancelled active input mode.")
    else:
        await event.reply("ℹ️ Nothing active to cancel.")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setvip(?:\s+([\s\S]+))?$"))
async def cmd_setvip(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply("⚠️ Reply to a message with `/setvip` or type `/setvip Your text`")
        return

    await set_setting("vip_text", text.strip())
    await event.reply("✅ VIP Details updated!")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setbank(?:\s+([\s\S]+))?$"))
async def cmd_setbank(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply("⚠️ Reply to a message with `/setbank` or type `/setbank Your details`")
        return

    await set_setting("bank_text", text.strip())
    await event.reply("✅ Bank Details updated!")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setproofs$"))
async def cmd_setproofs(event):
    global admin_input_mode, media_collect_list, media_collect_task
    if media_collect_task:
        media_collect_task.cancel()
        media_collect_task = None

    media_collect_list = []
    admin_input_mode = "proofs"
    await event.reply("📸 Send up to 10 payment proof photos now (or `/cancel` to abort).")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setsamples$"))
async def cmd_setsamples(event):
    global admin_input_mode, media_collect_list, media_collect_task
    if media_collect_task:
        media_collect_task.cancel()
        media_collect_task = None

    media_collect_list = []
    admin_input_mode = "samples"
    await event.reply("🖼 Send up to 10 sample photos/videos now (or `/cancel` to abort).")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/sendbank$"))
async def cmd_sendbank(event):
    if not event.is_reply:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply(ADMIN_USER_NOT_FOUND)
        return

    target_id = mapping["user_id"]
    try:
        await send_bank_details_to_user(target_id, force_resend=True)
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
        await event.reply(f"{ADMIN_BANK_SENT_TEXT} {target_link}", parse_mode="md")
    except Exception as e:
        await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/sendlink$"))
async def cmd_sendlink(event):
    if not event.is_reply:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply(ADMIN_USER_NOT_FOUND)
        return

    target_id = mapping["user_id"]
    try:
        target_link, status = await send_vip_invite_to_user(target_id)
        if status == "already_vip":
            await event.reply(f"👑 **Already VIP Member** • {target_link}", parse_mode="md")
        elif status == "reused":
            await event.reply(f"🔁 **Existing VIP Link Re-sent** • {target_link}", parse_mode="md")
        else:
            await event.reply(f"{ADMIN_VIP_SENT_TEXT} {target_link}", parse_mode="md")
    except Exception as e:
        await event.reply(f"{ADMIN_LINK_ERROR} {e}")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/info$"))
async def cmd_info(event):
    if not event.is_reply:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply(ADMIN_USER_NOT_FOUND)
        return

    target_id = mapping["user_id"]
    doc = await users_col.find_one({"_id": target_id}) or {}
    try:
        entity = await bot.get_entity(target_id)
        user_link = format_user_link(entity)
        username = f"@{entity.username}" if getattr(entity, "username", None) else "None"
    except Exception:
        user_link = doc.get("name", "User")
        username = f"@{doc['username']}" if doc.get("username") else "None"

    joined_dt = doc.get("joined_at")
    joined_str = joined_dt.strftime("%Y-%m-%d") if joined_dt else "Unknown"

    info_text = (
        f"👤 **User Profile Info**\n\n"
        f"• **Name:** {user_link}\n"
        f"• **User ID:** `{target_id}`\n"
        f"• **Username:** {username}\n"
        f"• **VIP Status:** {'👑 Active VIP' if doc.get('is_vip') else '🆓 Free User'}\n"
        f"• **Awaiting Slip:** {'⏳ Yes' if doc.get('awaiting_slip') else 'No'}\n"
        f"• **Link Already Sent:** {'🔗 Yes' if (doc.get('vip_link_sent') or doc.get('active_vip_link')) else 'No'}\n"
        f"• **Blocked:** {'🚫 Yes' if doc.get('is_blocked') else 'No'}\n"
        f"• **First Seen:** {joined_str}"
    )
    await event.reply(info_text, parse_mode="md")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/block$"))
async def cmd_block(event):
    if not event.is_reply:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply(ADMIN_USER_NOT_FOUND)
        return

    target_id = mapping["user_id"]
    await cancel_payment_reminder(target_id)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"is_blocked": True, "awaiting_slip": False, "awaiting_buy_confirm": False}},
        upsert=True
    )
    try:
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
    except Exception:
        target_link = f"`{target_id}`"
    await event.reply(f"{ADMIN_USER_BLOCKED_TEXT} {target_link}", parse_mode="md")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/unblock$"))
async def cmd_unblock(event):
    if not event.is_reply:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply(ADMIN_USER_NOT_FOUND)
        return

    target_id = mapping["user_id"]
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"is_blocked": False}},
        upsert=True
    )
    try:
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
    except Exception:
        target_link = f"`{target_id}`"
    await event.reply(f"{ADMIN_USER_UNBLOCKED_TEXT} {target_link}", parse_mode="md")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/settings$"))
async def cmd_settings(event):
    text, buttons = await build_control_panel()
    await event.reply(text, buttons=buttons, parse_mode="md")


async def execute_broadcast(status_msg, query: dict, text: str, media, remove_blocked: bool, title: str):
    sent = 0
    blocked_removed = 0
    other_failed = 0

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
                logger.warning(f"Broadcast FloodWait: sleeping {fw.seconds}s")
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

    if remove_blocked:
        report = (
            f"✅ **{title}**\n"
            f"• Success: {sent}\n"
            f"• Bot Blocked (Removed): {blocked_removed}\n"
            f"• Failed: {other_failed}"
        )
    else:
        report = (
            f"✅ **{title}**\n"
            f"• Success: {sent}\n"
            f"• Bot Blocked: {blocked_removed}\n"
            f"• Failed: {other_failed}"
        )
    await status_msg.edit(report, parse_mode="md")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/broadcast(?:\s+([\s\S]+))?$"))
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
    query = {
        "started_bot": True,
        "is_vip": {"$ne": True},
        "is_blocked": {"$ne": True}
    }
    await execute_broadcast(
        status_msg,
        query,
        text.strip() if text else "",
        media,
        remove_blocked=True,
        title="Broadcast Report"
    )


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/vipbroadcast(?:\s+([\s\S]+))?$"))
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
    query = {
        "is_vip": True,
        "is_blocked": {"$ne": True}
    }
    await execute_broadcast(
        status_msg,
        query,
        text.strip() if text else "",
        media,
        remove_blocked=False,
        title="VIP Broadcast Report"
    )


# ---------------- 4. USER /start (WITH DEEP LINKS) & INLINE CALLBACKS ----------------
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
        now = datetime.now(timezone.utc)
        await users_col.update_one(
            {"_id": sender.id},
            {
                "$set": {
                    "started_bot": True,
                    "name": getattr(sender, "first_name", "User"),
                    "username": getattr(sender, "username", None)
                },
                "$setOnInsert": {"joined_at": now}
            },
            upsert=True
        )

    param = parts[1].lower() if len(parts) > 1 else ""

    if param == "proofs":
        await send_payment_proofs_to_user(sender.id)
    elif param == "vip":
        vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
        btns = [
            [Button.inline(BTN_REQUEST_BANK, b"req_pay")],
            [Button.inline(BTN_BACK, b"main_menu")]
        ]
        await event.respond(vip_text, buttons=btns, parse_mode="md")
    else:
        await event.respond(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    raise events.StopPropagation


@bot.on(events.CallbackQuery)
async def callback_handler(event):
    global admin_input_mode, media_collect_list, media_collect_task
    data = event.data.decode("utf-8")
    user_id = event.sender_id
    sender = await event.get_sender()

    if await is_user_blocked(user_id):
        return

    # ---- USER BUTTONS ----
    if data == "main_menu":
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data == "vip_details":
        vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
        btns = [
            [Button.inline(BTN_REQUEST_BANK, b"req_pay")],
            [Button.inline(BTN_BACK, b"main_menu")]
        ]
        await event.edit(vip_text, buttons=btns, parse_mode="md")

    elif data == "payment_proofs":
        await send_payment_proofs_to_user(user_id, alert_event=event)

    elif data.startswith("back_proofs_"):
        ids_part = data.replace("back_proofs_", "", 1)
        await delete_proof_album_ids(user_id, ids_part)
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data == "req_pay" or data.startswith("req_pay_proofs_"):
        if data.startswith("req_pay_proofs_"):
            ids_part = data.replace("req_pay_proofs_", "", 1)
            await delete_proof_album_ids(user_id, ids_part)

        auto_send_on = await get_setting("auto_send_enabled", is_sl_night_window())
        user_link = format_user_link(sender)

        if auto_send_on:
            await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")

            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"awaiting_buy_confirm": True}},
                upsert=True
            )
            await append_chat_history(user_id, "model", f"{BUY_Q1_TEXT} {BUY_Q2_TEXT}")

            admin_notif = (
                f"🔔 **New Payment Request** • {user_link}\n"
                f"├ 🤖 Q1: {BUY_Q1_TEXT}\n"
                f"└ 🤖 Q2: {BUY_Q2_TEXT}"
            )
            admin_msg = await bot.send_message(ADMIN_ID, admin_notif, parse_mode="md")
            await msg_map_col.insert_one({
                "admin_msg_id": admin_msg.id,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc)
            })

            asyncio.create_task(send_human_buy_questions(user_id))
        else:
            await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")
            admin_notif = (
                f"🔔 **New Payment Request** • {user_link}\n"
                f"└ ⏳ Waiting for Bank Details"
            )
            admin_btns = [
                [
                    Button.inline(BTN_ADMIN_SEND_BANK, f"approve_pay_{user_id}".encode()),
                    Button.inline(BTN_ADMIN_IGNORE, f"ignore_pay_{user_id}".encode())
                ]
            ]
            admin_msg = await bot.send_message(ADMIN_ID, admin_notif, buttons=admin_btns, parse_mode="md")
            await msg_map_col.insert_one({
                "admin_msg_id": admin_msg.id,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc)
            })

    # ---- ADMIN CONTROL PANEL BUTTONS ----
    elif user_id == ADMIN_ID and data in ("toggle_ai", "toggle_autosend", "toggle_reminder", "refresh_panel"):
        if data == "toggle_ai":
            curr = await get_setting("ai_enabled", is_sl_night_window())
            await set_setting("ai_enabled", not curr)
        elif data == "toggle_autosend":
            curr = await get_setting("auto_send_enabled", is_sl_night_window())
            await set_setting("auto_send_enabled", not curr)
        elif data == "toggle_reminder":
            curr = await get_setting("reminder_enabled", True)
            await set_setting("reminder_enabled", not curr)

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
        await bot.send_message(
            ADMIN_ID,
            f"💎 **Current VIP Details:**\n{curr}\n\n✏️ Send the new **VIP Details** text now (or `/cancel`).",
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_bank_details":
        admin_input_mode = "bank"
        curr = await get_setting("bank_text", DEFAULT_BANK_TEXT)
        await event.answer()
        await bot.send_message(
            ADMIN_ID,
            f"🏦 **Current Bank Details:**\n{curr}\n\n✏️ Send the new **Bank Details** text now (or `/cancel`).",
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_ai_rules":
        admin_input_mode = "rules"
        curr = await get_setting("ai_rules", DEFAULT_AI_RULES)
        await event.answer()
        await bot.send_message(
            ADMIN_ID,
            f"🧠 **Current AI Rules:**\n{curr}\n\n✏️ Send new **AI Rules / Channel Info** now (or `/cancel`).",
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_update_proofs":
        if media_collect_task:
            media_collect_task.cancel()
            media_collect_task = None
        media_collect_list = []
        admin_input_mode = "proofs"
        await event.answer()
        await bot.send_message(ADMIN_ID, "📸 Send up to 10 **Payment Proof** photos now (or `/cancel`).")

    elif user_id == ADMIN_ID and data == "panel_update_samples":
        if media_collect_task:
            media_collect_task.cancel()
            media_collect_task = None
        media_collect_list = []
        admin_input_mode = "samples"
        await event.answer()
        await bot.send_message(ADMIN_ID, "🖼 Send up to 10 **Sample** photos/videos now (or `/cancel`).")

    elif user_id == ADMIN_ID and data == "panel_broadcast":
        admin_input_mode = "broadcast"
        await event.answer()
        await bot.send_message(ADMIN_ID, "📢 Send the **Broadcast** text or photo/video now (or `/cancel`).")

    # ---- ADMIN APPROVAL BUTTONS ----
    elif data.startswith("approve_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            await send_bank_details_to_user(target_id, force_resend=True)
            target_entity = await bot.get_entity(target_id)
            target_link = format_user_link(target_entity)
            await event.edit(f"{ADMIN_BANK_SENT_TEXT} {target_link}", parse_mode="md")
        except Exception as e:
            await event.answer(f"Failed: {e}", alert=True)

    elif data.startswith("ignore_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            target_entity = await bot.get_entity(target_id)
            target_link = format_user_link(target_entity)
        except Exception:
            target_link = "User"
        await event.edit(f"{ADMIN_IGNORED_TEXT} {target_link}", parse_mode="md")

    elif data.startswith("send_vip_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            target_link, status = await send_vip_invite_to_user(target_id)
            if status == "already_vip":
                await event.edit(f"👑 **Already VIP Member** • {target_link}", parse_mode="md")
            elif status == "reused":
                await event.edit(f"🔁 **Existing VIP Link Re-sent** • {target_link}", parse_mode="md")
            else:
                await event.edit(f"{ADMIN_VIP_SENT_TEXT} {target_link}", parse_mode="md")
        except Exception as e:
            logger.error(f"Error creating/sending VIP link: {e}")
            await event.answer(f"{ADMIN_LINK_ERROR} {e}", alert=True)


# ---------------- 5. LIVEGRAM DIRECT MESSAGE, AI ASSISTANT, SLIP & ALBUM ROUTING ----------------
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
            await bot.send_file(
                target_uid,
                files,
                caption=captions,
                parse_mode="md"
            )
            await users_col.update_one(
                {"_id": target_uid},
                {"$set": {"last_admin_reply": datetime.now(timezone.utc)}},
                upsert=True
            )
    except Exception as e:
        await bot.send_message(ADMIN_ID, f"{ADMIN_DELIVERY_FAILED} {e}")


async def handle_slip_received(user_id: int, sender, user_doc: dict, slip_msg=None, reply_event=None):
    user_link = format_user_link(sender)
    auto_send_on = await get_setting("auto_send_enabled", is_sl_night_window())

    if auto_send_on:
        if slip_msg and slip_msg.photo:
            await send_typing_safely(user_id)
            is_valid_slip = await verify_payment_slip_image(slip_msg)
            if not is_valid_slip:
                await bot.send_message(user_id, SOFT_REVIEW_SLIP_REPLY, parse_mode="md")
                review_card = (
                    f"⚠️ **Slip Needs Manual Check** • {user_link}\n"
                    f"└ ❓ AI wasn't 100% sure — check photo above"
                )
                review_msg = await bot.send_message(
                    ADMIN_ID,
                    review_card,
                    buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                    parse_mode="md"
                )
                await msg_map_col.insert_one({
                    "admin_msg_id": review_msg.id,
                    "user_id": user_id,
                    "created_at": datetime.now(timezone.utc)
                })
                return

        await cancel_payment_reminder(user_id)
        try:
            await send_typing_safely(user_id)
            await asyncio.sleep(2.2)
            _, status = await send_vip_invite_to_user(user_id)

            if status == "already_vip":
                vip_card = (
                    f"👑 **Already VIP Member** • {user_link}\n"
                    f"└ ℹ️ Informed user they are already in VIP"
                )
            elif status == "reused":
                vip_card = (
                    f"🔁 **VIP Link Re-sent** • {user_link}\n"
                    f"└ 🔗 Sent existing unused invite link"
                )
            else:
                vip_card = (
                    f"💎 **VIP Access Granted** • {user_link}\n"
                    f"└ ✅ 1-Time VIP Invite Link Sent"
                )

            auto_notif = await bot.send_message(
                ADMIN_ID,
                vip_card,
                parse_mode="md"
            )
            await msg_map_col.insert_one({
                "admin_msg_id": auto_notif.id,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc)
            })
        except Exception as e:
            logger.error(f"Auto VIP link error: {e}")
            slip_card = (
                f"🧾 **Payment Slip Received** • {user_link}\n"
                f"└ ⏳ Waiting for VIP Invite Link"
            )
            slip_action = await bot.send_message(
                ADMIN_ID,
                slip_card,
                buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                parse_mode="md"
            )
            await msg_map_col.insert_one({
                "admin_msg_id": slip_action.id,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc)
            })
    else:
        await cancel_payment_reminder(user_id)
        slip_card = (
            f"🧾 **Payment Slip Received** • {user_link}\n"
            f"└ ⏳ Waiting for VIP Invite Link"
        )
        slip_action = await bot.send_message(
            ADMIN_ID,
            slip_card,
            buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
            parse_mode="md"
        )
        await msg_map_col.insert_one({
            "admin_msg_id": slip_action.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })
        if not user_doc.get("slip_confirmed", False):
            if reply_event:
                await reply_event.respond(SLIP_RECEIVED_AUTO_REPLY, parse_mode="md")
            else:
                await bot.send_message(user_id, SLIP_RECEIVED_AUTO_REPLY, parse_mode="md")
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"slip_confirmed": True}},
                upsert=True
            )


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
    awaiting_slip = user_doc.get("awaiting_slip", False)

    try:
        fwd_list = await bot.forward_messages(ADMIN_ID, [m.id for m in messages], from_peer=user_id)
        if not isinstance(fwd_list, list):
            fwd_list = [fwd_list]

        now = datetime.now(timezone.utc)
        docs = [
            {
                "admin_msg_id": fwd_m.id,
                "user_id": user_id,
                "created_at": now
            }
            for fwd_m in fwd_list if fwd_m
        ]
        if docs:
            await msg_map_col.insert_many(docs)
    except Exception:
        user_link = format_user_link(sender)
        files = [m.media for m in messages if has_real_media(m)]
        captions = [m.text or "" for m in messages if has_real_media(m)]
        if captions:
            captions[0] = f"📩 **From {user_link}**\n{captions[0]}".strip()
        sent_list = await bot.send_file(ADMIN_ID, files, caption=captions, parse_mode="md")
        if not isinstance(sent_list, list):
            sent_list = [sent_list]

        now = datetime.now(timezone.utc)
        docs = [
            {
                "admin_msg_id": sent_m.id,
                "user_id": user_id,
                "created_at": now
            }
            for sent_m in sent_list
        ]
        if docs:
            await msg_map_col.insert_many(docs)

    slip_candidates = [
        m for m in messages
        if m.photo or (m.document and "pdf" in (getattr(m.document, "mime_type", "") or "").lower())
    ]
    if awaiting_slip and slip_candidates:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=slip_candidates[0])
        return

    now = datetime.now(timezone.utc)
    last_reply = user_doc.get("last_auto_reply")
    if last_reply and last_reply.tzinfo is None:
        last_reply = last_reply.replace(tzinfo=timezone.utc)

    if not last_reply or (now - last_reply) > timedelta(hours=12):
        await bot.send_message(user_id, FIRST_MSG_AUTO_REPLY, parse_mode="md")
        await users_col.update_one({"_id": user_id}, {"$set": {"last_auto_reply": now}}, upsert=True)


async def process_merged_ai_messages(user_id: int):
    """
    Waits 3 seconds to merge rapid messages, locks during generation so new messages
    never cancel an in-flight reply, inspects chat history before sending bank details,
    and sends Bank Details cleanly whenever requested or confirmed.
    """
    try:
        await asyncio.sleep(3.0)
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

        last_admin_reply = user_doc.get("last_admin_reply")
        if last_admin_reply and last_admin_reply.tzinfo is None:
            last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)
        if last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15):
            return

        ai_in_flight.add(user_id)
        try:
            await send_typing_safely(user_id)
            ai_result = await generate_gemini_reply(combined_text, user_doc)

            default_state = is_sl_night_window()
            auto_send_on = await get_setting("auto_send_enabled", default_state)
            awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
            link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
            is_vip = bool(user_doc.get("is_vip", False))
            low_user = combined_text.lower().strip()
            closing_chat = is_closing_message(combined_text)

            if not ai_result or not ai_result.get("reply"):
                if is_vip or link_already_sent:
                    ai_result = {
                        "reply": "Uda ewala thiyena link eken VIP channel ekata join wenna bro.",
                        "send_bank": False,
                        "ask_buy_confirm": False,
                        "send_samples": False,
                        "send_proofs": False,
                        "send_vip_link": False
                    }
                elif closing_chat:
                    ai_result = {
                        "reply": "Ela bro, mona hari one unoth msg ekak danna!",
                        "send_bank": False,
                        "ask_buy_confirm": False,
                        "send_samples": False,
                        "send_proofs": False,
                        "send_vip_link": False
                    }
                elif auto_send_on and is_explicit_payment_yes_or_bank_req(combined_text, awaiting_buy, link_already_sent):
                    ai_result = {
                        "reply": "Ela bro! Bank details damma, payment eka karala slip eka ewanna.",
                        "send_bank": True,
                        "ask_buy_confirm": False,
                        "send_samples": False,
                        "send_proofs": False,
                        "send_vip_link": False
                    }
                elif any(w in low_user for w in ("sample", "smpl", "mnwd tiyenne", "monawada thiyenne")):
                    ai_result = {
                        "reply": "Aniwa bro, sample tika me danawa balanna!",
                        "send_bank": False,
                        "ask_buy_confirm": False,
                        "send_samples": True,
                        "send_proofs": False,
                        "send_vip_link": False
                    }
                elif "proof" in low_user:
                    ai_result = {
                        "reply": "Aniwa bro, payment proofs tika me danawa!",
                        "send_bank": False,
                        "ask_buy_confirm": False,
                        "send_samples": False,
                        "send_proofs": True,
                        "send_vip_link": False
                    }
                elif any(w in low_user for w in ("join", "ganna", "buy", "vip")):
                    ai_result = {
                        "reply": "Ela bro! VIP Rs. 500yi, dan payment eka karanawada?",
                        "send_bank": False,
                        "ask_buy_confirm": True,
                        "send_samples": False,
                        "send_proofs": False,
                        "send_vip_link": False
                    }
                else:
                    ai_result = {
                        "reply": "Ow bro kiyanna, VIP gana monawa hari danaganna oneda?",
                        "send_bank": False,
                        "ask_buy_confirm": False,
                        "send_samples": False,
                        "send_proofs": False,
                        "send_vip_link": False
                    }

            reply_text = ai_result["reply"]
            if link_already_sent or is_vip or closing_chat:
                wants_bank = False
                ask_buy_confirm = False
            else:
                wants_bank = ai_result.get("send_bank", False)
                ask_buy_confirm = ai_result.get("ask_buy_confirm", False)

            wants_samples = ai_result.get("send_samples", False)
            wants_proofs = ai_result.get("send_proofs", False)
            wants_vip_link = ai_result.get("send_vip_link", False)

            delay_sec = min(3.2, max(1.5, len(reply_text) * 0.04))
            await asyncio.sleep(delay_sec)

            await bot.send_message(user_id, reply_text, parse_mode="md")
            await append_chat_history(user_id, "model", reply_text)

            user_link = format_user_link(sender)
            safe_reply = clean_plain_text(reply_text)
            low_reply = reply_text.lower()
            actions_taken = []

            if not (link_already_sent or is_vip or closing_chat):
                if ask_buy_confirm or ("payment" in low_reply and "?" in low_reply):
                    await users_col.update_one(
                        {"_id": user_id},
                        {"$set": {"awaiting_buy_confirm": True}},
                        upsert=True
                    )

            # 1. Samples Auto-Send (once per 15 minutes)
            ai_promised_samples = (
                "sample" in low_reply
                or "sample" in low_user
                or "smpl" in low_user
                or "mnwd tiyenne" in low_user
                or "monawada thiyenne" in low_user
            )
            if wants_samples or ai_promised_samples:
                last_samples = user_doc.get("last_samples_sent")
                if last_samples and last_samples.tzinfo is None:
                    last_samples = last_samples.replace(tzinfo=timezone.utc)
                if not last_samples or (now - last_samples) > timedelta(minutes=15):
                    sent_ok = await send_samples_to_user(user_id)
                    if sent_ok:
                        await users_col.update_one(
                            {"_id": user_id},
                            {"$set": {"last_samples_sent": now}},
                            upsert=True
                        )
                        actions_taken.append("🖼 Samples")

            # 2. Payment Proofs Auto-Send (once per 15 minutes)
            ai_promised_proofs = "proof" in low_reply or "proof" in low_user
            if wants_proofs or ai_promised_proofs:
                last_proofs = user_doc.get("last_proofs_sent")
                if last_proofs and last_proofs.tzinfo is None:
                    last_proofs = last_proofs.replace(tzinfo=timezone.utc)
                if not last_proofs or (now - last_proofs) > timedelta(minutes=15):
                    sent_ok = await send_payment_proofs_to_user(user_id, include_footer=False)
                    if sent_ok:
                        await users_col.update_one(
                            {"_id": user_id},
                            {"$set": {"last_proofs_sent": now}},
                            upsert=True
                        )
                        actions_taken.append("✅ Proofs")

            # 3. History-Aware Bank Details Send: sends account details cleanly whenever requested/confirmed
            explicit_bank_trigger = is_explicit_payment_yes_or_bank_req(combined_text, awaiting_buy, link_already_sent)
            if auto_send_on and not link_already_sent and not is_vip and (wants_bank or explicit_bank_trigger):
                sent_now = await send_bank_details_to_user(user_id, force_resend=explicit_bank_trigger)
                if sent_now:
                    actions_taken.append("🏦 Bank Details")

            # 4. Re-send existing unused VIP link or block if already VIP
            if auto_send_on and (wants_vip_link or (link_already_sent and "link" in low_user)):
                if await is_user_currently_vip(user_id):
                    await bot.send_message(user_id, ALREADY_VIP_REPLY, parse_mode="md")
                    actions_taken.append("👑 Already VIP Info")
                elif user_doc.get("active_vip_link"):
                    _, status = await send_vip_invite_to_user(user_id)
                    if status == "reused":
                        actions_taken.append("🔁 Re-sent VIP Link")

            if actions_taken:
                actions_str = ", ".join(actions_taken)
                log_text = (
                    f"🤖 **AI Auto-Reply** • {user_link}\n"
                    f"├ 💬 {safe_reply}\n"
                    f"└ ⚡ **Actions:** {actions_str}"
                )
            else:
                log_text = (
                    f"🤖 **AI Auto-Reply** • {user_link}\n"
                    f"└ 💬 {safe_reply}"
                )

            log_msg = await bot.send_message(
                ADMIN_ID,
                log_text,
                reply_to=last_fwd_id,
                parse_mode="md"
            )
            await msg_map_col.insert_one({
                "admin_msg_id": log_msg.id,
                "user_id": user_id,
                "created_at": now
            })
        finally:
            ai_in_flight.discard(user_id)
            if ai_msg_buffer.get(user_id):
                ai_msg_tasks[user_id] = asyncio.create_task(process_merged_ai_messages(user_id))

    except asyncio.CancelledError:
        pass
    except Exception as e:
        ai_in_flight.discard(user_id)
        logger.error(f"process_merged_ai_messages error for {user_id}: {e}", exc_info=True)


@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def private_message_router(event):
    global admin_input_mode, media_collect_list, media_collect_task
    sender = await event.get_sender()
    if not sender:
        return

    # ---- A. ADMIN PANEL INPUTS OR REPLYING TO A USER ----
    if sender.id == ADMIN_ID:
        if event.text and event.text.startswith("/"):
            return

        if admin_input_mode and not event.is_reply:
            mode = admin_input_mode

            if mode in ("proofs", "samples"):
                if has_real_media(event):
                    media_collect_list.append(event.message)
                    if media_collect_task:
                        media_collect_task.cancel()
                    media_collect_task = asyncio.create_task(finalize_media_collection(mode))
                else:
                    await event.reply("⚠️ Please send photo/video media (or `/cancel`).")
                return

            if mode == "vip":
                if event.text:
                    await set_setting("vip_text", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ VIP Details updated!")
                else:
                    await event.reply("⚠️ Please send text for VIP Details (or `/cancel`).")
                return

            if mode == "bank":
                if event.text:
                    await set_setting("bank_text", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ Bank Details updated!")
                else:
                    await event.reply("⚠️ Please send text for Bank Details (or `/cancel`).")
                return

            if mode == "rules":
                if event.text:
                    await set_setting("ai_rules", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ AI Rules updated!")
                else:
                    await event.reply("⚠️ Please send text for AI Rules (or `/cancel`).")
                return

            if mode == "broadcast":
                media = event.media if has_real_media(event) else None
                b_text = event.text.strip() if event.text else ""
                if not b_text and not media:
                    await event.reply("⚠️ Please send text or media to broadcast (or `/cancel`).")
                    return
                admin_input_mode = None
                status_msg = await event.reply("⏳ Sending broadcast to active users...")
                query = {
                    "started_bot": True,
                    "is_vip": {"$ne": True},
                    "is_blocked": {"$ne": True}
                }
                await execute_broadcast(
                    status_msg,
                    query,
                    b_text,
                    media,
                    remove_blocked=True,
                    title="Broadcast Report"
                )
                return

        if event.is_reply:
            replied = await event.get_reply_message()
            if replied:
                mapping = await msg_map_col.find_one({"admin_msg_id": replied.id})
                if mapping:
                    target_uid = mapping["user_id"]

                    if event.message.grouped_id:
                        key = (event.message.grouped_id, target_uid)
                        admin_album_buffer.setdefault(key, []).append((event.message, target_uid))
                        if key in admin_album_tasks:
                            admin_album_tasks[key].cancel()
                        admin_album_tasks[key] = asyncio.create_task(process_admin_album(key))
                        return

                    try:
                        if has_real_media(event):
                            await bot.send_file(
                                target_uid,
                                event.media,
                                caption=event.text or "",
                                parse_mode="md"
                            )
                        elif event.text:
                            await bot.send_message(
                                target_uid,
                                event.text,
                                parse_mode="md"
                            )
                            await append_chat_history(target_uid, "model", event.text)
                        await users_col.update_one(
                            {"_id": target_uid},
                            {"$set": {"last_admin_reply": datetime.now(timezone.utc)}},
                            upsert=True
                        )
                    except Exception as e:
                        await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")
                else:
                    await event.reply(ADMIN_USER_NOT_FOUND)
        else:
            await event.reply(ADMIN_NO_REPLY_WARNING)
        return

    # ---- B. USER SENDING MESSAGE / SLIP TO BOT ----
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

    awaiting_slip = user_doc.get("awaiting_slip", False)

    is_pdf = False
    if event.document:
        mime = getattr(event.document, "mime_type", "") or ""
        if "pdf" in mime.lower():
            is_pdf = True

    is_slip_file = bool(awaiting_slip and (event.photo or is_pdf))

    fwd_admin_id = None
    try:
        fwd_msg = await bot.forward_messages(ADMIN_ID, event.message)
        if isinstance(fwd_msg, list):
            fwd_msg = fwd_msg[0]
        fwd_admin_id = fwd_msg.id

        await msg_map_col.insert_one({
            "admin_msg_id": fwd_msg.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })
    except Exception:
        user_link = format_user_link(sender)
        if has_real_media(event):
            sent_fallback = await bot.send_file(
                ADMIN_ID,
                event.media,
                caption=f"📩 **From {user_link}**\n{event.text or ''}",
                parse_mode="md"
            )
        else:
            sent_fallback = await bot.send_message(
                ADMIN_ID,
                f"📩 **From {user_link}:**\n{event.text or ''}",
                parse_mode="md"
            )
        fwd_admin_id = sent_fallback.id
        await msg_map_col.insert_one({
            "admin_msg_id": sent_fallback.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })

    if event.text:
        await append_chat_history(user_id, "user", event.text)

    if is_slip_file:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=event.message, reply_event=event)
        return

    now = datetime.now(timezone.utc)
    default_state = is_sl_night_window()
    ai_on = await get_setting("ai_enabled", default_state)
    last_admin_reply = user_doc.get("last_admin_reply")
    if last_admin_reply and last_admin_reply.tzinfo is None:
        last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)

    admin_active_recently = bool(last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15))

    if ai_on and GEMINI_API_KEY and event.text and not admin_active_recently:
        ai_msg_buffer.setdefault(user_id, []).append({
            "text": event.text.strip(),
            "fwd_id": fwd_admin_id,
            "sender": sender
        })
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
        await users_col.update_one(
            {"_id": user_id},
            {"$set": {"last_auto_reply": now}},
            upsert=True
        )


# ---------------- 6. BACKGROUND WORKERS (SL SCHEDULE, SILENT DELETE & 24H REMINDER) ----------------
async def sl_schedule_worker():
    """Auto-switches AI Reply & Auto Send ON at 8:00 PM SL Time and OFF at 6:00 AM SL Time."""
    while True:
        try:
            sl_now = get_sl_now()
            current_period = get_current_schedule_period(sl_now)
            last_period = await get_setting("last_schedule_period", None)

            if last_period != current_period:
                night_active = is_sl_night_window(sl_now)
                await set_setting("ai_enabled", night_active)
                await set_setting("auto_send_enabled", night_active)
                await set_setting("last_schedule_period", current_period)

                status_txt = "🟢 **ON** (Night Auto-Mode: 8:00 PM – 6:00 AM)" if night_active else "🔴 **OFF** (Day Manual-Mode: 6:00 AM – 8:00 PM)"
                try:
                    await bot.send_message(
                        ADMIN_ID,
                        f"🕒 **Schedule Update** • {sl_now.strftime('%I:%M %p')} SL\n"
                        f"└ 🤖 AI Reply & ⚡ Auto Send: {status_txt}",
                        parse_mode="md"
                    )
                except Exception:
                    pass
                logger.info(f"Schedule transitioned to {current_period}: AI & Auto-Send = {night_active}")
        except Exception as e:
            logger.error(f"SL schedule worker error: {e}")

        await asyncio.sleep(30)


async def auto_delete_worker():
    while True:
        try:
            now = datetime.now(timezone.utc)
            cursor = del_queue_col.find({"delete_at": {"$lte": now}})
            async for task in cursor:
                chat_id = task["chat_id"]
                msg_ids = task["message_ids"]
                try:
                    await bot.delete_messages(chat_id, msg_ids)
                except Exception as e:
                    logger.warning(f"Silent delete skipped for {chat_id}: {e}")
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
            cursor = reminder_col.find({"remind_at": {"$lte": now}, "sent": False})
            async for task in cursor:
                user_id = task["_id"]
                if reminder_on:
                    user_doc = await users_col.find_one({"_id": user_id}) or {}
                    if (
                        user_doc.get("awaiting_slip", False)
                        and not user_doc.get("is_vip", False)
                        and not user_doc.get("is_blocked", False)
                    ):
                        try:
                            await bot.send_message(user_id, PAYMENT_REMINDER_24H_TEXT, parse_mode="md")
                            logger.info(f"Sent 24h payment reminder to {user_id}")
                        except Exception as e:
                            logger.warning(f"Reminder send failed for {user_id}: {e}")
                await reminder_col.delete_one({"_id": user_id})
                await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Payment reminder worker error: {e}")

        await asyncio.sleep(60)


# ---------------- 7. BOT COMMAND MENUS & WEB SERVER ----------------
async def setup_bot_commands():
    try:
        await bot(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopeDefault(),
            lang_code="",
            commands=[
                types.BotCommand(command="start", description="Open Main Menu")
            ]
        ))

        admin_peer = await bot.get_input_entity(ADMIN_ID)
        await bot(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopePeer(peer=admin_peer),
            lang_code="",
            commands=[
                types.BotCommand(command="start", description="Open Main Menu"),
                types.BotCommand(command="settings", description="Bot Control Panel"),
                types.BotCommand(command="sendbank", description="Send Bank Details (Reply)"),
                types.BotCommand(command="sendlink", description="Send VIP Invite Link (Reply)"),
                types.BotCommand(command="info", description="View User Info (Reply)"),
                types.BotCommand(command="broadcast", description="Broadcast to Active Users"),
                types.BotCommand(command="vipbroadcast", description="Broadcast to VIP Members")
            ]
        ))
        logger.info("Bot command menus configured successfully.")
    except Exception as e:
        logger.warning(f"Command menu setup warning: {e}")


async def health_check(request):
    return web.Response(text="Bot is running 24/7!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"Health check server listening on port {PORT}")


async def main():
    await start_web_server()
    await bot.start(bot_token=BOT_TOKEN)
    logger.info("Bot connected to Telegram!")

    await setup_indexes()
    await sync_schedule_on_startup()
    await setup_bot_commands()
    await initial_vip_sync()
    asyncio.create_task(sl_schedule_worker())
    asyncio.create_task(auto_delete_worker())
    asyncio.create_task(payment_reminder_worker())

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

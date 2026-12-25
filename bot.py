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
ADMIN_GROUP_ID = int(os.environ.get("ADMIN_GROUP_ID", 0))
MONGO_URI = os.environ.get("MONGO_URI", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PORT = int(os.environ.get("PORT", 10000))

# Sri Lanka Timezone (UTC +5:30)
SL_TZ = timezone(timedelta(hours=5, minutes=30))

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
BTN_CANCEL_INLINE = "❌ Cancel"
BTN_DONE_INLINE = "✅ Done"

# 4. Hardcoded Telegram Stars Payment Link
STAR_PAYMENT_LINK = "https://t.me/+Yseo6YcZJiFhZjk1"
STAR_PAYMENT_MSG = (
    "⭐ **Telegram Stars Payment**\n"
    "පහළ link එකෙන් Stars payment කරලා කෙළින්ම VIP channel එකට join වෙන්න පුළුවන් (Slip එවන්න ඕනෙ නැහැ):\n"
    f"{STAR_PAYMENT_LINK}"
)

# 5. Default VIP Details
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

# 6. Default Bank Details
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

BANK_EXPIRED_NOTICE = "⏳ **Payment details expired.** ආයෙත් ඕනෙ නම් msg එකක් දාන්න."

BANK_SELECT_TEXT = "🏦 **පහසු Bank එකක් select කරන්න:**"
BANK_SELECT_BUTTONS = [
    [
        Button.inline("🏦 People's Bank", b"select_bank_peoples"),
        Button.inline("🏦 BOC Bank", b"select_bank_boc")
    ]
]

# 7. Default AI Rules / Channel Info (Adult 18+ Private VIP Channel)
DEFAULT_AI_RULES = (
    "You are the real human owner and admin of a Sri Lankan private adult (18+ nude/NSFW) VIP Telegram channel. "
    "Think, read, and reply 100% like a real, sharp-minded Sri Lankan guy managing his own VIP channel.\n\n"
    "How to Think, Handle Any Situation & Reply Like a Human:\n"
    "1. Always read the full real-time chat history first before replying. If a user forwards/pastes our own channel promo post back to us and asks 'meka ona' or 'mewada thiyenne', recognize it as our own VIP package description and confirm naturally.\n"
    "2. Smart Typo & Context Guessing: Sri Lankan users often type fast with heavy typos, missing letters, or shorthand (e.g., 'dneo dnn', 'dan danwa', 'ow krnw', 'acc no denn', 'link ek wda n'). Always look at what happened just before in the chat history to guess what they mean. Never point out or mock their spelling mistakes — just reply naturally to their intended meaning.\n"
    "3. NEVER Hallucinate or Pretend to Check Bank / Send Links:\n"
    "   - You CANNOT check the bank account yourself and you CANNOT send a VIP link in text!\n"
    "   - If a user says they paid WITHOUT sending a slip Photo/PDF (e.g., 'slip ek ewanna widiyak na', 'check karala balanna', 'salli damma slip na', gives their name/time instead of a slip): NEVER say 'check kala' or 'menna VIP link eka'! Instead, set needs_manual_check=true and tell them calmly in 1 short line that without a slip (Photo/PDF) it won't auto-approve, so you'll check the bank manually and send the link soon (e.g., 'Slip ekak nathuwa auto link eka yanne na mchn, man bank eka check karala link eka ewannam poddak inna.').\n"
    "4. Handle Any Unexpected Situation Calmly: Whether they ask about privacy/safety, ban recovery, phone gallery saving, discounts/bargaining (price is fixed at Rs. 500/-), technical issues, or weird questions — answer honestly, logically, and briefly in 1-2 short lines like a real experienced Sri Lankan admin.\n"
    "5. ONLY if a message is complete gibberish or impossible to guess even after checking the chat history, ask briefly in 1 short line (e.g., 'Therune na mchn, mokakda ahuwe?').\n\n"
    "Tone & Clean Singlish Rules:\n"
    "- Strictly match the user's exact script:\n"
    "  - Singlish (English letters) -> reply 100% in clean, natural Sri Lankan Singlish using English letters ONLY (e.g., 'witharai', 'ekama', 'puluwan'). NEVER output Sinhala Unicode letters or mangled words like 'ekaththaramai' when the user writes in Singlish.\n"
    "  - Sinhala Unicode -> reply in natural Sinhala Unicode.\n"
    "  - English -> reply in English.\n"
    "- Never use buddy/hangout slang ('set wemu', 'hamuwemu') or desperate/rushing words ('ikmanata', 'danma danna').\n"
    "- When a user closes the chat ('hari', 'ahh hari', 'ok', 'thanks'), reply ONLY with a cool, simple close like 'Ela mchn.' or 'Hari mchn.' — nothing extra.\n\n"
    "Channel & Payment Facts (Ground Truth):\n"
    "- VIP Package: Rs. 500/- fixed one-time fee for Lifetime Access to our private 18+ adult/nude channel (2500+ direct videos/photos, no link ads, daily updates, save & forward allowed, ban recovery guarantee).\n"
    "- Accepted Payment Methods (ONLY these 2):\n"
    "  1. Local Bank Transfer: Primary is our People's Bank account. Secondary is our BOC Bank account (only mention or send BOC via send_boc_bank=true if the user specifically asks for BOC or another bank account). No eZ Cash, no Binance/crypto.\n"
    "  2. Telegram Stars Payment: ONLY if a user directly asks to pay via Telegram Stars in their own words ('star payment kohomada', 'stars walin barida', 'star link denna'), set send_star_link=true and DO NOT trigger bank details. NEVER trigger Star payment just because they forwarded our promo post.\n\n"
    "Strict Bank Details Action Rule:\n"
    "- Check the chat history first:\n"
    "  - Trigger Bank Details (send_bank=true) ONLY when the user explicitly asks for bank/account details OR clearly confirms they want to pay via bank transfer AND bank details have NOT been sent yet.\n"
    "  - Once bank details have been sent in the chat above, NEVER trigger Bank Details again for status updates ('danagamn', 'dneo dnn', 'ok wait', 'hari dannam') or other payment questions — just reply with short text (e.g., 'Ela mchn, dala slip eka ewanna.').\n"
    "  - Only re-send Bank Details if the user explicitly asks to see the account number again.\n"
    "- When triggering Bank Details, say 'Ela mchn, menna account details tika, payment eka karala slip eka ewanna.' Never write bank account numbers or links inside your text reply.\n\n"
    "Edge Cases & Off-Topic Guard:\n"
    "- If a VIP link was already sent, never ask for payment or a slip again; remind them to join using the link sent above.\n"
    "- If a user sends unrelated spam, jokes, or random off-topic questions, do not play along — redirect in 1 short line ('Mchn meka VIP channel admin chat eka, VIP join wenna details oneda?')."
)

# 8. Text appended below Bank Details when sent to user
BANK_SLIP_INSTRUCTION = "Payment එක කරලා slip එක (Photo/PDF) එවන්න. ⭕"

# 9. Payment Proofs Section Texts
PROOFS_FOOTER_TEXT = "මෙතන Proofs ටිකයි තියෙන්නෙ...\nවැඩි විස්තර දැනගන්න msg එකක් දාන්න..💌 "
NO_PROOFS_ALERT_TEXT = "No payment proofs available right now."

# 10. Auto-Mode Two-Message Buy Confirmation Questions
BUY_Q1_TEXT = "VIP buy කරනවද bro?"
BUY_Q2_TEXT = "දැන් payment එක කරනවද?"

# 11. User Auto-Replies & Confirmations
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
PAYMENT_REMINDER_6H_TEXT = "Payment එක කරනවද.."

# 12. Admin Notifications & Warnings
ADMIN_BANK_SENT_TEXT = "✅ **Bank Details Sent** •"
ADMIN_IGNORED_TEXT = "❌ **Request Ignored** •"
ADMIN_VIP_SENT_TEXT = "✅ **VIP Invite Link Sent** •"
ADMIN_USER_BLOCKED_TEXT = "🚫 **User Blocked:**"
ADMIN_USER_UNBLOCKED_TEXT = "✅ **User Unblocked:**"

ADMIN_NO_REPLY_WARNING = "⚠️ Message not sent! Open a user's Topic (or reply to a user's message) to send."
ADMIN_REPLY_CMD_WARNING = "⚠️ Use this command inside a user's Topic or reply to a user's message."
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
topic_map_col = db["topic_map"]

MAIN_BUTTONS = [
    [Button.inline(BTN_VIP_DETAILS, b"vip_details")],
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

# AI Message Merging Buffers & In-Flight Lock
ai_msg_buffer = {}
ai_msg_tasks = {}
ai_in_flight = set()

admin_input_mode = None  # None | "vip" | "bank" | "rules" | "proofs" | "samples" | "broadcast"
media_collect_list = []
topic_creation_locks = {}
vip_link_locks = {}

spam_tracker = {}


# ---------------- SRI LANKA TIME HELPERS ----------------
def get_sl_now() -> datetime:
    return datetime.now(SL_TZ)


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



# ---------------- FORUM TOPIC ADMIN INBOX HELPERS ----------------
def get_admin_inbox_chat_id() -> int:
    """Returns ADMIN_GROUP_ID if configured, else falls back cleanly to ADMIN_ID DM."""
    return ADMIN_GROUP_ID if ADMIN_GROUP_ID else ADMIN_ID


def is_admin_authorized_chat(chat_id: int, sender_id: int) -> bool:
    """Allows admin actions in ADMIN_ID DM or by ADMIN_ID inside ADMIN_GROUP_ID."""
    if not sender_id or int(sender_id) != int(ADMIN_ID):
        return False
    if chat_id == ADMIN_ID:
        return True
    if ADMIN_GROUP_ID and chat_id == ADMIN_GROUP_ID:
        return True
    return False


def get_event_topic_id(event):
    """Extracts forum topic_id from a Telethon event/message in a forum supergroup."""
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
    """
    Finds or creates a dedicated Forum Topic in ADMIN_GROUP_ID for `user_id`.
    Returns None if ADMIN_GROUP_ID is not set.
    """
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
                # Send & pin Quick Action Panel at the top of the new Forum Topic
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
                            Button.inline("✅ Proofs", f"qa_proofs_{user_id}".encode())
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
    """
    Sends an admin notification/log either to the user's Forum Topic in ADMIN_GROUP_ID
    or to ADMIN_ID DM if ADMIN_GROUP_ID is not configured.
    Self-heals if a topic was deleted by recreating it automatically.
    """
    target_chat = get_admin_inbox_chat_id()
    if not ADMIN_GROUP_ID or not user_id:
        return await bot.send_message(
            target_chat,
            text,
            buttons=buttons,
            reply_to=reply_to,
            parse_mode=parse_mode
        )

    topic_id = _forced_topic_id or await get_or_create_user_topic(user_id)
    effective_reply_to = reply_to if reply_to else topic_id

    try:
        return await bot.send_message(
            ADMIN_GROUP_ID,
            text,
            buttons=buttons,
            reply_to=effective_reply_to,
            parse_mode=parse_mode
        )
    except Exception as e:
        err_str = str(e).upper()
        if any(k in err_str for k in ("TOPIC", "THREAD", "REPLY_MESSAGE_ID", "MESSAGE_ID_INVALID", "CLOSED", "DELETED")):
            logger.warning(f"Topic {topic_id} invalid/deleted for {user_id}, recreating...")
            await users_col.update_one({"_id": user_id}, {"$unset": {"topic_id": ""}})
            await topic_map_col.delete_many({"user_id": user_id})
            new_tid = await get_or_create_user_topic(user_id)
            return await bot.send_message(
                ADMIN_GROUP_ID,
                text,
                buttons=buttons,
                reply_to=new_tid,
                parse_mode=parse_mode
            )
        raise


async def forward_to_admin_inbox(user_id: int, messages, sender=None):
    """
    Forwards single message or list of messages from `user_id` into their Forum Topic
    (or ADMIN_ID DM), maps all resulting message IDs in `msg_map_col`, and returns forwarded msgs.
    """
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
                        logger.warning(f"Topic {topic_id} deleted/missing for {user_id} ({err_desc}), recreating...")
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
            logger.warning(f"Forum ForwardMessagesRequest fallback for {user_id}: {e}")
            break

    # Fallback if user has forwarding restricted (protected account)
    user_link = format_user_link(sender)
    sent_list = []
    for m in msg_list:
        if has_real_media(m):
            sm = await bot.send_file(
                ADMIN_GROUP_ID,
                m.media,
                caption=f"📩 **From {user_link}**\n{m.text or ''}".strip(),
                reply_to=topic_id,
                parse_mode="md"
            )
        else:
            sm = await bot.send_message(
                ADMIN_GROUP_ID,
                f"📩 **From {user_link}:**\n{m.text or ''}".strip(),
                reply_to=topic_id,
                parse_mode="md"
            )
        sent_list.append(sm)
    docs = [{"admin_msg_id": sm.id, "user_id": user_id, "created_at": now} for sm in sent_list if sm]
    if docs:
        await msg_map_col.insert_many(docs)
    return sent_list


async def resolve_target_user_from_admin_event(event):
    """
    Resolves the target user_id from an admin command or message in ADMIN_GROUP_ID or ADMIN_ID DM:
    1. If inside a Forum Topic in ADMIN_GROUP_ID -> maps directly via topic_id!
    2. If replying to a mapped message -> maps via msg_map_col!
    """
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


async def get_setting(key, default=None):
    doc = await settings_col.find_one({"_id": key})
    return doc["value"] if doc and "value" in doc else default


async def set_setting(key, value):
    await settings_col.update_one(
        {"_id": key},
        {"$set": {"value": value}},
        upsert=True
    )


async def is_auto_pilot_enabled() -> bool:
    """Single master switch for Auto Pilot (migrates old ai_enabled flag seamlessly)."""
    val = await get_setting("auto_pilot", None)
    if val is not None:
        return bool(val)
    legacy = await get_setting("ai_enabled", True)
    await set_setting("auto_pilot", bool(legacy))
    return bool(legacy)


async def append_chat_history(user_id: int, role: str, text: str):
    """
    Real-time conversation timeline sync (capped at last 30 turns via $slice: -30
    so MongoDB storage stays tiny while keeping complete context).
    """
    if not text:
        return
    clean_txt = text.strip()[:450]
    await users_col.update_one(
        {"_id": user_id},
        {
            "$push": {
                "chat_history": {
                    "$each": [{"role": role, "text": clean_txt}],
                    "$slice": -30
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
    proof_ids = await get_setting("proof_msg_ids", [])
    sample_ids = await get_setting("sample_msg_ids", [])

    active_users_count = await users_col.count_documents({
        "started_bot": True,
        "is_blocked": {"$ne": True}
    })
    vip_count = await users_col.count_documents({"is_vip": True})
    blocked_count = await users_col.count_documents({"is_blocked": True})

    pilot_badge = "🟢 ON" if auto_pilot_on else "🔴 OFF"
    rem_badge = "🟢 ON" if reminder_on else "🔴 OFF"
    sl_time_str = get_sl_now().strftime("%I:%M %p")

    text = (
        f"⚙️ **Bot Control Panel**\n"
        f"🕒 **SL Time:** {sl_time_str}\n\n"
        f"🤖 **Active Users:** {active_users_count}\n"
        f"👑 **VIP Members:** {vip_count}\n"
        f"🚫 **Blocked Users:** {blocked_count}\n"
        f"🖼 **Saved Proofs:** {len(proof_ids)} | **Samples:** {len(sample_ids)}\n\n"
        f"• **Auto Pilot:** {pilot_badge}\n"
        f"• **6h Reminder:** {rem_badge}"
    )

    buttons = [
        [
            Button.inline(f"Auto Pilot: {pilot_badge}", b"toggle_autopilot"),
            Button.inline(f"⏰ 6h Reminder: {rem_badge}", b"toggle_reminder")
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
    doc = {
        "chat_id": chat_id,
        "message_ids": message_ids,
        "delete_at": delete_at
    }
    if unlock_bank_user_id:
        doc["unlock_bank_user_id"] = int(unlock_bank_user_id)
    await del_queue_col.insert_one(doc)


async def schedule_payment_reminder(user_id: int, hours: int = 6):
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


def detect_script_hint(text: str) -> str:
    """Detects whether the user is writing in Sinhala Unicode, Singlish, or English."""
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
    """Formats recent conversation turns into a clear timeline for context & duplicate checks."""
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
    """Detects when a user is politely wrapping up or closing the conversation."""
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
    exact_closings = {"ok", "okay", "ok bro", "ok mchn", "hari", "hri", "ela", "ela bro", "thanks", "tnx", "hm", "hmm"}
    return low in exact_closings


def is_explicit_bank_re_request(text: str) -> bool:
    """True when the user asks to see the bank account details/number."""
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
    if any(p in low for p in bank_phrases):
        return True
    if low in ("ko", "koo", "ko?", "koo?", "ko details", "koo details"):
        return True
    return False


def is_explicit_boc_request(text: str) -> bool:
    """True when the user specifically asks for BOC or another bank account."""
    if not text:
        return False
    low = text.lower().strip()
    boc_phrases = (
        "boc", "bank of ceylon", "wena bank", "wena acc", "wena account",
        "anith bank", "another bank", "other bank", "boc eka", "boc acc",
        "boc account", "boc number", "boc details", "boc nadda", "වෙන බැංකු"
    )
    return any(p in low for p in boc_phrases)


def is_explicit_payment_yes_or_bank_req(text: str, awaiting_buy: bool, link_already_sent: bool) -> bool:
    """
    Returns True ONLY when the user has NOT already been given a VIP invite link,
    and either explicitly asks for bank/account details
    OR says YES to a buy confirmation prompt.
    """
    if not text or link_already_sent:
        return False
    low = text.lower().strip()

    if "star" in low:
        return False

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


async def send_bank_details_to_user(target_id: int, force_resend: bool = False, bank_type: str = "peoples") -> bool:
    """
    Sends bank details safely with 1-hour auto-expire edit.
    bank_type: "peoples" (primary) | "boc" (secondary).
    Duplicate lock stays active ONLY while the bank details message is still visible (1 hour),
    and automatically unlocks when the 1h auto-expire edit runs (or if force_resend=True).
    """
    now = datetime.now(timezone.utc)
    user_doc = await users_col.find_one({"_id": target_id}, {"last_bank_sent": 1, "bank_msg_visible": 1}) or {}

    if not force_resend:
        last_bank = user_doc.get("last_bank_sent")
        if last_bank and last_bank.tzinfo is None:
            last_bank = last_bank.replace(tzinfo=timezone.utc)
        still_within_1h = bool(last_bank and (now - last_bank) < timedelta(hours=1))
        if user_doc.get("bank_msg_visible", False) and still_within_1h:
            return False

    if bank_type == "boc":
        bank_text = await get_setting("boc_bank_text", DEFAULT_BOC_TEXT)
        hist_label = "(Sent BOC Bank Account Details Block to User)"
    else:
        bank_text = await get_setting("bank_text", DEFAULT_BANK_TEXT)
        hist_label = "(Sent People's Bank Account Details Block to User)"

    full_bank_msg = f"{bank_text}\n\n{BANK_SLIP_INSTRUCTION}"
    sent_bank = await bot.send_message(
        target_id,
        full_bank_msg,
        parse_mode="md",
        noforwards=True
    )
    # 1-hour auto-expire edit for bank details + auto unlock bank lock on expire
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
    """Sends the two bank selection buttons (People's Bank / BOC Bank) without exposing account numbers yet."""
    await bot.send_message(
        target_id,
        BANK_SELECT_TEXT,
        buttons=BANK_SELECT_BUTTONS,
        parse_mode="md"
    )
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {
            "awaiting_buy_confirm": False,
            "last_bank_select_sent": datetime.now(timezone.utc)
        }},
        upsert=True
    )
    await append_chat_history(target_id, "model", "(Sent Bank Selection Buttons: People's Bank / BOC Bank)")
    return True


async def send_star_payment_link_to_user(target_id: int) -> bool:
    """Sends the hardcoded Telegram Stars payment link and logs it to real-time chat history."""
    await bot.send_message(target_id, STAR_PAYMENT_MSG, parse_mode="md", link_preview=False)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"star_link_sent": True, "last_star_sent": datetime.now(timezone.utc)}},
        upsert=True
    )
    await append_chat_history(target_id, "model", f"(Sent Telegram Stars Payment Link: {STAR_PAYMENT_LINK})")
    return True


async def send_vip_invite_to_user(target_id: int):
    """
    Reuses existing permanent Join Request invite link if already created.
    Creates a new permanent Join Request link (request_needed=True, no expiry).
    Approved User IDs are auto-approved; unauthorized IDs are auto-rejected.
    Protected by per-user asyncio.Lock so parallel calls never create duplicates.
    Returns (target_link, status) where status is 'already_vip' | 'reused' | 'created'.
    """
    lock = vip_link_locks.setdefault(target_id, asyncio.Lock())
    async with lock:
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)

        user_doc = await users_col.find_one({"_id": target_id}) or {}
        existing_link = user_doc.get("active_vip_link")

        if await is_user_currently_vip(target_id):
            if existing_link:
                await bot.send_message(
                    target_id,
                    f"{ALREADY_VIP_REPLY}\n\n{existing_link}",
                    link_preview=False
                )
            else:
                await bot.send_message(target_id, ALREADY_VIP_REPLY, parse_mode="md")
            await append_chat_history(target_id, "model", "(Informed user they are already a VIP member)")
            return target_link, "already_vip"

        if existing_link:
            await bot.send_message(
                target_id,
                f"{VIP_LINK_CONFIRMED_TEXT}\n{existing_link}",
                link_preview=False
            )
            await users_col.update_one(
                {"_id": target_id},
                {"$set": {"approved_for_vip": True, "vip_link_sent": True}},
                upsert=True
            )
            await append_chat_history(target_id, "model", "(Re-sent permanent VIP Join Request Link)")
            return target_link, "reused"

        raw_name = " ".join(
            filter(None, [getattr(target_entity, "first_name", ""), getattr(target_entity, "last_name", "")])
        ).strip()
        link_title = (raw_name or f"User_{target_id}")[:32]

        invite = await bot(functions.messages.ExportChatInviteRequest(
            peer=VIP_CHANNEL_ID,
            request_needed=True,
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
                "approved_for_vip": True,
                "vip_link_sent": True,
                "active_vip_link": invite_link
            }},
            upsert=True
        )
        await append_chat_history(target_id, "model", "(Sent permanent VIP Join Request Link after payment confirmation)")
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
    """
    Sends stored admin media IDs (photos AND videos together in album chunks up to 10)
    as a protected media group and returns all sent message IDs.
    """
    media_source_chat = await get_setting("media_source_chat_id", ADMIN_ID)
    stored_msgs = await bot.get_messages(media_source_chat, ids=msg_ids)
    valid_msgs = [m for m in stored_msgs if has_real_media(m)]
    if not valid_msgs:
        return []

    sent_ids = []
    if len(valid_msgs) == 1:
        sent_msg = await bot.send_file(user_id, valid_msgs[0].media, noforwards=True)
        return [sent_msg.id]

    # Group photos & videos into albums of max 10 items
    for i in range(0, len(valid_msgs), 10):
        chunk = valid_msgs[i:i + 10]
        multi_media = []
        for m in chunk:
            if getattr(m, "photo", None):
                input_media = types.InputMediaPhoto(
                    id=types.InputPhoto(
                        id=m.photo.id,
                        access_hash=m.photo.access_hash,
                        file_reference=m.photo.file_reference
                    )
                )
                multi_media.append(types.InputSingleMedia(media=input_media, message=""))
            elif getattr(m, "document", None):
                input_media = types.InputMediaDocument(
                    id=types.InputDocument(
                        id=m.document.id,
                        access_hash=m.document.access_hash,
                        file_reference=m.document.file_reference
                    )
                )
                multi_media.append(types.InputSingleMedia(media=input_media, message=""))

        if len(multi_media) > 1:
            try:
                res = await bot(functions.messages.SendMultiMediaRequest(
                    peer=user_id,
                    multi_media=multi_media,
                    noforwards=True
                ))
                chunk_ids = [
                    u.id for u in res.updates
                    if isinstance(u, types.UpdateMessageID)
                ]
                sent_ids.extend(chunk_ids)
                continue
            except Exception as e:
                logger.warning(f"SendMultiMediaRequest fallback to individual files: {e}")

        for m in chunk:
            sent_msg = await bot.send_file(user_id, m.media, noforwards=True)
            sent_ids.append(sent_msg.id)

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
        await append_chat_history(user_id, "model", "(Sent Payment Proofs Album to User)")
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
            await append_chat_history(user_id, "model", "(Sent Sample Photos/Videos Album to User)")
            return True
    except Exception as e:
        logger.error(f"Error sending samples: {e}")
    return False


# ---------------- GEMINI VISION: STRICT 3-WAY IMAGE & SLIP CLASSIFIER ----------------
async def classify_uploaded_image(msg) -> dict:
    """
    Strictly classifies an uploaded photo into:
      - 'payment_slip': clear, completed bank/remittance/e-wallet payment receipt showing a real paid amount (>= Rs. 500 or equivalent)
      - 'unclear_slip': looks like a payment/bank screen or receipt, but blurry, $0.00/unpaid, wrong amount, or unreadable
      - 'not_a_slip': channel post screenshot, handwritten notes, math notebook, meme, selfie, or random photo
    FAIL-SAFE: If Vision API fails/times out, defaults to 'unclear_slip' (manual admin check) so fake images NEVER get auto-approved!
    """
    if not GEMINI_API_KEY or not msg or not msg.photo:
        return {"category": "unclear_slip", "summary": ""}

    try:
        img_bytes = await bot.download_media(msg, file=bytes)
        if not img_bytes:
            return {"category": "unclear_slip", "summary": ""}
        b64_img = base64.b64encode(img_bytes).decode("utf-8")

        prompt = (
            "You are a strict payment verification inspector. Examine this image carefully and classify it into ONE of three categories:\n"
            "1. 'payment_slip': MUST be a clear, genuine bank deposit receipt, ATM/CDM slip, Sri Lankan mobile banking/e-wallet transfer screenshot "
            "(Commercial, Peoples, BOC, Sampath, HNB, Seylan, NDB, Frimi, Solo, iPay, Genie, eZ Cash, mCash), OR international remittance receipt (Wise, Remitly, Western Union, etc.) "
            "that CLEARLY shows a COMPLETED/SUCCESSFUL payment transaction with a positive paid amount of at least LKR 500 (or equivalent foreign currency > 0).\n"
            "   - NEVER classify a wallet balance screen showing 0.00 (e.g. PayPal USD 0.00), a failed/pending screen, or a screen without a completed transfer amount as 'payment_slip'!\n"
            "2. 'unclear_slip': It appears to be a banking/payment app screen or receipt, but it is blurry, cropped, shows 0.00/no completed payment, or cannot be verified with certainty.\n"
            "3. 'not_a_slip': It is NOT a bank/payment receipt at all — for example: handwritten notebook pages, math equations, Telegram channel post screenshots, selfies, memes, or random photos.\n"
            "If 'not_a_slip', also provide a short 1-sentence 'summary' of what the image actually shows.\n"
            'Respond ONLY with valid JSON: {"category": "payment_slip" | "unclear_slip" | "not_a_slip", "summary": "..."}'
        )

        models = ["gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemma-3-27b-it"]
        async with ClientSession() as session:
            for model_name in models:
                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
                gen_config = {
                    "temperature": 0.1,
                    "maxOutputTokens": 120
                }
                if not model_name.startswith("gemma"):
                    gen_config["responseMimeType"] = "application/json"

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
                    "generationConfig": gen_config
                }
                try:
                    async with session.post(url, json=payload, timeout=20) as resp:
                        if resp.status != 200:
                            logger.warning(f"Slip vision ({model_name}) HTTP {resp.status}")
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
                    if isinstance(parsed, dict) and parsed.get("category") in ("payment_slip", "unclear_slip", "not_a_slip"):
                        return {
                            "category": parsed["category"],
                            "summary": str(parsed.get("summary", "")).strip()
                        }
                except Exception as e:
                    logger.warning(f"Slip vision ({model_name}) error: {e}")
    except Exception as e:
        logger.warning(f"Slip download/vision error: {e}")

    return {"category": "unclear_slip", "summary": ""}


# ---------------- FREE GEMINI AI ENGINE (REAL-TIME MEMORY + STRICT LOCKS) ----------------
async def generate_gemini_reply(user_message: str, user_doc: dict):
    """
    Calls Google Gemini Free API with full real-time conversation timeline inspection,
    1-hour bank visibility state, retry with backoff on rate limits, and silent failure.
    """
    if not GEMINI_API_KEY or not user_message:
        return None

    now = datetime.now(timezone.utc)
    vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
    ai_rules = await get_setting("ai_rules", DEFAULT_AI_RULES)
    auto_pilot_on = await is_auto_pilot_enabled()
    awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
    awaiting_slip = bool(user_doc.get("awaiting_slip", False))
    link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
    is_vip = bool(user_doc.get("is_vip", False))

    last_bank = user_doc.get("last_bank_sent")
    if last_bank and last_bank.tzinfo is None:
        last_bank = last_bank.replace(tzinfo=timezone.utc)
    bank_currently_visible = bool(
        user_doc.get("bank_msg_visible", False)
        and last_bank
        and (now - last_bank) < timedelta(hours=1)
    )
    script_hint = detect_script_hint(user_message)
    history_summary = format_history_summary(user_doc)

    system_prompt = (
        "You are the real human owner and admin of a Sri Lankan 18+ private VIP channel chatting directly with a user on Telegram.\n"
        "CRITICAL LANGUAGE & SCRIPT RULE:\n"
        f"- Detected user script: {script_hint}.\n"
        "- If the user wrote in English alphabet letters (Singlish), reply 100% in natural Sri Lankan Singlish using English letters ONLY. NEVER output a single Sinhala Unicode letter when the user writes in Singlish.\n"
        "- Only use Sinhala Unicode if the user's message contains Sinhala Unicode characters.\n"
        "- Keep replies ultra-short (1-2 lines), cool, natural, and direct. Never use weird translated words, 'set wemu', or 'ikmanata'.\n"
        "- NEVER write bank account numbers or URLs/links inside your text reply.\n\n"
        "STRICT ACTION & MEMORY RULES:\n"
        "- Inspect CONVERSATION TIMELINE and LIVE STATE carefully before setting any action flag.\n"
        "- bank_currently_visible=" + str(bank_currently_visible) + " (Note: Bank details auto-delete after 1 hour for security!):\n"
        "  - If bank_currently_visible=True: DO NOT set send_bank=true for status updates ('danagamn', 'dneo dnn', 'ok wait', 'hari dannam') or other bank questions ('wena bank nadda'). Set send_bank=true ONLY if the user explicitly says they can't see it or asks to re-send.\n"
        "  - If bank_currently_visible=False: Set send_bank=true whenever the user asks for bank/account details ('ac number dnn', 'details tika dpn', 'bank details', etc.) OR confirms they want to pay via bank transfer.\n"
        "- NEVER write 'menna account details tika' or 'man ayeth details tika dannm' unless you are setting send_bank=true!\n"
        "- send_star_link=true ONLY IF the user directly asks to pay via Telegram Stars in their own words (e.g., 'star payment kohomada', 'stars walin barida', 'star link denna'). NEVER set send_star_link=true just because the user forwarded/pasted our channel promo post that lists 'Telegram Star Payment'!\n"
        "- CRITICAL ANTI-FAKE RULE: You CANNOT verify bank transfers without a slip image/PDF, and you CANNOT send a VIP link in your text! NEVER write 'check kala' or 'menna VIP link eka' unless link_already_sent=True!\n"
        "- If the user says they paid WITHOUT a slip (e.g., 'slip ewanna widiyak na', 'check karala balanna', 'salli damma slip na', gives sender name/time instead of a slip image/PDF): set needs_manual_check=true and tell them honestly that without a slip (Photo/PDF) it won't auto-send, so the admin will check the bank manually and send the link soon.\n"
        "- If link_already_sent=True or is_vip=True: NEVER ask for payment or a slip again, NEVER set send_bank=true, and NEVER claim you sent a new link (you CANNOT send invite links in text!).\n"
        "  - If they say the link doesn't work, expired, channel isn't showing, or ask for a new link ('join wenna ba', 'channel penne na', 'aluth link ekak denna', 'link wada na'): set needs_link_help=true and reply naturally in 1 short line telling them to wait a moment while admin checks and sends a fresh link (also briefly mention enabling sensitive content in Telegram settings if channel doesn't show).\n"
        "  - Otherwise if they just ask where the link is, tell them in 1 short line to join using the link sent above.\n"
        "- If user says closing words ('hari', 'ahh hari', 'ok', 'thanks'), close in 2-3 words ('Ela mchn.' / 'Hari mchn.') with all action flags false.\n"
        "- send_samples=true IF user asks what content is inside or asks for samples/previews.\n"
        "- send_proofs=true IF user asks for payment proofs.\n\n"
        f"VIP DETAILS:\n{vip_text}\n\n"
        f"ADMIN AI RULES:\n{ai_rules}\n\n"
        f"LIVE STATE: auto_pilot={auto_pilot_on}, is_vip={is_vip}, awaiting_buy_confirm={awaiting_buy}, bank_currently_visible={bank_currently_visible}, awaiting_slip={awaiting_slip}, link_already_sent={link_already_sent}\n"
        f"REAL-TIME CONVERSATION TIMELINE:\n{history_summary}\n\n"
        'Respond ONLY with valid JSON: {"reply": "short natural message", "send_bank": false, "send_boc_bank": false, "send_star_link": false, "ask_buy_confirm": false, "send_samples": false, "send_proofs": false, "needs_link_help": false, "needs_manual_check": false}'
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

    models = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
        "gemma-4-31b-it"
    ]

    async with ClientSession() as session:
        for attempt in range(2):
            if attempt == 1:
                await asyncio.sleep(3.5)
            for model_name in models:
                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
                gen_config = {
                    "temperature": 0.4,
                    "maxOutputTokens": 220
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
                            logger.warning(f"Gemini ({model_name}) [try {attempt+1}] 429 Rate Limit - switching model...")
                            continue
                        if resp.status != 200:
                            err_txt = await resp.text()
                            logger.warning(f"Gemini ({model_name}) [try {attempt+1}] HTTP {resp.status}: {err_txt[:150]}")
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
                            "send_boc_bank": bool(parsed.get("send_boc_bank", False)),
                            "send_star_link": bool(parsed.get("send_star_link", False)),
                            "ask_buy_confirm": bool(parsed.get("ask_buy_confirm", False)),
                            "send_samples": bool(parsed.get("send_samples", False)),
                            "send_proofs": bool(parsed.get("send_proofs", False)),
                            "needs_link_help": bool(parsed.get("needs_link_help", False)),
                            "needs_manual_check": bool(parsed.get("needs_manual_check", False))
                        }
                except Exception as e:
                    logger.warning(f"Gemini ({model_name}) [try {attempt+1}] error: {e}")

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
@bot.on(events.Raw(types.UpdateBotChatInviteRequester))
async def vip_join_request_handler(update):
    try:
        peer = getattr(update, "peer", None)
        peer_id = None
        if isinstance(peer, types.PeerChannel):
            peer_id = int(f"-100{peer.channel_id}")
        if peer_id != VIP_CHANNEL_ID:
            return

        req_user_id = int(update.user_id)
        if req_user_id == ADMIN_ID:
            return

        doc = await users_col.find_one(
            {"_id": req_user_id},
            {"approved_for_vip": 1, "is_vip": 1, "vip_link_sent": 1, "is_blocked": 1}
        ) or {}

        is_allowed = (
            not doc.get("is_blocked", False)
            and (doc.get("approved_for_vip", False) or doc.get("is_vip", False) or doc.get("vip_link_sent", False))
        )

        if is_allowed:
            await bot(functions.messages.HideChatJoinRequestRequest(
                peer=VIP_CHANNEL_ID,
                user_id=req_user_id,
                approved=True
            ))
            await cancel_payment_reminder(req_user_id)
            await users_col.update_one(
                {"_id": req_user_id},
                {"$set": {
                    "is_vip": True,
                    "approved_for_vip": True,
                    "awaiting_buy_confirm": False,
                    "awaiting_slip": False
                }},
                upsert=True
            )
            await append_chat_history(req_user_id, "model", "(Auto-approved VIP Join Request)")
            logger.info(f"Auto-approved VIP Join Request for {req_user_id}")
        else:
            await bot(functions.messages.HideChatJoinRequestRequest(
                peer=VIP_CHANNEL_ID,
                user_id=req_user_id,
                approved=False
            ))
            logger.info(f"Auto-rejected unauthorized VIP Join Request for {req_user_id}")
    except Exception as e:
        logger.error(f"Join request handler error: {e}")


@bot.on(events.ChatAction(chats=VIP_CHANNEL_ID))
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
            await append_chat_history(user_id, "model", "(User successfully joined the VIP Channel)")
            if ADMIN_GROUP_ID:
                udoc = await users_col.find_one({"_id": user_id}, {"topic_id": 1, "name": 1}) or {}
                tid = udoc.get("topic_id")
                if tid:
                    try:
                        raw_nm = (udoc.get("name") or "User").lstrip("👤👑 ").strip() or "User"
                        edit_url = f"https://api.telegram.org/bot{BOT_TOKEN}/editForumTopic"
                        async with ClientSession() as session:
                            async with session.post(
                                edit_url,
                                json={
                                    "chat_id": ADMIN_GROUP_ID,
                                    "message_thread_id": int(tid),
                                    "name": raw_nm[:120],
                                    "icon_custom_emoji_id": "5235579393115438657"
                                },
                                timeout=10
                            ) as resp:
                                res_json = await resp.json()
                                if res_json.get("ok"):
                                    logger.info(f"editForumTopic VIP icon (⭐) updated for user {user_id} in topic {tid}")
                                else:
                                    logger.error(f"editForumTopic failed for user {user_id} in topic {tid}: {res_json}")
                    except Exception as e:
                        logger.error(f"editForumTopic exception for user {user_id} in topic {tid}: {e}")
                else:
                    logger.warning(f"No topic_id found in DB for VIP user {user_id}; skipping editForumTopic.")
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
async def save_collected_media(mode: str, status_msg=None):
    global admin_input_mode, media_collect_list
    admin_input_mode = None

    if not media_collect_list:
        msg = "⚠️ No media received. Cancelled."
        if status_msg:
            await status_msg.edit(msg)
        else:
            await bot.send_message(ADMIN_ID, msg)
        return

    media_collect_list.sort(key=lambda m: m.id)
    selected_msgs = media_collect_list[:10]
    msg_ids = [m.id for m in selected_msgs]
    media_collect_list = []

    src_chat = selected_msgs[0].chat_id if selected_msgs else get_admin_inbox_chat_id()
    await set_setting("media_source_chat_id", src_chat)
    if mode == "proofs":
        await set_setting("proof_msg_ids", msg_ids)
        done_txt = f"✅ Payment proof media saved! ({len(msg_ids)} items)"
    else:
        await set_setting("sample_msg_ids", msg_ids)
        done_txt = f"✅ Sample photos/videos saved! ({len(msg_ids)} items)"

    if status_msg:
        await status_msg.edit(done_txt)
    else:
        await bot.send_message(ADMIN_ID, done_txt)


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
                logger.warning(f"Failed to delete user message(s) {u_msg_ids} for {target_uid}: {e}")

    # Delete the replied message(s) in Admin Topic / DM + the /del command message itself
    admin_ids_to_del = [event.id, replied.id]
    if mapping and mapping.get("admin_msg_ids"):
        for aid in mapping["admin_msg_ids"]:
            if int(aid) not in admin_ids_to_del:
                admin_ids_to_del.append(int(aid))

    try:
        await bot.delete_messages(event.chat_id, admin_ids_to_del)
    except Exception as e:
        logger.warning(f"Admin side delete warning: {e}")

    if mapping and mapping.get("user_msg_ids"):
        if user_deleted_ok:
            notice = await bot.send_message(
                event.chat_id,
                "🗑️ **Deleted from both User Chat & Topic!**",
                reply_to=get_event_topic_id(event) if (ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID) else None,
                parse_mode="md"
            )
        else:
            notice = await bot.send_message(
                event.chat_id,
                f"⚠️ **Topic message deleted**, but could not delete in User Chat (`{user_err_reason or 'older than 48h'}`).",
                reply_to=get_event_topic_id(event) if (ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID) else None,
                parse_mode="md"
            )
        await asyncio.sleep(3.5)
        try:
            await bot.delete_messages(event.chat_id, [notice.id])
        except Exception:
            pass
    else:
        notice = await bot.send_message(
            event.chat_id,
            "🗑️ **Deleted from Topic** (User sent this message, so Telegram does not allow deleting it from their private chat).",
            reply_to=get_event_topic_id(event) if (ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID) else None,
            parse_mode="md"
        )
        await asyncio.sleep(4.0)
        try:
            await bot.delete_messages(event.chat_id, [notice.id])
        except Exception:
            pass


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/setvip(?:@\w+)?(?:\s+([\s\S]+))?$"))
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


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/setbank(?:@\w+)?(?:\s+([\s\S]+))?$"))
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


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/setproofs(?:@\w+)?$"))
async def cmd_setproofs(event):
    global admin_input_mode, media_collect_list
    media_collect_list = []
    admin_input_mode = "proofs"
    await event.reply(
        "📸 Send up to 10 **Payment Proof** photos/videos now, then tap **✅ Done**.",
        buttons=MEDIA_COLLECT_BUTTONS,
        parse_mode="md"
    )


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/setsamples(?:@\w+)?$"))
async def cmd_setsamples(event):
    global admin_input_mode, media_collect_list
    media_collect_list = []
    admin_input_mode = "samples"
    await event.reply(
        "🖼 Send up to 10 **Sample** photos & videos now, then tap **✅ Done**.",
        buttons=MEDIA_COLLECT_BUTTONS,
        parse_mode="md"
    )


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/sendbank(?:@\w+)?$"))
async def cmd_sendbank(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
    try:
        await send_bank_select_to_user(target_id)
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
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
        sent_ok = await send_samples_to_user(target_id)
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
        if sent_ok:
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
        if status == "already_vip":
            await event.reply(f"👑 **Already VIP Member** • {target_link}", parse_mode="md")
        elif status == "reused":
            await event.reply(f"🔁 **Existing VIP Link Re-sent** • {target_link}", parse_mode="md")
        else:
            await event.reply(f"{ADMIN_VIP_SENT_TEXT} {target_link}", parse_mode="md")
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


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/block(?:@\w+)?$"))
async def cmd_block(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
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


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/unblock(?:@\w+)?$"))
async def cmd_unblock(event):
    target_id = await resolve_target_user_from_admin_event(event)
    if not target_id:
        await event.reply(ADMIN_REPLY_CMD_WARNING)
        return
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


@bot.on(events.NewMessage(func=lambda e: is_admin_authorized_chat(e.chat_id, e.sender_id), pattern=r"^/settings(?:@\w+)?$"))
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

        if await is_user_currently_vip(user_id):
            await event.answer("👑 ඔයා දැනටමත් VIP member කෙනෙක්!", alert=True)
            return

        now = datetime.now(timezone.utc)
        u_doc = await users_col.find_one(
            {"_id": user_id},
            {"last_req_pay_at": 1, "last_bank_sent": 1, "bank_msg_visible": 1, "buy_q_asked": 1, "chat_history": 1}
        ) or {}

        last_req = u_doc.get("last_req_pay_at")
        if last_req and last_req.tzinfo is None:
            last_req = last_req.replace(tzinfo=timezone.utc)
        last_bank = u_doc.get("last_bank_sent")
        if last_bank and last_bank.tzinfo is None:
            last_bank = last_bank.replace(tzinfo=timezone.utc)

        if (last_req and (now - last_req) < timedelta(hours=1)) or (
            u_doc.get("bank_msg_visible", False) and last_bank and (now - last_bank) < timedelta(hours=1)
        ):
            await event.answer("⏳ ඔයා දැනටමත් request කරලා තියෙන්නේ! Bank details chat එකේ බලන්න..", alert=True)
            return

        auto_pilot_on = await is_auto_pilot_enabled()
        user_link = format_user_link(sender)

        # Check if user was already asked Q1/Q2 earlier (either via flag or existing chat history)
        already_asked_before = bool(
            u_doc.get("buy_q_asked", False)
            or any(BUY_Q1_TEXT in (t.get("text") or "") for t in (u_doc.get("chat_history") or []))
            or last_bank is not None
        )

        if auto_pilot_on:
            await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")

            if already_asked_before:
                # Never repeat duplicate Q1/Q2 questions — send Bank Details directly!
                await users_col.update_one(
                    {"_id": user_id},
                    {"$set": {"last_req_pay_at": now, "buy_q_asked": True}},
                    upsert=True
                )
                sent_now = await send_bank_select_to_user(user_id)
                if sent_now:
                    admin_notif = (
                        f"🏦 **Bank Select Sent (Returning Request)** • {user_link}\n"
                        f"└ ⚡ Skipped duplicate Q1/Q2 & sent Bank Select buttons"
                    )
                    admin_msg = await send_to_admin_inbox(user_id, admin_notif, parse_mode="md")
                    await msg_map_col.insert_one({
                        "admin_msg_id": admin_msg.id,
                        "user_id": user_id,
                        "created_at": now
                    })
            else:
                await users_col.update_one(
                    {"_id": user_id},
                    {"$set": {"awaiting_buy_confirm": True, "last_req_pay_at": now, "buy_q_asked": True}},
                    upsert=True
                )
                await append_chat_history(user_id, "model", f"{BUY_Q1_TEXT} {BUY_Q2_TEXT}")

                admin_notif = (
                    f"🔔 **New Payment Request** • {user_link}\n"
                    f"├ 🤖 Q1: {BUY_Q1_TEXT}\n"
                    f"└ 🤖 Q2: {BUY_Q2_TEXT}"
                )
                admin_msg = await send_to_admin_inbox(user_id, admin_notif, parse_mode="md")
                await msg_map_col.insert_one({
                    "admin_msg_id": admin_msg.id,
                    "user_id": user_id,
                    "created_at": now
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
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"last_req_pay_at": now}},
                upsert=True
            )
            admin_msg = await send_to_admin_inbox(user_id, admin_notif, buttons=admin_btns, parse_mode="md")
            await msg_map_col.insert_one({
                "admin_msg_id": admin_msg.id,
                "user_id": user_id,
                "created_at": now
            })

    # ---- ADMIN CANCEL & DONE MEDIA BUTTONS ----
    elif user_id == ADMIN_ID and data == "admin_cancel_input":
        admin_input_mode = None
        media_collect_list = []
        await event.edit("✅ Cancelled active input.")

    elif user_id == ADMIN_ID and data == "admin_done_media":
        mode = admin_input_mode or "samples"
        await save_collected_media(mode, status_msg=event)

    # ---- ADMIN CONTROL PANEL BUTTONS ----
    elif user_id == ADMIN_ID and data in ("toggle_autopilot", "toggle_reminder", "refresh_panel"):
        if data == "toggle_autopilot":
            curr = await is_auto_pilot_enabled()
            await set_setting("auto_pilot", not curr)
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
        await event.respond(
            f"💎 **Current VIP Details:**\n{curr}\n\n✏️ Send the new **VIP Details** text now:",
            buttons=CANCEL_INPUT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_bank_details":
        await event.answer()
        bank_menu_btns = [
            [Button.inline("🏦 People's Bank (Primary)", b"edit_bank_peoples")],
            [Button.inline("🏦 BOC Bank (Secondary)", b"edit_bank_boc")],
            [Button.inline("🔙 Back", b"refresh_panel")]
        ]
        await event.edit(
            "🏦 **Bank Details Settings**\n\nවෙනස් කරන්න ඕනෙ bank එක තෝරන්න:",
            buttons=bank_menu_btns,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "edit_bank_peoples":
        admin_input_mode = "bank"
        curr = await get_setting("bank_text", DEFAULT_BANK_TEXT)
        await event.answer()
        await event.respond(
            f"🏦 **Current People's Bank Details (Primary):**\n{curr}\n\n✏️ Send the new **People's Bank Details** text now:",
            buttons=CANCEL_INPUT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "edit_bank_boc":
        admin_input_mode = "boc"
        curr = await get_setting("boc_bank_text", DEFAULT_BOC_TEXT)
        await event.answer()
        await event.respond(
            f"🏦 **Current BOC Bank Details (Secondary):**\n{curr}\n\n✏️ Send the new **BOC Bank Details** text now:",
            buttons=CANCEL_INPUT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_ai_rules":
        admin_input_mode = "rules"
        curr = await get_setting("ai_rules", DEFAULT_AI_RULES)
        await event.answer()
        await event.respond(
            f"🧠 **Current AI Rules:**\n{curr}\n\n✏️ Send new **AI Rules / Channel Info** now:",
            buttons=CANCEL_INPUT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_update_proofs":
        media_collect_list = []
        admin_input_mode = "proofs"
        await event.answer()
        await event.respond(
            "📸 Send up to 10 **Payment Proof** photos/videos now, then tap **✅ Done**:",
            buttons=MEDIA_COLLECT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_update_samples":
        media_collect_list = []
        admin_input_mode = "samples"
        await event.answer()
        await event.respond(
            "🖼 Send up to 10 **Sample** photos & videos now (as an album or one-by-one), then tap **✅ Done**:",
            buttons=MEDIA_COLLECT_BUTTONS,
            parse_mode="md"
        )

    elif user_id == ADMIN_ID and data == "panel_broadcast":
        admin_input_mode = "broadcast"
        await event.answer()
        await event.respond(
            "📢 Send the **Broadcast** text or photo/video now:",
            buttons=CANCEL_INPUT_BUTTONS,
            parse_mode="md"
        )

    elif data in ("select_bank_peoples", "select_bank_boc"):
        bank_type = "boc" if data == "select_bank_boc" else "peoples"
        bank_label = "BOC Bank" if bank_type == "boc" else "People's Bank"
        await event.answer(f"{bank_label} selected ✅")
        try:
            await event.edit(f"✅ **{bank_label} selected.**", parse_mode="md")
        except Exception:
            pass

        sent_ok = await send_bank_details_to_user(user_id, force_resend=True, bank_type=bank_type)
        if sent_ok:
            user_link = format_user_link(sender)
            admin_notif = (
                f"🏦 **Bank Details Sent ({bank_label})** • {user_link}\n"
                f"└ ✅ User selected **{bank_label}**"
            )
            admin_msg = await send_to_admin_inbox(user_id, admin_notif, parse_mode="md")
            await msg_map_col.insert_one({
                "admin_msg_id": admin_msg.id,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc)
            })

    # ---- QUICK ACTION PANEL BUTTONS (PINNED IN TOPIC) ----
    elif data.startswith("qa_") and user_id == ADMIN_ID:
        parts = data.split("_")
        if len(parts) < 3:
            await event.answer()
            return
        action = parts[1]
        target_id = int(parts[2])

        try:
            target_entity = await bot.get_entity(target_id)
            target_link = format_user_link(target_entity)
        except Exception:
            target_entity = None
            target_link = f"`{target_id}`"

        if action == "bank":
            await event.answer("Sending Bank Select...")
            try:
                await send_bank_select_to_user(target_id)
                await send_to_admin_inbox(target_id, f"🏦 **Bank Select Buttons Sent** • {target_link}", parse_mode="md")
            except Exception as e:
                await event.answer(f"Failed: {e}", alert=True)

        elif action == "samples":
            await event.answer("Sending Samples...")
            try:
                sent_ok = await send_samples_to_user(target_id)
                if sent_ok:
                    await send_to_admin_inbox(target_id, f"🖼 **Samples Sent** • {target_link}", parse_mode="md")
                else:
                    await event.answer("⚠️ No saved samples found!", alert=True)
            except Exception as e:
                await event.answer(f"Failed: {e}", alert=True)

        elif action == "link":
            await event.answer("Sending VIP Link...")
            try:
                t_link, status = await send_vip_invite_to_user(target_id)
                if status == "already_vip":
                    await send_to_admin_inbox(target_id, f"👑 **Already VIP Member** • {t_link}", parse_mode="md")
                elif status == "reused":
                    await send_to_admin_inbox(target_id, f"🔁 **Existing VIP Link Re-sent** • {t_link}", parse_mode="md")
                else:
                    await send_to_admin_inbox(target_id, f"{ADMIN_VIP_SENT_TEXT} {t_link}", parse_mode="md")
            except Exception as e:
                await event.answer(f"Failed: {e}", alert=True)

        elif action == "info":
            await event.answer()
            doc = await users_col.find_one({"_id": target_id}) or {}
            username = f"@{getattr(target_entity, 'username', None)}" if (target_entity and getattr(target_entity, "username", None)) else "None"
            joined_dt = doc.get("joined_at")
            joined_str = joined_dt.strftime("%Y-%m-%d") if joined_dt else "Unknown"
            info_text = (
                f"👤 **User Profile Info**\n\n"
                f"• **Name:** {target_link}\n"
                f"• **User ID:** `{target_id}`\n"
                f"• **Username:** {username}\n"
                f"• **VIP Status:** {'👑 Active VIP' if doc.get('is_vip') else '🆓 Free User'}\n"
                f"• **Awaiting Slip:** {'⏳ Yes' if doc.get('awaiting_slip') else 'No'}\n"
                f"• **Link Already Sent:** {'🔗 Yes' if (doc.get('vip_link_sent') or doc.get('active_vip_link')) else 'No'}\n"
                f"• **Blocked:** {'🚫 Yes' if doc.get('is_blocked') else 'No'}\n"
                f"• **First Seen:** {joined_str}"
            )
            await send_to_admin_inbox(target_id, info_text, parse_mode="md")

        elif action == "proofs":
            await event.answer("Sending Proofs...")
            try:
                sent_ok = await send_payment_proofs_to_user(target_id, include_footer=False)
                if sent_ok:
                    await send_to_admin_inbox(target_id, f"✅ **Proofs Sent** • {target_link}", parse_mode="md")
                else:
                    await event.answer("⚠️ No saved proofs found!", alert=True)
            except Exception as e:
                await event.answer(f"Failed: {e}", alert=True)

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
            sent_res = await bot.send_file(
                target_uid,
                files,
                caption=captions,
                parse_mode="md"
            )
            sent_list = sent_res if isinstance(sent_res, list) else [sent_res]
            u_ids = [sm.id for sm in sent_list if sm]
            a_ids = [m.id for m in messages]
            now_dt = datetime.now(timezone.utc)
            if u_ids and a_ids:
                docs = [
                    {
                        "admin_msg_id": aid,
                        "admin_msg_ids": a_ids,
                        "user_id": target_uid,
                        "user_msg_ids": u_ids,
                        "created_at": now_dt
                    }
                    for aid in a_ids
                ]
                await msg_map_col.insert_many(docs)
            await users_col.update_one(
                {"_id": target_uid},
                {"$set": {"last_admin_reply": now_dt}},
                upsert=True
            )
            await append_chat_history(target_uid, "model", "(Admin manually sent media album)")
    except Exception as e:
        await bot.send_message(ADMIN_ID, f"{ADMIN_DELIVERY_FAILED} {e}")


async def handle_slip_received(user_id: int, sender, user_doc: dict, slip_msg=None, reply_event=None, fwd_admin_id=None):
    user_link = format_user_link(sender)
    auto_pilot_on = await is_auto_pilot_enabled()

    # Cancel any queued AI text reply so photo + caption sent together never race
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
            ctx_note = f"(User sent a non-slip image/screenshot{f': {img_summary}' if img_summary else ''})"
            await append_chat_history(user_id, "user", ctx_note)

            now = datetime.now(timezone.utc)
            last_admin_reply = user_doc.get("last_admin_reply")
            if last_admin_reply and last_admin_reply.tzinfo is None:
                last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)
            admin_active_recently = bool(last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15))

            if auto_pilot_on and GEMINI_API_KEY and not admin_active_recently and not await is_user_currently_vip(user_id):
                ai_prompt_text = caption_txt if caption_txt else f"[Sent an image/screenshot: {img_summary or 'channel post / photo'}]"
                ai_msg_buffer.setdefault(user_id, []).append({
                    "text": ai_prompt_text,
                    "fwd_id": fwd_admin_id,
                    "sender": sender
                })
                if user_id not in ai_in_flight:
                    if user_id in ai_msg_tasks:
                        ai_msg_tasks[user_id].cancel()
                    ai_msg_tasks[user_id] = asyncio.create_task(process_merged_ai_messages(user_id))
            return

        if category == "unclear_slip":
            await append_chat_history(user_id, "user", "(Uploaded Unclear/Blurry Payment Slip Photo)")
            await bot.send_message(user_id, SOFT_REVIEW_SLIP_REPLY, parse_mode="md")
            await append_chat_history(user_id, "model", SOFT_REVIEW_SLIP_REPLY)
            review_card = (
                f"⚠️ **Slip Needs Manual Check** • {user_link}\n"
                f"└ ❓ Slip image is unclear / $0 / unverified — check photo above"
            )
            review_msg = await send_to_admin_inbox(
                user_id,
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

    await append_chat_history(user_id, "user", "(Uploaded Payment Slip Photo/PDF)")

    if auto_pilot_on:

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

            auto_notif = await send_to_admin_inbox(
                user_id,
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
            slip_action = await send_to_admin_inbox(
                user_id,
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
        slip_action = await send_to_admin_inbox(
            user_id,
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
            await append_chat_history(user_id, "model", SLIP_RECEIVED_AUTO_REPLY)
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

    await forward_to_admin_inbox(user_id, messages, sender=sender)

    slip_candidates = [
        m for m in messages
        if m.photo or (m.document and "pdf" in (getattr(m.document, "mime_type", "") or "").lower())
    ]
    if awaiting_slip and slip_candidates:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=slip_candidates[0])
        return

    # VIP Members Auto-Reply Skip: do not send generic auto-replies to existing VIP members
    if await is_user_currently_vip(user_id):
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
    Waits 3 seconds to merge rapid messages, locks during generation, syncs real-time
    conversation state, enforces duplicate bank locks, and triggers hardcoded Star/VIP/Bank actions.
    """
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

        last_admin_reply = user_doc.get("last_admin_reply")
        if last_admin_reply and last_admin_reply.tzinfo is None:
            last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)
        if last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15):
            return

        ai_in_flight.add(user_id)
        try:
            await send_typing_safely(user_id)
            ai_result = await generate_gemini_reply(combined_text, user_doc)

            auto_pilot_on = await is_auto_pilot_enabled()
            awaiting_buy = bool(user_doc.get("awaiting_buy_confirm", False))
            link_already_sent = bool(user_doc.get("vip_link_sent", False) or user_doc.get("active_vip_link"))
            is_vip = bool(user_doc.get("is_vip", False))
            low_user = combined_text.lower().strip()
            closing_chat = is_closing_message(combined_text)

            user_link = format_user_link(sender)

            # If Gemini API failed/rate-limited after retry: stay completely silent to user (no dummy replies)
            if not ai_result or not ai_result.get("reply"):
                logger.warning(f"Gemini API failed after retry for {user_id}; staying silent to user.")
                silent_note = await send_to_admin_inbox(
                    user_id,
                    f"⏳ **AI Rate-Limited (Silent)** • {user_link}\n\n└ 🤫 Kept silent instead of sending a dummy reply",
                    reply_to=last_fwd_id,
                    parse_mode="md"
                )
                await msg_map_col.insert_one({
                    "admin_msg_id": silent_note.id,
                    "user_id": user_id,
                    "created_at": now
                })
                return

            reply_text = ai_result["reply"]
            if link_already_sent or is_vip or closing_chat:
                wants_bank = False
                ask_buy_confirm = False
            else:
                wants_bank = ai_result.get("send_bank", False)
                ask_buy_confirm = ai_result.get("ask_buy_confirm", False)

            # Only trigger Star payment if the user directly asks for it (not when forwarding a long promo post)
            is_promo_paste = len(low_user) > 120 or "2500+ direct videos" in low_user or "bank payment" in low_user
            direct_star_req = (
                not is_promo_paste
                and ("star" in low_user or "stars" in low_user)
                and any(k in low_user for k in ("pay", "payment", "barida", "puluwanda", "link", "kohomada", "danna", "ewanna", "denna", "karanna", "krnw", "ona", "one"))
            )
            wants_star_link = bool(ai_result.get("send_star_link", False) or direct_star_req)
            if wants_star_link:
                wants_bank = False

            wants_samples = ai_result.get("send_samples", False)
            wants_proofs = ai_result.get("send_proofs", False)
            needs_link_help = ai_result.get("needs_link_help", False)

            # Hard anti-hallucination guard: never allow AI to pretend it already sent a VIP link
            fake_link_claims = (
                "menna vip link", "menna aluth link", "aluth invite link ekak ewwa",
                "vip link eka damma", "vip link eka ewwa", "check kala. menna", "link ekak ewwa"
            )
            if any(fake in reply_text.lower() for fake in fake_link_claims):
                if link_already_sent or is_vip:
                    reply_text = "Poddak inna mchn, admin check karala aluth link ekak ewannam (18+ channel nisa Telegram settings wala sensitive content on karalada balanna)."
                    needs_link_help = True
                else:
                    reply_text = "Slip (Photo/PDF) ekak nathuwa auto link eka yanne na mchn, man bank eka check karala link eka ewannam poddak inna."

            # Detect if AI text claims it is sending bank details right now
            bank_claim_phrases = (
                "menna account details", "menna bank details", "account details tika",
                "evuwa account details", "ewwa account details", "details tika dannm", "details tika ewwa",
                "menna people's bank", "menna peoples bank", "people's bank details", "peoples bank details",
                "menna boc", "boc details tika", "boc bank details"
            )
            ai_claimed_bank = any(p in reply_text.lower() for p in bank_claim_phrases)
            explicit_re_req = is_explicit_bank_re_request(combined_text)
            explicit_first_trigger = is_explicit_payment_yes_or_bank_req(combined_text, awaiting_buy, link_already_sent)

            actions_taken = []
            bank_actually_sent = False

            # Detect BOC request (secondary bank) or explicit People's Bank switch
            wants_boc = bool(ai_result.get("send_boc_bank", False) or is_explicit_boc_request(combined_text))
            wants_peoples_explicit = any(k in low_user for k in ("peoples", "people's", "peopls", "piples"))
            bank_visible_now = bool(user_doc.get("bank_msg_visible", False))

            # Execute Bank Details / Bank Select check FIRST so AI text can NEVER falsely claim bank details were sent
            if auto_pilot_on and not link_already_sent and not is_vip and not wants_star_link:
                if wants_boc:
                    bank_actually_sent = await send_bank_details_to_user(
                        user_id,
                        force_resend=True,
                        bank_type="boc"
                    )
                    if bank_actually_sent:
                        actions_taken.append("🏦 BOC Bank Details")
                elif wants_peoples_explicit:
                    bank_actually_sent = await send_bank_details_to_user(
                        user_id,
                        force_resend=True,
                        bank_type="peoples"
                    )
                    if bank_actually_sent:
                        actions_taken.append("🏦 People's Bank Details")
                elif wants_bank or explicit_first_trigger or ai_claimed_bank or (not bank_visible_now and explicit_re_req):
                    if bank_visible_now and not explicit_re_req:
                        if ai_claimed_bank:
                            reply_text = "Uda ewala thiyena account details walata payment eka karala slip eka ewanna mchn."
                    else:
                        sent_sel = await send_bank_select_to_user(user_id)
                        if sent_sel:
                            bank_actually_sent = True
                            actions_taken.append("🏦 Sent Bank Select Buttons")
                            # Buttons යැව්වම AI text reply එක ("menna People's Bank details...") යන එක නවත්වනවා
                            reply_text = ""

            delay_sec = min(1.0, max(0.45, len(reply_text) * 0.018))
            await asyncio.sleep(delay_sec)

            ai_sent_user_msg_ids = []
            if reply_text:
                sent_ai_msg = await bot.send_message(user_id, reply_text, parse_mode="md")
                ai_sent_user_msg_ids = [sent_ai_msg.id] if sent_ai_msg else []
                await append_chat_history(user_id, "model", reply_text)

            safe_reply = clean_plain_text(reply_text)
            low_reply = reply_text.lower()

            if not (link_already_sent or is_vip or closing_chat):
                if ask_buy_confirm or ("payment" in low_reply and "?" in low_reply):
                    await users_col.update_one(
                        {"_id": user_id},
                        {"$set": {"awaiting_buy_confirm": True}},
                        upsert=True
                    )

            # 1. Hardcoded Telegram Stars Payment Link Action
            if auto_pilot_on and not link_already_sent and not is_vip and wants_star_link:
                await send_star_payment_link_to_user(user_id)
                actions_taken.append("⭐ Star Payment Link")

            # 2. Samples Multi-Media Album Auto-Send (once per 15 minutes)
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

            # 3. Payment Proofs Auto-Send (once per 15 minutes)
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

            # 5. If user already got a link (or is VIP) and reports join/link/channel issue, escalate cleanly to Admin Topic
            link_issue_tokens = (
                "join wenna ba", "join wenna bane", "join wenne na", "penne na", "penne nane",
                "wada na", "wada nane", "expire", "aluth link", "aluth ekak", "link eka", "link ek"
            )
            if (link_already_sent or is_vip) and (needs_link_help or any(t in low_user for t in link_issue_tokens)):
                last_link_alert = user_doc.get("last_link_issue_alert")
                if last_link_alert and last_link_alert.tzinfo is None:
                    last_link_alert = last_link_alert.replace(tzinfo=timezone.utc)
                if not last_link_alert or (now - last_link_alert) > timedelta(minutes=5):
                    link_alert_card = (
                        f"🔗 **VIP Link / Join Issue** • {user_link}\n"
                        f"├ 💬 User says link expired / can't join / channel not visible\n"
                        f"└ 📝 Msg: `{combined_text[:120]}`"
                    )
                    l_msg = await send_to_admin_inbox(
                        user_id,
                        link_alert_card,
                        buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                        parse_mode="md"
                    )
                    await msg_map_col.insert_one({
                        "admin_msg_id": l_msg.id,
                        "user_id": user_id,
                        "created_at": now
                    })
                    await users_col.update_one(
                        {"_id": user_id},
                        {"$set": {"last_link_issue_alert": now}},
                        upsert=True
                    )
                    actions_taken.append("🔗 Alerted Admin (New Link Request)")

            # 6. Manual Payment Check Escalation (if user paid without slip / asks to check bank manually)
            no_slip_phrases = (
                "slip ek ewanna widiyak na", "slip eka ewanna widiyak na", "slip na", "slip naha",
                "slip ekak na", "chek karal", "check karala", "check karanna", "bank eka check"
            )
            needs_manual = bool(
                not link_already_sent
                and not is_vip
                and (ai_result.get("needs_manual_check", False) or any(p in low_user for p in no_slip_phrases))
            )
            if needs_manual:
                last_manual_alert = user_doc.get("last_manual_check_alert")
                if last_manual_alert and last_manual_alert.tzinfo is None:
                    last_manual_alert = last_manual_alert.replace(tzinfo=timezone.utc)
                if not last_manual_alert or (now - last_manual_alert) > timedelta(minutes=10):
                    alert_card = (
                        f"⚠️ **Manual Payment Check Needed** • {user_link}\n"
                        f"├ 💬 User says they paid without a slip / asked to check bank\n"
                        f"└ 📝 Msg: `{combined_text[:120]}`"
                    )
                    alert_msg = await send_to_admin_inbox(
                        user_id,
                        alert_card,
                        buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
                        parse_mode="md"
                    )
                    await msg_map_col.insert_one({
                        "admin_msg_id": alert_msg.id,
                        "user_id": user_id,
                        "created_at": now
                    })
                    await users_col.update_one(
                        {"_id": user_id},
                        {"$set": {"last_manual_check_alert": now}},
                        upsert=True
                    )
                    actions_taken.append("⚠️ Alerted Admin (Manual Check)")

            if actions_taken:
                actions_str = ", ".join(actions_taken)
                if safe_reply:
                    log_text = (
                        f"🤖 **AI Auto-Reply** • {user_link}\n"
                        f"├ 💬 {safe_reply}\n"
                        f"└ ⚡ **Actions:** {actions_str}"
                    )
                else:
                    log_text = (
                        f"🤖 **AI Auto-Reply** • {user_link}\n"
                        f"└ ⚡ **Actions:** {actions_str}"
                    )
            else:
                log_text = (
                    f"🤖 **AI Auto-Reply** • {user_link}\n"
                    f"└ 💬 {safe_reply}"
                )

            log_msg = await send_to_admin_inbox(
                user_id,
                log_text,
                reply_to=last_fwd_id,
                parse_mode="md"
            )
            await msg_map_col.insert_one({
                "admin_msg_id": log_msg.id,
                "admin_msg_ids": [log_msg.id],
                "user_id": user_id,
                "user_msg_ids": ai_sent_user_msg_ids,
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


@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private or (ADMIN_GROUP_ID and e.chat_id == ADMIN_GROUP_ID)))
async def private_message_router(event):
    global admin_input_mode, media_collect_list
    sender = await event.get_sender()
    if not sender:
        return

    if getattr(sender, "bot", False):
        return

    if ADMIN_GROUP_ID and event.chat_id == ADMIN_GROUP_ID and sender.id != ADMIN_ID:
        return

    # ---- A. ADMIN PANEL INPUTS OR REPLYING TO A USER ----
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
                    if count >= 10:
                        await save_collected_media(mode)
                    elif count == 1 or not event.message.grouped_id:
                        await event.reply(
                            f"📥 Added ({count}/10). Send more or tap **✅ Done** when finished:",
                            buttons=MEDIA_COLLECT_BUTTONS,
                            parse_mode="md"
                        )
                else:
                    await event.reply(
                        "⚠️ Please send photo/video media, or tap **❌ Cancel**:",
                        buttons=CANCEL_INPUT_BUTTONS,
                        parse_mode="md"
                    )
                return

            if mode == "vip":
                if event.text:
                    await set_setting("vip_text", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ VIP Details updated!")
                else:
                    await event.reply("⚠️ Please send text for VIP Details:", buttons=CANCEL_INPUT_BUTTONS)
                return

            if mode == "bank":
                if event.text:
                    await set_setting("bank_text", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ People's Bank Details updated!")
                else:
                    await event.reply("⚠️ Please send text for People's Bank Details:", buttons=CANCEL_INPUT_BUTTONS)
                return

            if mode == "boc":
                if event.text:
                    await set_setting("boc_bank_text", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ BOC Bank Details updated!")
                else:
                    await event.reply("⚠️ Please send text for BOC Bank Details:", buttons=CANCEL_INPUT_BUTTONS)
                return

            if mode == "rules":
                if event.text:
                    await set_setting("ai_rules", event.text.strip())
                    admin_input_mode = None
                    await event.reply("✅ AI Rules updated!")
                else:
                    await event.reply("⚠️ Please send text for AI Rules:", buttons=CANCEL_INPUT_BUTTONS)
                return

            if mode == "broadcast":
                media = event.media if has_real_media(event) else None
                b_text = event.text.strip() if event.text else ""
                if not b_text and not media:
                    await event.reply("⚠️ Please send text or media to broadcast:", buttons=CANCEL_INPUT_BUTTONS)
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
                    sent_u_msg = await bot.send_file(
                        target_uid,
                        event.media,
                        caption=event.text or "",
                        parse_mode="md"
                    )
                    await append_chat_history(target_uid, "model", f"(Admin manually sent media: {event.text or 'photo/video'})")
                elif event.text:
                    sent_u_msg = await bot.send_message(
                        target_uid,
                        event.text,
                        parse_mode="md"
                    )
                    await append_chat_history(target_uid, "model", event.text)
                now_dt = datetime.now(timezone.utc)
                if sent_u_msg:
                    await msg_map_col.insert_one({
                        "admin_msg_id": event.id,
                        "admin_msg_ids": [event.id],
                        "user_id": target_uid,
                        "user_msg_ids": [sent_u_msg.id],
                        "created_at": now_dt
                    })
                await users_col.update_one(
                    {"_id": target_uid},
                    {"$set": {"last_admin_reply": now_dt}},
                    upsert=True
                )
            except Exception as e:
                await event.reply(f"{ADMIN_DELIVERY_FAILED} {e}")
        else:
            if event.chat_id == ADMIN_ID or event.is_reply:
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

    fwd_list = await forward_to_admin_inbox(user_id, event.message, sender=sender)
    fwd_admin_id = fwd_list[0].id if fwd_list else None

    if event.text:
        await append_chat_history(user_id, "user", event.text)

    if is_slip_file:
        await handle_slip_received(user_id, sender, user_doc, slip_msg=event.message, reply_event=event, fwd_admin_id=fwd_admin_id)
        return

    # VIP Members Auto-Reply Skip: existing VIP members' messages go silently to Admin Inbox with NO AI or auto-reply
    if await is_user_currently_vip(user_id):
        return

    now = datetime.now(timezone.utc)
    auto_pilot_on = await is_auto_pilot_enabled()
    last_admin_reply = user_doc.get("last_admin_reply")
    if last_admin_reply and last_admin_reply.tzinfo is None:
        last_admin_reply = last_admin_reply.replace(tzinfo=timezone.utc)

    admin_active_recently = bool(last_admin_reply and (now - last_admin_reply) < timedelta(minutes=15))

    if auto_pilot_on and GEMINI_API_KEY and event.text and not admin_active_recently:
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


# ---------------- 6. BACKGROUND WORKERS (SILENT DELETE & 24H REMINDER) ----------------
async def auto_delete_worker():
    while True:
        try:
            now = datetime.now(timezone.utc)
            cursor = del_queue_col.find({"delete_at": {"$lte": now}})
            async for task in cursor:
                chat_id = task["chat_id"]
                msg_ids = task["message_ids"]
                unlock_uid = task.get("unlock_bank_user_id")
                if unlock_uid:
                    for mid in msg_ids:
                        try:
                            await bot.edit_message(chat_id, mid, BANK_EXPIRED_NOTICE, parse_mode="md")
                        except Exception as e:
                            logger.warning(f"Bank expire edit failed for {chat_id}/{mid}, deleting instead: {e}")
                            try:
                                await bot.delete_messages(chat_id, [mid])
                            except Exception:
                                pass
                    await users_col.update_one(
                        {"_id": int(unlock_uid)},
                        {"$set": {"bank_msg_visible": False}, "$unset": {"last_req_pay_at": ""}}
                    )
                    logger.info(f"1h bank auto-expired (edited) for {unlock_uid} -> bank & req_pay locks auto-unlocked.")
                else:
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
                            await bot.send_message(user_id, PAYMENT_REMINDER_6H_TEXT, parse_mode="md")
                            await append_chat_history(user_id, "model", PAYMENT_REMINDER_6H_TEXT)
                            logger.info(f"Sent 6h payment reminder to {user_id}")

                            try:
                                target_entity = await bot.get_entity(user_id)
                                target_link = format_user_link(target_entity)
                            except Exception:
                                safe_name = (user_doc.get("name") or "User").replace("[", "").replace("]", "")
                                target_link = f"[{safe_name}](tg://user?id={user_id})"

                            admin_rem_msg = await send_to_admin_inbox(
                                user_id,
                                f"⏰ **6h Payment Reminder Sent** • {target_link}\n└ 💬 {PAYMENT_REMINDER_6H_TEXT}",
                                parse_mode="md"
                            )
                            await msg_map_col.insert_one({
                                "admin_msg_id": admin_rem_msg.id,
                                "user_id": user_id,
                                "created_at": now
                            })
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

        admin_cmds_list = [
            types.BotCommand(command="start", description="Open Main Menu"),
            types.BotCommand(command="del", description="Delete Replied Message from User Chat"),
            types.BotCommand(command="settings", description="Bot Control Panel"),
            types.BotCommand(command="sendbank", description="Send Bank Select Buttons"),
            types.BotCommand(command="sendsamples", description="Send Saved Samples"),
            types.BotCommand(command="sendlink", description="Send VIP Invite Link"),
            types.BotCommand(command="info", description="View User Info"),
            types.BotCommand(command="block", description="Block User"),
            types.BotCommand(command="unblock", description="Unblock User"),
            types.BotCommand(command="broadcast", description="Broadcast to Active Users"),
            types.BotCommand(command="vipbroadcast", description="Broadcast to VIP Members")
        ]
        admin_peer = await bot.get_input_entity(ADMIN_ID)
        await bot(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopePeer(peer=admin_peer),
            lang_code="",
            commands=admin_cmds_list
        ))
        if ADMIN_GROUP_ID:
            try:
                bot_api_cmds = [
                    {"command": c.command, "description": c.description}
                    for c in admin_cmds_list
                ]
                set_cmd_url = f"https://api.telegram.org/bot{BOT_TOKEN}/setMyCommands"
                async with ClientSession() as session:
                    async with session.post(
                        set_cmd_url,
                        json={
                            "commands": bot_api_cmds,
                            "scope": {
                                "type": "chat_member",
                                "chat_id": ADMIN_GROUP_ID,
                                "user_id": ADMIN_ID
                            }
                        },
                        timeout=15
                    ) as resp:
                        cmd_res = await resp.json()
                        if not cmd_res.get("ok"):
                            logger.warning(f"Bot API setMyCommands group warning: {cmd_res}")
            except Exception as ge:
                logger.warning(f"Group command menu warning: {ge}")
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
    await setup_bot_commands()
    await initial_vip_sync()
    asyncio.create_task(auto_delete_worker())
    asyncio.create_task(payment_reminder_worker())

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

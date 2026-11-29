import os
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
    FloodWaitError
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
PORT = int(os.environ.get("PORT", 10000))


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

# 4. Default VIP Details (Used if /setvip has not been run yet)
DEFAULT_VIP_TEXT = (
    "**VIP Membership**\n"
    "• Full access to all exclusive videos & photos\n"
    "• Daily new uploads without ads\n"
    "• Price: Rs. XXXX\n\n"
    "**VIP සාමාජිකත්වය**\n"
    "• සියලුම වීඩියෝ සහ ෆොටෝ සඳහා පූර්ණ ප්‍රවේශය\n"
    "• දිනපතා අලුත් වීඩියෝ ඇතුළත් කෙරේ\n"
    "• මිල: රු. XXXX"
)

# 5. Default Bank Details (Used if /setbank has not been run yet)
DEFAULT_BANK_TEXT = (
    "**Payment Details**\n"
    "Bank: XXXX\n"
    "Acc No: XXXXXXXX\n"
    "Name: XXXX"
)

# 6. Text appended below Bank Details when sent to user
BANK_SLIP_INSTRUCTION = "Payment එක කරලා slip එක (Photo/PDF) එවන්න. ⭕"

# 7. Payment Proofs Section Texts
PROOFS_FOOTER_TEXT = "මෙතන Proofs ටිකයි තියෙන්නෙ...\nවැඩි විස්තර දැනගන්න msg එකක් දාන්න..💌 "
NO_PROOFS_ALERT_TEXT = "No payment proofs available right now."

# 8. User Auto-Replies & Confirmations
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

VIP_LINK_CONFIRMED_TEXT = "**Payment confirmed!** 💵"
PAYMENT_REMINDER_24H_TEXT = "Payment එක කරනවද.. 👀"

# 9. Admin Notifications & Warnings (Short English)
ADMIN_NEW_REQ_HEADER = "🔔 **New Payment Request**\n👤 User:"
ADMIN_SLIP_HEADER = "🧾 **Payment Slip —**"
ADMIN_BANK_SENT_TEXT = "✅ Bank Details sent to"
ADMIN_IGNORED_TEXT = "❌ Ignored request from"
ADMIN_VIP_SENT_TEXT = "✅ VIP Link sent to"
ADMIN_USER_BLOCKED_TEXT = "🚫 User blocked:"
ADMIN_USER_UNBLOCKED_TEXT = "✅ User unblocked:"

ADMIN_NO_REPLY_WARNING = "⚠️ Message not sent! Please reply to a user's message to send."
ADMIN_REPLY_CMD_WARNING = "⚠️ Please reply to a user's message first."
ADMIN_USER_NOT_FOUND = "⚠️ User not found. Reply directly to a user's message."
ADMIN_DELIVERY_FAILED = "⚠️ Could not deliver message:"
ADMIN_LINK_ERROR = "⚠️ Error creating VIP link:"

# 10. Admin Setup & Broadcast Texts (Short English)
SETVIP_USAGE_TEXT = "⚠️ Reply to a message with `/setvip` or type `/setvip Your text`"
SETVIP_SUCCESS_TEXT = "✅ VIP Details updated!"
SETBANK_USAGE_TEXT = "⚠️ Reply to a message with `/setbank` or type `/setbank Your details`"
SETBANK_SUCCESS_TEXT = "✅ Bank Details updated!"
SETPROOFS_PROMPT_TEXT = "📸 Send up to 10 payment proof photos now (or `/cancel` to abort)."
SETPROOFS_SAVED_TEXT = "✅ Payment proof images saved!"
VIP_BROADCAST_USAGE_TEXT = "⚠️ Reply to a message/media with `/vipbroadcast` or type `/vipbroadcast Your text`"
VIP_BROADCAST_START_TEXT = "⏳ Sending broadcast to VIP members..."
USER_BROADCAST_USAGE_TEXT = "⚠️ Reply to a message/media with `/broadcast` or type `/broadcast Your text`"
USER_BROADCAST_START_TEXT = "⏳ Sending broadcast to active users..."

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

# Buffers & State
db_album_buffer = {}
db_album_tasks = {}

user_album_buffer = {}
user_album_tasks = {}

admin_album_buffer = {}
admin_album_tasks = {}

awaiting_proofs = False
proof_collect_list = []
proof_collect_task = None

spam_tracker = {}


# ---------------- DATABASE INDEXES ----------------
async def setup_indexes():
    try:
        await msg_map_col.create_index("admin_msg_id", sparse=True)
        await msg_map_col.create_index("admin_reply_id", sparse=True)
        await msg_map_col.create_index([("user_id", 1), ("user_msg_id", 1)], sparse=True)
        await msg_map_col.create_index("created_at", expireAfterSeconds=5184000)

        await users_col.create_index([("started_bot", 1), ("is_vip", 1), ("is_blocked", 1)])
        await del_queue_col.create_index("delete_at")
        await reminder_col.create_index([("remind_at", 1), ("sent", 1)])

        logger.info("MongoDB indexes configured successfully.")
    except Exception as e:
        logger.warning(f"Index setup warning: {e}")


# ---------------- ENABLE REACTION UPDATES ON TELEGRAM SERVER ----------------
async def enable_reaction_updates():
    """Registers allowed_updates including message_reaction so Telegram pushes reaction events."""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/deleteWebhook"
        payload = {"drop_pending_updates": False}
        async with ClientSession() as session:
            await session.post(url, json=payload)
            get_url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
            await session.post(get_url, json={
                "timeout": 0,
                "limit": 1,
                "allowed_updates": [
                    "message",
                    "edited_message",
                    "channel_post",
                    "edited_channel_post",
                    "message_reaction",
                    "message_reaction_count",
                    "callback_query",
                    "chat_member",
                    "my_chat_member"
                ]
            })
        logger.info("Reaction updates registered with Telegram API.")
    except Exception as e:
        logger.warning(f"Reaction registration warning: {e}")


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


async def schedule_delete(chat_id: int, message_ids: list, hours: int):
    delete_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    await del_queue_col.insert_one({
        "chat_id": chat_id,
        "message_ids": message_ids,
        "delete_at": delete_at
    })


async def schedule_payment_reminder(user_id: int, hours: int = 24):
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


async def send_bank_details_to_user(target_id: int):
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
        {"$set": {"awaiting_slip": True, "slip_confirmed": False}},
        upsert=True
    )


async def send_vip_invite_to_user(target_id: int, admin_ref_msg_id: int = None):
    target_entity = await bot.get_entity(target_id)
    target_link = format_user_link(target_entity)

    raw_name = " ".join(
        filter(None, [getattr(target_entity, "first_name", ""), getattr(target_entity, "last_name", "")])
    ).strip()
    link_title = (raw_name or f"User_{target_id}")[:32]

    expire_ts = int((datetime.now(timezone.utc) + timedelta(hours=24)).timestamp())
    invite = await bot(functions.messages.ExportChatInviteRequest(
        peer=VIP_CHANNEL_ID,
        expire_date=expire_ts,
        usage_limit=1,
        title=link_title
    ))
    invite_link = invite.link

    sent_link_msg = await bot.send_message(
        target_id,
        f"{VIP_LINK_CONFIRMED_TEXT}\n{invite_link}",
        link_preview=False
    )
    await cancel_payment_reminder(target_id)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"awaiting_slip": False, "vip_link_sent": True}},
        upsert=True
    )
    if admin_ref_msg_id:
        await msg_map_col.insert_one({
            "admin_reply_id": admin_ref_msg_id,
            "user_id": target_id,
            "user_msg_id": sent_link_msg.id,
            "created_at": datetime.now(timezone.utc)
        })
    return target_link


async def delete_proof_album_ids(user_id: int, ids_part: str):
    if not ids_part:
        return
    try:
        album_ids = [int(x) for x in ids_part.split(",") if x.isdigit()]
        if album_ids:
            await bot.delete_messages(user_id, album_ids)
    except Exception as e:
        logger.warning(f"Could not delete proof album messages: {e}")


async def send_payment_proofs_to_user(user_id: int, alert_event=None):
    proof_ids = await get_setting("proof_msg_ids", [])
    if not proof_ids:
        if alert_event:
            await alert_event.answer(NO_PROOFS_ALERT_TEXT, alert=True)
        else:
            await bot.send_message(user_id, NO_PROOFS_ALERT_TEXT)
        return

    if alert_event:
        await alert_event.answer()

    try:
        proof_msgs = await bot.get_messages(ADMIN_ID, ids=proof_ids)
        valid_msgs = [m for m in proof_msgs if has_real_media(m)]
        if not valid_msgs:
            await bot.send_message(user_id, NO_PROOFS_ALERT_TEXT)
            return

        sent_ids = []
        photo_msgs = [m for m in valid_msgs if getattr(m, "photo", None)]

        if len(valid_msgs) == 1 or len(photo_msgs) != len(valid_msgs):
            for m in valid_msgs:
                sent_msg = await bot.send_file(
                    user_id,
                    m.media,
                    noforwards=True
                )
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

        if alert_event:
            try:
                await alert_event.delete()
            except Exception:
                pass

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

        all_to_delete = sent_ids + [footer_msg.id]
        await schedule_delete(user_id, all_to_delete, hours=3)
    except Exception as e:
        logger.error(f"Error sending payment proofs: {e}")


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
                {"$set": {"is_vip": True, "awaiting_slip": False, "vip_link_sent": False}},
                upsert=True
            )
            logger.info(f"User {user_id} joined VIP Channel -> is_vip=True.")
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


# ---------------- 3. ADMIN COMMANDS ----------------
async def finalize_proof_save():
    global awaiting_proofs, proof_collect_list, proof_collect_task
    await asyncio.sleep(2.5)
    awaiting_proofs = False
    proof_collect_task = None

    if not proof_collect_list:
        return

    proof_collect_list.sort(key=lambda m: m.id)
    selected_msgs = proof_collect_list[:10]
    msg_ids = [m.id for m in selected_msgs]
    proof_collect_list = []

    await set_setting("proof_msg_ids", msg_ids)
    await bot.send_message(ADMIN_ID, f"{SETPROOFS_SAVED_TEXT} ({len(msg_ids)})")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/cancel$"))
async def cmd_cancel(event):
    global awaiting_proofs, proof_collect_list, proof_collect_task
    if awaiting_proofs:
        awaiting_proofs = False
        proof_collect_list = []
        if proof_collect_task:
            proof_collect_task.cancel()
            proof_collect_task = None
        await event.reply("✅ Cancelled proof collection mode.")
    else:
        await event.reply("ℹ️ Nothing active to cancel.")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setvip(?:\s+([\s\S]+))?$"))
async def cmd_setvip(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply(SETVIP_USAGE_TEXT)
        return

    await set_setting("vip_text", text.strip())
    await event.reply(SETVIP_SUCCESS_TEXT)


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setbank(?:\s+([\s\S]+))?$"))
async def cmd_setbank(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply(SETBANK_USAGE_TEXT)
        return

    await set_setting("bank_text", text.strip())
    await event.reply(SETBANK_SUCCESS_TEXT)


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setproofs$"))
async def cmd_setproofs(event):
    global awaiting_proofs, proof_collect_list, proof_collect_task
    if proof_collect_task:
        proof_collect_task.cancel()
        proof_collect_task = None

    proof_collect_list = []
    awaiting_proofs = True
    await event.reply(SETPROOFS_PROMPT_TEXT)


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
        await send_bank_details_to_user(target_id)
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
        target_link = await send_vip_invite_to_user(target_id, admin_ref_msg_id=event.message.id)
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
        {"$set": {"is_blocked": True, "awaiting_slip": False}},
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
    vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
    bank_text = await get_setting("bank_text", DEFAULT_BANK_TEXT)
    proof_ids = await get_setting("proof_msg_ids", [])

    active_users_count = await users_col.count_documents({
        "started_bot": True,
        "is_blocked": {"$ne": True}
    })
    vip_count = await users_col.count_documents({"is_vip": True})
    blocked_count = await users_col.count_documents({"is_blocked": True})

    summary = (
        f"⚙️ **Current Bot Settings**\n\n"
        f"💎 **VIP Details:**\n{vip_text}\n\n"
        f"🏦 **Bank Details:**\n{bank_text}\n\n"
        f"🖼 **Saved Proof Images:** {len(proof_ids)}\n"
        f"🤖 **Active Users:** {active_users_count}\n"
        f"👑 **VIP Members:** {vip_count}\n"
        f"🚫 **Blocked Users:** {blocked_count}"
    )
    await event.reply(summary, parse_mode="md")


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
        await event.reply(USER_BROADCAST_USAGE_TEXT)
        return

    status_msg = await event.reply(USER_BROADCAST_START_TEXT)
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
        await event.reply(VIP_BROADCAST_USAGE_TEXT)
        return

    status_msg = await event.reply(VIP_BROADCAST_START_TEXT)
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

        await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]], parse_mode="md")

        user_link = format_user_link(sender)
        admin_notif = f"{ADMIN_NEW_REQ_HEADER} {user_link}"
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

    # ---- ADMIN APPROVAL BUTTONS ----
    elif data.startswith("approve_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            await send_bank_details_to_user(target_id)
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
            target_link = await send_vip_invite_to_user(target_id, admin_ref_msg_id=event.message_id)
            await event.edit(f"{ADMIN_VIP_SENT_TEXT} {target_link}", parse_mode="md")
        except Exception as e:
            logger.error(f"Error creating/sending VIP link: {e}")
            await event.answer(f"{ADMIN_LINK_ERROR} {e}", alert=True)


# ---------------- 5. LIVEGRAM MESSAGE, ALBUM, EDIT/DELETE & REACTION SYNC ----------------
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
            sent_list = await bot.send_file(
                target_uid,
                files,
                caption=captions,
                parse_mode="md"
            )
            if not isinstance(sent_list, list):
                sent_list = [sent_list]

            now = datetime.now(timezone.utc)
            docs = []
            for admin_m, user_m in zip(messages, sent_list):
                docs.append({
                    "admin_reply_id": admin_m.id,
                    "user_id": target_uid,
                    "user_msg_id": user_m.id,
                    "created_at": now
                })
            if docs:
                await msg_map_col.insert_many(docs)
    except Exception as e:
        await bot.send_message(ADMIN_ID, f"{ADMIN_DELIVERY_FAILED} {e}")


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
        docs = []
        for orig_m, fwd_m in zip(messages, fwd_list):
            if fwd_m:
                docs.append({
                    "admin_msg_id": fwd_m.id,
                    "user_id": user_id,
                    "user_msg_id": orig_m.id,
                    "created_at": now
                })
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
        docs = []
        for orig_m, sent_m in zip(messages, sent_list):
            docs.append({
                "admin_msg_id": sent_m.id,
                "user_id": user_id,
                "user_msg_id": orig_m.id,
                "created_at": now
            })
        if docs:
            await msg_map_col.insert_many(docs)

    has_slip = any(
        m.photo or (m.document and "pdf" in (getattr(m.document, "mime_type", "") or "").lower())
        for m in messages
    )
    if awaiting_slip and has_slip:
        await cancel_payment_reminder(user_id)
        user_link = format_user_link(sender)
        slip_action = await bot.send_message(
            ADMIN_ID,
            f"{ADMIN_SLIP_HEADER} {user_link}",
            buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
            parse_mode="md"
        )
        await msg_map_col.insert_one({
            "admin_msg_id": slip_action.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })
        if not user_doc.get("slip_confirmed", False):
            await bot.send_message(user_id, SLIP_RECEIVED_AUTO_REPLY, parse_mode="md")
            await users_col.update_one({"_id": user_id}, {"$set": {"slip_confirmed": True}}, upsert=True)
        return

    now = datetime.now(timezone.utc)
    last_reply = user_doc.get("last_auto_reply")
    if last_reply and last_reply.tzinfo is None:
        last_reply = last_reply.replace(tzinfo=timezone.utc)

    if not last_reply or (now - last_reply) > timedelta(hours=12):
        await bot.send_message(user_id, FIRST_MSG_AUTO_REPLY, parse_mode="md")
        await users_col.update_one({"_id": user_id}, {"$set": {"last_auto_reply": now}}, upsert=True)


@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def private_message_router(event):
    global awaiting_proofs, proof_collect_list, proof_collect_task
    sender = await event.get_sender()
    if not sender:
        return

    # ---- A. ADMIN SENDING PROOFS OR REPLYING TO A USER ----
    if sender.id == ADMIN_ID:
        if event.text and event.text.startswith("/"):
            return

        if awaiting_proofs and has_real_media(event) and not event.is_reply:
            proof_collect_list.append(event.message)
            if proof_collect_task:
                proof_collect_task.cancel()
            proof_collect_task = asyncio.create_task(finalize_proof_save())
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
                        sent_to_user = None
                        if has_real_media(event):
                            sent_to_user = await bot.send_file(
                                target_uid,
                                event.media,
                                caption=event.text or "",
                                parse_mode="md"
                            )
                        elif event.text:
                            sent_to_user = await bot.send_message(
                                target_uid,
                                event.text,
                                parse_mode="md"
                            )

                        if sent_to_user:
                            await msg_map_col.insert_one({
                                "admin_reply_id": event.message.id,
                                "user_id": target_uid,
                                "user_msg_id": sent_to_user.id,
                                "created_at": datetime.now(timezone.utc)
                            })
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

    reply_to_admin_id = None
    if event.is_reply and event.message.reply_to_msg_id:
        ref_map = await msg_map_col.find_one({
            "user_id": user_id,
            "user_msg_id": event.message.reply_to_msg_id
        })
        if ref_map:
            reply_to_admin_id = ref_map.get("admin_reply_id") or ref_map.get("admin_msg_id")

    try:
        if reply_to_admin_id:
            user_link = format_user_link(sender)
            if has_real_media(event):
                sent_ref = await bot.send_file(
                    ADMIN_ID,
                    event.media,
                    caption=f"↩️ **{user_link}:**\n{event.text or ''}".strip(),
                    reply_to=reply_to_admin_id,
                    parse_mode="md"
                )
            else:
                sent_ref = await bot.send_message(
                    ADMIN_ID,
                    f"↩️ **{user_link}:**\n{event.text or ''}".strip(),
                    reply_to=reply_to_admin_id,
                    parse_mode="md"
                )
            await msg_map_col.insert_one({
                "admin_msg_id": sent_ref.id,
                "user_id": user_id,
                "user_msg_id": event.message.id,
                "created_at": datetime.now(timezone.utc)
            })
        else:
            fwd_msg = await bot.forward_messages(ADMIN_ID, event.message)
            if isinstance(fwd_msg, list):
                fwd_msg = fwd_msg[0]

            await msg_map_col.insert_one({
                "admin_msg_id": fwd_msg.id,
                "user_id": user_id,
                "user_msg_id": event.message.id,
                "created_at": datetime.now(timezone.utc)
            })
    except Exception:
        user_link = format_user_link(sender)
        if has_real_media(event):
            sent_fallback = await bot.send_file(
                ADMIN_ID,
                event.media,
                caption=f"📩 **From {user_link}**\n{event.text or ''}",
                reply_to=reply_to_admin_id,
                parse_mode="md"
            )
        else:
            sent_fallback = await bot.send_message(
                ADMIN_ID,
                f"📩 **From {user_link}:**\n{event.text or ''}",
                reply_to=reply_to_admin_id,
                parse_mode="md"
            )
        await msg_map_col.insert_one({
            "admin_msg_id": sent_fallback.id,
            "user_id": user_id,
            "user_msg_id": event.message.id,
            "created_at": datetime.now(timezone.utc)
        })

    if is_slip_file:
        await cancel_payment_reminder(user_id)
        user_link = format_user_link(sender)
        slip_action = await bot.send_message(
            ADMIN_ID,
            f"{ADMIN_SLIP_HEADER} {user_link}",
            buttons=[[Button.inline(BTN_ADMIN_SEND_VIP, f"send_vip_{user_id}".encode())]],
            parse_mode="md"
        )
        await msg_map_col.insert_one({
            "admin_msg_id": slip_action.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })

        if not user_doc.get("slip_confirmed", False):
            await event.respond(SLIP_RECEIVED_AUTO_REPLY, parse_mode="md")
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"slip_confirmed": True}},
                upsert=True
            )
        return

    now = datetime.now(timezone.utc)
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


# ---- TWO-WAY EDIT SYNC ----
@bot.on(events.MessageEdited(incoming=True, func=lambda e: e.is_private))
async def two_way_edit_sync_handler(event):
    sender = await event.get_sender()
    if not sender:
        return

    if sender.id == ADMIN_ID:
        mapping = await msg_map_col.find_one({"admin_reply_id": event.message.id})
        if not mapping:
            return
        try:
            await bot.edit_message(
                mapping["user_id"],
                mapping["user_msg_id"],
                event.text or "",
                parse_mode="md"
            )
        except Exception as e:
            logger.warning(f"Could not sync admin edit to user: {e}")
        return

    user_id = sender.id
    mapping = await msg_map_col.find_one({
        "user_id": user_id,
        "user_msg_id": event.message.id,
        "admin_msg_id": {"$exists": True}
    })
    if not mapping:
        return

    user_link = format_user_link(sender)
    edited_text = f"✏️ **Edited by {user_link}:**\n{event.text or '[Media]'}"
    try:
        await bot.edit_message(ADMIN_ID, mapping["admin_msg_id"], edited_text, parse_mode="md")
    except Exception:
        try:
            sent_edit = await bot.send_message(
                ADMIN_ID,
                edited_text,
                reply_to=mapping["admin_msg_id"],
                parse_mode="md"
            )
            await msg_map_col.insert_one({
                "admin_msg_id": sent_edit.id,
                "user_id": user_id,
                "user_msg_id": event.message.id,
                "created_at": datetime.now(timezone.utc)
            })
        except Exception as e:
            logger.warning(f"Could not sync user edit to admin: {e}")


# ---- ADMIN DELETE SYNC ("Delete for me" deletes for user too) ----
@bot.on(events.MessageDeleted(chats=ADMIN_ID))
async def admin_reply_deleted_handler(event):
    if not event.deleted_ids:
        return
    cursor = msg_map_col.find({"admin_reply_id": {"$in": event.deleted_ids}})
    async for mapping in cursor:
        try:
            await bot.delete_messages(mapping["user_id"], [mapping["user_msg_id"]])
        except Exception as e:
            logger.warning(f"Could not sync deleted message to user: {e}")
        await msg_map_col.delete_one({"_id": mapping["_id"]})


# ---- TWO-WAY REACTION SYNC ----
@bot.on(events.Raw(types.UpdateBotMessageReaction))
async def two_way_reaction_sync_handler(event):
    try:
        peer = event.peer
        if not isinstance(peer, types.PeerUser):
            return

        chat_uid = peer.user_id
        msg_id = event.msg_id

        reactions = []
        for r in event.new_reaction:
            if isinstance(r, types.ReactionEmoji):
                reactions.append(types.ReactionEmoji(emoticon=r.emoticon))

        if chat_uid == ADMIN_ID:
            mapping = await msg_map_col.find_one({"admin_msg_id": msg_id})
            if mapping and mapping.get("user_msg_id"):
                await bot(functions.messages.SendReactionRequest(
                    peer=mapping["user_id"],
                    msg_id=mapping["user_msg_id"],
                    reaction=reactions
                ))
        else:
            mapping = await msg_map_col.find_one({
                "user_id": chat_uid,
                "user_msg_id": msg_id
            })
            if mapping:
                target_admin_msg = mapping.get("admin_reply_id") or mapping.get("admin_msg_id")
                if target_admin_msg:
                    await bot(functions.messages.SendReactionRequest(
                        peer=ADMIN_ID,
                        msg_id=target_admin_msg,
                        reaction=reactions
                    ))
    except Exception as e:
        logger.debug(f"Reaction sync skipped: {e}")


# ---------------- 6. BACKGROUND WORKERS (SILENT DELETE & 24H REMINDER) ----------------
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
            cursor = reminder_col.find({"remind_at": {"$lte": now}, "sent": False})
            async for task in cursor:
                user_id = task["_id"]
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
                types.BotCommand(command="sendbank", description="Send Bank Details (Reply)"),
                types.BotCommand(command="sendlink", description="Send VIP Invite Link (Reply)"),
                types.BotCommand(command="info", description="View User Info (Reply)"),
                types.BotCommand(command="settings", description="View Settings & Stats"),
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
    await enable_reaction_updates()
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

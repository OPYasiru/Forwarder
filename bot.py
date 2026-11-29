import os
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from aiohttp import web
from motor.motor_asyncio import AsyncIOMotorClient
from telethon import TelegramClient, events, Button, functions, types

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

# 2. Main Menu & Navigation Button Labels
BTN_VIP_DETAILS = "💎 VIP Details"
BTN_PAYMENT_PROOFS = "✅ Payment Proofs"
BTN_REQUEST_BANK = "💳 Request Bank Details"
BTN_BACK = "🔙 Back"

# 3. Default VIP Details (Used if /setvip has not been run yet)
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

# 4. Default Bank Details (Used if /setbank has not been run yet)
DEFAULT_BANK_TEXT = (
    "**Payment Details**\n"
    "Bank: XXXX\n"
    "Acc No: XXXXXXXX\n"
    "Name: XXXX"
)

# 5. Text appended below Bank Details when sent to user
BANK_SLIP_INSTRUCTION = "**Payment එක කරලා slip එක (Photo/PDF) එවන්න.**"

# 6. Message shown under Payment Proofs Album
PROOFS_FOOTER_TEXT = "**මෙතන Proofs ටිකයි තියෙන්නෙ වැඩි විස්තර දැනගන්න msg එකක් දාන්න**"
NO_PROOFS_ALERT_TEXT = "No payment proofs available right now."

# 7. Reply shown after user clicks 'Request Bank Details'
REQUEST_SENT_TEXT = (
    "**Request sent!** 📩\n"
    "**Admin විසින් ඉක්මනින් Payment විස්තර එවනු ඇත.**"
)

# 8. Auto-reply when user sends their first normal message
FIRST_MSG_AUTO_REPLY = (
    "**Message received!** 🙋\n"
    "**Admin ඉක්මනින්ම ඔයාව සම්බන්ධ කරගනීවි.**"
)

# 9. Auto-reply when user sends a Payment Slip (Photo or PDF)
SLIP_RECEIVED_AUTO_REPLY = (
    "**Slip received!** ✅\n"
    "**Check කරපු ගමන් VIP link එක එවන්නම්."
)

# 10. Message sent along with the 1-use VIP Invite Link
VIP_LINK_CONFIRMED_TEXT = "**Payment confirmed!** 💵"

# 11. 24-Hour Auto-Reminder if slip is not sent after receiving Bank Details
PAYMENT_REMINDER_24H_TEXT = "Payment එක කරනවද.. 👀"

# ==============================================================================


# ---------------- MONGODB SETUP ----------------
mongo_client = AsyncIOMotorClient(MONGO_URI)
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

# Album buffer for DB -> VIP auto-forwarding
album_buffer = {}
album_tasks = {}

# State & buffer for /setproofs
awaiting_proofs = False
proof_collect_list = []
proof_collect_task = None


# ---------------- HELPER FUNCTIONS ----------------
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


async def send_vip_invite_to_user(target_id: int):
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

    await bot.send_message(
        target_id,
        f"{VIP_LINK_CONFIRMED_TEXT}\n{invite_link}",
        link_preview=False
    )
    await cancel_payment_reminder(target_id)
    await users_col.update_one(
        {"_id": target_id},
        {"$set": {"awaiting_slip": False, "is_vip": True}},
        upsert=True
    )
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


# ---------------- 1. DB -> VIP AUTO-FORWARDER (NO FORWARD TAG) ----------------
async def process_db_album(grouped_id):
    await asyncio.sleep(2.5)
    messages = album_buffer.pop(grouped_id, [])
    album_tasks.pop(grouped_id, None)
    if not messages:
        return

    messages.sort(key=lambda m: m.id)
    try:
        files = [m.media for m in messages if m.media]
        captions = [m.text or "" for m in messages if m.media]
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
        album_buffer.setdefault(gid, []).append(msg)
        if gid in album_tasks:
            album_tasks[gid].cancel()
        album_tasks[gid] = asyncio.create_task(process_db_album(gid))
        return

    try:
        if msg.media:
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
                {"$set": {"is_vip": True, "awaiting_slip": False}},
                upsert=True
            )
            logger.info(f"User {user_id} marked as VIP.")
        elif event.user_left or event.user_kicked:
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"is_vip": False}},
                upsert=True
            )
            logger.info(f"User {user_id} removed from VIP.")
    except Exception as e:
        logger.error(f"ChatAction sync error: {e}")


async def initial_vip_sync():
    try:
        count = 0
        async for member in bot.iter_participants(VIP_CHANNEL_ID):
            if not member.bot and member.id != ADMIN_ID:
                await users_col.update_one(
                    {"_id": member.id},
                    {"$set": {"is_vip": True}},
                    upsert=True
                )
                count += 1
        logger.info(f"Initial VIP sync complete: {count} members synced.")
    except Exception as e:
        logger.warning(f"Initial VIP sync skipped/warning: {e}")


# ---------------- 3. ADMIN COMMANDS ----------------
async def finalize_proof_save():
    global awaiting_proofs, proof_collect_list, proof_collect_task
    await asyncio.sleep(3.0)
    awaiting_proofs = False
    proof_collect_task = None

    if not proof_collect_list:
        return

    proof_collect_list.sort(key=lambda m: m.id)
    selected_msgs = proof_collect_list[:10]
    msg_ids = [m.id for m in selected_msgs]
    proof_collect_list = []

    await set_setting("proof_msg_ids", msg_ids)
    await bot.send_message(ADMIN_ID, f"✅ Saved {len(msg_ids)} payment proof images!")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setvip(?:\s+([\s\S]+))?$"))
async def cmd_setvip(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply("Reply to a message with `/setvip` or send `/setvip Your VIP text`")
        return

    await set_setting("vip_text", text.strip())
    await event.reply("✅ VIP Details updated successfully!")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setbank(?:\s+([\s\S]+))?$"))
async def cmd_setbank(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply("Reply to a message with `/setbank` or send `/setbank Your bank details`")
        return

    await set_setting("bank_text", text.strip())
    await event.reply("✅ Bank Details updated successfully!")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/setproofs$"))
async def cmd_setproofs(event):
    global awaiting_proofs, proof_collect_list, proof_collect_task
    if proof_collect_task:
        proof_collect_task.cancel()
        proof_collect_task = None

    proof_collect_list = []
    awaiting_proofs = True
    await event.reply("📸 දැන් Payment Proof photos ටික (උපරිම 10ක්) chat එකට එවන්න.")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/sendbank$"))
async def cmd_sendbank(event):
    if not event.is_reply:
        await event.reply("⚠️ User ගේ message එකකට Reply කරලා `/sendbank` යවන්න.")
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply("⚠️ User හඳුනාගත නොහැක. User එවපු message එකකට reply කරන්න.")
        return

    target_id = mapping["user_id"]
    try:
        await send_bank_details_to_user(target_id)
        target_entity = await bot.get_entity(target_id)
        target_link = format_user_link(target_entity)
        await event.reply(f"✅ Bank Details Sent to {target_link}", parse_mode="md")
    except Exception as e:
        await event.reply(f"⚠️ Failed to send bank details: {e}")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/sendlink$"))
async def cmd_sendlink(event):
    if not event.is_reply:
        await event.reply("⚠️ User ගේ message එකකට Reply කරලා `/sendlink` යවන්න.")
        return

    replied = await event.get_reply_message()
    mapping = await msg_map_col.find_one({"admin_msg_id": replied.id}) if replied else None
    if not mapping:
        await event.reply("⚠️ User හඳුනාගත නොහැක. User එවපු message එකකට reply කරන්න.")
        return

    target_id = mapping["user_id"]
    try:
        target_link = await send_vip_invite_to_user(target_id)
        await event.reply(f"✅ VIP Link Sent to {target_link}", parse_mode="md")
    except Exception as e:
        await event.reply(f"⚠️ Error creating/sending VIP link: {e}")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/settings$"))
async def cmd_settings(event):
    vip_text = await get_setting("vip_text", DEFAULT_VIP_TEXT)
    bank_text = await get_setting("bank_text", DEFAULT_BANK_TEXT)
    proof_ids = await get_setting("proof_msg_ids", [])
    vip_count = await users_col.count_documents({"is_vip": True})

    summary = (
        f"⚙️ **Current Bot Settings**\n\n"
        f"💎 **VIP Details:**\n{vip_text}\n\n"
        f"🏦 **Bank Details:**\n{bank_text}\n\n"
        f"🖼 **Saved Proof Images:** {len(proof_ids)}\n"
        f"👥 **Tracked VIP Members:** {vip_count}"
    )
    await event.reply(summary, parse_mode="md")


@bot.on(events.NewMessage(from_users=ADMIN_ID, pattern=r"^/vipbroadcast(?:\s+([\s\S]+))?$"))
async def cmd_vipbroadcast(event):
    text = event.pattern_match.group(1)
    if not text and event.is_reply:
        reply_msg = await event.get_reply_message()
        text = reply_msg.text if reply_msg else None

    if not text:
        await event.reply("Usage: `/vipbroadcast Your message or new VIP link`")
        return

    status_msg = await event.reply("⏳ Sending broadcast to VIP members...")
    sent = 0
    failed = 0

    async for user_doc in users_col.find({"is_vip": True}):
        uid = user_doc["_id"]
        try:
            await bot.send_message(uid, text.strip(), parse_mode="md")
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    await status_msg.edit(f"✅ **VIP Broadcast Complete**\n• Sent: {sent}\n• Failed/Blocked: {failed}")


# ---------------- 4. USER /start & INLINE BUTTON CALLBACKS ----------------
@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
async def start_command_check(event):
    if not event.text or event.text.strip().split()[0] != "/start":
        return

    sender = await event.get_sender()
    if sender and sender.id != ADMIN_ID:
        await users_col.update_one(
            {"_id": sender.id},
            {"$set": {"name": getattr(sender, "first_name", "User")}},
            upsert=True
        )

    await event.respond(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")
    raise events.StopPropagation


@bot.on(events.CallbackQuery)
async def callback_handler(event):
    data = event.data.decode("utf-8")
    user_id = event.sender_id
    sender = await event.get_sender()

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
        proof_ids = await get_setting("proof_msg_ids", [])
        if not proof_ids:
            await event.answer(NO_PROOFS_ALERT_TEXT, alert=True)
            return

        await event.answer()
        try:
            proof_msgs = await bot.get_messages(ADMIN_ID, ids=proof_ids)
            valid_msgs = [m for m in proof_msgs if m and m.media]
            if not valid_msgs:
                await bot.send_message(user_id, NO_PROOFS_ALERT_TEXT)
                return

            sent_ids = []
            if len(valid_msgs) == 1:
                sent_msg = await bot.send_file(
                    user_id,
                    valid_msgs[0].media,
                    noforwards=True
                )
                sent_ids = [sent_msg.id]
            else:
                multi_media = []
                for m in valid_msgs:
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

            try:
                await event.delete()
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

    elif data.startswith("back_proofs_"):
        ids_part = data.replace("back_proofs_", "", 1)
        await delete_proof_album_ids(user_id, ids_part)
        await event.edit(WELCOME_TEXT, buttons=MAIN_BUTTONS, parse_mode="md")

    elif data == "req_pay" or data.startswith("req_pay_proofs_"):
        if data.startswith("req_pay_proofs_"):
            ids_part = data.replace("req_pay_proofs_", "", 1)
            await delete_proof_album_ids(user_id, ids_part)

        await event.edit(REQUEST_SENT_TEXT, buttons=[[Button.inline(BTN_BACK, b"main_menu")]])

        user_link = format_user_link(sender)
        admin_notif = f"🔔 **New Payment Request**\n👤 User: {user_link}"
        admin_btns = [
            [
                Button.inline("✅ Send Payment Details", f"approve_pay_{user_id}".encode()),
                Button.inline("❌ Ignore", f"ignore_pay_{user_id}".encode())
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
            await event.edit(f"✅ Payment Details Sent to {target_link}", parse_mode="md")
        except Exception as e:
            await event.answer(f"Failed to send: {e}", alert=True)

    elif data.startswith("ignore_pay_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            target_entity = await bot.get_entity(target_id)
            target_link = format_user_link(target_entity)
        except Exception:
            target_link = "User"
        await event.edit(f"❌ Ignored request from {target_link}", parse_mode="md")

    elif data.startswith("send_vip_") and user_id == ADMIN_ID:
        target_id = int(data.split("_")[-1])
        try:
            target_link = await send_vip_invite_to_user(target_id)
            await event.edit(f"✅ VIP Link Sent to {target_link}", parse_mode="md")
        except Exception as e:
            logger.error(f"Error creating/sending VIP link: {e}")
            await event.answer(f"Error creating invite link: {e}", alert=True)


# ---------------- 5. LIVEGRAM DIRECT MESSAGE & SLIP ROUTING ----------------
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

        if awaiting_proofs and event.media and not event.is_reply:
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
                    try:
                        if event.media:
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
                    except Exception as e:
                        await event.reply(f"⚠️ Could not deliver reply: {e}")
        return

    # ---- B. USER SENDING MESSAGE / SLIP TO BOT ----
    user_id = sender.id
    user_doc = await users_col.find_one({"_id": user_id}) or {}
    awaiting_slip = user_doc.get("awaiting_slip", False)

    is_pdf = False
    if event.document:
        mime = getattr(event.document, "mime_type", "") or ""
        if "pdf" in mime.lower():
            is_pdf = True

    is_slip_file = bool(awaiting_slip and (event.photo or is_pdf))

    # Forward message to Admin (Livegram style)
    try:
        fwd_msg = await bot.forward_messages(ADMIN_ID, event.message)
        if isinstance(fwd_msg, list):
            fwd_msg = fwd_msg[0]

        await msg_map_col.insert_one({
            "admin_msg_id": fwd_msg.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })
    except Exception:
        user_link = format_user_link(sender)
        if event.media:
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
        await msg_map_col.insert_one({
            "admin_msg_id": sent_fallback.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })

    # If user sent a payment slip (Photo or PDF) after receiving bank details
    if is_slip_file:
        await cancel_payment_reminder(user_id)
        user_link = format_user_link(sender)
        slip_action = await bot.send_message(
            ADMIN_ID,
            f"🧾 **Payment Slip — {user_link}**",
            buttons=[[Button.inline("🎟️ Send VIP Invite Link", f"send_vip_{user_id}".encode())]],
            parse_mode="md"
        )
        await msg_map_col.insert_one({
            "admin_msg_id": slip_action.id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc)
        })

        if not user_doc.get("slip_confirmed", False):
            await event.respond(SLIP_RECEIVED_AUTO_REPLY)
            await users_col.update_one(
                {"_id": user_id},
                {"$set": {"slip_confirmed": True}},
                upsert=True
            )
        return

    # First normal message auto-reply (resets after 12 hours of inactivity)
    now = datetime.now(timezone.utc)
    last_reply = user_doc.get("last_auto_reply")
    if last_reply and last_reply.tzinfo is None:
        last_reply = last_reply.replace(tzinfo=timezone.utc)

    if not last_reply or (now - last_reply) > timedelta(hours=12):
        await event.respond(FIRST_MSG_AUTO_REPLY)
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
                try:
                    await bot.delete_messages(chat_id, msg_ids)
                except Exception as e:
                    logger.warning(f"Silent delete skipped for {chat_id}: {e}")
                await del_queue_col.delete_one({"_id": task["_id"]})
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
                if user_doc.get("awaiting_slip", False) and not user_doc.get("is_vip", False):
                    try:
                        await bot.send_message(user_id, PAYMENT_REMINDER_24H_TEXT)
                        logger.info(f"Sent 24h payment reminder to {user_id}")
                    except Exception as e:
                        logger.warning(f"Reminder send failed for {user_id}: {e}")
                await reminder_col.delete_one({"_id": user_id})
        except Exception as e:
            logger.error(f"Payment reminder worker error: {e}")

        await asyncio.sleep(60)


# ---------------- 7. BOT COMMAND MENUS & WEB SERVER ----------------
async def setup_bot_commands():
    try:
        # Normal users see ONLY /start
        await bot(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopeDefault(),
            lang_code="",
            commands=[
                types.BotCommand(command="start", description="Open Main Menu")
            ]
        ))

        # Admin sees clean management & quick-send commands
        admin_peer = await bot.get_input_entity(ADMIN_ID)
        await bot(functions.bots.SetBotCommandsRequest(
            scope=types.BotCommandScopePeer(peer=admin_peer),
            lang_code="",
            commands=[
                types.BotCommand(command="start", description="Open Main Menu"),
                types.BotCommand(command="sendbank", description="Send Bank Details (Reply)"),
                types.BotCommand(command="sendlink", description="Send VIP Invite Link (Reply)"),
                types.BotCommand(command="settings", description="View Saved Settings"),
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

    await setup_bot_commands()
    await initial_vip_sync()
    asyncio.create_task(auto_delete_worker())
    asyncio.create_task(payment_reminder_worker())

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

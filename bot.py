import os
import asyncio
from aiohttp import web
from telethon import TelegramClient, events

# Render Environment Variables වලින් දත්ත ලබා ගැනීම (Code එකේ කිසිවක් නොපෙනේ)
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
DB_CHANNEL_ID = int(os.environ.get("DB_CHANNEL_ID", 0))
VIP_CHANNEL_ID = int(os.environ.get("VIP_CHANNEL_ID", 0))

client = TelegramClient("vip_forwarder_bot", API_ID, API_HASH)

# 1. Album (Media Group) එකක් DB Channel එකට ආ විට
@client.on(events.Album(chats=DB_CHANNEL_ID))
async def handle_album(event):
    try:
        # Caption එක ඇත්නම් ලබා ගැනීම
        caption = ""
        for msg in event.messages:
            if msg.text:
                caption = msg.text
                break

        # Forward tag නොමැතිව Album එක ඒ ආකාරයෙන්ම VIP Channel එකට යැවීම
        await client.send_file(
            VIP_CHANNEL_ID,
            file=event.messages,
            caption=caption
        )
    except Exception as e:
        print(f"[!] Album Copy Error: {e}", flush=True)

# 2. තනි Video / Photo / Text එකක් DB Channel එකට ආ විට
@client.on(events.NewMessage(chats=DB_CHANNEL_ID))
async def handle_single_message(event):
    # Album එකක කොටසක් නම් ඉහත handle_album මඟින් එය සිදු කරන නිසා skip කිරීම
    if event.grouped_id:
        return

    try:
        msg = event.message
        if msg.media:
            # Forward tag නොමැතිව තනි media එක copy කිරීම
            await client.send_file(
                VIP_CHANNEL_ID,
                file=msg.media,
                caption=msg.text or ""
            )
        elif msg.text:
            await client.send_message(
                VIP_CHANNEL_ID,
                message=msg.text
            )
    except Exception as e:
        print(f"[!] Single Message Copy Error: {e}", flush=True)

# Render Free Web Service එක සඳහා Health Check Server එක
async def health_check(request):
    return web.Response(text="VIP Auto-Forwarder Bot is Running!")

async def main():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await client.start(bot_token=BOT_TOKEN)
    print("Bot is online and listening to DB Channel...", flush=True)
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())

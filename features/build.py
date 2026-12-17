"""
build.py — scaffold project baru dari template.
return: dict {text, file}.
"""
import os
import re

TEMPLATES = {
    "telegram_bot": '''"""
{name}/main.py — aiogram telegram bot
"""
import asyncio
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

BOT_TOKEN = "ISI_TOKEN_DARI_BOTFATHER"

dp = Dispatcher()

@dp.message(CommandStart())
async def start(m: Message):
    await m.answer("halo! bot {name} siap.")

async def main():
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
''',

    "flask_app": '''"""
{name}/app.py — flask web app
"""
from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/")
def index():
    return jsonify(message="hello from {name}")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
''',

    "website": '''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{name}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 0;
            display: grid; place-items: center; min-height: 100vh;
            background: #0b0b0f; color: #eee; }}
    h1 {{ font-size: 3rem; }}
  </style>
</head>
<body>
  <main>
    <h1>{name}</h1>
    <p>selamat datang.</p>
  </main>
</body>
</html>
''',

    "discord_bot": '''"""
{name}/main.py — discord bot
pip install discord.py
"""
import os, discord

intents = discord.Intents.default()
intents.message_content = True
client  = discord.Client(intents=intents)

@client.event
async def on_ready():
    print(f"login sebagai {{client.user}}")

@client.event
async def on_message(msg: discord.Message):
    if msg.author.bot or not msg.content.startswith("!"):
        return
    if msg.content == "!ping":
        await msg.channel.send("pong")

client.run(os.getenv("DISCORD_TOKEN", "ISI_TOKEN"))
''',
}

ALIASES = {
    "telegram": "telegram_bot", "bot": "telegram_bot",
    "flask": "flask_app", "webapp": "flask_app",
    "website": "website", "site": "website", "html": "website",
    "discord": "discord_bot",
}


def build_app(text: str):
    parts = text.strip().split()
    if len(parts) < 3 or parts[0].lower() != "bikin":
        return {"text": ("format: `bikin <jenis> <nama>`\n"
                         "jenis: telegram, flask, website, discord")}

    kind = ALIASES.get(parts[1].lower())
    if not kind:
        return {"text": f"jenis '{parts[1]}' belum ada. pilihan: {list(ALIASES)}"}

    name = re.sub(r"[^A-Za-z0-9_-]+", "_", parts[2])[:40].strip("_")
    if not name:
        return {"text": "nama project nggak valid. pakai huruf/angka/underscore."}
    path = os.path.join("out", name)
    os.makedirs(path, exist_ok=True)

    if kind == "website":
        target = os.path.join(path, "index.html")
        with open(target, "w") as f:
            f.write(TEMPLATES[kind].format(name=name))
    else:
        target = os.path.join(path, "main.py")
        with open(target, "w") as f:
            f.write(TEMPLATES[kind].format(name=name))

    return {"text": f"dibuat: `{target}`\njenis: {kind}", "file": target}

import discord
from discord.ext import commands
import logging
from dotenv import load_dotenv
import os
import time
import math
import motor.motor_asyncio  # NEU: Für die Datenbank

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
mongo_uri = os.getenv('MONGO_URI')  # Deine MongoDB Connection URL

handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True

bot = commands.Bot(command_prefix='.', intents=intents, help_command=None)

# --- DATENBANK SETUP ---
# Verbinde mit MongoDB
db_client = motor.motor_asyncio.AsyncIOMotorClient(mongo_uri)
db = db_client["iblali_bot"]  # Name der Datenbank
collection = db["level_data"]  # Name der Tabelle (Collection)

vc_sessions = {}
ROLE_MILESTONES = {10: "lvl10+", 20: "lvl20+", 30: "lvl30+", 50: "lvl50+"}


def calculate_level(xp):
    return int(math.sqrt(xp / 100))


# Neue asynchrone DB-Funktionen
async def get_user_data(user_id):
    data = await collection.find_one({"_id": str(user_id)})
    if not data:
        return {"_id": str(user_id), "xp": 0, "level": 0}
    return data


async def update_user_data(user_id, xp, level):
    await collection.update_one(
        {"_id": str(user_id)},
        {"$set": {"xp": xp, "level": level}},
        upsert=True  # Legt den User an, falls er nicht existiert
    )


async def check_level_up(member, current_xp, current_level, channel=None):
    new_level = calculate_level(current_xp)

    if new_level > current_level:
        await update_user_data(member.id, current_xp, new_level)

        msg = (f"**OOOOOH MEIN GOOOTT!** Was geeeeht ab! {member.mention} ist einfach auf **Level {new_level}** "
               f"aufgestiegen! Richtig nice! Gönn dir 'nen fetten Döner zur Feier des Tages, du aktiver Dude! 🥙 BAM!")

        if channel:
            await channel.send(msg)
        else:
            system_channel = member.guild.system_channel
            if system_channel:
                await system_channel.send(msg)

        for level_req, role_name in ROLE_MILESTONES.items():
            if new_level >= level_req:
                role = discord.utils.get(member.guild.roles, name=role_name)
                if not role:
                    role = await member.guild.create_role(name=role_name, reason="iBlali Bot Level Auto-Creation")
                if role not in member.roles:
                    await member.add_roles(role)
    else:
        # Nur XP speichern, wenn kein Level Up
        await update_user_data(member.id, current_xp, current_level)


@bot.event
async def on_ready():
    print(f'Was geeeeht ab meine aktiven Freunde! {bot.user.name} ist am Start und die Datenbank ist verbunden!')


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # XP aus der DB holen
    user_data = await get_user_data(message.author.id)
    char_count = len(message.content)
    new_xp = user_data["xp"] + char_count

    await check_level_up(message.author, new_xp, user_data["level"], message.channel)

    if "ping" in message.content.lower():
        await message.channel.send('Pong! Richtig nice!')

    await bot.process_commands(message)


@bot.event
async def on_voice_state_update(member, before, after):
    if member.bot:
        return

    if before.channel is None and after.channel is not None:
        vc_sessions[member.id] = time.time()

    elif before.channel is not None and after.channel is None:
        if member.id in vc_sessions:
            duration = time.time() - vc_sessions[member.id]
            del vc_sessions[member.id]

            xp_gained = int(duration)
            if xp_gained > 0:
                user_data = await get_user_data(member.id)
                new_xp = user_data["xp"] + xp_gained
                await check_level_up(member, new_xp, user_data["level"])


@bot.command(aliases=['lb'])
async def leaderboard(ctx):
    # Top 10 User aus der Datenbank abrufen
    cursor = collection.find().sort("xp", -1).limit(10)
    top_users = await cursor.to_list(length=10)

    if not top_users:
        await ctx.send("Noch niemand hier? Schreibt mal was in den Chat, Freunde!")
        return

    lb_text = "**🏆 DIE AKTIVSTEN ZUSCHAUER DER WOCHE 🏆**\n\n"

    for idx, data in enumerate(top_users, start=1):
        user = ctx.guild.get_member(int(data['_id']))
        username = user.name if user else f"Unknown User ({data['_id']})"
        lb_text += f"**{idx}.** {username} - Level {data.get('level', 0)} ({data.get('xp', 0)} XP)\n"

    lb_text += "\nRichtig nice! Macht weiter so, meine Dönerfreunde!"
    await ctx.send(lb_text)


bot.run(token, log_handler=handler, log_level=logging.DEBUG)
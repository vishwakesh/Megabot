import ast
import math
import operator
import re
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils import db
from utils.timeparse import parse_duration


_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_LENGTH_UNITS = {
    "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
    "in": 0.0254, "ft": 0.3048, "mi": 1609.344,
}
_MASS_UNITS = {
    "mg": 0.001, "g": 1.0, "kg": 1000.0, "lb": 453.59237, "oz": 28.349523125,
}
_UNIT_PATTERN = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*([a-z]+)\s+to\s+([a-z]+)\s*$",
    re.IGNORECASE,
)


def evaluate_expression(expression: str) -> float:
    if len(expression) > 100:
        raise ValueError("Expression is too long.")
    try:
        root = ast.parse(expression, mode="eval").body
    except SyntaxError as error:
        raise ValueError("Enter a valid arithmetic expression.") from error

    def evaluate(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent magnitude must be 100 or less.")
            return _BINOPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARYOPS:
            return _UNARYOPS[type(node.op)](evaluate(node.operand))
        raise ValueError("Only basic arithmetic operators and numbers are allowed.")

    try:
        result = evaluate(root)
    except (OverflowError, ZeroDivisionError) as error:
        raise ValueError("That expression cannot be evaluated.") from error
    try:
        finite = math.isfinite(result)
    except OverflowError as error:
        raise ValueError("The result is outside the supported numeric range.") from error
    if not finite:
        raise ValueError("The result is not finite.")
    return result


def calculate(query: str) -> str:
    match = _UNIT_PATTERN.match(query)
    if match:
        amount = float(match.group(1))
        source, target = match.group(2).lower(), match.group(3).lower()
        if source in _LENGTH_UNITS and target in _LENGTH_UNITS:
            result = amount * _LENGTH_UNITS[source] / _LENGTH_UNITS[target]
        elif source in _MASS_UNITS and target in _MASS_UNITS:
            result = amount * _MASS_UNITS[source] / _MASS_UNITS[target]
        elif source in {"c", "f"} and target in {"c", "f"}:
            result = amount if source == target else (
                (amount * 9 / 5 + 32) if source == "c" else (amount - 32) * 5 / 9
            )
        else:
            raise ValueError("Unsupported or incompatible units.")
        return f"{result:.8g} {target}"
    return f"{evaluate_expression(query):.12g}"


class UtilitySlash(commands.Cog):
    """Everyday slash utilities: reminders, polls, info, calculations, and help."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        if not self.reminder_watcher.is_running():
            self.reminder_watcher.start()

    async def cog_unload(self):
        self.reminder_watcher.cancel()

    @app_commands.command(name="userinfo", description="Show information about a server member")
    async def userinfo(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ):
        target = member or interaction.user
        embed = discord.Embed(
            title=f"{target.display_name} · user info",
            color=target.color if target.color.value else discord.Color.blurple(),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Account created", value=discord.utils.format_dt(target.created_at, "R"))
        if isinstance(target, discord.Member) and target.joined_at:
            embed.add_field(name="Joined server", value=discord.utils.format_dt(target.joined_at, "R"))
            roles = [role.mention for role in target.roles if role != interaction.guild.default_role]
            role_text = " ".join(roles) or "None"
            embed.add_field(name="Roles", value=role_text[:1024], inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="serverinfo", description="Show information about this server")
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction):
        guild = interaction.guild
        embed = discord.Embed(title=guild.name, color=discord.Color.blurple())
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.add_field(name="Owner", value=str(guild.owner or "Unknown"))
        embed.add_field(name="Members", value=str(guild.member_count or "Unknown"))
        embed.add_field(name="Created", value=discord.utils.format_dt(guild.created_at, "R"))
        embed.add_field(name="Channels", value=str(len(guild.channels)))
        embed.add_field(name="Roles", value=str(len(guild.roles)))
        embed.add_field(name="Boosts", value=str(guild.premium_subscription_count or 0))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="poll", description="Create a yes/no poll")
    @app_commands.describe(question="Question to put to the server")
    @app_commands.guild_only()
    async def poll(self, interaction: discord.Interaction, question: str):
        if not question.strip() or len(question) > 250:
            await interaction.response.send_message(
                "Poll question must contain 1–250 characters.", ephemeral=True
            )
            return
        embed = discord.Embed(
            title="📊 Poll",
            description=question,
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"Started by {interaction.user.display_name}")
        await interaction.response.send_message(embed=embed)
        message = await interaction.original_response()
        try:
            await message.add_reaction("👍")
            await message.add_reaction("👎")
        except discord.HTTPException:
            await interaction.followup.send(
                "Poll posted, but I couldn't add the vote reactions. Check my Add Reactions permission.",
                ephemeral=True,
            )

    @app_commands.command(name="remind", description="Set a reminder, e.g. 10m or 1h30m")
    @app_commands.describe(duration="Time from now, up to 30 days", message="What to remind you about")
    async def remind(self, interaction: discord.Interaction, duration: str, message: str):
        seconds = parse_duration(duration)
        if not seconds or seconds > 30 * 86400:
            await interaction.response.send_message(
                "Use a duration like `10m`, `1h30m`, or `2d` (maximum 30 days).",
                ephemeral=True,
            )
            return
        if len(message) > 500:
            await interaction.response.send_message(
                "Reminder text must be 500 characters or fewer.", ephemeral=True
            )
            return
        due_at = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
        reminder_id = await db.create_reminder(
            interaction.user.id,
            interaction.guild_id,
            interaction.channel_id,
            message,
            due_at,
        )
        await interaction.response.send_message(
            f"⏰ Reminder `#{reminder_id}` set for {discord.utils.format_dt(datetime.fromisoformat(due_at), 'R')}.",
            ephemeral=True,
        )

    @app_commands.command(name="calc", description="Calculate arithmetic or convert common units")
    @app_commands.describe(query="Expression or conversion, e.g. 2*(3+4), 1 km to mi")
    async def calc(self, interaction: discord.Interaction, query: str):
        try:
            result = calculate(query)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        except (ArithmeticError, OverflowError):
            await interaction.response.send_message(
                "That calculation is outside the supported range.", ephemeral=True
            )
            return
        await interaction.response.send_message(f"`{query}` = **{result}**")

    @app_commands.command(name="ping", description="Check bot latency")
    async def ping(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"🏓 Pong! Gateway latency: `{round(self.bot.latency * 1000)} ms`.",
            ephemeral=True,
        )

    @app_commands.command(name="help", description="Browse command categories")
    async def help(self, interaction: discord.Interaction):
        categories = {
            "Crypto": "`/cryptohelp`, `/cryptoprice`, `/marketcap`, `/pricealert`, `/alerts`, `/removealert`, `/txstatus`, `/payments`",
            "Wallet": "`/wallet connect`, `/wallet verify`, `/wallet dashboard`, `/wallet balance`, `/wallet receive`, `/wallet disconnect`",
            "AI": "`/ask`, `/summarize`, `/translate`, `/imagine`",
            "Utilities": "`/userinfo`, `/serverinfo`, `/poll`, `/remind`, `/calc`",
            "Server economy": "`/economy balance`, `/economy daily`, `/economy work`, `/economy deposit`, `/economy withdraw`, `/economy pay`, `/economy leaderboard` (server-only virtual coins)",
        }
        select = discord.ui.Select(
            placeholder="Choose a command category",
            options=[
                discord.SelectOption(label=name, value=name)
                for name in categories
            ],
        )

        async def show_category(component_interaction: discord.Interaction):
            name = component_interaction.data["values"][0]
            embed = discord.Embed(
                title=f"Command guide · {name}",
                description=categories[name],
                color=discord.Color.blurple(),
            )
            await component_interaction.response.edit_message(embed=embed, view=view)

        select.callback = show_category
        view = discord.ui.View(timeout=120)
        view.add_item(select)
        embed = discord.Embed(
            title="Command categories",
            description="Choose a category below for commands and usage.",
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @tasks.loop(seconds=15)
    async def reminder_watcher(self):
        for reminder in await db.get_due_reminders():
            channel = self.bot.get_channel(reminder["channel_id"]) if reminder["channel_id"] else None
            sent = False
            if channel:
                try:
                    await channel.send(f"<@{reminder['user_id']}> ⏰ Reminder: {reminder['message']}")
                    sent = True
                except discord.HTTPException:
                    sent = False
            if not sent:
                try:
                    user = await self.bot.fetch_user(reminder["user_id"])
                    await user.send(f"⏰ Reminder: {reminder['message']}")
                    sent = True
                except discord.HTTPException:
                    sent = False
            await db.finish_reminder(reminder["id"], sent)


async def setup(bot: commands.Bot):
    await bot.add_cog(UtilitySlash(bot))

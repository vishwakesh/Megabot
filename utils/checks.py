from discord import app_commands
from discord.ext import commands

import config
from utils import db


class OwnerOnly(commands.CheckFailure):
    pass


class PremiumOnly(commands.CheckFailure):
    pass


class Blacklisted(commands.CheckFailure):
    pass


class PremiumAppCommandRequired(app_commands.CheckFailure):
    pass


class BlacklistedAppCommand(app_commands.CheckFailure):
    pass


async def has_premium_access(user_id: int, guild_id: int) -> bool:
    if await db.is_blacklisted(user_id):
        return False
    return user_id in config.OWNER_IDS or await db.is_user_premium(user_id, guild_id)


def app_is_premium():
    """Restricts an application command to premium users and bot owners."""
    async def predicate(interaction):
        guild_id = interaction.guild_id
        if await db.is_blacklisted(interaction.user.id):
            raise BlacklistedAppCommand("This command is not available to your account.")
        if guild_id is None or not await has_premium_access(interaction.user.id, guild_id):
            raise PremiumAppCommandRequired(
                "Wallet features are available to Premium users. Contact a server administrator about access."
            )
        return True
    return app_commands.check(predicate)


def is_owner():
    """Restricts a command to the bot owner(s) set in OWNER_IDS."""
    async def predicate(ctx: commands.Context) -> bool:
        if ctx.author.id not in config.OWNER_IDS:
            raise OwnerOnly("This command is restricted to the bot owner.")
        return True
    return commands.check(predicate)


def is_premium():
    """Restricts a command to users with an active premium subscription
    (owners always pass)."""
    async def predicate(ctx: commands.Context) -> bool:
        if ctx.author.id in config.OWNER_IDS:
            return True
        guild_id = ctx.guild.id if ctx.guild else 0
        if not await db.is_user_premium(ctx.author.id, guild_id):
            raise PremiumOnly(
                "This command is Premium-only. Use `cryptopay` or `linkupi` to subscribe."
            )
        return True
    return commands.check(predicate)

from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from utils import db


class ModerationSlash(commands.Cog):
    """Moderation commands with both caller and bot permission checks."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _allowed(self, interaction: discord.Interaction, permission: str) -> bool:
        bot_member = interaction.guild.me if interaction.guild else None
        return bool(
            interaction.guild
            and bot_member
            and getattr(interaction.permissions, permission, False)
            and getattr(bot_member.guild_permissions, permission, False)
        )

    async def _deny(self, interaction: discord.Interaction, permission: str):
        await interaction.response.send_message(
            f"Both you and the bot need `{permission.replace('_', ' ')}` permission.",
            ephemeral=True,
        )

    @app_commands.command(name="kick", description="Remove a member from this server")
    @app_commands.default_permissions(kick_members=True)
    @app_commands.guild_only()
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        if not self._allowed(interaction, "kick_members"):
            await self._deny(interaction, "kick_members")
            return
        if member.id == interaction.user.id or member.id == self.bot.user.id:
            await interaction.response.send_message("You cannot kick yourself or the bot.", ephemeral=True)
            return
        try:
            await member.kick(reason=f"{reason} (by {interaction.user})")
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the kick; check role hierarchy.", ephemeral=True)
            return
        await interaction.response.send_message(f"👢 Kicked {member.mention}. Reason: {reason}")

    @app_commands.command(name="ban", description="Ban a member from this server")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.guild_only()
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        if not self._allowed(interaction, "ban_members"):
            await self._deny(interaction, "ban_members")
            return
        if member.id in {interaction.user.id, self.bot.user.id}:
            await interaction.response.send_message("You cannot ban yourself or the bot.", ephemeral=True)
            return
        try:
            await member.ban(reason=f"{reason} (by {interaction.user})")
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the ban; check role hierarchy.", ephemeral=True)
            return
        await interaction.response.send_message(f"🔨 Banned {member.mention}. Reason: {reason}")

    @app_commands.command(name="timeout", description="Temporarily prevent a member from chatting")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: app_commands.Range[int, 1, 40320],
        reason: str = "No reason provided",
    ):
        if not self._allowed(interaction, "moderate_members"):
            await self._deny(interaction, "moderate_members")
            return
        if member.id in {interaction.user.id, self.bot.user.id}:
            await interaction.response.send_message("You cannot timeout yourself or the bot.", ephemeral=True)
            return
        try:
            await member.timeout(
                timedelta(minutes=minutes),
                reason=f"{reason} (by {interaction.user})",
            )
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the timeout; check role hierarchy.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"⏳ Timed out {member.mention} for {minutes} minutes. Reason: {reason}"
        )

    @app_commands.command(name="untimeout", description="Remove a member's timeout")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def untimeout(self, interaction: discord.Interaction, member: discord.Member):
        if not self._allowed(interaction, "moderate_members"):
            await self._deny(interaction, "moderate_members")
            return
        try:
            await member.timeout(None, reason=f"Timeout removed by {interaction.user}")
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the change; check role hierarchy.", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Removed timeout for {member.mention}.")

    @app_commands.command(name="purge", description="Delete recent messages from this channel")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def purge(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 100],
    ):
        if not self._allowed(interaction, "manage_messages"):
            await self._deny(interaction, "manage_messages")
            return
        if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                "Purge is only supported in text channels and threads.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            deleted = await interaction.channel.purge(limit=count)
        except discord.Forbidden:
            await interaction.followup.send("Discord denied message deletion.", ephemeral=True)
            return
        await interaction.followup.send(f"🧹 Deleted {len(deleted)} message(s).", ephemeral=True)

    @app_commands.command(name="slowmode", description="Set this channel's slowmode")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def slowmode(
        self,
        interaction: discord.Interaction,
        seconds: app_commands.Range[int, 0, 21600],
    ):
        if not self._allowed(interaction, "manage_channels"):
            await self._deny(interaction, "manage_channels")
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("Slowmode requires a text channel.", ephemeral=True)
            return
        try:
            await interaction.channel.edit(slowmode_delay=seconds, reason=f"Changed by {interaction.user}")
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the channel update.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"🐢 Slowmode set to {seconds} second(s)."
            if seconds
            else "🐇 Slowmode disabled."
        )

    async def _set_channel_lock(self, interaction: discord.Interaction, locked: bool):
        if not self._allowed(interaction, "manage_channels"):
            await self._deny(interaction, "manage_channels")
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("This command requires a text channel.", ephemeral=True)
            return
        overwrite = interaction.channel.overwrites_for(interaction.guild.default_role)
        overwrite.send_messages = False if locked else None
        try:
            await interaction.channel.set_permissions(
                interaction.guild.default_role,
                overwrite=overwrite,
                reason=f"Channel {'locked' if locked else 'unlocked'} by {interaction.user}",
            )
        except discord.Forbidden:
            await interaction.response.send_message("Discord denied the channel update.", ephemeral=True)
            return
        await interaction.response.send_message(
            "🔒 Channel locked." if locked else "🔓 Channel unlocked."
        )

    @app_commands.command(name="lock", description="Prevent @everyone from sending messages here")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def lock(self, interaction: discord.Interaction):
        await self._set_channel_lock(interaction, True)

    @app_commands.command(name="unlock", description="Allow @everyone to send messages here")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def unlock(self, interaction: discord.Interaction):
        await self._set_channel_lock(interaction, False)

    @app_commands.command(name="warn", description="Record a warning for a member")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        if not self._allowed(interaction, "moderate_members"):
            await self._deny(interaction, "moderate_members")
            return
        if member.bot or member.id == interaction.user.id:
            await interaction.response.send_message("Choose another human member.", ephemeral=True)
            return
        await db.add_warning(member.id, interaction.guild_id, interaction.user.id, reason[:500])
        await interaction.response.send_message(
            f"⚠️ Recorded a warning for {member.mention}. Reason: {reason[:500]}"
        )

    @app_commands.command(name="warnings", description="View warnings recorded for a member")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        if not self._allowed(interaction, "moderate_members"):
            await self._deny(interaction, "moderate_members")
            return
        warnings = await db.get_warnings(member.id, interaction.guild_id)
        if not warnings:
            await interaction.response.send_message(
                f"{member.mention} has no recorded warnings.", ephemeral=True
            )
            return
        lines = [
            f"`#{warning['id']}` <t:{int(datetime.fromisoformat(warning['created_at']).timestamp())}:d> — "
            f"{warning['reason'] or 'No reason'}"
            for warning in warnings[-20:]
        ]
        await interaction.response.send_message(
            embed=discord.Embed(
                title=f"Warnings · {member}",
                description="\n".join(lines)[:4000],
                color=discord.Color.orange(),
            ),
            ephemeral=True,
        )

    @app_commands.command(name="clearwarnings", description="Clear all recorded warnings for a member")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def clearwarnings(self, interaction: discord.Interaction, member: discord.Member):
        if not self._allowed(interaction, "moderate_members"):
            await self._deny(interaction, "moderate_members")
            return
        await db.clear_warnings(member.id, interaction.guild_id)
        await interaction.response.send_message(
            f"Cleared recorded warnings for {member.mention}.", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ModerationSlash(bot))

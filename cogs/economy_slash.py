import random

import discord
from discord import app_commands
from discord.ext import commands

from utils import db

WORK_TASKS = (
    ("delivered pizzas", 40, 90),
    ("debugged legacy code", 80, 150),
    ("walked dogs", 30, 70),
    ("busked on the street corner", 10, 60),
)


class EconomySlash(commands.Cog):
    """Guild-local virtual coin economy; these coins are not cryptocurrency."""

    economy = app_commands.Group(
        name="economy",
        description="Manage server-local virtual coins",
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @economy.command(name="balance", description="Check a member's server coin balance")
    async def balance(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ):
        target = member or interaction.user
        account = await db.get_user(target.id, interaction.guild_id)
        await interaction.response.send_message(
            f"💰 **{target.display_name}** has **{account['balance']} server coins** "
            f"(bank: {account['bank']}). These are not cryptocurrency.",
            ephemeral=True,
        )

    @economy.command(name="daily", description="Claim your once-per-day server coins")
    async def daily(self, interaction: discord.Interaction):
        claimed, amount = await db.claim_daily_balance(interaction.user.id, interaction.guild_id)
        if not claimed:
            hours, seconds = divmod(amount, 3600)
            minutes = seconds // 60
            await interaction.response.send_message(
                f"⏳ Your next daily claim is available in {hours}h {minutes}m.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"🎁 You claimed **{amount} server coins**. These are not cryptocurrency."
        )

    @economy.command(name="work", description="Earn server coins once per hour")
    async def work(self, interaction: discord.Interaction):
        task, low, high = random.choice(WORK_TASKS)
        amount = random.randint(low, high)
        earned, remaining = await db.claim_work_balance(
            interaction.user.id, interaction.guild_id, amount
        )
        if not earned:
            await interaction.response.send_message(
                f"⏳ You can work again in {remaining // 60}m {remaining % 60}s.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"💼 You {task} and earned **{amount} server coins**."
        )

    @economy.command(name="deposit", description="Move server coins into your bank")
    async def deposit(
        self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 1000000000]
    ):
        if not await db.move_bank_balance(
            interaction.user.id, interaction.guild_id, amount, deposit=True
        ):
            await interaction.response.send_message(
                "Not enough server coins in your wallet.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"🏦 Deposited **{amount} server coins** into your bank."
        )

    @economy.command(name="withdraw", description="Move server coins from your bank")
    async def withdraw(
        self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 1000000000]
    ):
        if not await db.move_bank_balance(
            interaction.user.id, interaction.guild_id, amount, deposit=False
        ):
            await interaction.response.send_message(
                "Not enough server coins in your bank.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"🏦 Withdrew **{amount} server coins** from your bank."
        )

    @economy.command(name="pay", description="Transfer server coins to another member")
    async def pay(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        amount: app_commands.Range[int, 1, 1000000000],
    ):
        if member.bot or member.id == interaction.user.id:
            await interaction.response.send_message(
                "Choose another human member.", ephemeral=True
            )
            return
        transferred = await db.transfer_user_balance(
            interaction.user.id, member.id, interaction.guild_id, amount
        )
        if not transferred:
            await interaction.response.send_message(
                "Not enough server coins to complete that transfer.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"💸 {interaction.user.mention} sent **{amount} server coins** to {member.mention}."
        )

    @economy.command(name="leaderboard", description="Show the server coin leaderboard")
    async def leaderboard(self, interaction: discord.Interaction):
        rows = await db.leaderboard(interaction.guild_id, by="balance", limit=10)
        if not rows:
            await interaction.response.send_message(
                "No server coin balances have been recorded yet.", ephemeral=True
            )
            return
        lines = [
            f"**{rank}.** <@{row['user_id']}> — {row['balance']} server coins"
            for rank, row in enumerate(rows, start=1)
        ]
        embed = discord.Embed(
            title=f"{interaction.guild.name} · Server Coin Leaderboard",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        embed.set_footer(text="Server coins are virtual and are not cryptocurrency.")
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(EconomySlash(bot))

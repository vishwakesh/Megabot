import io
import secrets
from datetime import datetime, timedelta, timezone

import discord
import qrcode
from discord import app_commands
from discord.ext import commands

import config
from utils import checks, db
from utils.wallet_security import WalletSignatureError, verify_signed_challenge
from utils.wallet_rpc import WalletRPCError, format_eth_balance, get_native_balance

SESSION_LIFETIME = timedelta(minutes=10)
BALANCE_CACHE_SECONDS = 20


def make_wallet_embed(connection: dict, balance: str | None = None, updated_at: str | None = None):
    embed = discord.Embed(
        title="Moonpetal Wallet",
        description="Connected external wallet · Ethereum Sepolia testnet",
        color=discord.Color.dark_teal(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="Address", value=f"`{connection['address']}`", inline=False)
    embed.add_field(name="Network", value="Ethereum Sepolia (testnet)", inline=True)
    embed.add_field(
        name="Native balance",
        value=f"{balance} ETH" if balance is not None else "Unavailable",
        inline=True,
    )
    embed.add_field(
        name="Connection",
        value="Verified by signed message; the bot never receives keys.",
        inline=False,
    )
    if updated_at:
        embed.set_footer(text=f"Balance synchronized {updated_at}")
    return embed


async def wallet_balance(user_id: int, address: str | None = None):
    connection = await db.get_wallet_connection(user_id, address)
    if not connection:
        return None, None, None
    cached = await db.get_cached_wallet_balance(
        connection["address"], config.SEPOLIA_CHAIN_ID, BALANCE_CACHE_SECONDS
    )
    if cached:
        return (
            connection,
            format_eth_balance(int(cached["balance_wei"])),
            cached["updated_at"],
        )
    balance_wei = await get_native_balance(connection["address"])
    await db.cache_wallet_balance(
        connection["address"], config.SEPOLIA_CHAIN_ID, str(balance_wei)
    )
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return connection, format_eth_balance(balance_wei), updated


def make_receive_file(address: str) -> discord.File:
    image = qrcode.make(address)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return discord.File(buffer, filename="sepolia-wallet.png")


async def send_premium_upgrade(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Premium wallet tools",
        description=(
            "Connect and track an external wallet with a Premium subscription. "
            "Use `!cryptopay` for subscription options."
        ),
        color=discord.Color.gold(),
    )
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def interaction_has_wallet_access(interaction: discord.Interaction) -> bool:
    if interaction.guild_id is None:
        return False
    if await db.is_blacklisted(interaction.user.id):
        return False
    return await checks.has_premium_access(interaction.user.id, interaction.guild_id)


class WalletDashboardView(discord.ui.View):
    def __init__(self, owner_id: int, address: str):
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.address = address

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This wallet dashboard belongs to another user.", ephemeral=True
            )
            return False
        if not await interaction_has_wallet_access(interaction):
            await send_premium_upgrade(interaction)
            return False
        return True

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.primary, emoji="🔄")
    async def refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            connection, balance, updated = await wallet_balance(self.owner_id, self.address)
        except WalletRPCError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        if not connection:
            await interaction.response.edit_message(
                content="This wallet has been disconnected.", embed=None, view=None
            )
            return
        await interaction.response.edit_message(
            embed=make_wallet_embed(connection, balance, updated), view=self
        )

    @discord.ui.button(label="Send", style=discord.ButtonStyle.secondary, disabled=True)
    async def send_unavailable(self, interaction: discord.Interaction, button: discord.ui.Button):
        return

    @discord.ui.button(label="Receive", style=discord.ButtonStyle.secondary, emoji="📥")
    async def receive(self, interaction: discord.Interaction, button: discord.ui.Button):
        connection = await db.get_wallet_connection(self.owner_id, self.address)
        if not connection:
            await interaction.response.send_message(
                "This wallet has been disconnected.", ephemeral=True
            )
            return
        embed = discord.Embed(
            title="Receive to your wallet",
            description=(
                "This displays your public address only. Verify the network and address "
                "before sharing; this bot does not monitor incoming payments."
            ),
            color=discord.Color.dark_teal(),
        )
        embed.add_field(name="Ethereum Sepolia address", value=f"`{self.address}`", inline=False)
        embed.set_image(url="attachment://sepolia-wallet.png")
        await interaction.response.send_message(
            embed=embed, file=make_receive_file(self.address), ephemeral=True
        )

    @discord.ui.button(label="Transactions", style=discord.ButtonStyle.secondary, disabled=True)
    async def transactions_unavailable(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        return

    @discord.ui.button(label="Disconnect", style=discord.ButtonStyle.danger, emoji="🔌")
    async def disconnect(self, interaction: discord.Interaction, button: discord.ui.Button):
        await db.disconnect_wallet(self.owner_id, self.address)
        self.stop()
        await interaction.response.edit_message(
            content="Wallet disconnected from your Discord account.",
            embed=None,
            view=None,
        )


class Wallet(commands.Cog):
    """Non-custodial, signed-message wallet linking and Sepolia read-only tools."""

    wallet = app_commands.Group(
        name="wallet",
        description="Connect and inspect your external wallet",
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @wallet.command(name="connect", description="Create a short-lived wallet ownership challenge")
    @checks.app_is_premium()
    @app_commands.checks.cooldown(1, 1, key=lambda interaction: interaction.user.id)
    async def connect(self, interaction: discord.Interaction):
        expires_at = datetime.now(timezone.utc) + SESSION_LIFETIME
        nonce = secrets.token_urlsafe(32)
        challenge = (
            "Moonpetal external wallet connection\n"
            f"Discord user: {interaction.user.id}\n"
            f"Network: Ethereum Sepolia (chain ID {config.SEPOLIA_CHAIN_ID})\n"
            f"Nonce: {nonce}\n"
            f"Expires: {expires_at.isoformat()}"
        )
        await db.create_wallet_session(
            interaction.user.id, challenge, expires_at.isoformat()
        )
        embed = discord.Embed(
            title="Connect an external wallet",
            description=(
                "Sign the exact message below using your wallet's **personal_sign** feature, "
                "then run `/wallet verify` with your public address and signature. "
                "This signs a message only; it does not authorize or send a transaction.\n\n"
                f"```text\n{challenge}\n```"
            ),
            color=discord.Color.dark_teal(),
            timestamp=expires_at,
        )
        embed.set_footer(
            text="The challenge expires in 10 minutes. Never share a seed phrase or private key."
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @wallet.command(name="verify", description="Verify a wallet by signing your pending challenge")
    @checks.app_is_premium()
    @app_commands.checks.cooldown(3, 60, key=lambda interaction: interaction.user.id)
    async def verify(
        self,
        interaction: discord.Interaction,
        address: str,
        signature: str,
    ):
        session = await db.get_wallet_session(interaction.user.id)
        if not session or datetime.fromisoformat(session["expires_at"]) <= datetime.now(timezone.utc):
            await interaction.response.send_message(
                "No active connection challenge. Run `/wallet connect` to create one.",
                ephemeral=True,
            )
            return
        try:
            normalized = verify_signed_challenge(session["challenge"], address, signature)
        except WalletSignatureError as error:
            await interaction.response.send_message(
                str(error),
                ephemeral=True,
            )
            return

        connected = await db.complete_wallet_connection(
            interaction.user.id,
            normalized,
            config.SEPOLIA_CHAIN_ID,
            session["challenge"],
        )
        if not connected:
            await interaction.response.send_message(
                "This challenge expired or was already used. Run `/wallet connect` again.",
                ephemeral=True,
            )
            return
        embed = discord.Embed(
            title="Wallet connected",
            description=f"`{normalized}` is verified for your Discord account on Sepolia.",
            color=discord.Color.green(),
        )
        embed.set_footer(text="Only the public address and verification metadata are stored.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @wallet.command(name="dashboard", description="View your verified Sepolia wallet")
    @checks.app_is_premium()
    async def dashboard(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            connection, balance, updated = await wallet_balance(interaction.user.id)
        except WalletRPCError as error:
            connection = await db.get_wallet_connection(interaction.user.id)
            if not connection:
                await interaction.followup.send(
                    "No connected wallet. Run `/wallet connect` first.", ephemeral=True
                )
                return
            embed = make_wallet_embed(connection)
            embed.set_footer(text=str(error))
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        if not connection:
            await interaction.followup.send(
                "No connected wallet. Run `/wallet connect` first.", ephemeral=True
            )
            return
        await interaction.followup.send(
            embed=make_wallet_embed(connection, balance, updated),
            view=WalletDashboardView(interaction.user.id, connection["address"]),
            ephemeral=True,
        )

    @wallet.command(name="balance", description="Read your native ETH balance on Sepolia")
    @checks.app_is_premium()
    async def balance(self, interaction: discord.Interaction, address: str | None = None):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            connection, balance, updated = await wallet_balance(interaction.user.id, address)
        except WalletRPCError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        if not connection:
            await interaction.followup.send(
                "No connected wallet for that address. Run `/wallet connect` first.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            embed=make_wallet_embed(connection, balance, updated), ephemeral=True
        )

    @wallet.command(name="receive", description="Show your public Sepolia address and QR code")
    @checks.app_is_premium()
    async def receive(self, interaction: discord.Interaction, address: str | None = None):
        connection = await db.get_wallet_connection(interaction.user.id, address)
        if not connection:
            await interaction.response.send_message(
                "No connected wallet for that address. Run `/wallet connect` first.",
                ephemeral=True,
            )
            return
        embed = discord.Embed(
            title="Receive to your wallet",
            description=(
                "This shows your public address only. Confirm the network before sharing. "
                "Incoming payments are not monitored or confirmed by this version."
            ),
            color=discord.Color.dark_teal(),
        )
        embed.add_field(
            name="Ethereum Sepolia address",
            value=f"`{connection['address']}`",
            inline=False,
        )
        embed.set_image(url="attachment://sepolia-wallet.png")
        await interaction.response.send_message(
            embed=embed,
            file=make_receive_file(connection["address"]),
            ephemeral=True,
        )

    @wallet.command(name="disconnect", description="Disconnect one wallet or all your wallets")
    @checks.app_is_premium()
    async def disconnect(self, interaction: discord.Interaction, address: str | None = None):
        connections = await db.get_wallet_connections(interaction.user.id)
        if address and not any(
            item["address"].lower() == address.lower() for item in connections
        ):
            await interaction.response.send_message(
                "That address is not connected to your account.", ephemeral=True
            )
            return
        if not connections:
            await interaction.response.send_message(
                "You have no connected wallets.", ephemeral=True
            )
            return
        await db.disconnect_wallet(interaction.user.id, address)
        message = (
            f"Disconnected `{address}` from your Discord account."
            if address
            else "Disconnected all wallets from your Discord account."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @wallet.command(name="send", description="Sending is unavailable without an external signing flow")
    @checks.app_is_premium()
    async def send_unavailable(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "Sending is disabled. This bot-only integration cannot collect an externally "
            "signed transaction; use your wallet directly. The bot never signs or broadcasts "
            "a transfer on your behalf.",
            ephemeral=True,
        )

    @wallet.command(name="history", description="Transaction history is not available yet")
    @checks.app_is_premium()
    async def history_unavailable(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "Transaction history is not available yet; no transactions are being indexed.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Wallet(bot))

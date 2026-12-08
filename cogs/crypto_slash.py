import io
from datetime import datetime, timezone

import discord
import matplotlib
from discord import app_commands
from discord.ext import commands, tasks

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import aiohttp

from emoji import crypto_emoji
from services import blockchair, coingecko
from services.blockchair import BlockchairError
from services.coingecko import MarketDataError
import config
from utils import db


CRYPTO_HELP = {
    "Prices": (
        "`/cryptoprice coin` — current USD price, 24-hour movement, high/low, and chart.\n"
        "`/marketcap coin` — market cap, rank, and recent price chart."
    ),
    "Alerts": (
        "`/pricealert coin direction price` — DM once when the price crosses a USD target.\n"
        "`/alerts` — list your active and previous alerts.\n"
        "`/removealert id` — cancel one active alert."
    ),
    "Transactions": (
        "`/txstatus network hash` — look up a transaction on Blockchair.\n"
        "`/payments` — show your recorded bot payment history."
    ),
    "Wallets & transfers": (
        "`/wallet ...` — connect and inspect your verified Sepolia wallet.\n"
        "Custodial deposits, on-chain withdrawals, and funded crypto tips are not enabled."
    ),
}


class CryptoHelpView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        select = discord.ui.Select(
            placeholder="Choose a crypto command category",
            options=[
                discord.SelectOption(label=category, value=category)
                for category in CRYPTO_HELP
            ],
        )
        select.callback = self.show_category
        self.add_item(select)

    async def show_category(self, interaction: discord.Interaction):
        category = interaction.data["values"][0]
        embed = discord.Embed(
            title=f"Crypto commands · {category}",
            description=CRYPTO_HELP[category],
            color=discord.Color.blurple(),
        )
        await interaction.response.edit_message(embed=embed, view=self)


def chart_file(symbol: str, points: list[tuple[int, float]], label: str) -> discord.File:
    timestamps = [
        datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc) for timestamp, _ in points
    ]
    prices = [price for _, price in points]
    figure, axis = plt.subplots(figsize=(7, 2.4), dpi=130)
    figure.patch.set_facecolor("#2b2d31")
    axis.set_facecolor("#2b2d31")
    axis.plot(timestamps, prices, color="#57f287", linewidth=1.8)
    axis.fill_between(timestamps, prices, min(prices), color="#57f287", alpha=0.12)
    axis.tick_params(colors="#dbdee1", labelsize=7)
    axis.grid(color="#4e5058", alpha=0.45)
    for spine in axis.spines.values():
        spine.set_color("#4e5058")
    axis.set_title(f"{symbol.upper()} · {label}", color="white", fontsize=10)
    figure.autofmt_xdate()
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", facecolor=figure.get_facecolor())
    plt.close(figure)
    buffer.seek(0)
    return discord.File(buffer, filename="crypto-chart.png")


class CryptoSlash(commands.Cog):
    """Slash commands for market information, price alerts, and payment history."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        if not self.price_alert_watcher.is_running():
            self.price_alert_watcher.start()

    async def cog_unload(self):
        self.price_alert_watcher.cancel()

    @app_commands.command(name="cryptohelp", description="Browse crypto command categories")
    async def cryptohelp(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Crypto command guide",
            description="\n".join(f"• **{name}**" for name in CRYPTO_HELP)
            + "\n\nChoose a category below to see command usage.",
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(
            embed=embed, view=CryptoHelpView(), ephemeral=True
        )

    @app_commands.command(name="cryptoprice", description="Get current price and recent chart")
    @app_commands.describe(coin="Coin symbol, for example BTC or ETH")
    async def cryptoprice(self, interaction: discord.Interaction, coin: str):
        await interaction.response.defer(thinking=True)
        try:
            market = await coingecko.coin_market(coin)
            points = await coingecko.market_chart(coin, days=1)
        except MarketDataError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        symbol = market["symbol"].upper()
        price = market["current_price"]
        embed = discord.Embed(
            title=f"{crypto_emoji(self.bot, symbol)} {market['name']} ({symbol})",
            color=discord.Color.green()
            if (market.get("price_change_percentage_24h") or 0) >= 0
            else discord.Color.red(),
        )
        embed.add_field(name="Price (USD)", value=f"${price:,.8f}".rstrip("0").rstrip("."))
        embed.add_field(
            name="24h change",
            value=f"{market.get('price_change_percentage_24h') or 0:+.2f}%",
        )
        embed.add_field(
            name="24h high / low",
            value=f"${market.get('high_24h') or 0:,.4f} / ${market.get('low_24h') or 0:,.4f}",
            inline=False,
        )
        embed.set_image(url="attachment://crypto-chart.png")
        await interaction.followup.send(
            embed=embed, file=chart_file(symbol, points, "24 hours")
        )

    @app_commands.command(name="marketcap", description="Show a coin's market cap and chart")
    @app_commands.describe(coin="Coin symbol, for example BTC or ETH")
    async def marketcap(self, interaction: discord.Interaction, coin: str):
        await interaction.response.defer(thinking=True)
        try:
            market = await coingecko.coin_market(coin)
            points = await coingecko.market_chart(coin, days=7)
        except MarketDataError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        symbol = market["symbol"].upper()
        embed = discord.Embed(
            title=f"{market['name']} ({symbol}) market cap",
            color=discord.Color.blurple(),
        )
        embed.add_field(name="Market cap", value=f"${market.get('market_cap') or 0:,.0f}")
        rank = market.get("market_cap_rank")
        embed.add_field(name="Rank", value=f"#{rank}" if rank else "Unranked")
        embed.add_field(name="Current price", value=f"${market['current_price']:,.8f}".rstrip("0").rstrip("."))
        embed.set_image(url="attachment://crypto-chart.png")
        await interaction.followup.send(
            embed=embed, file=chart_file(symbol, points, "7 days")
        )

    @app_commands.command(name="cryptoconvert", description="Convert between two supported coins")
    @app_commands.describe(amount="Amount to convert", source="Coin symbol", target="Coin symbol or USD")
    async def cryptoconvert(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[float, 0.00000001, 1000000000.0],
        source: str,
        target: str,
    ):
        try:
            source_market = await coingecko.coin_market(source)
            source_price = float(source_market["current_price"])
            if target.upper() == "USD":
                converted = float(amount) * source_price
                result = f"${converted:,.2f} USD"
            else:
                target_market = await coingecko.coin_market(target)
                target_price = float(target_market["current_price"])
                if target_price <= 0:
                    raise MarketDataError("The target coin has no valid current price.")
                converted = float(amount) * source_price / target_price
                result = f"{converted:,.8f} {target_market['symbol'].upper()}"
        except MarketDataError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await interaction.response.send_message(
            f"**{amount:g} {source.upper()}** ≈ **{result}** "
            "(indicative market-price conversion; no trade was executed)."
        )

    @app_commands.command(name="cryptonews", description="Show recent crypto headlines")
    async def cryptonews(self, interaction: discord.Interaction):
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(
                    "https://min-api.cryptocompare.com/data/v2/news/",
                    params={"lang": "EN"},
                ) as response:
                    if response.status != 200:
                        raise ValueError(f"HTTP {response.status}")
                    data = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            await interaction.response.send_message(
                "The crypto news feed is temporarily unavailable.", ephemeral=True
            )
            return
        articles = (data.get("Data") or [])[:5] if isinstance(data, dict) else []
        if not articles:
            await interaction.response.send_message(
                "No crypto headlines are available right now.", ephemeral=True
            )
            return
        embed = discord.Embed(title="📰 Crypto news", color=discord.Color.orange())
        for article in articles:
            title = str(article.get("title") or "Article")[:250]
            url = article.get("url")
            source = str(article.get("source") or "News source")[:100]
            if isinstance(url, str) and url.startswith("https://"):
                embed.add_field(name=source, value=f"[{title}]({url})", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="gasfee", description="Show current Ethereum gas prices")
    async def gasfee(self, interaction: discord.Interaction):
        if not config.ETHERSCAN_API_KEY:
            await interaction.response.send_message(
                "Gas estimates require `ETHERSCAN_API_KEY` in the bot configuration.",
                ephemeral=True,
            )
            return
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(
                    "https://api.etherscan.io/api",
                    params={
                        "module": "gastracker",
                        "action": "gasoracle",
                        "apikey": config.ETHERSCAN_API_KEY,
                    },
                ) as response:
                    data = await response.json()
            result = data["result"]
            slow, standard, fast = (
                float(result["SafeGasPrice"]),
                float(result["ProposeGasPrice"]),
                float(result["FastGasPrice"]),
            )
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
            await interaction.response.send_message(
                "Ethereum gas estimates are temporarily unavailable.", ephemeral=True
            )
            return
        embed = discord.Embed(title="Ethereum gas estimates", color=discord.Color.orange())
        embed.add_field(name="Slow", value=f"{slow:g} gwei")
        embed.add_field(name="Standard", value=f"{standard:g} gwei")
        embed.add_field(name="Fast", value=f"{fast:g} gwei")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="pricealert", description="Create a one-time USD price alert")
    @app_commands.describe(
        coin="Coin symbol",
        direction="Notify when price is above or below target",
        price="Target price in USD",
    )
    @app_commands.choices(
        direction=[
            app_commands.Choice(name="Above", value="above"),
            app_commands.Choice(name="Below", value="below"),
        ]
    )
    async def pricealert(
        self,
        interaction: discord.Interaction,
        coin: str,
        direction: app_commands.Choice[str],
        price: app_commands.Range[float, 0.00000001, 1000000000000.0],
    ):
        try:
            symbol = coin.upper()
            coingecko.resolve_coin(symbol)
        except MarketDataError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        active = await db.get_crypto_price_alerts(interaction.user.id, active_only=True)
        if len(active) >= 10:
            await interaction.response.send_message(
                "You can have up to 10 active price alerts.", ephemeral=True
            )
            return
        alert_id = await db.create_crypto_price_alert(
            interaction.user.id, symbol, direction.value, float(price)
        )
        await interaction.response.send_message(
            f"🔔 Alert `#{alert_id}` set: **{symbol}** {direction.value} "
            f"${price:,.8f}. I’ll DM you once it crosses the target.",
            ephemeral=True,
        )

    @app_commands.command(name="alerts", description="List your price alerts")
    async def alerts(self, interaction: discord.Interaction):
        alerts = await db.get_crypto_price_alerts(interaction.user.id)
        if not alerts:
            await interaction.response.send_message("You have no price alerts.", ephemeral=True)
            return
        lines = [
            f"`#{alert['id']}` **{alert['symbol']}** {alert['direction']} "
            f"${alert['target_usd']:,.8f} · {alert['status']}"
            for alert in alerts[:20]
        ]
        await interaction.response.send_message(
            embed=discord.Embed(
                title="Your crypto price alerts",
                description="\n".join(lines),
                color=discord.Color.blurple(),
            ),
            ephemeral=True,
        )

    @app_commands.command(name="removealert", description="Remove one active price alert")
    @app_commands.describe(alert_id="The alert ID shown by /alerts")
    async def removealert(self, interaction: discord.Interaction, alert_id: int):
        if alert_id <= 0 or not await db.remove_crypto_price_alert(
            interaction.user.id, alert_id
        ):
            await interaction.response.send_message(
                "That active alert wasn’t found in your account.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"Removed price alert `#{alert_id}`.", ephemeral=True
        )

    @app_commands.command(name="txstatus", description="Look up a transaction on Blockchair")
    @app_commands.describe(network="Blockchain name", tx_hash="Transaction hash")
    @app_commands.choices(
        network=[
            app_commands.Choice(name=name.title(), value=name)
            for name in blockchair.NETWORKS
        ]
    )
    async def txstatus(
        self,
        interaction: discord.Interaction,
        network: app_commands.Choice[str],
        tx_hash: str,
    ):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            tx = await blockchair.transaction(network.value, tx_hash)
        except BlockchairError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        confirmations = tx.get("confirmations")
        status = f"{confirmations:,} confirmations" if confirmations is not None else "Indexed; confirmation count unavailable"
        embed = discord.Embed(
            title="Transaction lookup",
            description=f"**Network:** {network.name}\n**Status:** {status}",
            color=discord.Color.green(),
        )
        embed.add_field(name="Transaction", value=f"`{tx_hash}`", inline=False)
        if tx.get("time"):
            embed.add_field(name="Time", value=str(tx["time"]))
        embed.url = blockchair.explorer_url(network.value, tx_hash)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="payments", description="Show your bot payment history")
    async def payments(self, interaction: discord.Interaction):
        rows = await db.get_payment_history(interaction.user.id)
        if not rows:
            await interaction.response.send_message(
                "No bot payment records were found.", ephemeral=True
            )
            return
        description = "\n".join(
            f"`#{row['id']}` {row['coin']} · {row['status']} · {row['created_at'][:10]}"
            for row in rows[:15]
        )
        await interaction.response.send_message(
            embed=discord.Embed(
                title="Your bot payment history",
                description=description,
                color=discord.Color.blurple(),
            ),
            ephemeral=True,
        )

    @tasks.loop(seconds=60)
    async def price_alert_watcher(self):
        alerts = await db.get_active_crypto_price_alerts()
        symbols = {alert["symbol"] for alert in alerts}
        prices = {}
        for symbol in symbols:
            try:
                prices[symbol] = await coingecko.current_usd_price(symbol)
            except MarketDataError:
                continue
        for alert in alerts:
            current = prices.get(alert["symbol"])
            if current is None:
                continue
            crossed = (
                current >= alert["target_usd"]
                if alert["direction"] == "above"
                else current <= alert["target_usd"]
            )
            if not crossed:
                continue
            try:
                user = await self.bot.fetch_user(alert["user_id"])
                await user.send(
                    f"🔔 **{alert['symbol']}** is now ${current:,.8f}, "
                    f"{alert['direction']} your ${alert['target_usd']:,.8f} alert."
                )
            except discord.HTTPException:
                await db.mark_crypto_price_alert(alert["id"], "unreachable")
            else:
                await db.mark_crypto_price_alert(alert["id"], "triggered")


async def setup(bot: commands.Bot):
    await bot.add_cog(CryptoSlash(bot))

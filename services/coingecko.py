"""Small cached CoinGecko client for public market data."""

import asyncio
import time

import aiohttp

import config

BASE_URL = "https://api.coingecko.com/api/v3"
COIN_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "USDT": "tether",
    "USDC": "usd-coin",
    "SOL": "solana",
    "TRX": "tron",
    "LTC": "litecoin",
    "BNB": "binancecoin",
    "DOGE": "dogecoin",
    "XRP": "ripple",
    "ADA": "cardano",
    "AVAX": "avalanche-2",
    "DOT": "polkadot",
    "LINK": "chainlink",
    "TON": "the-open-network",
}

_cache: dict[tuple, tuple[float, object]] = {}
_locks: dict[tuple, asyncio.Lock] = {}


class MarketDataError(Exception):
    """Raised when CoinGecko cannot provide valid market data."""


def resolve_coin(symbol: str) -> str:
    coin_id = COIN_IDS.get(symbol.upper())
    if not coin_id:
        raise MarketDataError(f"Unsupported symbol `{symbol}`. Try one of: {', '.join(COIN_IDS)}.")
    return coin_id


async def _get(path: str, params: dict, ttl: int):
    key = (path, tuple(sorted(params.items())))
    cached = _cache.get(key)
    if cached and time.monotonic() - cached[0] < ttl:
        return cached[1]

    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        cached = _cache.get(key)
        if cached and time.monotonic() - cached[0] < ttl:
            return cached[1]
        headers = {}
        if config.COINGECKO_API_KEY:
            headers["x-cg-demo-api-key"] = config.COINGECKO_API_KEY
        timeout = aiohttp.ClientTimeout(total=12)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(
                    f"{BASE_URL}/{path}", params=params, headers=headers
                ) as response:
                    if response.status != 200:
                        raise MarketDataError(
                            f"Market data provider returned HTTP {response.status}; try again shortly."
                        )
                    data = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            raise MarketDataError("Market data is temporarily unavailable.") from error
        _cache[key] = (time.monotonic(), data)
        return data


async def coin_market(symbol: str) -> dict:
    coin_id = resolve_coin(symbol)
    data = await _get(
        "coins/markets",
        {
            "vs_currency": "usd",
            "ids": coin_id,
            "price_change_percentage": "24h",
        },
        60,
    )
    if not data:
        raise MarketDataError(f"No market data found for `{symbol.upper()}`.")
    return data[0]


async def market_chart(symbol: str, days: int = 1) -> list[tuple[int, float]]:
    coin_id = resolve_coin(symbol)
    data = await _get(
        f"coins/{coin_id}/market_chart",
        {"vs_currency": "usd", "days": days},
        300,
    )
    prices = data.get("prices")
    if not prices:
        raise MarketDataError(f"No price history found for `{symbol.upper()}`.")
    return [(int(timestamp), float(price)) for timestamp, price in prices]


async def current_usd_price(symbol: str) -> float:
    market = await coin_market(symbol)
    return float(market["current_price"])

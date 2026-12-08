CRYPTO_EMOJIS = {
    "usdc": "<:usdc:1575566430517067937>",
    "tron": "<:tronx:1575565475042173099>",
    "usdt": "<:tether:1575565388685512785>",
    "sol": "<:solana:1575565435661717675>",
    "money": "<:money_bag:1575917189364715741>",
    "ltc": "<:ltc:1575562911579897857>",
    "crypto": "<:combined_crypto_emoji:1575563958213935115>",
    "btc": "<:btc:1575565073458401321>",
    "bnb": "<:bnb:1575564266566590595>",
    "eth": "<:Ethereum:1575565013391908934>",
}


def crypto_emoji(bot, symbol: str) -> str:
    emoji = CRYPTO_EMOJIS.get(symbol.lower(), CRYPTO_EMOJIS["crypto"])
    emoji_id = emoji.rsplit(":", 1)[-1].rstrip(">")
    if bot.get_emoji(int(emoji_id)) is None:
        return "💱"
    return emoji

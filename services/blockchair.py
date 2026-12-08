"""Read-only Blockchair client for supported transaction lookups."""

import aiohttp
import re

import config

NETWORKS = {
    "bitcoin": "bitcoin",
    "litecoin": "litecoin",
    "ethereum": "ethereum",
}


class BlockchairError(Exception):
    """Raised when a transaction lookup cannot be completed."""


async def transaction(network: str, tx_hash: str) -> dict:
    chain = NETWORKS.get(network.lower())
    if not chain:
        raise BlockchairError(f"Unsupported network. Choose: {', '.join(NETWORKS)}.")
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", tx_hash) and not re.fullmatch(
        r"[0-9a-fA-F]{64}", tx_hash
    ):
        raise BlockchairError("Provide a valid transaction hash.")
    headers = {}
    if config.BLOCKCHAIR_API_KEY:
        headers["x-api-key"] = config.BLOCKCHAIR_API_KEY
    timeout = aiohttp.ClientTimeout(total=12)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                f"https://api.blockchair.com/{chain}/dashboards/transaction/{tx_hash}",
                headers=headers,
            ) as response:
                if response.status != 200:
                    raise BlockchairError(
                        f"Blockchair returned HTTP {response.status}; check the hash or try again."
                    )
                data = await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        raise BlockchairError("Transaction lookup is temporarily unavailable.") from error
    tx = (data.get("data") or {}).get(tx_hash, {}).get("transaction")
    if not tx:
        raise BlockchairError("Transaction was not found on that network.")
    return tx


def explorer_url(network: str, tx_hash: str) -> str:
    explorers = {
        "bitcoin": "https://blockchair.com/bitcoin/transaction/",
        "litecoin": "https://blockchair.com/litecoin/transaction/",
        "ethereum": "https://blockchair.com/ethereum/transaction/",
    }
    return explorers[network.lower()] + tx_hash

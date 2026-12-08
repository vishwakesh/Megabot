"""Read-only Ethereum Sepolia RPC helpers for externally owned wallets."""

from decimal import Decimal

import aiohttp

import config


class WalletRPCError(Exception):
    """Raised when the configured Sepolia RPC cannot provide a valid response."""


async def rpc_request(session: aiohttp.ClientSession, method: str, params: list):
    try:
        async with session.post(
            config.SEPOLIA_RPC_URL,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        ) as response:
            if response.status != 200:
                raise WalletRPCError(f"RPC returned HTTP {response.status}")
            data = await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        raise WalletRPCError("Could not reach the configured Sepolia RPC.") from error
    if not isinstance(data, dict) or data.get("error"):
        raise WalletRPCError("Sepolia RPC rejected the request or returned an invalid response.")
    if "result" not in data:
        raise WalletRPCError("Sepolia RPC returned an invalid response.")
    return data["result"]


async def _native_balance(address: str, request):
    chain_id = await request("eth_chainId", [])
    if not isinstance(chain_id, str):
        raise WalletRPCError("Sepolia RPC returned an invalid chain ID.")
    try:
        if int(chain_id, 16) != config.SEPOLIA_CHAIN_ID:
            raise WalletRPCError("The configured RPC is not connected to Ethereum Sepolia.")
    except ValueError as error:
        raise WalletRPCError("Sepolia RPC returned an invalid chain ID.") from error

    balance = await request("eth_getBalance", [address, "latest"])
    if not isinstance(balance, str) or not balance.startswith("0x"):
        raise WalletRPCError("Sepolia RPC returned an invalid balance.")
    try:
        balance_wei = int(balance, 16)
    except ValueError as error:
        raise WalletRPCError("Sepolia RPC returned an invalid balance.") from error
    if balance_wei < 0:
        raise WalletRPCError("Sepolia RPC returned an invalid balance.")
    return balance_wei


async def get_native_balance(address: str) -> int:
    if not config.SEPOLIA_RPC_URL:
        raise WalletRPCError("Set SEPOLIA_RPC_URL to enable Sepolia balance lookups.")
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        return await _native_balance(
            address, lambda method, params: rpc_request(session, method, params)
        )


def format_eth_balance(balance_wei: int) -> str:
    return f"{Decimal(balance_wei) / Decimal(10**18):,.6f}"

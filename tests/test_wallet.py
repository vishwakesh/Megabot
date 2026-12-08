import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from eth_account import Account
from eth_account.messages import encode_defunct

import config
from utils import db
from utils.wallet_rpc import WalletRPCError, _native_balance, format_eth_balance
from utils.wallet_security import WalletSignatureError, verify_signed_challenge


class WalletSignatureTests(unittest.TestCase):
    def test_valid_signature_recovers_address(self):
        account = Account.create()
        challenge = "Moonpetal wallet test nonce"
        signature = "0x" + Account.sign_message(
            encode_defunct(text=challenge), account.key
        ).signature.hex()

        self.assertEqual(
            verify_signed_challenge(challenge, account.address, signature),
            account.address,
        )

    def test_signature_cannot_verify_a_different_address(self):
        account = Account.create()
        other_account = Account.create()
        challenge = "Moonpetal wallet test nonce"
        signature = "0x" + Account.sign_message(
            encode_defunct(text=challenge), account.key
        ).signature.hex()

        with self.assertRaises(WalletSignatureError):
            verify_signed_challenge(challenge, other_account.address, signature)

    def test_rejects_malformed_address_or_signature(self):
        with self.assertRaises(WalletSignatureError):
            verify_signed_challenge("challenge", "not-an-address", "0x1234")


class WalletDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_data_dir = config.DATA_DIR
        self.old_db_path = config.DB_PATH
        config.DATA_DIR = self.temp_dir.name
        config.DB_PATH = str(Path(self.temp_dir.name) / "wallet-test.db")
        await db.init_db()

    async def asyncTearDown(self):
        config.DATA_DIR = self.old_data_dir
        config.DB_PATH = self.old_db_path
        self.temp_dir.cleanup()

    async def test_wallet_session_is_single_use_and_address_is_persisted(self):
        account = Account.create()
        challenge = "unique signed challenge"
        expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        await db.create_wallet_session(42, challenge, expires)

        connected = await db.complete_wallet_connection(
            42, account.address, config.SEPOLIA_CHAIN_ID, challenge
        )
        replayed = await db.complete_wallet_connection(
            42, account.address, config.SEPOLIA_CHAIN_ID, challenge
        )

        self.assertTrue(connected)
        self.assertFalse(replayed)
        wallets = await db.get_wallet_connections(42)
        self.assertEqual([wallet["address"] for wallet in wallets], [account.address])
        self.assertIsNone(await db.get_wallet_session(42))

    async def test_expired_session_cannot_connect(self):
        challenge = "expired challenge"
        expires = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        await db.create_wallet_session(42, challenge, expires)

        connected = await db.complete_wallet_connection(
            42, Account.create().address, config.SEPOLIA_CHAIN_ID, challenge
        )

        self.assertFalse(connected)

    async def test_balance_cache_expires(self):
        address = Account.create().address
        await db.cache_wallet_balance(address, config.SEPOLIA_CHAIN_ID, "123")
        self.assertEqual(
            (await db.get_cached_wallet_balance(address, config.SEPOLIA_CHAIN_ID))[
                "balance_wei"
            ],
            "123",
        )
        async with __import__("aiosqlite").connect(config.DB_PATH) as connection:
            await connection.execute(
                "UPDATE wallet_balance_cache SET updated_at = ? WHERE address = ?",
                ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), address),
            )
            await connection.commit()
        self.assertIsNone(
            await db.get_cached_wallet_balance(address, config.SEPOLIA_CHAIN_ID)
        )


class WalletRPCTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_balance_only_from_sepolia(self):
        calls = []

        async def rpc(method, params):
            calls.append((method, params))
            return {
                "eth_chainId": hex(config.SEPOLIA_CHAIN_ID),
                "eth_getBalance": hex(1500000000000000000),
            }[method]

        result = await _native_balance("0x" + "1" * 40, rpc)

        self.assertEqual(result, 1500000000000000000)
        self.assertEqual(calls[-1][1], ["0x" + "1" * 40, "latest"])
        self.assertEqual(format_eth_balance(result), "1.500000")

    async def test_rejects_wrong_network(self):
        async def rpc(method, params):
            return hex(1)

        with self.assertRaises(WalletRPCError):
            await _native_balance("0x" + "1" * 40, rpc)


class WalletPremiumTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_bypasses_premium_but_not_blacklist(self):
        with (
            patch.object(config, "OWNER_IDS", [7]),
            patch("utils.checks.db.is_blacklisted", new=AsyncMock(return_value=False)),
            patch("utils.checks.db.is_user_premium", new=AsyncMock()) as is_premium,
        ):
            from utils.checks import has_premium_access

            self.assertTrue(await has_premium_access(7, 100))
            is_premium.assert_not_awaited()

        with (
            patch.object(config, "OWNER_IDS", [7]),
            patch("utils.checks.db.is_blacklisted", new=AsyncMock(return_value=True)),
        ):
            self.assertFalse(await has_premium_access(7, 100))


if __name__ == "__main__":
    unittest.main()

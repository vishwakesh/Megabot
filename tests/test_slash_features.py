import tempfile
import unittest
from pathlib import Path

import config
import discord
from discord import app_commands
from discord.ext import commands
from cogs.utility_slash import calculate
from main import SLASH_COGS
from services.media import MediaError, _validate_video_url
from utils import db


class CalculatorTests(unittest.TestCase):
    def test_arithmetic_and_unit_conversions(self):
        self.assertEqual(calculate("2 * (3 + 4)"), "14")
        self.assertEqual(calculate("1 km to mi"), "0.62137119 mi")
        self.assertEqual(calculate("0 c to f"), "32 f")

    def test_rejects_code_and_incompatible_units(self):
        with self.assertRaises(ValueError):
            calculate("__import__('os').system('echo unsafe')")
        with self.assertRaises(ValueError):
            calculate("1 kg to km")
        with self.assertRaises(ValueError):
            calculate(f"{'9' * 100} ** 100")


class SlashDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_data_dir = config.DATA_DIR
        self.old_db_path = config.DB_PATH
        config.DATA_DIR = self.temp_dir.name
        config.DB_PATH = str(Path(self.temp_dir.name) / "slash-test.db")
        await db.init_db()

    async def asyncTearDown(self):
        config.DATA_DIR = self.old_data_dir
        config.DB_PATH = self.old_db_path
        self.temp_dir.cleanup()

    async def test_alert_is_owned_by_creator_and_can_be_removed(self):
        alert_id = await db.create_crypto_price_alert(5, "BTC", "above", 100000)
        self.assertEqual(len(await db.get_crypto_price_alerts(5, active_only=True)), 1)
        self.assertFalse(await db.remove_crypto_price_alert(6, alert_id))
        self.assertTrue(await db.remove_crypto_price_alert(5, alert_id))
        self.assertEqual((await db.get_crypto_price_alerts(5))[0]["status"], "removed")

    async def test_economy_transfer_and_bank_operations_are_atomic(self):
        self.assertFalse(await db.transfer_user_balance(5, 6, 9, 101))
        self.assertTrue(await db.transfer_user_balance(5, 6, 9, 50))
        sender = await db.get_user(5, 9)
        recipient = await db.get_user(6, 9)
        self.assertEqual((sender["balance"], recipient["balance"]), (50, 150))
        self.assertTrue(await db.move_bank_balance(6, 9, 40, deposit=True))
        self.assertTrue(await db.move_bank_balance(6, 9, 25, deposit=False))
        recipient = await db.get_user(6, 9)
        self.assertEqual((recipient["balance"], recipient["bank"]), (135, 15))

    async def test_daily_claim_has_cooldown(self):
        self.assertEqual(await db.claim_daily_balance(5, 9), (True, 200))
        claimed, remaining = await db.claim_daily_balance(5, 9)
        self.assertFalse(claimed)
        self.assertGreater(remaining, 0)

    async def test_startup_cogs_register_exactly_fifty_slash_commands(self):
        bot = commands.Bot(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents.none(),
            help_command=None,
        )
        try:
            for name in SLASH_COGS:
                await bot.load_extension(f"cogs.{name}")
            commands_list = [
                command
                for command in bot.tree.walk_commands()
                if not isinstance(command, app_commands.Group)
            ]
            self.assertEqual(len(commands_list), 50)
            self.assertEqual(len(bot.commands), 0)
        finally:
            await bot.close()


class MediaURLTests(unittest.TestCase):
    def test_video_downloader_restricts_schemes_and_hosts(self):
        self.assertEqual(
            _validate_video_url("https://youtu.be/example"),
            "https://youtu.be/example",
        )
        for url in (
            "http://youtube.com/watch?v=example",
            "https://127.0.0.1/video",
            "https://example.com/video",
        ):
            with self.subTest(url=url), self.assertRaises(MediaError):
                _validate_video_url(url)


if __name__ == "__main__":
    unittest.main()

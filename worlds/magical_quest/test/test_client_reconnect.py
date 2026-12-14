import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from .. import Ram, RomData
from ..Client import IDENTITY_LENGTH, MagicalQuestSNIClient


def _fake_rom(identity: bytes):
    async def snes_read(ctx, address, size):
        if address == Ram.ROM_START + RomData.HEADER_TITLE_OFFSET:
            return RomData.CONFIG_SIGNATURE
        if address == Ram.ROM_START + RomData.IDENTITY_BASE:
            return identity
        if address == Ram.ROM_START + RomData.MAX_HEALTH_TABLE_OFFSET:
            return bytes([3])
        return bytes(size)
    return snes_read


class TestSnesReconnect(unittest.TestCase):
    """SNIClient clears ctx.rom whenever the SNES connection drops (emulator restart, /snes). The server does not
    resend ReceivedItems then, so the handler must not forget it already has the item history for the same ROM."""

    def validate(self, handler: MagicalQuestSNIClient, ctx, identity: bytes) -> bool:
        with mock.patch("SNIClient.snes_read", _fake_rom(identity)), \
                mock.patch("worlds.magical_quest.Client.gui.attach"):
            return asyncio.run(handler.validate_rom(ctx))

    def setUp(self) -> None:
        self.handler = MagicalQuestSNIClient()
        self.ctx = SimpleNamespace(rom=None, game=None, items_handling=None, allow_collect=False,
                                   command_processor=None)
        self.rom_a = b"A" * IDENTITY_LENGTH
        self.assertTrue(self.validate(self.handler, self.ctx, self.rom_a))
        self.handler.items_synced = True          # the server's ReceivedItems arrived

    def test_same_rom_after_snes_drop_stays_synced(self) -> None:
        self.ctx.rom = None                       # what snes_disconnect does
        self.assertTrue(self.validate(self.handler, self.ctx, self.rom_a))
        self.assertTrue(self.handler.items_synced)
        self.assertEqual(self.ctx.rom, self.rom_a)

    def test_different_rom_waits_for_a_new_item_history(self) -> None:
        self.ctx.rom = None
        self.assertTrue(self.validate(self.handler, self.ctx, b"B" * IDENTITY_LENGTH))
        self.assertFalse(self.handler.items_synced)


if __name__ == "__main__":
    unittest.main()

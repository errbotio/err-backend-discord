import importlib.metadata
import logging
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from errbot.backend_plugin_manager import BackendPluginManager
from errbot.bootstrap import CORE_BACKENDS, bot_config_defaults
from errbot.core import ErrBot
from errbot.utils import entry_point_plugins, find_roots

log = logging.getLogger(__name__)

try:
    from err_backend_discord import DiscordBackend

    class MockedDiscordBackend(DiscordBackend):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.test_msgs = []
            self.bot_identifier = MagicMock()

except SystemExit:
    log.exception("Can't import discord backend for testing")


def _make_config(tmp_path):
    # reset the config every time
    sys.modules.pop("errbot.config-template", None)
    __import__("errbot.config-template")
    config = sys.modules["errbot.config-template"]
    bot_config_defaults(config)
    config.BOT_DATA_DIR = str(tmp_path)
    config.BOT_LOG_FILE = os.path.join(str(tmp_path), "log.txt")
    config.BOT_EXTRA_PLUGIN_DIR = []
    config.BOT_LOG_LEVEL = logging.DEBUG
    config.BOT_IDENTITY = {
        "token": "token_abcd",
        "initial_intents": "default",
        "intents": [],
    }
    config.BOT_ASYNC = False
    config.BOT_PREFIX = "!"
    config.CHATROOM_FN = "test_room"
    return config


@pytest.fixture
def backend(tmp_path):
    config = _make_config(tmp_path)
    return MockedDiscordBackend(config)


class TestPackaging:
    def test_entry_point_registered(self):
        eps = importlib.metadata.entry_points(group="errbot.backend_plugins")
        names = [ep.name for ep in eps]
        assert "discord" in names

        ep = next(ep for ep in eps if ep.name == "discord")
        plugin_cls = ep.load()
        assert plugin_cls is DiscordBackend
        assert plugin_cls.__name__ == "DiscordBackend"

    def test_entry_point_discovers_plug_file(self):
        paths = entry_point_plugins("errbot.backend_plugins")
        plug_files = [
            Path(p) / "err_backend_discord.plug" for p in paths if (Path(p) / "err_backend_discord.plug").exists()
        ]
        assert plug_files, "Expected err_backend_discord.plug to be discoverable via errbot.backend_plugins entry point"

    def test_repo_root_discovers_plug_file(self):
        repo_root = Path(__file__).resolve().parent.parent
        roots = find_roots(str(repo_root))
        expected = str(repo_root / "src" / "err_backend_discord")
        assert expected in roots

    def test_backend_plugin_manager_loads_via_entry_point(self, tmp_path):
        config = _make_config(tmp_path)
        bpm = BackendPluginManager(config, "errbot.backends", "Discord", ErrBot, CORE_BACKENDS)
        plugin = bpm.load_plugin()
        assert isinstance(plugin, ErrBot)
        assert plugin.__class__.__name__ == "DiscordBackend"


def test_build_identifier(backend):
    with (
        patch("err_backend_discord.err_backend_discord.DiscordPerson") as mock_person,
        patch("err_backend_discord.err_backend_discord.DiscordRoom") as mock_room,
    ):
        # Test userid mention format: <@userid>
        backend.build_identifier("<@1234567890>")
        mock_person.assert_called_with(user_id="1234567890")

        # Test channelid mention format: <#channelid>
        backend.build_identifier("<#9876543210>")
        mock_room.assert_called_with(channel_id="9876543210")

        # Test unsupported identification
        with pytest.raises(ValueError):
            backend.build_identifier("<invalid>")

        # Test raw text channel general format: #channel
        backend.build_identifier("#general")
        mock_room.assert_called_with("general")

        # Test channel on specific guild format: #channel@guild_id
        backend.build_identifier("#general@1234")
        mock_room.assert_called_with("general", "1234")

        # Test username with discriminator: @user#discriminator
        backend.build_identifier("@someone#1234")
        mock_person.assert_called_with(username="someone", discriminator="1234")

        # Test username without discriminator: @user
        backend.build_identifier("@someone")
        mock_person.assert_called_with(username="someone")


def todo_extract_identifiers(backend):
    raise NotImplementedError


def todo_send_message(backend):
    raise NotImplementedError

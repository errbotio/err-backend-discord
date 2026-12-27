import importlib.metadata
import logging
import os
import pickle
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import discord
import pytest
from errbot.backend_plugin_manager import BackendPluginManager
from errbot.backends.base import Person, Room, RoomOccupant
from errbot.bootstrap import CORE_BACKENDS, bot_config_defaults
from errbot.core import ErrBot
from errbot.storage.shelf import ShelfStoragePlugin
from errbot.utils import entry_point_plugins, find_roots

from err_backend_discord.discordlib.person import DiscordPerson, DiscordSender
from err_backend_discord.discordlib.room import DiscordCategory, DiscordRoom, DiscordRoomOccupant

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
        with patch.object(backend, "_resolve_room_by_name") as mock_resolve:
            backend.build_identifier("#general")
            mock_resolve.assert_called_once_with("general")

        # Test channel on specific guild format: #channel@guild_id
        backend.build_identifier("#general@1234")
        mock_room.assert_called_with("general", "1234")

        # Test username with discriminator: @user#discriminator
        backend.build_identifier("@someone#1234")
        mock_person.assert_called_with(username="someone", discriminator="1234")

        # Test username with modern #0 discriminator: @user#0
        backend.build_identifier("@someone#0")
        mock_person.assert_called_with(username="someone", discriminator="0")

        # Test username without discriminator: @user
        backend.build_identifier("@someone")
        mock_person.assert_called_with(username="someone")

        # Test bare Person str() representations (modern #0 and legacy 4-digit)
        backend.build_identifier("errbot#0")
        mock_person.assert_called_with(username="errbot", discriminator="0")

        backend.build_identifier("errbot#1234")
        mock_person.assert_called_with(username="errbot", discriminator="1234")

        # Test nickname mention format: <@!userid>
        backend.build_identifier("<@!1234567890>")
        mock_person.assert_called_with(user_id="1234567890")

        # Test invalid representations
        for invalid in ("", "plain_text", "alice#abc", "alice#123", "alice#12345", "alice#0@", "alice@general"):
            with pytest.raises(ValueError):
                backend.build_identifier(invalid)


def _setup_live_discord_backend(tmp_path, user_discriminator="0", bot_discriminator="1234"):
    config = _make_config(tmp_path)
    config.BOT_IDENTITY["intents"] = ["members", "message_content"]
    backend = DiscordBackend(config)
    backend.initialise_client()
    state = DiscordBackend.client._connection

    bot_data = {
        "id": "111111111111111111",
        "username": "errbot",
        "discriminator": bot_discriminator,
        "avatar": None,
        "bot": True,
    }
    user_data = {
        "id": "222222222222222222",
        "username": "alice",
        "discriminator": user_discriminator,
        "avatar": None,
        "bot": False,
    }
    guild1_data = {
        "id": "333333333333333333",
        "name": "Guild One",
        "icon": None,
        "splash": None,
        "owner_id": "222222222222222222",
        "afk_timeout": 300,
        "verification_level": 0,
        "default_message_notifications": 0,
        "explicit_content_filter": 0,
        "roles": [],
        "emojis": [],
        "features": [],
        "mfa_level": 0,
        "system_channel_flags": 0,
        "channels": [
            {
                "id": "444444444444444444",
                "type": 0,
                "name": "general",
                "position": 0,
                "permission_overwrites": [],
                "topic": "General chat",
                "nsfw": False,
            },
            {
                "id": "444444444444444445",
                "type": 4,
                "name": "topics",
                "position": 1,
                "permission_overwrites": [],
                "nsfw": False,
            },
        ],
        "members": [
            {
                "user": bot_data,
                "roles": [],
                "joined_at": "2024-01-01T00:00:00+00:00",
                "deaf": False,
                "mute": False,
                "flags": 0,
            },
            {
                "user": user_data,
                "roles": [],
                "joined_at": "2024-01-01T00:00:00+00:00",
                "deaf": False,
                "mute": False,
                "flags": 0,
            },
        ],
    }
    guild2_data = {
        **guild1_data,
        "id": "555555555555555555",
        "name": "Guild Two",
        "channels": [
            {
                "id": "666666666666666666",
                "type": 0,
                "name": "general",
                "position": 0,
                "permission_overwrites": [],
                "topic": "Second guild general",
                "nsfw": False,
            },
            {
                "id": "666666666666666667",
                "type": 0,
                "name": "unique-room",
                "position": 1,
                "permission_overwrites": [],
                "topic": "Unique room",
                "nsfw": False,
            },
        ],
    }

    state.user = discord.ClientUser(state=state, data=bot_data)
    state._add_guild(state._add_guild_from_data(guild1_data))
    state._add_guild(state._add_guild_from_data(guild2_data))
    backend.bot_identifier = DiscordPerson(DiscordBackend.client.user.id)
    return backend, config


@pytest.fixture
def restore_discord_clients():
    saved = {
        "backend": DiscordBackend.client,
        "sender": DiscordSender.client,
        "person": DiscordPerson.__dict__.get("client"),
        "room": DiscordRoom.client,
        "occupant": DiscordRoomOccupant.__dict__.get("client"),
        "category": DiscordCategory.client,
    }
    yield
    DiscordBackend.client = saved["backend"]
    DiscordSender.client = saved["sender"]
    if saved["person"] is not None:
        DiscordPerson.client = saved["person"]
    DiscordRoom.client = saved["room"]
    if saved["occupant"] is not None:
        DiscordRoomOccupant.client = saved["occupant"]
    DiscordCategory.client = saved["category"]


class TestIdentifierCompliance:
    @pytest.mark.parametrize(
        ("user_disc", "bot_disc"),
        [
            ("0", "0"),
            ("0", "1234"),
            ("1234", "0"),
            ("5678", "1234"),
        ],
    )
    def test_person_round_trip_and_shelf_storage(self, tmp_path, restore_discord_clients, user_disc, bot_disc):
        backend, config = _setup_live_discord_backend(
            tmp_path, user_discriminator=user_disc, bot_discriminator=bot_disc
        )
        user = DiscordPerson(222222222222222222)
        bot = backend.bot_identifier

        assert isinstance(user, Person)
        assert isinstance(bot, Person)
        assert str(user) == f"alice#{user_disc}"
        assert str(bot) == f"errbot#{bot_disc}"

        # str -> build_identifier round-trip
        assert backend.build_identifier(str(user)) == user
        assert backend.build_identifier(str(bot)) == bot
        assert backend.build_identifier(f"<@{user.id}>") == user
        assert backend.build_identifier(f"@{user}") == user

        # pickle (protocol 2 & highest) and ShelfStoragePlugin round-trip
        assert pickle.loads(pickle.dumps(user, protocol=2)) == user
        assert pickle.loads(pickle.dumps(bot, protocol=2)) == bot

        shelf = ShelfStoragePlugin(config).open("test_person")
        try:
            shelf.set("user", user)
            shelf.set("bot", bot)
            assert shelf.get("user") == user
            assert shelf.get("bot") == bot
        finally:
            shelf.close()

    @pytest.mark.parametrize("channel_id", [444444444444444444, 666666666666666666])
    def test_room_and_category_round_trip_and_shelf_storage(self, tmp_path, restore_discord_clients, channel_id):
        backend, config = _setup_live_discord_backend(tmp_path)
        room = DiscordRoom.from_id(channel_id)

        assert isinstance(room, Room)
        assert str(room) == f"<#{channel_id}>"

        # str -> build_identifier & str -> query_room round-trips (including multi-guild #general)
        built = backend.build_identifier(str(room))
        queried = backend.query_room(str(room))
        assert isinstance(built, Room)
        assert built == room
        assert queried == room

        # Explicit #channel@guild_id in query_room
        assert backend.query_room(f"#{room.name}@{room.guild}") == room

        # Unique #channel name resolution and whitespace trimming in build_identifier
        unique_room = DiscordRoom.from_id(666666666666666667)
        assert backend.build_identifier("#unique-room") == unique_room
        assert backend.build_identifier(f"  <#{channel_id}>  ") == room

        # Hashability and uncreated room reflexivity
        assert hash(built) == hash(room)
        assert room in {built}
        uncreated_a = DiscordRoom.__new__(DiscordRoom)
        uncreated_a._channel_id = None
        uncreated_a._guild_id = 333333333333333333
        uncreated_a._channel_name = "future-chan"
        uncreated_a.discord_channel = None
        uncreated_b = DiscordRoom.__new__(DiscordRoom)
        uncreated_b._channel_id = None
        uncreated_b._guild_id = 333333333333333333
        uncreated_b._channel_name = "future-chan"
        uncreated_b.discord_channel = None
        assert uncreated_a == uncreated_a
        assert uncreated_a == uncreated_b
        assert hash(uncreated_a) == hash(uncreated_b)

        # Category round-trip
        category = DiscordCategory.from_id(444444444444444445)
        queried_cat = backend.query_room(str(category))
        assert isinstance(queried_cat, DiscordCategory)
        assert queried_cat == category

        # ShelfStoragePlugin round-trip with real discord.TextChannel / CategoryChannel
        shelf = ShelfStoragePlugin(config).open("test_room")
        try:
            shelf.set("room", room)
            shelf.set("category", category)
            assert shelf.get("room") == room
            assert shelf.get("category") == category
        finally:
            shelf.close()

    @pytest.mark.parametrize(
        ("user_disc", "channel_id"),
        [
            ("0", 444444444444444444),
            ("0", 666666666666666666),
            ("1234", 444444444444444444),
        ],
    )
    def test_room_occupant_round_trip_and_shelf_storage(self, tmp_path, restore_discord_clients, user_disc, channel_id):
        backend, config = _setup_live_discord_backend(tmp_path, user_discriminator=user_disc)
        occupant = DiscordRoomOccupant(222222222222222222, channel_id)
        person = DiscordPerson(222222222222222222)

        assert isinstance(occupant, Person)
        assert isinstance(occupant, RoomOccupant)
        assert isinstance(occupant.room, Room)
        assert occupant != person
        assert person != occupant
        assert str(occupant) == f"alice#{user_disc}@<#{channel_id}>"

        # str -> build_identifier round-trip and hashability
        built = backend.build_identifier(str(occupant))
        assert isinstance(built, DiscordRoomOccupant)
        assert built == occupant
        assert hash(built) == hash(occupant)
        assert hash(person) == hash(DiscordPerson(222222222222222222))
        assert {person, occupant} == {DiscordPerson(222222222222222222), built}

        # Additional supported occupant string formats
        assert backend.build_identifier(f"<@{occupant.id}>@<#{channel_id}>") == occupant
        assert backend.build_identifier(f"@{occupant}") == occupant
        assert backend.build_identifier(f"alice#{user_disc}@#general@{occupant.room.guild}") == occupant

        # Channel name resolution for a unique channel across guilds
        unique_occ = DiscordRoomOccupant(222222222222222222, 666666666666666667)
        assert backend.build_identifier(f"alice#{user_disc}@unique-room") == unique_occ

        # ShelfStoragePlugin round-trip with real discord.py objects
        shelf = ShelfStoragePlugin(config).open("test_occupant")
        try:
            shelf.set("occupant", occupant)
            restored = shelf.get("occupant")
            assert isinstance(restored, DiscordRoomOccupant)
            assert restored == occupant
        finally:
            shelf.close()


def todo_extract_identifiers(backend):
    raise NotImplementedError


def todo_send_message(backend):
    raise NotImplementedError

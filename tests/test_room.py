import logging
import pickle
from unittest.mock import MagicMock, patch

import pytest

from err_backend_discord.discordlib.person import DiscordPerson
from err_backend_discord.discordlib.room import DiscordCategory, DiscordRoom, DiscordRoomOccupant

log = logging.getLogger(__name__)


@pytest.fixture
def discord_room():
    room = DiscordRoom
    setattr(room, "client", MagicMock())
    return room


def test_create_room_without_arguments():
    with pytest.raises(ValueError) as excinfo:
        DiscordRoom()
    assert "A name or channel id + guild id is required to create a Room." in str(excinfo.value)


def test_create_room_with_name_only():
    with pytest.raises(ValueError) as excinfo:
        DiscordRoom(channel_name="#testing_ground")
    assert "A name or channel id + guild id is required to create a Room." in str(excinfo.value)


def test_create_room_with_guild_only():
    with pytest.raises(ValueError) as excinfo:
        DiscordRoom(guild_id="1234567890123456789")
    assert "A name or channel id + guild id is required to create a Room." in str(excinfo.value)


def test_create_room_with_id(discord_room):
    room = discord_room(channel_id="1234567890132456789")
    assert room.id == 1234567890132456789


def test_create_room_with_name_and_guild_id(discord_room):
    mock_guild = MagicMock()
    mock_channel = MagicMock()
    mock_channel.name = "#testing_ground"
    mock_channel.id = 1234567890132456789
    mock_guild.channels = [mock_channel]
    DiscordRoom.client.get_guild.return_value = mock_guild

    room = discord_room(channel_name="#testing_ground", guild_id="2345678901234567890")
    assert room.id == 1234567890132456789


def test_room_from_id_accepts_str_and_int():
    mock_channel = MagicMock(id=444444444444444444)
    mock_channel.name = "general"
    mock_channel.guild = MagicMock(id=333333333333333333)
    mock_client = MagicMock()
    mock_client.get_channel.side_effect = lambda cid: mock_channel if cid == 444444444444444444 else None

    with patch.object(DiscordRoom, "client", mock_client):
        room_from_str = DiscordRoom.from_id("444444444444444444")
        room_from_int = DiscordRoom.from_id(444444444444444444)
        assert room_from_str == room_from_int
        assert str(room_from_str) == "<#444444444444444444>"
        assert room_from_str.name == "general"


@pytest.mark.parametrize("protocol", [2, pickle.HIGHEST_PROTOCOL])
def test_room_and_category_pickle_round_trip(protocol):
    mock_channel = MagicMock(id=444444444444444444)
    mock_channel.name = "general"
    mock_channel.guild = MagicMock(id=333333333333333333)
    mock_client = MagicMock()
    mock_client.get_channel.return_value = mock_channel

    with patch.object(DiscordRoom, "client", mock_client):
        room = DiscordRoom.from_id(444444444444444444)
        cat = DiscordCategory.from_id(444444444444444444)
        room_data = pickle.dumps(room, protocol=protocol)
        cat_data = pickle.dumps(cat, protocol=protocol)

        restored_room = pickle.loads(room_data)
        restored_cat = pickle.loads(cat_data)
        assert restored_room == room
        assert str(restored_room) == "<#444444444444444444>"
        assert restored_room.discord_channel is mock_channel
        assert isinstance(restored_cat, DiscordCategory)
        assert restored_cat == cat

    with patch.object(DiscordRoom, "client", None):
        offline_room = pickle.loads(room_data)
        assert offline_room == room
        assert offline_room.discord_channel is None
        assert offline_room.name == "general"
        assert offline_room.guild == 333333333333333333
        assert offline_room.exists is False
        assert str(offline_room) == "<#444444444444444444>"


@pytest.mark.parametrize("protocol", [2, pickle.HIGHEST_PROTOCOL])
def test_room_occupant_str_eq_and_pickle(protocol):
    mock_user = MagicMock(id=222222222222222222, discriminator="0")
    mock_user.name = "alice"
    mock_channel = MagicMock(id=444444444444444444)
    mock_channel.name = "general"
    mock_channel.guild = MagicMock(id=333333333333333333)

    mock_client = MagicMock()
    mock_client.get_user.return_value = mock_user
    mock_client.get_channel.return_value = mock_channel

    with (
        patch.object(DiscordPerson, "client", mock_client),
        patch.object(DiscordRoom, "client", mock_client),
    ):
        occupant = DiscordRoomOccupant("222222222222222222", "444444444444444444")
        assert str(occupant) == "alice#0@<#444444444444444444>"
        assert occupant.room.id == 444444444444444444

        data = pickle.dumps(occupant, protocol=protocol)
        restored = pickle.loads(data)
        assert isinstance(restored, DiscordRoomOccupant)
        assert restored == occupant
        assert str(restored) == str(occupant)

    with (
        patch.object(DiscordPerson, "client", None),
        patch.object(DiscordRoom, "client", None),
    ):
        offline = pickle.loads(data)
        assert offline == occupant
        assert offline.username == "alice"
        assert offline.room.name == "general"
        assert str(offline) == "alice#0@<#444444444444444444>"

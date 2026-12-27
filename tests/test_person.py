import logging
import pickle
from unittest.mock import MagicMock, patch

import pytest

from err_backend_discord.discordlib.person import DiscordPerson
from err_backend_discord.discordlib.room import DiscordRoom, DiscordRoomOccupant

log = logging.getLogger(__name__)


@pytest.fixture(autouse=True)
def mock_client():
    with patch("err_backend_discord.discordlib.person.DiscordPerson.client", MagicMock()) as mock:
        yield mock


def test_wrong_userid():
    with pytest.raises(ValueError):
        DiscordPerson(user_id="abc")


def test_create_person_without_args():
    with pytest.raises(ValueError):
        DiscordPerson()


def test_create_person_with_username_only():
    with pytest.raises(LookupError):
        DiscordPerson(username="someone")


def test_create_person_with_discriminator_only():
    with pytest.raises(ValueError):
        DiscordPerson(discriminator="#1234")


@pytest.mark.parametrize(
    "id_val",
    [
        123456789012345,  # 15 digits
        1234567890123456,  # 16 digits
        12345678901234567,  # 17 digits
        123456789012345678,  # 18 digits
        12345678901234567890,  # 20 digits
    ],
)
def test_create_person_with_valid_id(mock_client, id_val):
    mock_user = MagicMock()
    mock_user.id = id_val
    mock_client.get_user.return_value = mock_user
    person = DiscordPerson(user_id=str(id_val))
    assert person.id == id_val


def test_create_person_username_and_discriminator(mock_client):
    mock_user = MagicMock()
    mock_user.id = 123456789012345678
    mock_user.name = "someone"
    mock_user.discriminator = "1234"

    with patch.object(DiscordPerson, "resolve_username", return_value=mock_user):
        mock_client.get_user.return_value = mock_user
        person = DiscordPerson(username="someone", discriminator="1234")
        assert person.id == 123456789012345678
        assert person.username == "someone"


@pytest.mark.parametrize("discriminator", ["0", "1234"])
def test_create_person_resolves_modern_and_legacy_discriminators(mock_client, discriminator):
    mock_user = MagicMock()
    mock_user.id = 123456789012345678
    mock_user.name = "alice"
    mock_user.discriminator = discriminator

    mock_client.get_all_members.return_value = [mock_user]
    mock_client.users = []
    mock_client.user = None
    mock_client.get_user.return_value = mock_user

    person = DiscordPerson(username="alice", discriminator=discriminator)
    assert person.id == 123456789012345678
    assert person.username == "alice"
    assert person.discriminator == discriminator
    assert str(person) == f"alice#{discriminator}"


def test_resolve_username_falls_back_to_bot_user(mock_client):
    bot_user = MagicMock()
    bot_user.id = 111111111111111111
    bot_user.name = "errbot"
    bot_user.discriminator = "0"

    mock_client.get_all_members.return_value = []
    mock_client.users = []
    mock_client.user = bot_user
    mock_client.get_user.return_value = None

    person = DiscordPerson(username="errbot", discriminator="0")
    assert person.id == 111111111111111111
    assert str(person) == "errbot#0"


def test_person_equality_and_occupant_inequality(mock_client):
    user1 = MagicMock(id=111111111111111111, discriminator="0")
    user1.name = "alice"
    user2 = MagicMock(id=222222222222222222, discriminator="0")
    user2.name = "bob"
    channel = MagicMock(id=333333333333333333)
    channel.name = "general"
    channel.guild = MagicMock(id=444444444444444444)

    mock_client.get_user.side_effect = lambda uid: {user1.id: user1, user2.id: user2}.get(uid)

    p1 = DiscordPerson(user_id=str(user1.id))
    p1_copy = DiscordPerson(user_id=str(user1.id))
    p2 = DiscordPerson(user_id=str(user2.id))

    assert p1 == p1_copy
    assert p1 != p2
    assert p1 != "alice#0"

    with patch.object(DiscordRoom, "client", mock_client):
        mock_client.get_channel.return_value = channel
        occupant = DiscordRoomOccupant(str(user1.id), str(channel.id))
        assert p1 != occupant
        assert occupant != p1


@pytest.mark.parametrize("protocol", [2, pickle.HIGHEST_PROTOCOL])
def test_person_pickle_round_trip(mock_client, protocol):
    mock_user = MagicMock(id=123456789012345678, discriminator="0")
    mock_user.name = "alice"
    mock_client.get_user.return_value = mock_user

    person = DiscordPerson(user_id="123456789012345678")
    payload = pickle.dumps(person, protocol=protocol)

    # Unpickle with live client
    restored = pickle.loads(payload)
    assert restored == person
    assert str(restored) == "alice#0"
    assert restored.discord_user is mock_user

    # Unpickle with no client (offline)
    with patch("err_backend_discord.discordlib.person.DiscordPerson.client", None):
        offline = pickle.loads(payload)
        assert offline == person
        assert offline.discord_user is None
        assert offline.username == "alice"
        assert offline.discriminator == "0"
        assert str(offline) == "alice#0"

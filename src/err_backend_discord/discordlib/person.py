import logging
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import List, Optional, Union

from errbot.backends.base import Person, RoomOccupant

log = logging.getLogger(__name__)

# Discord Snowflake IDs are 64-bit unsigned integers, which can be 1 to 20 digits long.
RE_DISCORD_ID = re.compile(r"^[0-9]{1,20}$")

try:
    import discord
except ImportError:
    log.exception("Could not start err_backend_discord")
    log.fatal("The required discord module could not be found.")
    sys.exit(1)


class DiscordSender(ABC, discord.abc.Snowflake):
    """
    DiscordSender's discord_client property is used to share a single discord instance
    with all classes.  It is populated when the backend is initialised.
    """

    client = None

    @abstractmethod
    async def send(self, content: str = None, embed: discord.Embed = None):
        raise NotImplementedError

    @abstractmethod
    def get_discord_object(self) -> discord.abc.Messageable:
        raise NotImplementedError


class DiscordPerson(Person, DiscordSender):
    @classmethod
    def _get_discord_client(cls):
        client = DiscordPerson.client
        if client is None or isinstance(client, property):
            return None
        return client

    @classmethod
    def _lookup_user(cls, user_id: int):
        client = cls._get_discord_client()
        if client is None:
            return None
        user = client.get_user(user_id)
        if user is None:
            bot_user = getattr(client, "user", None)
            if bot_user is not None and getattr(bot_user, "id", None) == user_id:
                user = bot_user
        return user

    @classmethod
    def resolve_username(cls, username: str, discriminator: str):
        client = cls._get_discord_client()
        if client is None:
            return None

        candidates = list(client.get_all_members())
        users = getattr(client, "users", None)
        if isinstance(users, Iterable):
            candidates.extend(users)
        bot_user = getattr(client, "user", None)
        if bot_user is not None:
            candidates.append(bot_user)

        target_discriminator = str(discriminator)
        for m in candidates:
            if m.name == username and str(m.discriminator) == target_discriminator:
                return m

        # Discord dropped discriminators for user accounts (now "0") but kept them for bot accounts.
        for m in candidates:
            if m.name == username and str(m.discriminator) == "0":
                return m

        return None

    def __init__(self, user_id: str = None, username: str = None, discriminator: str = "0"):
        """
        @user_id: _must_ be a string representation of a Discord Snowflake (an integer).
        @username: Discord username.
        @discriminator: Discord discriminator to uniquely identify the username
            (defaults to "0" since Discord dropped them for user accounts).
        """
        if user_id:
            if not re.match(RE_DISCORD_ID, str(user_id)):
                raise ValueError(f"Invalid Discord user id {type(user_id)} {user_id}.")
            # cast required so that calls to discord module methods are handled correctly.
            self._user_id = int(user_id)
        else:
            if username and discriminator:
                member = DiscordPerson.resolve_username(username, discriminator)
                if member is None:
                    raise LookupError(
                        "The user {}#{} can't be found.  If you're certain the username "
                        "exists, check the spelling is correct and/or the bot has been "
                        "granted the required intents and permissions to lookup members "
                        "for the guild.".format(
                            username,
                            discriminator,
                        )
                    )
                self._user_id = member.id
            else:
                raise ValueError("Username/discrimator pair or user id not provided.")

        self.discord_user = DiscordPerson._lookup_user(self._user_id)
        if self.discord_user is None:
            raise ValueError(f"Failed to get the user {self._user_id}")

        self._username = self.discord_user.name if isinstance(self.discord_user.name, str) else None
        self._discriminator = (
            self.discord_user.discriminator if isinstance(self.discord_user.discriminator, str) else None
        )

    def __getstate__(self):
        username = self._username
        discriminator = self._discriminator
        if self.discord_user is not None:
            if isinstance(self.discord_user.name, str):
                username = self.discord_user.name
            if isinstance(self.discord_user.discriminator, str):
                discriminator = self.discord_user.discriminator
        return {
            "_user_id": self._user_id,
            "_username": username,
            "_discriminator": discriminator,
        }

    def __setstate__(self, state):
        self._user_id = state["_user_id"]
        self._username = state.get("_username")
        self._discriminator = state.get("_discriminator")
        self.discord_user = DiscordPerson._lookup_user(self._user_id)

    def get_discord_object(self) -> discord.abc.Messageable:
        if self.discord_user is None:
            self.discord_user = DiscordPerson._lookup_user(self._user_id)
        return self.discord_user

    @property
    def created_at(self):
        return discord.utils.snowflake_time(self.id)

    @property
    def person(self) -> str:
        return str(self)

    @property
    def email(self) -> str:
        return "Unavailable"

    @property
    def client(self) -> str:
        return str(self._user_id)

    @property
    def id(self) -> str:
        return self._user_id

    @property
    def username(self) -> str:
        """Return the user name"""
        if self.discord_user is not None:
            return self.discord_user.name
        return self._username

    nick = username

    @property
    def discriminator(self) -> str:
        """Return the user discriminator"""
        if self.discord_user is not None:
            return self.discord_user.discriminator
        return self._discriminator

    @property
    def fullname(self) -> str:
        return f"{self.username}#{self.discriminator}"

    @property
    def aclattr(self) -> str:
        return self.fullname

    async def send(
        self,
        content: str = None,
        tts: bool = False,
        embed: discord.Embed = None,
        file: discord.File = None,
        files: List[discord.File] = None,
        delete_after: float = None,
        nonce: int = None,
        allowed_mentions: discord.AllowedMentions = None,
        reference: Union[discord.Message, discord.MessageReference] = None,
        mention_author: Optional[bool] = None,
    ):
        await self.get_discord_object().send(
            content=content,
            tts=tts,
            embed=embed,
            file=file,
            files=files,
            delete_after=delete_after,
            nonce=nonce,
            allowed_mentions=allowed_mentions,
            reference=reference,
            mention_author=mention_author,
        )

    def __eq__(self, other):
        return isinstance(other, DiscordPerson) and not isinstance(other, RoomOccupant) and other.id == self.id

    def __hash__(self):
        return hash(self._user_id)

    def __str__(self):
        return f"{self.fullname}"

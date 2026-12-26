import asyncio
import logging
import sys
from typing import List

from errbot.backends.base import Room, RoomError, RoomOccupant

from err_backend_discord.discordlib.person import DiscordPerson, DiscordSender

log = logging.getLogger(__name__)

try:
    import discord
except ImportError:
    log.exception("Could not start err_backend_discord")
    log.fatal("The required discord module could not be found.")
    sys.exit(1)


class DiscordRoom(Room, DiscordSender):
    """
    DiscordRoom objects can be in two states:

    1. They exist and we have a channel_id of that room
    2. They don't currently exist and we have a channel name and guild
    """

    @classmethod
    def from_id(cls, channel_id):
        channel_id = int(channel_id)
        channel = DiscordRoom.client.get_channel(channel_id)

        if channel is None:
            raise ValueError(f"Channel id:{channel_id} doesn't exist!")

        return cls(channel.name, channel.guild.id, channel.id)

    def __init__(self, channel_name: str = None, guild_id: str = None, channel_id: str = None):
        """
        Allows to specify an existing room (via name + guild or via id) or allows the
        creation of a future room by specifying a name and guild to create the channel in.

        :param channel_name:
        :param guild_id:
        :param channel_id:
        """
        self.discord_channel = None
        self._channel_id = int(channel_id) if channel_id else None
        self._guild_id = int(guild_id) if guild_id else None
        self._channel_name = channel_name

        if self._channel_id:
            self.discord_channel = DiscordRoom.client.get_channel(self._channel_id)
            if self.discord_channel:
                self._channel_name = self.discord_channel.name
                self._guild_id = self.discord_channel.guild.id
        elif self._guild_id and self._channel_name:
            guild = DiscordRoom.client.get_guild(self._guild_id)
            if guild:
                channels = [c for c in guild.channels if self._channel_name == c.name]
                if len(channels) == 0:
                    raise ValueError(f"Failed to find channel {self._channel_name} in guild {guild.name}")
                if len(channels) > 1:
                    raise ValueError(f"More than one channel matched {self._channel_name} in guild {guild.name}")
                self.discord_channel = channels[0]
                self._channel_id = self.discord_channel.id
            else:
                raise ValueError(f"Failed to get guild id {self._guild_id}")
        else:
            raise ValueError("A name or channel id + guild id is required to create a Room.")

    def __getstate__(self):
        return {
            "_channel_id": self._channel_id,
            "_guild_id": self._guild_id if isinstance(self._guild_id, int) else None,
            "_channel_name": self._channel_name if isinstance(self._channel_name, str) else None,
        }

    def __setstate__(self, state):
        self._channel_id = state["_channel_id"]
        self._guild_id = state.get("_guild_id")
        self._channel_name = state.get("_channel_name")
        self.discord_channel = (
            DiscordRoom.client.get_channel(self._channel_id)
            if self._channel_id is not None and DiscordRoom.client is not None
            else None
        )

    def get_discord_object(self):
        if self.discord_channel is None and self._channel_id is not None and DiscordRoom.client is not None:
            self.discord_channel = DiscordRoom.client.get_channel(self._channel_id)
        return self.discord_channel

    def channel_name_to_id(self):
        """
        Channel names are non-unique across Discord. Hence we require a guild name to uniquely
        identify a room id

        :return: ID of the room
        """
        matching = [
            channel
            for channel in DiscordRoom.client.get_all_channels()
            if self._channel_name == channel.name
            and channel.guild.id == self._guild_id
            and isinstance(channel, discord.TextChannel)
        ]

        if len(matching) == 0:
            raise ValueError(f"Failed to look up {self._channel_name} on server/guild {self._guild_id}!")

        if len(matching) > 1:
            log.warning(f"Multiple matching channels for channelname {self._channel_name} in guild id {self._guild_id}")

        return int(matching[0].id)

    @property
    def created_at(self):
        return discord.utils.snowflake_time(self.id)

    def invite(self, *args) -> None:
        if not self.exists:
            raise RuntimeError("Can't invite to a non-existent channel")

        for identifier in args:
            if not isinstance(identifier, DiscordPerson):
                raise RuntimeError("Can't invite non Discord Users")

            asyncio.run_coroutine_threadsafe(
                self.discord_channel.set_permissions(identifier.discord_user, read_messages=True),
                loop=DiscordRoom.client.loop,
            )

    @property
    def joined(self) -> bool:
        log.error("Not implemented")
        return True

    def leave(self, reason: str = None) -> None:
        """
        Can't just leave a room
        :param reason:
        :return:
        """
        log.error("Not implemented")

    async def create_room(self):
        guild = DiscordRoom.client.get_guild(self._guild_id)

        channel = await guild.create_text_channel(self._channel_name)

        log.info(f"Created channel {self._channel_name} in guild {guild.name}")

        self._channel_id = channel.id

    def create(self) -> None:
        if self.exists:
            log.warning(f"Tried to create {self._channel_name} which already exists.")
            raise RoomError("Room exists")

        asyncio.run_coroutine_threadsafe(self.create_room(), loop=DiscordRoom.client.loop).result(timeout=5)

    def destroy(self) -> None:
        if not self.exists:
            log.warning(f"Tried to destroy {self._channel_name} which doesn't exist.")
            raise RoomError("Room doesn't exist")

        asyncio.run_coroutine_threadsafe(
            self.discord_channel.delete(reason="Bot deletion command"),
            loop=DiscordRoom.client.loop,
        ).result(timeout=5)

    def join(self, username: str = None, password: str = None) -> None:
        """
        All public channels are already joined. Only private channels can be joined and we
        need an invite for that.
        :param username:
        :param password:
        :return:
        """
        log.warning(
            "Can't join channels.  Public channels are automatically joined and private channels are invite only."
        )

    @property
    def topic(self) -> str:
        if not self.exists:
            return ""

        topic = self.discord_channel.topic
        topic = "" if topic is None else topic

        return topic

    @property
    def occupants(self) -> List[RoomOccupant]:
        if not self.exists:
            return []

        occupants = []
        for member in self.discord_channel.members:
            occupants.append(DiscordRoomOccupant(member.id, self._channel_id))

        return occupants

    @property
    def exists(self) -> bool:
        return (
            self._channel_id is not None
            and DiscordRoom.client is not None
            and DiscordRoom.client.get_channel(self._channel_id) is not None
        )

    @property
    def guild(self):
        """
        Gets the guild_id this channel belongs to. None if it doesn't exist
        :return: Guild id or None
        """
        return self._guild_id

    @property
    def name(self) -> str:
        """
        Gets the channels' name

        :return: channels' name
        """
        if self._channel_id is not None and DiscordRoom.client is not None:
            channel = DiscordRoom.client.get_channel(self._channel_id)
            if channel is not None:
                self._channel_name = channel.name
        return self._channel_name

    @property
    def id(self):
        """
        Can return none if not created
        :return: Channel ID or None
        """
        return self._channel_id

    async def send(self, content: str = None, embed: discord.Embed = None):
        if not self.exists:
            raise RuntimeError("Can't send a message on a non-existent channel")
        channel = self.get_discord_object()
        if not isinstance(channel, discord.abc.Messageable):
            raise RuntimeError(f"Channel {self.name}[id:{self._channel_id}] doesn't support sending text messages")

        await channel.send(content=content, embed=embed)

    def __str__(self):
        if self.id is not None:
            return f"<#{self.id}>"
        if self._guild_id is not None:
            return f"#{self._channel_name}@{self._guild_id}"
        return f"#{self._channel_name}"

    def __eq__(self, other: "DiscordRoom"):
        if not isinstance(other, DiscordRoom):
            return False

        if self.id is not None and other.id is not None:
            return other.id == self.id
        if self.id is None and other.id is None:
            return self._channel_name == other._channel_name and self._guild_id == other._guild_id
        return False

    def __hash__(self):
        if self.id is not None:
            return hash(self.id)
        return hash((self._channel_name, self._guild_id))


class DiscordRoomOccupant(DiscordPerson, RoomOccupant):
    def __init__(self, user_id: str, channel_id: str):
        super().__init__(user_id)

        self._channel = DiscordRoom.from_id(channel_id)

    def __getstate__(self):
        state = super().__getstate__()
        state["_channel"] = self._channel
        return state

    def __setstate__(self, state):
        super().__setstate__(state)
        self._channel = state["_channel"]

    @property
    def room(self) -> DiscordRoom:
        return self._channel

    async def send(self, content: str = None, embed: discord.Embed = None):
        await self.room.send(content=content, embed=embed)

    def __eq__(self, other):
        return isinstance(other, DiscordRoomOccupant) and other.id == self.id and other.room.id == self.room.id

    def __hash__(self):
        return hash((self.id, self.room.id))

    def __str__(self):
        return f"{super().__str__()}@{self._channel}"


class DiscordCategory(DiscordRoom):
    def channel_name_to_id(self):
        """
        Channel names are non-unique across Discord. Hence we require a guild name to
        uniquely identify a room id.

        :return: ID of the room
        """
        matching = [
            channel
            for channel in DiscordCategory.client.get_all_channels()
            if self._channel_name == channel.name
            and channel.guild.id == self._guild_id
            and isinstance(channel, discord.CategoryChannel)
        ]

        if len(matching) == 0:
            return None

        if len(matching) > 1:
            log.warning(
                f"Multiple matching channels for channel name {self._channel_name} in guild id {self._guild_id}"
            )

        return matching[0].id

    def create_subchannel(self, name: str) -> DiscordRoom:
        category = self.get_discord_object()

        if not isinstance(category, discord.CategoryChannel):
            raise RuntimeError("Category is not a discord category object")

        text_channel = asyncio.run_coroutine_threadsafe(
            category.create_text_channel(name), loop=DiscordCategory.client.loop
        ).result(timeout=5)

        return DiscordRoom.from_id(text_channel.id)

    async def create_room(self):
        guild = DiscordCategory.client.get_guild(self._guild_id)

        channel = await guild.create_category(self._channel_name)

        log.info(f"Created category {self._channel_name} in guild {guild.name}")

        self._channel_id = channel.id

    def join(self, username: str = None, password: str = None) -> None:
        raise RuntimeError("Can't join categories")

    def leave(self, reason: str = None) -> None:
        raise RuntimeError("Can't leave categories")

    @property
    def joined(self) -> bool:
        raise RuntimeError("Can't join categories")

    @property
    def topic(self) -> str:
        raise RuntimeError("Can't set category topic")

    @property
    def occupants(self) -> List[RoomOccupant]:
        raise NotImplementedError("Not implemented yet")

    def invite(self, *args) -> None:
        raise RuntimeError("Can't invite to categories")

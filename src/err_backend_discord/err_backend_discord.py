import asyncio
import logging
import re
import sys

from errbot.backends.base import AWAY, DND, OFFLINE, ONLINE, Message, Person, Presence
from errbot.core import ErrBot

from err_backend_discord.discordlib.person import DiscordPerson, DiscordSender
from err_backend_discord.discordlib.room import (
    DiscordCategory,
    DiscordRoom,
    DiscordRoomOccupant,
)

log = logging.getLogger("err_backend_discord")

# Discord discriminators are either "0" (modern accounts) or 4 digits (legacy/bot accounts).
RE_DISCRIMINATOR = re.compile(r"^(?:0|[0-9]{4})$")

try:
    import discord
except ImportError:
    log.exception("Could not start err_backend_discord")
    log.fatal("The required discord module could not be found.")
    sys.exit(1)

COLOURS = {
    "red": 0xFF0000,
    "green": 0x008000,
    "yellow": 0xFFA500,
    "blue": 0x0000FF,
    "white": 0xFFFFFF,
    "cyan": 0x00FFFF,
}


class DiscordBackend(ErrBot):
    """
    Discord backend for Errbot.
    """

    client = None

    def __init__(self, config):
        super().__init__(config)

        self.token = config.BOT_IDENTITY.get("token", None)
        self.initial_intents = config.BOT_IDENTITY.get("initial_intents", "default")
        self.intents = config.BOT_IDENTITY.get("intents", None)

        if not self.token:
            log.fatal("You need to set a token entry in the BOT_IDENTITY setting of your configuration.")
            sys.exit(1)

        self.bot_identifier = None

    def set_message_size_limit(self, limit=2000, hard_limit=2000):
        """
        Discord supports up to 2000 characters per message.
        """
        super().set_message_size_limit(limit, hard_limit)

    async def on_error(self, event, *args, **kwargs):
        super().on_error(event, *args, **kwargs)
        # A stub entry in case special error handling is required.
        pass

    async def on_ready(self):
        """
        Discord client ready event handler
        """
        # Call connect only after successfully connected and ready to service Discord events.
        self.connect_callback()

        log.debug(f"Logged in as {DiscordBackend.client.user.name}, {DiscordBackend.client.user.id}")
        if self.bot_identifier is None:
            self.bot_identifier = DiscordPerson(DiscordBackend.client.user.id)

        for channel in DiscordBackend.client.get_all_channels():
            log.debug(f"Found channel: {channel}")

    async def on_message_edit(self, before, after):
        """
        Edit message event handler
        """
        log.warning("Message editing not supported.")

    async def on_message(self, msg: discord.Message):
        """
        Message event handler
        """
        err_msg = Message(msg.content, extras=msg.embeds)

        # if the message coming in is from a webhook, it will not have a username
        # this will cause the whole process to fail.  In those cases, return without
        # processing.

        if msg.author.bot:
            return

        if isinstance(msg.channel, discord.abc.PrivateChannel):
            err_msg.frm = DiscordPerson(msg.author.id)
            err_msg.to = self.bot_identifier
        else:
            err_msg.to = DiscordRoom.from_id(msg.channel.id)
            err_msg.frm = DiscordRoomOccupant(msg.author.id, msg.channel.id)

        if self.process_message(err_msg):
            # Message contains a command
            recipient = err_msg.frm

            if not isinstance(recipient, DiscordSender):
                raise ValueError("Message object from is not a DiscordSender")

            async with recipient.get_discord_object().typing():
                self._dispatch_to_plugins("callback_message", err_msg)

        if msg.mentions:
            self.callback_mention(
                err_msg,
                [DiscordRoomOccupant(mention.id, msg.channel.id) for mention in msg.mentions],
            )

    def is_from_self(self, msg: Message) -> bool:
        """
        Test if message is from the bot instance.
        """
        if not isinstance(msg.frm, DiscordPerson):
            return False

        return msg.frm.id == self.bot_identifier.id

    async def on_member_update(self, before, after):
        """
        Member update event handler
        """
        if before.status != after.status:
            person = DiscordPerson(after.id)

            log.debug(f"Person {person} changed status to {after.status} from {before.status}")
            if after.status == discord.Status.online:
                self.callback_presence(Presence(person, ONLINE))
            elif after.status == discord.Status.offline:
                self.callback_presence(Presence(person, OFFLINE))
            elif after.status == discord.Status.idle:
                self.callback_presence(Presence(person, AWAY))
            elif after.status == discord.Status.dnd:
                self.callback_presence(Presence(person, DND))
        else:
            log.debug("Unrecognised member update, ignoring...")

    def query_room(self, room):
        """
        Query room.

        This method implicitly assume the bot is in one guild server unless a
        channel ID (``<#channel_id>``) or explicit guild ID (``#room@guild_id``)
        is supplied.

        <#channel_id> -> a room or category by ID
        ##category -> a category
        #room -> Creates a room
        #room@guild_id -> a room in a specific guild

        :param room:
        :return:
        """
        if room.startswith("<#") and room.endswith(">"):
            channel_id = room[2:-1]
            channel = DiscordBackend.client.get_channel(int(channel_id)) if DiscordBackend.client else None
            if isinstance(channel, discord.CategoryChannel):
                return DiscordCategory(channel_id=channel_id)
            return DiscordRoom(channel_id=channel_id)

        if room.startswith("#") and not room.startswith("##") and "@" in room:
            channel_name, guild_id = room.split("@", 1)
            return DiscordRoom(channel_name[1:], guild_id)

        if len(DiscordBackend.client.guilds) == 0:
            log.error(f"Unable to join room '{room}' because no guilds were found!")
            return None

        guild = DiscordBackend.client.guilds[0]

        room_name = room
        if room_name.startswith("##"):
            return DiscordCategory(room_name[2:], guild.id)
        elif room_name.startswith("#"):
            return DiscordRoom(room_name[1:], guild.id)
        else:
            return DiscordRoom(room_name, guild.id)

    def send_message(self, msg: Message):
        super().send_message(msg)

        if not isinstance(msg.to, DiscordSender):
            raise RuntimeError(
                f"{msg.to} doesn't support sending messages.  Expected DiscordSender object but got {type(msg.to)}."
            )

        log.debug(
            f"Message to:{msg.to}({type(msg.to)}) from:{msg.frm}({type(msg.frm)}),"
            f" is_direct:{msg.is_direct} extras: {msg.extras} size: {len(msg.body)}"
        )

        for message in [
            msg.body[i : i + self.message_size_limit] for i in range(0, len(msg.body), self.message_size_limit)
        ]:
            asyncio.run_coroutine_threadsafe(msg.to.send(content=message), loop=DiscordBackend.client.loop)

    def send_card(self, card):
        recipient = card.to

        if not isinstance(recipient, DiscordSender):
            raise RuntimeError(
                f"{recipient} doesn't support sending messages.  Expected {DiscordSender} but got {type(recipient)}"
            )

        if card.color:
            color = COLOURS.get(card.color, int(card.color.replace("#", "0x"), 16))
        else:
            color = None

        # Create Embed object
        em = discord.Embed(title=card.title, description=card.body, color=color)

        if card.image:
            em.set_image(url=card.image)

        if card.thumbnail:
            em.set_thumbnail(url=card.thumbnail)

        if card.fields:
            for key, value in card.fields:
                em.add_field(name=key, value=value, inline=True)

        asyncio.run_coroutine_threadsafe(recipient.send(embed=em), loop=DiscordBackend.client.loop).result(5)

    def build_reply(self, mess, text=None, private=False, threaded=False):
        response = self.build_message(text)

        if mess.is_direct:
            response.frm = self.bot_identifier
            response.to = mess.frm
        else:
            if not isinstance(mess.frm, DiscordRoomOccupant):
                raise RuntimeError("Non-Direct messages must come from a room occupant")

            response.frm = DiscordRoomOccupant(self.bot_identifier.id, mess.frm.room.id)
            response.to = DiscordPerson(mess.frm.id) if private else mess.to
        return response

    def config_intents(self):
        """
        Process discord intents configuration for bot.
        """

        def apply_as_int(bot_intents, intent):
            if intent >= 0:
                if intent < 64:  # Assume bit index
                    bot_intents._set_flag(intent, True)
                else:  # Assume bitmask
                    bot_intents.value |= intent
            else:
                intent *= -1
                if intent < 64:
                    bot_intents._set_flag(intent, False)
                else:
                    bot_intents.value &= ~intent
            return bot_intents

        def apply_as_str(bot_intents, intent):
            if intent.isdigit() or (intent.startswith("-") and intent[1:].isdigit()):
                return apply_as_int(bot_intents, int(intent))

            toggle = True
            if intent.startswith("-"):
                toggle = False
                intent = intent[1:]

            if hasattr(bot_intents, intent):
                setattr(bot_intents, intent, toggle)
            else:
                log.warning("Unknown intent '%s'.", intent)
            return bot_intents

        bot_intents = {
            "none": discord.Intents.none,
            "default": discord.Intents.default,
            "all": discord.Intents.all,
        }.get(self.initial_intents, discord.Intents.default)()

        if isinstance(self.intents, list):
            for intent in self.intents:
                if isinstance(intent, int):
                    bot_intents = apply_as_int(bot_intents, intent)
                elif isinstance(intent, str):
                    bot_intents = apply_as_str(bot_intents, intent)
                else:
                    log.warning("Unknown intent type %s for '%s'", type(intent), str(intent))
        elif isinstance(self.intents, int):
            bot_intents = apply_as_int(bot_intents, self.intents)
        elif isinstance(self.intents, str):
            bot_intents = apply_as_str(bot_intents, self.intents)
        else:
            if self.intents is not None:
                log.warning(
                    "Unsupported intent type %s for '%s'",
                    type(self.intents),
                    str(self.intents),
                )

        log.info("Enabled intents - {}".format(", ".join([i[0] for i in list(bot_intents) if i[1]])))
        log.info("Disabled intents - {}".format(", ".join([i[0] for i in list(bot_intents) if i[1] is False])))
        return bot_intents

    def initialise_client(self):
        """
        Initialise discord client.  This function is called whenever the serve_once
        is restarted.  This involves initialising the intents, callback handlers
        and dependency injection for classes that use the discord client.
        """

        bot_intents = self.config_intents()
        DiscordBackend.client = discord.Client(intents=bot_intents)

        # Register discord event coroutines.
        for func in [
            self.on_ready,
            self.on_message,
            self.on_member_update,
            self.on_message_edit,
        ]:
            DiscordBackend.client.event(func)

        # Use dependency injection to make discord client available to submodule classes.
        DiscordCategory.client = DiscordBackend.client
        DiscordRoomOccupant.client = DiscordBackend.client
        DiscordRoom.client = DiscordBackend.client
        DiscordPerson.client = DiscordBackend.client
        DiscordSender.client = DiscordBackend.client

    def serve_once(self):
        """
        Initialise discord client and establish connection.
        """

        async def start_client(token):
            """
            Start the discord client using asynchronous event loop.
            """
            async with DiscordBackend.client:
                await DiscordBackend.client.start(token)

        try:
            self.initialise_client()

            # Discord.py 2.0's client.run convenience method traps KeyboardInterrupt so it can not be used.
            # The documented manual method is used here so errbot can handle KeyboardInterrupt exceptions.
            asyncio.run(start_client(self.token))

        except KeyboardInterrupt:
            self.disconnect_callback()
            return True

    def change_presence(self, status: str = ONLINE, message: str = ""):
        log.debug(f'Presence changed to {status} and activity "{message}".')
        activity = discord.Activity(name=message)
        DiscordBackend.client.change_presence(status=status, activity=activity)

    def prefix_groupchat_reply(self, message, identifier: Person):
        message.body = f"@{identifier.nick} {message.body}"

    def rooms(self):
        return [DiscordRoom.from_id(channel.id) for channel in DiscordBackend.client.get_all_channels()]

    @property
    def mode(self):
        return "discord"

    def _resolve_room_by_name(self, channel_name: str) -> DiscordRoom:
        if DiscordBackend.client is not None:
            matching = [c for c in DiscordBackend.client.get_all_channels() if c.name == channel_name]
            if len(matching) == 1:
                return DiscordRoom.from_id(matching[0].id)

        room = self.query_room(channel_name)
        if room is None:
            raise ValueError(f"Unable to resolve room '{channel_name}'")
        return room

    def _build_room_occupant(self, user_part: str, room_part: str, original: str, allow_bare_username: bool = False):
        if not user_part or not room_part:
            raise ValueError(f"Invalid representation {original}")

        if user_part.startswith("<@") and user_part.endswith(">"):
            user_id = user_part[2:-1]
            if user_id.startswith("!"):
                user_id = user_id[1:]
            person = DiscordPerson(user_id=user_id)
        elif "#" in user_part:
            user, discriminator = user_part.split("#", 1)
            if not user or not RE_DISCRIMINATOR.match(discriminator):
                raise ValueError(f"Invalid representation {original}")
            person = DiscordPerson(username=user, discriminator=discriminator)
        elif allow_bare_username:
            person = DiscordPerson(username=user_part)
        else:
            raise ValueError(f"Invalid representation {original}")

        if room_part.startswith("<#") and room_part.endswith(">"):
            channel_id = room_part[2:-1]
            return DiscordRoomOccupant(person.id, channel_id)
        elif "@" in room_part:
            channel_name, guild_id = room_part.split("@", 1)
            room = DiscordRoom(channel_name.lstrip("#"), guild_id)
            return DiscordRoomOccupant(person.id, room.id)
        else:
            room = self._resolve_room_by_name(room_part.lstrip("#"))
            return DiscordRoomOccupant(person.id, room.id)

    def build_identifier(self, text: str):
        """
        Guilds in Discord represent an isolated collection of users and channels,
        and are often referred to as "servers" in the UI.

        Valid forms of strreps:
        <@userid>                      -> Person
        <#channelid>                   -> Room
        @user#discriminator            -> Person
        @user                          -> Person
        user#discriminator             -> Person (supports both modern #0 and legacy 4-digit discriminators)
        #channel                       -> Room (a uniquely identified channel on any guild)
        #channel@guild_id              -> Room (a channel on a specific guild)
        user#discriminator@<#chanid>   -> RoomOccupant
        user#discriminator@channel     -> RoomOccupant
        <@userid>@<#channelid>         -> RoomOccupant

        :param text:  The text that represents an Identifier
        :return: Identifier

        Room Example:
            #general@12345678901234567 -> Sends a message to the
            #general channel of the guild with id 12345678901234567
        """
        if not text or not text.strip():
            raise ValueError("A string must be provided to build an identifier.")

        text = text.strip()
        log.debug(f"Build_identifier {text}")

        # Mention-based RoomOccupant: <@userid>@<#channelid> or <@userid>@channel
        if text.startswith("<@") and ">@" in text:
            user_part, room_part = text.split(">@", 1)
            return self._build_room_occupant(f"{user_part}>", room_part, text)

        # Mentions are wrapped by <>
        if text.startswith("<") and text.endswith(">"):
            inner = text[1:-1]
            if inner.startswith("@!"):
                return DiscordPerson(user_id=inner[2:])
            elif inner.startswith("@"):
                return DiscordPerson(user_id=inner[1:])
            elif inner.startswith("#"):
                # channel id
                return DiscordRoom(channel_id=inner[1:])
            else:
                raise ValueError(f"Unsupport identification {inner}")
        # Raw text channel name starts with #
        elif text.startswith("#"):
            if "@" in text:
                channel_name, guild_id = text.split("@", 1)
                return DiscordRoom(channel_name[1:], guild_id)
            else:
                return self._resolve_room_by_name(text[1:])
        # Raw text username starts with @
        elif text.startswith("@"):
            rest = text[1:]
            if "@" in rest:
                user_part, room_part = rest.split("@", 1)
                return self._build_room_occupant(user_part, room_part, text, allow_bare_username=True)
            if "#" in rest:
                user, discriminator = rest.split("#", 1)
                return DiscordPerson(username=user, discriminator=discriminator)
            else:
                return DiscordPerson(username=rest)
        # RoomOccupant representation: user#discriminator@<#channelid> or user#discriminator@channel
        elif "@" in text:
            user_part, room_part = text.split("@", 1)
            return self._build_room_occupant(user_part, room_part, text)
        # Bare Person str() representation: user#discriminator (e.g. errbot#0 or errbot#1234)
        elif "#" in text:
            user, discriminator = text.split("#", 1)
            if user and RE_DISCRIMINATOR.match(discriminator):
                return DiscordPerson(username=user, discriminator=discriminator)

        raise ValueError(f"Invalid representation {text}")

    def upload_file(self, msg, filename):
        with open(filename, "r") as f:
            dest = None
            if msg.is_direct:
                dest = DiscordPerson(msg.frm.id).get_discord_object()
            else:
                dest = msg.to.get_discord_object()

            log.info(f"Sending file {filename} to user {msg.frm}")
            asyncio.run_coroutine_threadsafe(
                dest.send(file=discord.File(f, filename=filename)),
                loop=self.client.loop,
            )

    def history(self, channelname, before=None):
        mychannel = discord.utils.get(self.client.get_all_channels(), name=channelname)

        async def gethist(mychannel, before=None):
            return [i async for i in mychannel.history(limit=10, before=before)]

        future = asyncio.run_coroutine_threadsafe(gethist(mychannel, before), loop=self.client.loop)
        return future.result(timeout=None)

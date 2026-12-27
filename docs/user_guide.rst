.. _user_guide:

User Guide
========================================================================

Message destination (User, Channel and Guild)
------------------------------------------------------------------------

Communication with a specific person or group of people requires a method to express the
destination for a message.  Security mechanisms also require a method to express people and groups
in a non ambiguous way also.

Person
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Discord accounts use numeric 18+ digit IDs internally. Modern user accounts use ``#0`` as their
discriminator, while bot and legacy accounts use a 4-digit discriminator (e.g. ``#1234``). All of
the following formats are accepted by ``build_identifier()``:

::

        <@userid>                      -> Person
        <@!userid>                     -> Person (nickname mention)
        @user                          -> Person
        @user#discriminator            -> Person
        user#discriminator             -> Person (e.g. alice#0 or bot#1234)

Channel
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Channel communication is expressed as a hash ``#`` followed by the channel name, or as a channel
mention ``<#channelid>``. When the bot operates in multiple servers (guilds), a channel name such as
``#general`` may not be unique across servers. To target a channel on a specific guild, append
``@guild_id``:

::

        <#channelid>                   -> Room
        #channel                       -> Room (a uniquely named channel across guilds)
        #channel@guild_id              -> Room (a channel on a specific guild)

Room Occupant
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A user inside a specific channel (``DiscordRoomOccupant``) is formatted as
``user#discriminator@<#channelid>`` so it remains unambiguous across multiple guilds. All of the
following formats are accepted by ``build_identifier()``:

::

        user#discriminator@<#channelid>       -> RoomOccupant
        <@userid>@<#channelid>                -> RoomOccupant
        user#discriminator@channel            -> RoomOccupant (uniquely named channel)
        user#discriminator@#channel@guild_id  -> RoomOccupant (channel on a specific guild)

Guild
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Not available.  Such a target will probably not be supported in the future.


Troubleshooting
------------------------------------------------------------------------

privileged intents not explicitly enabled in the developer portal
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

::

    discord.errors.PrivilegedIntentsRequired: Shard ID None is requesting privileged intents that have not been explicitly enabled in the developer portal.  It is recommended to go to https://discord.com/developers/applications/ and explicitly enable the privileged intents within your application's page.  If this is not possible, then consider disabling the privileged intents instead.

This is caused by a mismatch between the intents requested by errbot-backend-discord and the Discord application intent settings.  Give the application the permissions it needs or disable them in the configuration.

failed to lookup user
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

::

    ValueError: Failed to get the user <18_digit_id>

This error can be caused when the bot has not been allowed access to the ``member`` privileged intent.

Bot ignores all messages
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When running with debug logs enable, it's possible to see the message event received from Discord.  The event field ``content`` is empty.

::

    17:27:06 DEBUG    discord.gateway           For Shard ID None: WebSocket Event: { "t": "MESSAGE_CREATE", <snip>... "content": "", <snip>... }}

This indicates the bot has not been allowed access to the ``message_content`` privileged intent.


Acknowledgements
------------------------------------------------------------------------

This backend uses the `python-discord <https://pypi.org/project/python-discord/>`_ module.  We are most grateful to the dedicated and talented team that provide such a top class project.

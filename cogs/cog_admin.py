import logging
import traceback

import discord
from discord import app_commands
from discord.ext import commands
from discord.ext.tasks import loop

from utils import (
    db_add_to_changelog,
    db_get_version,
    db_new_version,
    edit_release,
    is_legacy_version,
    json_update,
    release_type,
    validate_date,
    version_validator,
)

_logger = logging.getLogger(__name__)

ANNOUNCEMENT_TYPES = ("Important", "Warning", "Info")
ANNOUNCEMENT_SCOPES = ("Website", "App", "Website & App")


def new_version_layout(version, type, package, sections, user):
    """
    Builds the message that announces a new version.

    Args:
        version (str): The version with its mini version
        type (str): The type of the release [beta, legacy, main]
        package (str): The file name of the package to download
        sections (dict): The text of each section by title, empty ones are skipped
        user (discord.User): Who released the version

    Returns:
        view (discord.ui.LayoutView): The message
    """

    releases = "https://github.com/Droptop-Four/Droptop-Four/releases"
    style = discord.ButtonStyle.url

    container = discord.ui.Container(
        discord.ui.TextDisplay(
            f"## 📢 [Droptop Four {version}{' Beta' if type == 'beta' else ''}]({releases}/tag/v{version})"
        ),
        discord.ui.Separator(),
        accent_colour=discord.Color.from_rgb(75, 215, 100),
    )
    for title, text in sections.items():
        if text:
            container.add_item(discord.ui.TextDisplay(f"### {title}\n{text}"))
    container.add_item(
        discord.ui.ActionRow(
            discord.ui.Button(
                style=style,
                label="Download",
                url=f"{releases}/download/v{version}/{package}",
            ),
            discord.ui.Button(
                style=style,
                label="See on GitHub",
                url=f"{releases}/tag/v{version}",
            ),
        )
    )
    container.add_item(
        discord.ui.TextDisplay(
            f"-# UserID: ( {user.id} ) | sID: ( {user.display_name} )"
        )
    )

    view = discord.ui.LayoutView()
    view.add_item(container)
    return view


class NewVersion(discord.ui.Modal, title="New Version"):
    def __init__(self, configs, db_client):
        super().__init__()
        self.configs = configs
        self.db_client = db_client

        self.version = discord.ui.TextInput(
            label="Version",
            placeholder="Use only numbers and dots. ex '4.309'",
        )

        self.miniversion = discord.ui.TextInput(
            label="Mini Version",
            placeholder="Two digits. '00' = stable, '01' and up = beta",
        )

        self.features = discord.ui.TextInput(
            label="New Features",
            style=discord.TextStyle.paragraph,
            placeholder="Only the main new features, Github lists every change",
            required=False,
        )

        self.modifications = discord.ui.TextInput(
            label="Modifications",
            style=discord.TextStyle.paragraph,
            placeholder="Only the main modifications, Github lists every change",
            required=False,
        )

        self.bugfixes = discord.ui.TextInput(
            label="Bug Fixes",
            style=discord.TextStyle.paragraph,
            placeholder="Only the main bug fixes, Github lists every change",
            required=False,
        )

        self.add_item(self.version)
        self.add_item(self.miniversion)
        self.add_item(self.features)
        self.add_item(self.modifications)
        self.add_item(self.bugfixes)

    async def on_submit(self, interaction: discord.Interaction):
        dtbrping = discord.utils.get(
            interaction.guild.roles, id=self.configs["newversion_role"]
        )
        annchannel = interaction.guild.get_channel(
            self.configs["announcements_channel"]
        )

        if version_validator(self.version.value):
            versiontuple = (self.version.value, self.miniversion.value)

            if not (self.miniversion.value.isdigit() and len(versiontuple[1]) == 2):
                await interaction.response.send_message(
                    f"Mini version `{self.miniversion.value}` is not acceptable, use two digits",
                    ephemeral=True,
                )
                return

            type = release_type(*versiontuple)

            if type == "beta":
                package = "Droptop_Beta_Update.rmskin"
                annchannel = interaction.guild.get_channel(
                    self.configs.get("beta_announcements_channel")
                )
                if not annchannel:
                    await interaction.response.send_message(
                        "The beta announcements channel was not found, check `beta_announcements_channel` in the configs",
                        ephemeral=True,
                    )
                    return
            else:
                package = "Droptop_Update.rmskin"

            view = new_version_layout(
                f"{self.version.value}.{self.miniversion.value}",
                type,
                package,
                {
                    "<:New:1219373925062934689> New features": self.features.value,
                    "<:Caution:1219373926791250000> Modifications": self.modifications.value,
                    "<:Mosquito:1219373928867303535> Bug Fixes": self.bugfixes.value,
                },
                interaction.user,
            )
            if view.content_length() > 4000:
                await interaction.response.send_message(
                    f"The text is {view.content_length() - 4000} characters too long, nothing was released",
                    ephemeral=True,
                )
                return

            await interaction.response.send_message(
                f"Version {self.version.value}.{self.miniversion.value} of droptop is being released",
                ephemeral=True,
            )

            entries = ["base"] if type == "main" else [type]
            if type == "legacy":
                # Old clients and the website only read the main version, so the
                # 4.5 line stays there too until a 4.500 release takes its place
                success, current = await db_get_version(self.db_client)
                if not success:
                    await interaction.edit_original_response(
                        content="Failed to read the current version, nothing was released"
                    )
                    return
                if is_legacy_version(current["version"]):
                    entries.append("base")

            if not await db_new_version(self.db_client, versiontuple, entries):
                await interaction.edit_original_response(
                    content="Failed to update the version, nothing was released"
                )
                return

            features = []
            if self.features.value != "":
                for r in self.features.value.split("\n"):
                    features.append(r.strip().removeprefix("- "))
            modifications = []
            if self.modifications.value != "":
                for r in self.modifications.value.split("\n"):
                    modifications.append(r.strip().removeprefix("- "))
            bugfixes = []
            if self.bugfixes.value != "":
                for r in self.bugfixes.value.split("\n"):
                    bugfixes.append(r.strip().removeprefix("- "))

            if "base" in entries:
                json_update(
                    self.configs["github_private_key"], "version", version=versiontuple
                )

            if type != "beta":
                json_update(
                    self.configs["github_private_key"],
                    "changelog",
                    version=versiontuple,
                    cl_features=features,
                    cl_modifications=modifications,
                    cl_bugfixes=bugfixes,
                )

                await db_add_to_changelog(
                    self.db_client, versiontuple, features, modifications, bugfixes
                )

            if type == "beta":
                await annchannel.send("New Droptop Beta!")
            else:
                await annchannel.send(f"New Droptop Announcement! {dtbrping.mention}")
            # Unlike an embed, this layout would ping any mention typed in the form
            await annchannel.send(
                view=view, allowed_mentions=discord.AllowedMentions.none()
            )
            await interaction.edit_original_response(
                content=f"Version {self.version.value}.{self.miniversion.value} of droptop was released"
            )

            if type == "beta":
                return

            edited = edit_release(
                self.configs["github_private_key"],
                versiontuple,
                features,
                modifications,
                bugfixes,
            )

            if not edited:
                await interaction.followup.send(
                    f"The release with the v{versiontuple[0]}.{versiontuple[1]} tag doesn't exists!!\nMake sure to publish the release first or to use a valid version!",
                    ephemeral=True,
                )
                return
        else:
            await interaction.response.send_message(
                f"Version `{self.version.value}` is not accettable", ephemeral=True
            )

    async def on_error(
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        channel = interaction.guild.get_channel(self.configs["commandlog_channel"])

        embed = discord.Embed(
            title="!!ERROR!!", color=discord.Color.from_rgb(255, 0, 0)
        )
        embed.add_field(name="User", value=f"<@{interaction.user.id}>", inline=False)
        embed.add_field(
            name="Channel", value=f"<#{interaction.channel_id}>", inline=False
        )
        embed.add_field(
            name="Command", value=f"{interaction.command.qualified_name}", inline=False
        )
        embed.add_field(
            name="Command mention",
            value=f"{interaction.command.extras['mention']}",
            inline=False,
        )
        embed.add_field(name="Error", value=error, inline=False)
        traceback_str = "".join(traceback.format_tb(error.__traceback__))
        embed.add_field(
            name="Traceback", value=f"```fix\n{traceback_str}\n```", inline=False
        )

        await channel.send(embed=embed)

        _logger.error(
            f"User: <@{interaction.user.id}>; Channel: <#{interaction.channel_id}>; Command: {interaction.command.qualified_name}; Error: {error}; Traceback: {traceback_str}"
        )

        await interaction.followup.send(
            f"Oops! Something went wrong.\n{error}", ephemeral=True
        )


class NewAnnouncement(discord.ui.Modal, title="New Announcement"):
    def __init__(self, configs):
        super().__init__()
        self.configs = configs

        self.type = discord.ui.RadioGroup(
            options=[
                discord.RadioGroupOption(label=type, value=type.lower())
                for type in ANNOUNCEMENT_TYPES
            ]
        )

        self.scope = discord.ui.RadioGroup(
            options=[
                discord.RadioGroupOption(label=scope) for scope in ANNOUNCEMENT_SCOPES
            ]
        )

        self.date = discord.ui.TextInput(
            label="Date", placeholder="dd/mm/yy", required=True
        )

        self.expiration = discord.ui.TextInput(
            label="Expiration", placeholder="dd/mm/yy", required=False
        )

        self.announcement = discord.ui.TextInput(
            label="Announcement", placeholder="Your announcement", required=True
        )

        self.add_item(discord.ui.Label(text="Type", component=self.type))
        self.add_item(discord.ui.Label(text="Scope", component=self.scope))
        self.add_item(self.date)
        self.add_item(self.expiration)
        self.add_item(self.announcement)

    async def on_submit(self, interaction: discord.Interaction):

        await interaction.response.send_message(
            "Creating new announcement", ephemeral=True
        )

        date_raw = self.date.value
        expiration_raw = self.expiration.value
        announcement_raw = self.announcement.value

        if validate_date(date_raw) and (
            not expiration_raw or validate_date(expiration_raw)
        ):

            date_day = date_raw[:2]
            date_month = date_raw[3:5]
            date_year = date_raw[6:]

            date = date_year + "." + date_month + date_day

            if not expiration_raw:
                expiration = "none"
            else:
                expiration_day = expiration_raw[:2]
                expiration_month = expiration_raw[3:5]
                expiration_year = expiration_raw[6:]

                expiration = (
                    expiration_year + "." + expiration_month + expiration_day
                )

            announcement = announcement_raw

            json_update(
                self.configs["github_private_key"],
                "announcement",
                ann_date=date,
                ann_expiration=expiration,
                announcement=announcement,
                ann_type=self.type.value,
                ann_scope=self.scope.value,
            )

            await interaction.edit_original_response(
                content="New announcement created"
            )

        else:
            await interaction.followup.send(
                "Invalid dates\nThe dates you entered are not formatted correctly: they should be in the `dd/mm/yy` format!",
                ephemeral=True,
            )

    async def on_error(
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        await interaction.followup.send(
            f"Oops! Something went wrong, contact Bunz.\n{error}", ephemeral=True
        )

        channel = interaction.guild.get_channel(self.configs["commandlog_channel"])

        embed = discord.Embed(
            title="!!ERROR!!", color=discord.Color.from_rgb(255, 0, 0)
        )
        embed.add_field(
            name="User", value=f"<@{interaction.user.id}>", inline=False
        )
        embed.add_field(
            name="Channel", value=f"<#{interaction.channel_id}>", inline=False
        )
        embed.add_field(
            name="Command",
            value=f"{interaction.command.qualified_name}",
            inline=False,
        )
        embed.add_field(
            name="Command mention",
            value=f"{interaction.command.extras['mention']}",
            inline=False,
        )
        embed.add_field(name="Error", value=error, inline=False)
        traceback_str = "".join(traceback.format_tb(error.__traceback__))
        embed.add_field(
            name="Traceback", value=f"```fix\n{traceback_str}\n```", inline=False
        )

        await channel.send(embed=embed)

        _logger.error(
            f"User: <@{interaction.user.id}>; Channel: <#{interaction.channel_id}>; Command: {interaction.command.qualified_name}; Error: {error}; Traceback: {traceback_str}"
        )


class AdminCommands(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.member_stats.start()
        self.version_stats.start()
        self.supporter_stats.start()

    @loop(seconds=600)
    async def member_stats(self):
        channel = self.bot.get_channel(self.bot.configs["memberstats_channel"])
        guild = self.bot.get_guild(self.bot.configs["server_id"])
        members = guild.member_count
        if str(members) in channel.name:
            pass
        else:
            await channel.edit(name="👥╏Members: " + str(members))

    @loop(seconds=600)
    async def version_stats(self):
        channel = self.bot.get_channel(self.bot.configs["versionstats_channel"])
        success, data = await db_get_version(self.bot.db_client)
        if success:
            await channel.edit(name="🆕╏Version: " + str(data["version"]))

    @loop(seconds=600)
    async def supporter_stats(self):
        channel = self.bot.get_channel(self.bot.configs["supporterstats_channel"])
        guild = self.bot.get_guild(self.bot.configs["server_id"])
        role = guild.get_role(self.bot.configs["supporter_role"])
        members = (await guild.role_member_counts()).get(role, 0)
        await channel.edit(name="💚╏Supporters: " + str(members))

    @app_commands.command(name="new_version")
    @app_commands.guild_only()
    async def new_version(self, interaction: discord.Interaction):
        """Creates a new version of droptop."""

        await interaction.response.send_modal(
            NewVersion(self.bot.configs, self.bot.db_client)
        )

    @app_commands.command(name="new-announcement")
    @app_commands.guild_only()
    async def new_announcement(self, interaction: discord.Interaction):
        """Creates a new announcement for the website/app"""

        await interaction.response.send_modal(NewAnnouncement(self.bot.configs))

    @app_commands.command(name="remove-announcement")
    @app_commands.describe(scope="Scopes")
    @app_commands.guild_only()
    @app_commands.choices(
        scope=[
            app_commands.Choice(name=scope, value=scope)
            for scope in ANNOUNCEMENT_SCOPES
        ]
    )
    async def remove_announcement(self, interaction: discord.Interaction, scope: str):
        """Removes an announcement on the website/app"""

        await interaction.response.send_message(
            "Removing the announcement...", ephemeral=True
        )
        json_update(
            self.bot.configs["github_private_key"],
            "announcement",
            ann_date=None,
            ann_expiration=None,
            announcement="",
            ann_type="",
            ann_scope=scope,
        )

        await interaction.edit_original_response(
            content=f"The announcement was removed for the {scope} scope!"
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCommands(bot))

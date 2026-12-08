import mimetypes
import secrets
import tempfile
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands, tasks

from services.media import (
    MAX_DISCORD_BYTES,
    MEDIA_DIR,
    MediaError,
    TemporaryMediaHost,
    download_attachment,
    download_video,
    run_ffmpeg,
)


def discord_upload_limit(interaction: discord.Interaction) -> int:
    limit = interaction.guild.filesize_limit if interaction.guild else MAX_DISCORD_BYTES
    return min(limit, MAX_DISCORD_BYTES)


class VideoSlash(commands.Cog):
    """Video tools for supported public links and uploaded media."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.host = TemporaryMediaHost()

    async def cog_load(self):
        await self.host.cleanup()
        if not self.cleanup_hosted_files.is_running():
            self.cleanup_hosted_files.start()

    async def cog_unload(self):
        self.cleanup_hosted_files.cancel()
        await self.host.close()

    @app_commands.command(name="download", description="Download a small public video")
    @app_commands.describe(url="HTTPS YouTube or Vimeo video URL")
    @app_commands.checks.cooldown(1, 60, key=lambda interaction: interaction.user.id)
    async def download(self, interaction: discord.Interaction, url: str):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            with tempfile.TemporaryDirectory(prefix="megabot-download-") as directory:
                path = Path(await download_video(url, directory))
                if path.stat().st_size > discord_upload_limit(interaction):
                    await interaction.followup.send(
                        "The video exceeds this server's Discord upload limit. Try `/host` with a video you own.",
                        ephemeral=True,
                    )
                    return
                await interaction.followup.send(
                    file=discord.File(path, filename="video.mp4"),
                    ephemeral=True,
                )
        except MediaError as error:
            await interaction.followup.send(str(error), ephemeral=True)

    @app_commands.command(name="audio", description="Extract an MP3 from a video")
    @app_commands.describe(
        url="Optional HTTPS YouTube or Vimeo video URL",
        video="Optional uploaded video",
    )
    @app_commands.checks.cooldown(1, 60, key=lambda interaction: interaction.user.id)
    async def audio(
        self,
        interaction: discord.Interaction,
        url: str | None = None,
        video: discord.Attachment | None = None,
    ):
        if bool(url) == bool(video):
            await interaction.response.send_message(
                "Provide exactly one video URL or video attachment.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            with tempfile.TemporaryDirectory(prefix="megabot-audio-") as directory:
                if url:
                    source = await download_video(url, directory, mode="audio")
                    if Path(source).stat().st_size > MAX_UPLOAD_BYTES:
                        raise MediaError("The downloaded audio source exceeds the 50 MB processing limit.")
                else:
                    source = await download_attachment(video, directory)
                output = str(Path(directory) / "audio.mp3")
                await run_ffmpeg(
                    "-i", source, "-vn", "-codec:a", "libmp3lame",
                    "-b:a", "128k", "-y", output,
                )
                output_path = Path(output)
                if output_path.stat().st_size > discord_upload_limit(interaction):
                    await interaction.followup.send(
                        "The extracted audio exceeds this server's upload limit.",
                        ephemeral=True,
                    )
                    return
                await interaction.followup.send(
                    file=discord.File(output_path, filename="audio.mp3"),
                    ephemeral=True,
                )
        except MediaError as error:
            await interaction.followup.send(str(error), ephemeral=True)
        except OSError:
            await interaction.followup.send(
                "Could not read the processed audio file.", ephemeral=True
            )

    @app_commands.command(name="optimize", description="Compress a video to a selected resolution")
    @app_commands.describe(video="Video file to compress", quality="Target vertical resolution")
    @app_commands.choices(
        quality=[
            app_commands.Choice(name=value, value=value)
            for value in ("360p", "480p", "720p", "1080p")
        ]
    )
    @app_commands.checks.cooldown(1, 90, key=lambda interaction: interaction.user.id)
    async def optimize(
        self,
        interaction: discord.Interaction,
        video: discord.Attachment,
        quality: app_commands.Choice[str],
    ):
        await interaction.response.defer(ephemeral=True, thinking=True)
        height = int(quality.value[:-1])
        width = int(height * 16 / 9)
        try:
            with tempfile.TemporaryDirectory(prefix="megabot-optimize-") as directory:
                source = await download_attachment(video, directory)
                output = str(Path(directory) / "optimized.mp4")
                await run_ffmpeg(
                    "-i", source, "-vf",
                    f"scale=w='min(iw,{width})':h='min(ih,{height})':"
                    "force_original_aspect_ratio=decrease:force_divisible_by=2",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                    "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                    "-y", output,
                )
                output_path = Path(output)
                if output_path.stat().st_size > discord_upload_limit(interaction):
                    await interaction.followup.send(
                        "The optimized file still exceeds this server's upload limit.",
                        ephemeral=True,
                    )
                    return
                await interaction.followup.send(
                    file=discord.File(output_path, filename=f"optimized-{quality.value}.mp4"),
                    ephemeral=True,
                )
        except MediaError as error:
            await interaction.followup.send(str(error), ephemeral=True)
        except OSError:
            await interaction.followup.send(
                "Could not read the processed video file.", ephemeral=True
            )

    @app_commands.command(name="host", description="Create a temporary public link for your video")
    @app_commands.describe(video="Video file (up to 50 MB); link expires after six hours")
    @app_commands.checks.cooldown(1, 3600, key=lambda interaction: interaction.user.id)
    async def host(self, interaction: discord.Interaction, video: discord.Attachment):
        await interaction.response.defer(ephemeral=True, thinking=True)
        hosted_path = None
        try:
            MEDIA_DIR.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(
                prefix="megabot-host-upload-", dir=MEDIA_DIR
            ) as directory:
                source = Path(await download_attachment(video, directory))
                hosted_path = MEDIA_DIR / f"{secrets.token_hex(16)}{source.suffix}"
                source.replace(hosted_path)
            content_type = mimetypes.guess_type(hosted_path.name)[0] or "application/octet-stream"
            url = await self.host.publish(str(hosted_path), content_type)
        except MediaError as error:
            if hosted_path:
                hosted_path.unlink(missing_ok=True)
            await interaction.followup.send(str(error), ephemeral=True)
            return
        await interaction.followup.send(
            f"Temporary public link (expires in 6 hours): {url}",
            ephemeral=True,
        )

    @tasks.loop(minutes=5)
    async def cleanup_hosted_files(self):
        await self.host.cleanup()


async def setup(bot: commands.Bot):
    await bot.add_cog(VideoSlash(bot))

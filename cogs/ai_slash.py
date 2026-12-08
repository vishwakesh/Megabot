import io

import discord
from discord import app_commands
from discord.ext import commands

from services.image_generation import ImageGenerationError, generate_image
from utils import ai_client


class AISlash(commands.Cog):
    """AI question, summarization, and translation commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _reply(self, interaction: discord.Interaction, prompt: str, system: str, limit: int):
        await interaction.response.defer(thinking=True)
        try:
            answer = await ai_client.ai_chat(prompt, system=system, max_tokens=limit)
        except ai_client.AIError as error:
            await interaction.followup.send(f"AI is unavailable: {error}", ephemeral=True)
            return
        parts = [answer[index:index + 1900] for index in range(0, len(answer), 1900)] or [
            "(empty response)"
        ]
        await interaction.followup.send(parts[0])
        for part in parts[1:]:
            await interaction.followup.send(part)

    @app_commands.command(name="ask", description="Ask the AI a question")
    @app_commands.describe(question="Question to ask")
    @app_commands.checks.cooldown(1, 8, key=lambda interaction: interaction.user.id)
    async def ask(self, interaction: discord.Interaction, question: str):
        await self._reply(
            interaction,
            question,
            "Answer helpfully and concisely. Ask for clarification if needed.",
            300,
        )

    @app_commands.command(name="summarize", description="Summarize text")
    @app_commands.describe(text="Text to summarize, up to 6000 characters")
    @app_commands.checks.cooldown(1, 8, key=lambda interaction: interaction.user.id)
    async def summarize(self, interaction: discord.Interaction, text: str):
        if len(text) > 6000:
            await interaction.response.send_message(
                "Text must be 6,000 characters or fewer.", ephemeral=True
            )
            return
        await self._reply(
            interaction,
            text,
            "Summarize this text in 2-3 short sentences.",
            140,
        )

    @app_commands.command(name="translate", description="Translate text to a language")
    @app_commands.describe(text="Text to translate", language="Target language")
    @app_commands.checks.cooldown(1, 8, key=lambda interaction: interaction.user.id)
    async def translate(
        self, interaction: discord.Interaction, text: str, language: str
    ):
        if len(text) > 4000 or len(language) > 40:
            await interaction.response.send_message(
                "Text must be 4,000 characters or fewer and language 40 or fewer.",
                ephemeral=True,
            )
            return
        await self._reply(
            interaction,
            text,
            f"Translate the input into {language}. Return only the translation.",
            400,
        )

    @app_commands.command(name="imagine", description="Generate an image from a prompt")
    @app_commands.describe(prompt="Image description (up to 800 characters)")
    @app_commands.checks.cooldown(1, 30, key=lambda interaction: interaction.user.id)
    async def imagine(self, interaction: discord.Interaction, prompt: str):
        if not prompt.strip() or len(prompt) > 800:
            await interaction.response.send_message(
                "Prompt must contain 1–800 characters.", ephemeral=True
            )
            return
        await interaction.response.defer(thinking=True)
        try:
            image = await generate_image(prompt)
        except ImageGenerationError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        if len(image) > 8 * 1024 * 1024:
            await interaction.followup.send(
                "The generated image exceeds the Discord upload size limit.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            content=f"Image prompt: {prompt[:500]}",
            file=discord.File(fp=io.BytesIO(image), filename="generated.png"),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(AISlash(bot))

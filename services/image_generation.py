"""Client for an OpenAI-compatible image generation endpoint."""

import base64
import binascii

import aiohttp

import config


class ImageGenerationError(Exception):
    """Raised when image generation is not configured or fails."""


async def generate_image(prompt: str) -> bytes:
    if not config.IMAGE_API_URL or not config.IMAGE_API_KEY:
        raise ImageGenerationError(
            "Image generation is not configured. Set IMAGE_API_URL and IMAGE_API_KEY."
        )
    timeout = aiohttp.ClientTimeout(total=90)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{config.IMAGE_API_URL}/images/generations",
                headers={"Authorization": f"Bearer {config.IMAGE_API_KEY}"},
                json={"prompt": prompt, "n": 1, "size": "1024x1024", "response_format": "b64_json"},
            ) as response:
                data = await response.json()
                if response.status != 200:
                    raise ImageGenerationError(
                        f"Image provider returned HTTP {response.status}."
                    )
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        raise ImageGenerationError("Image provider is temporarily unavailable.") from error
    try:
        return base64.b64decode(data["data"][0]["b64_json"], validate=True)
    except (KeyError, IndexError, TypeError, binascii.Error) as error:
        raise ImageGenerationError("Image provider returned an invalid image response.") from error

"""
Both Groq and OpenRouter expose OpenAI-compatible /chat/completions endpoints,
so this is plain aiohttp - no extra SDK needed. Groq is tried first (very fast,
generous free tier); OpenRouter's free-tier model is the fallback if Groq
fails or isn't configured.
"""

import aiohttp

import config

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class AIError(Exception):
    pass


async def _call(url: str, headers: dict, model: str, prompt: str, system: str | None, max_tokens: int):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.8}

    timeout = aiohttp.ClientTimeout(total=30)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, headers=headers, json=payload) as resp:
                data = await resp.json()
                if resp.status != 200:
                    detail = data.get("error", {}).get("message") if isinstance(data, dict) else None
                    raise AIError(detail or f"AI provider returned HTTP {resp.status}.")
    except AIError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        raise AIError("AI provider is temporarily unavailable.") from error
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise AIError("AI provider returned an invalid response.") from error
    if not isinstance(content, str) or not content.strip():
        raise AIError("AI provider returned an empty response.")
    return content.strip()


async def groq_chat(prompt: str, system: str | None = None, max_tokens: int = 300) -> str:
    if not config.GROQ_API_KEY:
        raise AIError("GROQ_API_KEY not configured")
    headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
    return await _call(GROQ_URL, headers, config.GROQ_MODEL, prompt, system, max_tokens)


async def nvidia_chat(prompt: str, system: str | None = None, max_tokens: int = 300) -> str:
    if not config.NVIDIA_API_KEY:
        raise AIError("NVIDIA_API_KEY not configured")
    headers = {"Authorization": f"Bearer {config.NVIDIA_API_KEY}"}
    return await _call(NVIDIA_URL, headers, config.NVIDIA_MODEL, prompt, system, max_tokens)


async def openrouter_chat(prompt: str, system: str | None = None, max_tokens: int = 300) -> str:
    if not config.OPENROUTER_API_KEY:
        raise AIError("OPENROUTER_API_KEY not configured")
    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://github.com/",  # OpenRouter asks for an identifying referer
        "X-Title": "Discord Mega Bot",
    }
    return await _call(OPENROUTER_URL, headers, config.OPENROUTER_MODEL, prompt, system, max_tokens)


async def ai_chat(prompt: str, system: str | None = None, max_tokens: int = 300) -> str:
    """Try configured providers in order, falling back when one is unavailable."""
    errors = []
    providers = (
        ("Groq", config.GROQ_API_KEY, groq_chat),
        ("NVIDIA", config.NVIDIA_API_KEY, nvidia_chat),
        ("OpenRouter", config.OPENROUTER_API_KEY, openrouter_chat),
    )
    for name, api_key, chat in providers:
        if not api_key:
            continue
        try:
            return await chat(prompt, system, max_tokens)
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise AIError("No AI provider available. " + " | ".join(errors) if errors else
                  "Set GROQ_API_KEY, NVIDIA_API_KEY, or OPENROUTER_API_KEY in .env")

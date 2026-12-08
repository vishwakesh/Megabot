"""Bounded media downloads and temporary streaming links."""

import asyncio
import os
import re
import secrets
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import aiohttp
from aiohttp import web

MEDIA_DIR = Path(tempfile.gettempdir()) / "megabot-media"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_DISCORD_BYTES = 8 * 1024 * 1024
HOST_TTL_SECONDS = 6 * 60 * 60
STREAM_CHUNK_SIZE = 8 * 1024 * 1024
ALLOWED_VIDEO_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "vimeo.com", "www.vimeo.com",
}
_SAFE_ID = re.compile(r"^[a-f0-9]{32}$")


class MediaError(Exception):
    """Raised when a media operation is invalid or unavailable."""


def _validate_video_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_VIDEO_HOSTS:
        raise MediaError("Only HTTPS YouTube and Vimeo URLs are supported.")
    return url


def _download_youtube(url: str, folder: str, mode: str = "video") -> str:
    try:
        import yt_dlp
    except ImportError as error:
        raise MediaError("Install yt-dlp to enable video downloads.") from error

    url = _validate_video_url(url)
    output = str(Path(folder) / "%(id)s.%(ext)s")
    options = {
        "format": "best[filesize<7864320]/best[filesize_approx<7864320]",
        "outtmpl": output,
        "max_filesize": MAX_DISCORD_BYTES - 256 * 1024,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "merge_output_format": "mp4",
        "socket_timeout": 15,
        "retries": 2,
    }
    if mode == "audio":
        options["format"] = "bestaudio/best"
        options["max_filesize"] = MAX_UPLOAD_BYTES
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
            path = downloader.prepare_filename(info)
        if not Path(path).exists():
            path = str(Path(folder) / f"{info['id']}.mp4")
        if not Path(path).exists():
            candidates = list(Path(folder).glob("*"))
            if not candidates:
                raise MediaError("The provider did not produce a media file.")
            path = str(candidates[0])
        return path
    except MediaError:
        raise
    except Exception as error:
        raise MediaError("Could not download that video. Check the URL and try again.") from error


async def download_video(url: str, folder: str, mode: str = "video") -> str:
    return await asyncio.to_thread(_download_youtube, url, folder, mode)


async def download_attachment(attachment, folder: str) -> str:
    if attachment.size > MAX_UPLOAD_BYTES:
        raise MediaError("Uploaded media must be 50 MB or smaller.")
    suffix = Path(attachment.filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".webm", ".mkv", ".m4v"}:
        raise MediaError("Upload an MP4, MOV, WebM, MKV, or M4V video.")
    destination = Path(folder) / f"{secrets.token_hex(16)}{suffix}"
    timeout = aiohttp.ClientTimeout(total=60)
    total = 0
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(attachment.url) as response:
                if response.status != 200:
                    raise MediaError("Could not download the Discord attachment.")
                with destination.open("wb") as file:
                    async for chunk in response.content.iter_chunked(256 * 1024):
                        total += len(chunk)
                        if total > MAX_UPLOAD_BYTES:
                            raise MediaError("Uploaded media must be 50 MB or smaller.")
                        file.write(chunk)
    except MediaError:
        destination.unlink(missing_ok=True)
        raise
    except (aiohttp.ClientError, TimeoutError, OSError) as error:
        destination.unlink(missing_ok=True)
        raise MediaError("Could not download the Discord attachment.") from error
    return str(destination)


async def run_ffmpeg(*arguments: str):
    if not shutil.which("ffmpeg"):
        raise MediaError("ffmpeg is required for audio extraction and video optimization.")
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=180)
    except (OSError, asyncio.TimeoutError) as error:
        raise MediaError("ffmpeg could not process that file.") from error
    if process.returncode:
        detail = stderr.decode(errors="replace")[-300:]
        raise MediaError(f"Media processing failed: {detail or 'ffmpeg error'}")


class TemporaryMediaHost:
    def __init__(self):
        self.runner = None
        self.tunnel = None
        self.files: dict[str, tuple[Path, float, str]] = {}
        self.port = int(os.getenv("MEDIA_HOST_PORT", "8765"))

    async def start(self) -> str:
        if self.tunnel:
            return self.tunnel.public_url
        token = os.getenv("NGROK_AUTHTOKEN", "")
        if not token:
            raise MediaError("Set NGROK_AUTHTOKEN to enable temporary public hosting.")
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        application = web.Application()
        application.router.add_get("/media/{file_id}", self.serve_file)
        self.runner = web.AppRunner(application)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", self.port)
        try:
            await site.start()
            self.tunnel = await asyncio.to_thread(self._open_tunnel, token)
        except Exception as error:
            await self.runner.cleanup()
            self.runner = None
            raise MediaError("Could not start the temporary media host.") from error
        return self.tunnel.public_url

    def _open_tunnel(self, token: str):
        from pyngrok import ngrok

        ngrok.set_auth_token(token)
        return ngrok.connect(self.port, "http")

    async def publish(self, file_path: str, content_type: str) -> str:
        base_url = await self.start()
        file_id = secrets.token_hex(16)
        self.files[file_id] = (
            Path(file_path),
            time.time() + HOST_TTL_SECONDS,
            content_type,
        )
        return f"{base_url}/media/{file_id}"

    async def serve_file(self, request: web.Request):
        file_id = request.match_info.get("file_id", "")
        if not _SAFE_ID.fullmatch(file_id):
            raise web.HTTPNotFound()
        hosted = self.files.get(file_id)
        if not hosted or hosted[1] <= time.time() or not hosted[0].is_file():
            self.files.pop(file_id, None)
            raise web.HTTPNotFound()
        path, _, content_type = hosted
        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": content_type,
                "Content-Length": str(path.stat().st_size),
                "Content-Disposition": f'inline; filename="{path.name}"',
                "Cache-Control": "private, max-age=3600",
            },
        )
        await response.prepare(request)
        with path.open("rb") as file:
            while chunk := await asyncio.to_thread(file.read, STREAM_CHUNK_SIZE):
                await response.write(chunk)
        await response.write_eof()
        return response

    async def cleanup(self):
        now = time.time()
        for file_id, (path, expires_at, _) in list(self.files.items()):
            if expires_at <= now:
                path.unlink(missing_ok=True)
                self.files.pop(file_id, None)
        if MEDIA_DIR.exists():
            for path in MEDIA_DIR.iterdir():
                if path.is_file() and now - path.stat().st_mtime > HOST_TTL_SECONDS:
                    path.unlink(missing_ok=True)

    async def close(self):
        if self.tunnel:
            from pyngrok import ngrok

            await asyncio.to_thread(ngrok.disconnect, self.tunnel.public_url)
            self.tunnel = None
        if self.runner:
            await self.runner.cleanup()
            self.runner = None

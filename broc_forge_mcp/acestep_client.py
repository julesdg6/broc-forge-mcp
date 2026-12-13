"""Playwright-driven client for ACE-Step 1.5's Gradio UI (remote/Docker aware).

Unlike SongForge-MCP, this client connects to an already-running ACE-Step instance
without requiring a local installation or launching subprocesses.
"""

import asyncio
import logging
import os
import re
import shutil
import socket
import time
from pathlib import Path
from typing import Awaitable, Callable

import psutil
import soundfile as sf
from playwright.async_api import async_playwright

from .constants import GradioServer, Paths, Timeouts, ensure_private_dir

logger = logging.getLogger(__name__)

# Reference audio trimming window (seconds) - ACE-Step samples 3 chunks from front/middle/back
_REFERENCE_TRIM_WINDOW_SECONDS = 32.0


def _trim_reference_for_key_coherence(path: str, window_seconds: float = _REFERENCE_TRIM_WINDOW_SECONDS) -> str:
    """Trim reference audio to a short window for consistent key/timbre conditioning."""
    info = sf.info(path)
    duration = info.frames / info.samplerate
    
    if duration <= window_seconds:
        return path
    
    # Take middle portion to avoid intro/outro fades
    start_seconds = max(0.0, (duration - window_seconds) / 2)
    start_frame = int(start_seconds * info.samplerate)
    stop_frame = start_frame + int(window_seconds * info.samplerate)
    data, samplerate = sf.read(path, start=start_frame, stop=stop_frame)
    
    ensure_private_dir(Paths.REFERENCE_AUDIO_CACHE)
    trimmed_path = os.path.join(
        Paths.REFERENCE_AUDIO_CACHE, 
        f"trimmed_{os.path.splitext(os.path.basename(path))[0]}.wav"
    )
    sf.write(trimmed_path, data, samplerate)
    return trimmed_path


def _slugify_title(title: str, max_length: int = 60) -> str:
    """Filesystem-safe slug for song title."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")
    return slug[:max_length]


ProgressCallback = Callable[[float, str], Awaitable[None]]


class ACEStepClient:
    """Client for connecting to a remote ACE-Step Gradio server."""
    
    def __init__(self):
        self.url = GradioServer.URL
        ensure_private_dir(Paths.RENDERS_DIR)
        self._lock = asyncio.Lock()
    
    def _is_server_up(self) -> bool:
        """Check if the ACE-Step server is reachable."""
        try:
            # Parse host and port from URL
            url_parts = self.url.replace("http://", "").split(":")
            host = url_parts[0]
            port = int(url_parts[1]) if len(url_parts) > 1 else 7860
            
            with socket.create_connection((host, port), timeout=5):
                return True
        except (OSError, ValueError):
            return False
    
    async def ensure_server_running(self, on_progress: ProgressCallback | None = None) -> None:
        """Verify the ACE-Step server is running (no local launch needed)."""
        if await asyncio.to_thread(self._is_server_up):
            logger.info(f"ACE-Step server is already running at {self.url}")
            return
        
        raise RuntimeError(
            f"ACE-Step server not reachable at {self.url}. "
            "Please ensure the server is running and accessible."
        )
    
    async def generate_music(
        self,
        caption: str,
        lyrics: str = "",
        output_format: str = "wav",
        reference_youtube_url: str | None = None,
        advanced_settings: dict | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> str:
        """Generate music using the remote ACE-Step server.
        
        Args:
            caption: Style/mood description
            lyrics: Lyrics text (empty for instrumental)
            output_format: Output format (wav, mp3, flac, etc.)
            reference_youtube_url: YouTube URL for reference audio
            advanced_settings: Override specific UI fields
            on_progress: Progress callback (0.0-1.0, message)
            
        Returns:
            Path to the generated audio file
        """
        async with self._lock:
            await self.ensure_server_running()
            
            start_time = time.time()
            
            # Download reference audio if YouTube URL provided
            reference_audio_path = None
            if reference_youtube_url:
                reference_audio_path = await self._download_youtube_audio(reference_youtube_url)
                if reference_audio_path:
                    reference_audio_path = _trim_reference_for_key_coherence(reference_audio_path)
            
            async with async_playwright() as p:
                browser = await p.chromium.launch()
                try:
                    page = await browser.new_page(viewport={"width": 1600, "height": 2400})
                    
                    # Navigate to ACE-Step UI
                    await page.goto(self.url, timeout=60000)
                    await page.wait_for_timeout(4000)
                    
                    # Set output format if needed
                    if output_format != "mp3":  # Default is mp3
                        await self._set_output_format(page, output_format)
                    
                    # Fill in caption and lyrics
                    await self._fill_form_fields(page, caption, lyrics, reference_audio_path, advanced_settings)
                    
                    # Click Generate button
                    await page.click("button:has-text('Generate')")
                    await page.wait_for_timeout(2000)  # Brief delay to ensure request registers
                    
                    # Wait for generation to complete
                    output_path = await self._wait_for_generation(page, start_time, on_progress)
                    
                    return output_path
                    
                finally:
                    await browser.close()
    
    async def _download_youtube_audio(self, youtube_url: str) -> str | None:
        """Download audio from YouTube URL using yt-dlp."""
        try:
            ensure_private_dir(Paths.REFERENCE_AUDIO_CACHE)
            
            # Extract video ID for filename
            video_id = youtube_url.split("v=")[-1].split("&")[0] if "v=" in youtube_url else youtube_url.split("/")[-1]
            output_path = os.path.join(Paths.REFERENCE_AUDIO_CACHE, f"{video_id}.wav")
            
            # Use yt-dlp to download audio
            cmd = [
                "yt-dlp",
                "--extract-audio",
                "--audio-format", "wav",
                "--output", output_path,
                youtube_url
            ]
            
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=Timeouts.YOUTUBE_DOWNLOAD)
            
            if process.returncode == 0 and os.path.exists(output_path):
                logger.info(f"Downloaded reference audio from {youtube_url}")
                return output_path
            else:
                logger.error(f"Failed to download YouTube audio: {stderr.decode()}")
                return None
                
        except Exception as e:
            logger.error(f"YouTube download error: {e}")
            return None
    
    async def _set_output_format(self, page, output_format: str) -> None:
        """Set the output format in ACE-Step's Settings panel."""
        try:
            # Open Settings panel
            await page.click("button:has-text('Settings')")
            await page.wait_for_timeout(1000)
            
            # Expand "Audio Output & Post-processing" accordion if collapsed
            accordion = page.locator("text=Audio Output & Post-processing")
            if await accordion.is_visible():
                await accordion.click()
                await page.wait_for_timeout(500)
            
            # Find and click the Audio Format combobox
            format_combobox = page.locator("role=listbox[name='Audio Format']")
            await format_combobox.click()
            await page.wait_for_timeout(500)
            
            # Select the desired format
            format_option = page.locator(f"role=option[name='{output_format.upper()}']")
            await format_option.click()
            await page.wait_for_timeout(500)
            
            # Close Settings panel
            await page.click("button:has-text('Close')")
            await page.wait_for_timeout(500)
            
        except Exception as e:
            logger.warning(f"Failed to set output format to {output_format}: {e}")
    
    async def _fill_form_fields(
        self, 
        page, 
        caption: str, 
        lyrics: str, 
        reference_audio_path: str | None,
        advanced_settings: dict | None
    ) -> None:
        """Fill in the generation form fields."""
        # Fill Music Caption
        caption_field = page.locator("textarea[name='Music Caption']")
        await caption_field.fill(caption)
        
        # Fill Lyrics if provided
        if lyrics:
            lyrics_field = page.locator("textarea[name='Lyrics']")
            await lyrics_field.fill(lyrics)
        
        # Upload reference audio if provided
        if reference_audio_path:
            reference_field = page.locator("input[type='file'][name*='Reference']")
            await reference_field.set_input_files(reference_audio_path)
        
        # Apply advanced settings if provided
        if advanced_settings:
            for field_name, value in advanced_settings.items():
                try:
                    field = page.locator(f"[name='{field_name}'], [aria-label='{field_name}']")
                    if await field.is_visible():
                        await field.fill(str(value))
                except Exception as e:
                    logger.warning(f"Failed to set {field_name}: {e}")
    
    async def _wait_for_generation(
        self, 
        page, 
        start_time: float, 
        on_progress: ProgressCallback | None
    ) -> str:
        """Wait for generation to complete and return output file path."""
        # Look for progress indicator or completion message
        max_wait = Timeouts.GENERATION
        
        while time.time() - start_time < max_wait:
            # Check for completion indicators
            try:
                # Look for download button or success message
                download_button = page.locator("button:has-text('Download')")
                if await download_button.is_visible():
                    # Generation complete, find the output file
                    return await self._find_output_file(page)
                
                # Check for error messages
                error_message = page.locator(".error, .alert-danger")
                if await error_message.is_visible():
                    error_text = await error_message.text_content()
                    raise RuntimeError(f"Generation failed: {error_text}")
                    
            except Exception:
                pass
            
            # Report progress if callback provided
            if on_progress:
                elapsed = time.time() - start_time
                progress = min(elapsed / max_wait, 1.0)
                await on_progress(progress, f"Generating... ({elapsed:.0f}s elapsed)")
            
            await page.wait_for_timeout(5000)  # Check every 5 seconds
        
        raise TimeoutError(f"Generation timed out after {max_wait} seconds")
    
    async def _find_output_file(self, page) -> str:
        """Find the generated output file from the page."""
        # This is a simplified implementation - actual implementation would need to
        # parse the download URL or find the file in the output directory
        # For now, we'll use a placeholder that looks for recent files
        
        ensure_private_dir(Paths.RENDERS_DIR)
        
        # Look for recently created audio files
        import glob
        audio_files = glob.glob(os.path.join(Paths.RENDERS_DIR, "*.wav")) + \
                     glob.glob(os.path.join(Paths.RENDERS_DIR, "*.mp3")) + \
                     glob.glob(os.path.join(Paths.RENDERS_DIR, "*.flac"))
        
        if not audio_files:
            raise FileNotFoundError("No output file found in renders directory")
        
        # Return the most recent file
        return max(audio_files, key=os.path.getctime)
"""Constants and configuration for Broc-Forge-MCP."""

import os
from pathlib import Path


class Paths:
    """File system paths for output and cache."""
    
    # Project root (where pyproject.toml lives)
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    
    # Output directory - can be overridden with BROCFORGE_OUTPUT_DIR
    OUTPUT_ROOT = os.environ.get(
        "BROCFORGE_OUTPUT_DIR",
        str(PROJECT_ROOT / "output")
    )
    
    # Subdirectories
    RENDERS_DIR = os.path.join(OUTPUT_ROOT, "renders")
    REFERENCE_AUDIO_CACHE = os.path.join(OUTPUT_ROOT, "reference_audio")
    REFERENCE_VOICES_DIR = os.path.join(OUTPUT_ROOT, "reference_voices")


class GradioServer:
    """ACE-Step Gradio server connection settings."""
    
    # URL of the ACE-Step Gradio UI (e.g., http://192.168.1.64:7860)
    URL = os.environ.get("BROCFORGE_ACESTEP_URL", "http://127.0.0.1:7860")
    
    # Timeout for server startup (seconds)
    STARTUP_TIMEOUT = 300.0
    
    # Generation timeout (seconds) - generous for reference audio
    GENERATION_TIMEOUT = 1800.0


class Timeouts:
    """Timeout values for various operations."""
    
    SERVER_STARTUP = 300.0
    GENERATION = 1800.0
    YOUTUBE_DOWNLOAD = 120.0
    SEPARATION = 600.0
    FFMPEG_CONVERT = 120.0


# Limits
MAX_CAPTION_LENGTH = 1000
MAX_LYRICS_LENGTH = 4000
MAX_MIDI_NOTES_PER_PAGE = 500


def ensure_private_dir(path: str) -> None:
    """Create directory if missing, restrict to owner only (0700)."""
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
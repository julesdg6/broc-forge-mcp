"""Main MCP server entry point for Broc-Forge-MCP."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncIterator

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    # Fallback for newer MCP versions
    from mcp.server.mcpserver import MCPServer as FastMCP

from .acestep_client import ACEStepClient
from .constants import Paths, GradioServer, ensure_private_dir

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)-8s %(name)s: %(message)s",
    stream=sys.stderr
)
logger = logging.getLogger(__name__)

# Global client instance and results storage
_acestep_client = ACEStepClient()
_generation_results: dict[str, dict] = {}


@asynccontextmanager
async def _lifespan(_app: FastMCP) -> AsyncIterator[dict]:
    """Start warming up ACE-Step connection as soon as this MCP server starts."""
    
    async def warm_up() -> None:
        try:
            sys.stderr.write("[broc-forge-mcp] checking ACE-Step server availability...\n")
            await _acestep_client.ensure_server_running()
            sys.stderr.write("[broc-forge-mcp] ACE-Step server is ready\n")
        except Exception as e:
            sys.stderr.write(f"[broc-forge-mcp] ACE-Step warm-up failed: {e}\n")
    
    # Start warm-up in background
    asyncio.create_task(warm_up())
    
    yield {}


# Create the MCP server
mcp = FastMCP(
    "broc-forge-mcp",
    lifespan=_lifespan,
    instructions="""Broc-Forge-MCP: Generate music using ACE-Step 1.5 via remote Gradio UI.
    
This server connects to an already-running ACE-Step instance (Docker, remote server, or local).
No local installation required - just point BROCFORGE_ACESTEP_URL at your running server.

Available tools:
- generate_vocal_track: Generate music from caption + lyrics + optional YouTube reference
- check_generation_status: Poll job status  
- split_vocal_stems: Separate vocals/instrumentals
- analyze_reference_audio: Measure BPM/key/duration
""",
)


@mcp.tool()
async def generate_vocal_track(
    caption: str,
    lyrics: str = "",
    output_format: str = "wav",
    reference_youtube_url: str | None = None,
    advanced_settings: dict | None = None,
) -> dict:
    """Generate a complete vocal track from style description and lyrics.
    
    Args:
        caption: Style/mood/instrumentation description (e.g., "upbeat pop, 120 bpm, female vocals")
        lyrics: Lyrics text with section tags like [Verse], [Chorus] (empty for instrumental)
        output_format: Output format - wav, mp3, flac, opus, aac (default: wav)
        reference_youtube_url: YouTube URL for reference audio style/timbre matching
        advanced_settings: Override specific ACE-Step UI fields (optional)
        
    Returns:
        dict with job_id and status information
        
    Example:
        generate_vocal_track(
            caption="melodic dubstep, dreamy female vocals",
            lyrics="[Verse]\\nHolding on to memories...\\n[Chorus]\\nNever let go...",
            reference_youtube_url="https://youtu.be/lgegAcKJN8g"
        )
    """
    try:
        # Start generation in background
        job_id = f"gen_{asyncio.get_event_loop().time()}"
        
        # Run generation asynchronously
        async def run_generation():
            try:
                output_path = await _acestep_client.generate_music(
                    caption=caption,
                    lyrics=lyrics,
                    output_format=output_format,
                    reference_youtube_url=reference_youtube_url,
                    advanced_settings=advanced_settings,
                )
                
                # Store result
                _generation_results[job_id] = {
                    "status": "completed",
                    "output_path": output_path,
                    "timestamp": asyncio.get_event_loop().time()
                }
                
            except Exception as e:
                logger.error(f"Generation failed for {job_id}: {e}")
                _generation_results[job_id] = {
                    "status": "failed",
                    "error": str(e),
                    "timestamp": asyncio.get_event_loop().time()
                }
        
        # Start generation task
        asyncio.create_task(run_generation())
        
        return {
            "job_id": job_id,
            "status": "started",
            "message": f"Generation started. Use check_generation_status('{job_id}') to monitor progress."
        }
        
    except Exception as e:
        logger.error(f"Failed to start generation: {e}")
        return {
            "error": str(e),
            "status": "failed"
        }


@mcp.tool()
async def check_generation_status(job_id: str) -> dict:
    """Check the status of a generation job.
    
    Args:
        job_id: The job ID returned from generate_vocal_track
        
    Returns:
        dict with current status and output path if completed
    """
    result = _generation_results.get(job_id)
    
    if not result:
        return {
            "job_id": job_id,
            "status": "not_found",
            "message": "Job ID not found or expired"
        }
    
    return {
        "job_id": job_id,
        **result
    }


@mcp.tool()
async def split_vocal_stems(audio_path: str) -> dict:
    """Split a generated track into vocal and instrumental stems.
    
    Note: This requires audio-separator to be installed separately.
    
    Args:
        audio_path: Path to the audio file to split
        
    Returns:
        dict with paths to vocal and instrumental stems
    """
    # Placeholder implementation - would need audio-separator integration
    return {
        "error": "Stem splitting not yet implemented in broc-forge-mcp",
        "status": "not_implemented",
        "message": "Use SongForge-MCP or install audio-separator separately"
    }


@mcp.tool()  
async def analyze_reference_audio(audio_path: str) -> dict:
    """Analyze reference audio to measure BPM, key, and duration.
    
    Args:
        audio_path: Path to the audio file to analyze
        
    Returns:
        dict with BPM, key, duration, and other metrics
    """
    try:
        import librosa
        
        # Load audio file
        y, sr = librosa.load(audio_path, duration=30)  # Analyze first 30 seconds
        
        # Estimate tempo
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        
        # Estimate key (simplified - would need more sophisticated method)
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
        key_estimate = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][
            chroma.mean(axis=1).argmax()
        ]
        
        # Get duration
        duration = librosa.get_duration(y=y, sr=sr)
        
        return {
            "bpm": float(tempo),
            "key": key_estimate,
            "duration_seconds": float(duration),
            "sample_rate": sr,
            "status": "completed"
        }
        
    except Exception as e:
        logger.error(f"Audio analysis failed: {e}")
        return {
            "error": str(e),
            "status": "failed"
        }


def main():
    """Main entry point for the MCP server."""
    # Ensure output directories exist
    ensure_private_dir(Paths.RENDERS_DIR)
    ensure_private_dir(Paths.REFERENCE_AUDIO_CACHE)
    
    logger.info(f"Starting broc-forge-mcp v{__import__('broc_forge_mcp').__version__}")
    logger.info(f"ACE-Step URL: {GradioServer.URL}")
    logger.info(f"Output directory: {Paths.RENDERS_DIR}")
    
    # Run the MCP server
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
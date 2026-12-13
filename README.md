# Broc-Forge-MCP

Docker-aware MCP server for ACE-Step 1.5 music generation via remote Gradio UI.

![Broc Logo](assets/broc-logo-stylized.png)

## Why This Exists

SongForge-MCP requires a local ACE-Step installation and launches it as a subprocess. This version connects to an already-running ACE-Step instance (e.g., Docker container) without needing local files or GPU setup.

**Key difference:** No `SONGFORGE_ACESTEP_HOME` requirement — just point it at a running Gradio server.

## Features

- **Remote ACE-Step support**: Connect to any ACE-Step Gradio UI via URL
- **YouTube reference audio**: Use YouTube links for style/timbre matching
- **Vocal/instrumental stem splitting**: Separate generated tracks into stems (requires audio-separator)
- **Audio analysis**: Measure BPM, key, and duration of reference audio
- **No local installation needed**: Works with Docker, remote servers, or local installs

## Installation

```bash
git clone https://github.com/yourusername/broc-forge-mcp.git
cd broc-forge-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Configuration

Add to `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  broc_forge:
    enabled: true
    command: /path/to/broc-forge-mcp/.venv/bin/broc-forge-mcp
    env:
      BROCFORGE_ACESTEP_URL: http://192.168.1.64:7860  # Your ACE-Step Gradio URL
      BROCFORGE_OUTPUT_DIR: /home/julesd/broc-forge-output
```

## Usage

Once configured, ask Claude/Hermes:

```
"Generate an upbeat pop track about summer road trips using this YouTube reference: https://youtu.be/lgegAcKJN8g"
```

## Tools

### `generate_vocal_track`
Generate music from caption + lyrics + optional YouTube reference.

**Parameters:**
- `caption` (required): Style/mood description (e.g., "upbeat pop, 120 bpm, female vocals")
- `lyrics`: Lyrics text with section tags like [Verse], [Chorus] (empty for instrumental)
- `output_format`: wav, mp3, flac, opus, aac (default: wav)
- `reference_youtube_url`: YouTube URL for reference audio style/timbre matching
- `advanced_settings`: Override specific ACE-Step UI fields

**Returns:** Job ID for status checking

### `check_generation_status`
Poll job status and get output path when completed.

### `split_vocal_stems`
Separate vocals/instrumentals (requires audio-separator installation).

### `analyze_reference_audio`
Measure BPM, key, and duration of an audio file.

## Requirements

- Python 3.10+
- Running ACE-Step 1.5 Gradio server (local or remote)
- `ffmpeg` on PATH (for YouTube audio extraction)
- Optional: NVIDIA GPU for stem separation

## Architecture

Unlike SongForge-MCP, this server:
1. **Does not launch ACE-Step** — connects to an existing instance
2. **Uses environment variable** `BROCFORGE_ACESTEP_URL` instead of `SONGFORGE_ACESTEP_HOME`
3. **Supports remote/Docker deployments** out of the box
4. **Simpler architecture** — no subprocess management or local file dependencies

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Install MIDI support (optional)
pip install -e ".[midi]"
```

## License

Apache License 2.0

## Credits

Based on [SongForge-MCP](https://github.com/xDarkzx/SongForge-MCP) by xDarkzx, adapted for remote/Docker ACE-Step instances.

## Comparison with SongForge-MCP

| Feature | SongForge-MCP | Broc-Forge-MCP |
|---------|---------------|----------------|
| Local ACE-Step required | Yes (~40GB) | No |
| Remote/Docker support | No | Yes |
| Subprocess management | Yes | No |
| YouTube reference audio | Yes | Yes |
| Stem splitting | Yes | Planned |
| MIDI transcription | Yes | Optional |
| Setup complexity | High | Low |

## Troubleshooting

### "ACE-Step server not reachable"
Ensure your ACE-Step Gradio server is running and accessible at the URL specified in `BROCFORGE_ACESTEP_URL`.

### YouTube download fails
Install ffmpeg: `sudo apt install ffmpeg` (Ubuntu/Debian) or `brew install ffmpeg` (macOS).

### Generation times out
Reference audio generations are slower. Increase timeout in `constants.py` if needed.
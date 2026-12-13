"""Tests for Broc-Forge-MCP."""

import pytest
from broc_forge_mcp.constants import GradioServer, Paths


def test_gradio_server_url():
    """Test that GradioServer URL is read from environment."""
    assert GradioServer.URL.startswith("http://")
    assert ":" in GradioServer.URL


def test_paths_exist():
    """Test that output paths are configured."""
    assert Paths.RENDERS_DIR is not None
    assert Paths.REFERENCE_AUDIO_CACHE is not None


if __name__ == "__main__":
    pytest.main([__file__])
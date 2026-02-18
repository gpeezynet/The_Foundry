"""
Pytest configuration and fixtures for SliceFoundry Studio tests.
"""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio.app import app


@pytest.fixture(autouse=True)
def isolated_pitches_dir(tmp_path, monkeypatch):
    """
    Run tests against a temporary copy of docs/pitches to prevent repo mutation.
    """
    repo_root = Path(__file__).resolve().parent.parent
    source = repo_root / "docs" / "pitches"
    target = tmp_path / "pitches"
    shutil.copytree(source, target)
    monkeypatch.setenv("SLICEFOUNDRY_PITCHES_DIR", str(target))
    yield


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)

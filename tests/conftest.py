"""Test fixtures for Prometheus V9."""
import os
import tempfile
import pytest


@pytest.fixture
def tmp_db(tmp_path):
    """Provide a temporary database path."""
    return str(tmp_path / "test.db")


@pytest.fixture
def life(tmp_db):
    """Provide a Life instance with temp database."""
    from prometheus_v9 import Life
    return Life(db_path=tmp_db)

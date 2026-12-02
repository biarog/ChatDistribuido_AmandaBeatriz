
import sys
from pathlib import Path

import pytest

# Add chat_distribuido/ to Python's module search path.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from app import create_app


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "REDIS_DB": 15,
    })

    redis_client = app.extensions["redis"]
    redis_client.flushdb()

    yield app

    redis_client.flushdb()
    redis_client.close()


@pytest.fixture
def client(app):
    return app.test_client()

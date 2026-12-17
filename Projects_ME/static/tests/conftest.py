"""Every test gets a fresh data folder, a fresh workspace and a scripted (fake) model."""

import pytest
from fastapi.testclient import TestClient

from assistant.api.app import create_app
from assistant.config.settings import Settings
from assistant.container import Container
from assistant.llm.providers import FakeProvider

TOKEN = "test-token"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ["LDA_API_TOKEN", "LDA_DATA_DIR", "ANTHROPIC_API_KEY", "LDA_WORKSPACES"]:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    return ws


@pytest.fixture
def fake():
    return FakeProvider()


@pytest.fixture
def c(tmp_path, workspace, fake):
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", api_token=TOKEN,
                        workspaces={"main": str(workspace)}, timezone="UTC")
    settings.data_dir.mkdir()
    return Container(settings, llm_provider=fake)


@pytest.fixture
def client(c):
    return TestClient(create_app(c), headers={"Authorization": f"Bearer {TOKEN}"})

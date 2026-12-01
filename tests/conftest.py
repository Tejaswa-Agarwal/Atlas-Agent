import json
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings, ProviderConfig
from app.main import create_app


def headers(token):
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def team(tmp_path):
    owner = secrets.token_urlsafe(32)
    path = tmp_path / "atlas.sqlite3"
    config = Settings(SecretStr(owner), path, (ProviderConfig("fake", "https://local.test", "test", SecretStr("key")),))
    def echo(request):
        messages = json.loads(request.content)["messages"]
        return httpx.Response(200, json={"choices": [{"message": {"content": messages[-1]["content"]}}]})
    app = create_app(config, httpx.MockTransport(echo))
    with TestClient(app, headers=headers(owner)) as client:
        yield client, path



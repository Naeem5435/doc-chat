import json

import pytest
from fastapi.testclient import TestClient

from docchat.llm import DemoLLM
from docchat.server import create_app
from docchat.store import Store


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(Store(tmp_path / "t.db"), DemoLLM()))


def sse(resp) -> list[dict]:
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]

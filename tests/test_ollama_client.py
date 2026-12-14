"""Check the Ollama client against a tiny fake server that answers the way Ollama's API does."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from docchat.llm import LLMError, Ollama

SEEN = []


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._json({"models": [{"name": "qwen3:4b", "size": 2_500_000_000,
                                    "details": {"family": "qwen3", "parameter_size": "4.0B"}}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append((self.path, body))
        if self.path == "/api/show":
            self._json({"capabilities": ["completion", "thinking"]})
        elif self.path == "/api/embed":
            self._json({"embeddings": [[3.0, 4.0] for _ in body["input"]]})
        elif self.path == "/api/chat" and body["model"] == "missing":
            self._json({"error": "model 'missing' not found"}, 404)
        elif self.path == "/api/chat" and not body["stream"]:
            self._json({"message": {"role": "assistant", "content": "Pump specs"}, "done": True})
        elif self.path == "/api/chat":
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            lines = [{"message": {"role": "assistant", "content": "", "thinking": "Let me see."}, "done": False},
                     {"message": {"role": "assistant", "content": "Two "}, "done": False},
                     {"message": {"role": "assistant", "content": "years."}, "done": False},
                     {"message": {"role": "assistant", "content": ""}, "done": True, "total_duration": 2_000_000_000,
                      "prompt_eval_count": 120, "eval_count": 40, "eval_duration": 1_000_000_000}]
            for line in lines:
                self.wfile.write((json.dumps(line) + "\n").encode())


@pytest.fixture(scope="module")
def ollama():
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield Ollama(f"http://127.0.0.1:{srv.server_port}")
    srv.shutdown()


def test_models_and_capabilities(ollama):
    assert ollama.models() == [{"name": "qwen3:4b", "size_gb": 2.5, "family": "qwen3", "parameters": "4.0B"}]
    assert "thinking" in ollama.capabilities("qwen3:4b")


def test_embed_batches_and_normalizes(ollama):
    v = ollama.embed([f"t{i}" for i in range(70)], model="e", batch=32)
    assert v.shape == (70, 2) and np.allclose(v[0], [0.6, 0.8])
    assert [len(b["input"]) for p, b in SEEN if p == "/api/embed"][-3:] == [32, 32, 6]


def test_stream_events_and_stats(ollama):
    evs = list(ollama.stream("qwen3:4b", [{"role": "user", "content": "warranty?"}], think=True))
    assert [e["type"] for e in evs] == ["thinking", "token", "token", "done"]
    assert "".join(e["text"] for e in evs if e["type"] == "token") == "Two years."
    assert evs[-1]["stats"] == {"tokens": 40, "tokens_per_s": 40.0, "prompt_tokens": 120, "seconds": 2.0}
    assert SEEN[-1][1]["think"] is True and SEEN[-1][1]["stream"] is True


def test_chat_turns_thinking_off_and_errors_are_readable(ollama):
    assert ollama.chat("qwen3:4b", [{"role": "user", "content": "title"}]) == "Pump specs"
    assert SEEN[-1][1]["think"] is False
    with pytest.raises(LLMError, match="not found"):
        ollama.chat("missing", [{"role": "user", "content": "x"}])


def test_unreachable_server_gives_clear_message():
    with pytest.raises(LLMError, match="Start the Ollama app"):
        Ollama("http://127.0.0.1:9").models()

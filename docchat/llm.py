"""Model access. `Ollama` talks to a local Ollama server; `DemoLLM` is a stand-in for testing without one."""
from __future__ import annotations

import hashlib
import json
import re
import time
from functools import lru_cache
from typing import Iterator

import numpy as np
import requests

from . import config


class LLMError(RuntimeError):
    pass


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Ollama:
    name = "ollama"
    defaults = (config.CHAT_MODEL, config.EMBED_MODEL)

    def __init__(self, url: str = config.OLLAMA_URL):
        self.url = url.rstrip("/")
        self._caps: dict[str, list[str]] = {}

    def _post(self, path: str, body: dict, timeout: int = 600, stream: bool = False):
        try:
            r = requests.post(f"{self.url}{path}", json=body, timeout=timeout, stream=stream)
        except requests.ConnectionError as e:
            raise LLMError(f"Cannot reach Ollama at {self.url}. Start the Ollama app and try again.") from e
        if r.status_code != 200:
            msg = r.text[:300]
            try:
                msg = r.json().get("error", msg)
            except ValueError:
                pass
            raise LLMError(f"Ollama {path}: {msg}")
        return r

    def models(self) -> list[dict]:
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=10)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMError(f"Cannot reach Ollama at {self.url}. Start the Ollama app and try again.") from e
        out = []
        for m in r.json().get("models", []):
            d = m.get("details") or {}
            out.append({"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 1),
                        "family": d.get("family", ""), "parameters": d.get("parameter_size", "")})
        return sorted(out, key=lambda m: m["name"])

    def capabilities(self, model: str) -> list[str]:
        if model not in self._caps:
            try:
                self._caps[model] = self._post("/api/show", {"model": model}, timeout=30).json().get("capabilities") or []
            except LLMError:
                return []
        return self._caps[model]

    def embed(self, texts: list[str], model: str = config.EMBED_MODEL, batch: int = 32) -> np.ndarray:
        vecs = []
        for i in range(0, len(texts), batch):
            vecs.extend(self._post("/api/embed", {"model": model, "input": texts[i:i + batch]}).json()["embeddings"])
        return _unit(np.asarray(vecs))

    def chat(self, model: str, messages: list[dict], options: dict | None = None) -> str:
        body = {"model": model, "messages": messages, "stream": False, "options": options or {}}
        if "thinking" in self.capabilities(model):
            body["think"] = False
        return self._post("/api/chat", body).json()["message"]["content"]

    def stream(self, model: str, messages: list[dict], options: dict | None = None,
               think: bool = False) -> Iterator[dict]:
        """Yield {"type": "thinking"|"token", "text"} events, then {"type": "done", "stats"}."""
        body = {"model": model, "messages": messages, "stream": True, "options": options or {}}
        if "thinking" in self.capabilities(model):
            body["think"] = think
        r = self._post("/api/chat", body, stream=True)
        try:
            for line in r.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise LLMError(chunk["error"])
                msg = chunk.get("message") or {}
                if msg.get("thinking"):
                    yield {"type": "thinking", "text": msg["thinking"]}
                if msg.get("content"):
                    yield {"type": "token", "text": msg["content"]}
                if chunk.get("done"):
                    ev, ed = chunk.get("eval_count") or 0, chunk.get("eval_duration") or 0
                    yield {"type": "done", "stats": {
                        "tokens": ev, "tokens_per_s": round(ev / (ed / 1e9), 1) if ed else None,
                        "prompt_tokens": chunk.get("prompt_eval_count"),
                        "seconds": round((chunk.get("total_duration") or 0) / 1e9, 2)}}
        finally:
            r.close()


class DemoLLM:
    """A fake model for trying the interface without Ollama. It quotes the passages it is given."""
    name = "demo"
    defaults = ("demo-chat", "demo-embed")
    VOCAB = 512

    def models(self) -> list[dict]:
        return [{"name": "demo-chat", "size_gb": 0, "family": "demo", "parameters": ""},
                {"name": "demo-vision", "size_gb": 0, "family": "demo", "parameters": ""},
                {"name": "demo-embed", "size_gb": 0, "family": "demo", "parameters": ""}]

    def capabilities(self, model: str) -> list[str]:
        return {"demo-chat": ["completion", "thinking"], "demo-vision": ["completion", "vision"],
                "demo-embed": ["embedding"]}.get(model, ["completion"])

    def embed(self, texts: list[str], model: str = "") -> np.ndarray:
        out = np.zeros((len(texts), self.VOCAB), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % self.VOCAB] += 1
        return _unit(out)

    def chat(self, model: str, messages: list[dict], options: dict | None = None) -> str:
        last = messages[-1]["content"]
        if "Follow-up question:" in last:
            return last.split("Follow-up question:")[-1].strip()
        if "Conversation:" in last:
            words = re.findall(r"\w+", last.split("Conversation:")[-1])
            return " ".join(words[1:6]).capitalize() or "New chat"
        return "OK"

    def stream(self, model: str, messages: list[dict], options: dict | None = None,
               think: bool = False) -> Iterator[dict]:
        last = messages[-1]
        text = last["content"]
        sources = re.findall(r"^\[(\d+)\] \(([^)]*)\)\n(.+)$", text, flags=re.M)
        if think:
            for w in "The user asked a question. Let me look at what I was given before answering.".split():
                time.sleep(0.01)
                yield {"type": "thinking", "text": w + " "}
        if sources:
            # Quote the sentence that shares the most words with the question.
            q = set(re.findall(r"[a-z0-9]+", text.split("Question:")[-1].lower())) - {"the", "a", "is", "of", "on", "what", "how"}
            best = max(((sum(map(len, q & set(re.findall(r"[a-z0-9]+", sent.lower())))), n, where, sent)
                        for n, where, body in sources for sent in re.split(r"(?<=[.!?])\s+", body) if len(sent) > 20),
                       default=(0, sources[0][0], sources[0][1], sources[0][2][:200]))
            _, n, where, sent = best
            answer = (f"This is the **demo model**, so it only quotes the closest sentence it was given. "
                      f"From {where}: \"{sent.strip()[:300]}\" [{n}]")
            others = [s[0] for s in sources if s[0] != n]
            if others:
                answer += "\n\nOther passages it was given: " + ", ".join(f"[{o}]" for o in others) + "."
        elif last.get("images"):
            answer = f"This is the **demo model**. I received {len(last['images'])} image(s) but cannot look at them."
        else:
            q = text.split("Question:")[-1].strip()
            answer = ("This is the **demo model**, so it can't really answer. Install Ollama and pick a real model "
                      f"in the menu at the top.\n\nYou asked:\n\n> {q[:200]}\n\n```python\nprint(\"hello from DocChat\")\n```")
        n = 0
        for w in re.split(r"(\s+)", answer):
            if w:
                n += 1
                time.sleep(0.012)
                yield {"type": "token", "text": w}
        yield {"type": "done", "stats": {"tokens": n, "tokens_per_s": 80.0, "prompt_tokens": len(text) // 4,
                                         "seconds": round(n * 0.012, 2)}}


@lru_cache(maxsize=1)
def get_llm():
    return DemoLLM() if config.DEMO else Ollama()


"""Check Python, the packages and Ollama before the first run."""
import importlib
import platform
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
ok = True
print(f"Python {platform.python_version()} on {platform.system()} {platform.release()}")
if sys.version_info < (3, 10):
    print("  PROBLEM: Python 3.10 or newer is needed")
    ok = False

for mod, pkg in [("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("multipart", "python-multipart"), ("numpy", "numpy"),
                 ("pypdf", "pypdf"), ("docx", "python-docx"), ("requests", "requests"), ("pytest", "pytest")]:
    try:
        m = importlib.import_module(mod)
        print(f"  {pkg:17s} {getattr(m, '__version__', 'ok')}")
    except ImportError:
        print(f"  {pkg:17s} MISSING  (run: pip install -r requirements.txt)")
        ok = False

from docchat import config  # noqa: E402
from docchat.llm import LLMError, Ollama  # noqa: E402

llm = Ollama()
print(f"Ollama at {config.OLLAMA_URL}")
try:
    models = llm.models()
    names = [m["name"] for m in models]
    for m in models:
        print(f"  installed: {m['name']:28s} {m['parameters']:>6s}  {m['size_gb']} GB  {', '.join(llm.capabilities(m['name']))}")
    for need in (config.CHAT_MODEL, config.EMBED_MODEL):
        have = need in names or f"{need}:latest" in names
        print(f"  needed:    {need:28s} {'found' if have else 'NOT FOUND  (run: ollama pull ' + need + ')'}")
        ok &= have
    if ok:
        t = time.time()
        v = llm.embed(["hello world"])
        print(f"  embedding test: vector of length {v.shape[1]} in {time.time() - t:.1f}s")
        reply, stats = "", {}
        for ev in llm.stream(config.CHAT_MODEL, [{"role": "user", "content": "Reply with the single word: ready"}],
                             {"temperature": 0}):
            if ev["type"] == "token":
                reply += ev["text"]
            elif ev["type"] == "done":
                stats = ev["stats"]
        print(f"  chat test: {reply.strip()[:60]!r}  ({stats.get('seconds')}s, {stats.get('tokens_per_s')} tokens/s)")
except LLMError as e:
    print("  PROBLEM:", e)
    ok = False

print("\nALL GOOD" if ok else "\nSomething needs fixing, see PROBLEM / MISSING / NOT FOUND above")

"""Start DocChat and open it in your browser.

    python run.py              # normal use, needs Ollama running
    python run.py --demo       # try the interface without Ollama (a fake model answers)
"""
import argparse
import os
import threading
import webbrowser

ap = argparse.ArgumentParser()
ap.add_argument("--demo", action="store_true", help="use the built-in fake model instead of Ollama")
ap.add_argument("--port", type=int, default=8000)
ap.add_argument("--no-browser", action="store_true")
args = ap.parse_args()
if args.demo:
    os.environ["DOCCHAT_DEMO"] = "1"
    os.environ.setdefault("DOCCHAT_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "demo"))

import uvicorn  # noqa: E402

from docchat.server import create_app  # noqa: E402

url = f"http://127.0.0.1:{args.port}"
print(f"DocChat is running at {url}  (press Ctrl+C to stop)")
if not args.no_browser:
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")

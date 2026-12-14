"""Add every document in a folder to DocChat's library (the same library the app uses).

You can also just drag files into the app. This is handy for many files at once.

    python ingest.py D:/papers
"""
import argparse
import sys
import time
from pathlib import Path

from docchat.config import DB_PATH
from docchat.engine import Engine
from docchat.parsers import SUPPORTED
from docchat.store import Store

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("folder")
args = ap.parse_args()

files = sorted(f for f in Path(args.folder).iterdir() if f.suffix.lower() in SUPPORTED)
if not files:
    sys.exit(f"No {', '.join(SUPPORTED)} files in {args.folder}")
engine = Engine(Store(DB_PATH))
have = {d["name"] for d in engine.store.list_documents()}
t0 = time.time()
for f in files:
    if f.name in have:
        print(f"  skip  {f.name} (already in the library)")
        continue
    t = time.time()
    try:
        d = engine.add_document(f.name, f.read_bytes())
        print(f"  added {f.name}: {d['sections']} {d['unit']}s, {d['chunks']} chunks, {time.time() - t:.1f}s")
    except Exception as e:
        print(f"  FAILED {f.name}: {e}")
print(f"Done in {time.time() - t0:.0f}s. Start the app with: python run.py")

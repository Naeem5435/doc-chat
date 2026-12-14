"""Settings. Most can also be changed in the app's Settings panel or with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DOCCHAT_DATA", ROOT / "data"))
DB_PATH = DATA_DIR / "docchat.db"
STATIC_DIR = ROOT / "static"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
CHAT_MODEL = os.environ.get("DOCCHAT_CHAT_MODEL", "llama3.2:3b")
EMBED_MODEL = os.environ.get("DOCCHAT_EMBED_MODEL", "nomic-embed-text")
# DOCCHAT_DEMO=1 uses a built-in fake model, so the app runs without Ollama (for testing the interface).
DEMO = os.environ.get("DOCCHAT_DEMO", "") == "1"

CHUNK_WORDS = 220        # words per chunk
OVERLAP_WORDS = 40       # words shared by neighbouring chunks on the same page
TOP_K = 5                # passages given to the model per question
CANDIDATES = 20          # passages each search method proposes before fusion
HISTORY_CHARS = 6000     # how much earlier conversation is sent with each question
MAX_UPLOAD_MB = 50

DEFAULT_SYSTEM = (
    "You are a helpful, precise assistant running locally on the user's computer. "
    "Answer clearly and keep answers as short as the question allows. Use Markdown for lists, tables and code."
)

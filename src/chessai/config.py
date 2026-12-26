"""Settings. They live in the file .env, which setup.sh writes. See README.md."""

import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")  # real environment variables still win

MODEL = os.getenv("CHESSAI_MODEL") or "gemma4:e2b-it-qat"
THINK_SECONDS = float(os.getenv("CHESSAI_THINK_SECONDS") or 1.0)
LINES = int(os.getenv("CHESSAI_LINES") or 3)
THREADS = int(os.getenv("CHESSAI_THREADS") or 2)
HASH_MB = 64


def stockfish_path() -> str:
    """Find Stockfish: STOCKFISH_PATH first, then PATH, then the usual folders."""
    if configured := os.getenv("STOCKFISH_PATH"):
        if not Path(configured).is_file():
            raise FileNotFoundError(f"STOCKFISH_PATH points to {configured}, which is not a file.")
        return configured
    if found := shutil.which("stockfish"):
        return found
    for folder in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/games"):
        if (candidate := Path(folder) / "stockfish").exists():
            return str(candidate)
    raise FileNotFoundError("Stockfish not found. Run: brew install stockfish")

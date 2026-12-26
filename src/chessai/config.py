"""Settings. Override any of them with an environment variable."""

import os
import shutil
from pathlib import Path

MODEL = os.getenv("CHESSAI_MODEL", "qwen3:8b")
THINK_SECONDS = float(os.getenv("CHESSAI_THINK_SECONDS", "1.0"))
LINES = int(os.getenv("CHESSAI_LINES", "3"))


def stockfish_path() -> str:
    """Find Stockfish: STOCKFISH_PATH first, then PATH, then common folders."""
    if configured := os.getenv("STOCKFISH_PATH"):
        return configured
    if found := shutil.which("stockfish"):
        return found
    for folder in ("/usr/games", "/opt/homebrew/bin", "/usr/local/bin"):
        if (candidate := Path(folder) / "stockfish").exists():
            return str(candidate)
    raise FileNotFoundError(
        "Stockfish not found. Install it, or set STOCKFISH_PATH to the program file."
    )

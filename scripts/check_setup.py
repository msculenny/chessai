"""Check that Stockfish, Ollama and the model are ready. Run this first."""

import sys

import ollama

from chessai import config
from chessai.engine import Engine


def check_stockfish() -> str:
    with Engine() as engine:
        return engine.name


def check_ollama() -> str:
    installed = [model.model for model in ollama.list().models]
    wanted = config.MODEL if ":" in config.MODEL else f"{config.MODEL}:latest"
    if wanted not in installed:
        raise RuntimeError(
            f"{wanted} is not installed. Run: ollama pull {wanted}\n"
            f"     Installed: {', '.join(installed) or 'none'}"
        )
    return wanted


failed = False
for label, check in (("Stockfish", check_stockfish), ("Ollama", check_ollama)):
    try:
        print(f"OK   {label}: {check()}")
    except Exception as error:  # report every problem, not only the first
        failed = True
        print(f"FAIL {label}: {error}")
sys.exit(failed)

# chessai

A local chess tutor. **Stockfish finds the move. Python checks the reasons. Ollama explains them.**

## Set up

1. Install [Stockfish](https://stockfishchess.org/download/). If it isn't on your PATH, set `STOCKFISH_PATH`.
2. Then:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[web,dev]"
ollama pull qwen3:8b
python scripts/check_setup.py
```

## Use

```bash
# Judge a move in a position
chessai "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3" --move Nf6

# Same, but show the raw facts (no Ollama needed)
chessai "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3" --move Nf6 --facts

# Web API
uvicorn chessai.server:app --reload

# Tests
pytest
```

## Settings

| Variable | Default |
|---|---|
| `CHESSAI_MODEL` | `qwen3:8b` |
| `CHESSAI_THINK_SECONDS` | `1.0` |
| `CHESSAI_LINES` | `3` |
| `STOCKFISH_PATH` | found automatically |

Next: [how it works](docs/ARCHITECTURE.md) · [what to build](docs/ROADMAP.md)

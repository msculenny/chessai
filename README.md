# chessai

A local chess tutor. Play it, or give it a position. **Stockfish finds the move, Python checks the reasons, Ollama explains them.** Nothing leaves your computer.

![The board, with a knight fork explained](docs/board.png)

## Set up (Mac)

```bash
git clone https://github.com/msculenny/chessai
cd chessai
bash setup.sh
```

It installs what's missing (Python, Stockfish, the Ollama model) and writes your settings. It asks first. Needs [Homebrew](https://brew.sh).

## Play

```bash
bash start.sh
```

- **Drag a piece.** After a bad move, the tutor stops you and says why.
- **See it on the board:** click any line to watch it play out.
- **Set up a position:** place pieces or paste a FEN.
- **Click an old move** to have it explained.

In the terminal instead:

```bash
.venv/bin/chessai "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3" --move Nf6
```

## Settings

`setup.sh` fills in `.env`. To change something, run `open -e .env`, save, and restart.

| Setting | What it does |
|---|---|
| `STOCKFISH_PATH` | Where Stockfish is. Find it with `which stockfish` |
| `CHESSAI_MODEL` | The Ollama model. Run `bash setup.sh` after changing it |
| `CHESSAI_THINK_SECONDS` | More is stronger and slower |
| `CHESSAI_LINES` | How many good moves to show |
| `CHESSAI_THREADS` | Processor cores for Stockfish |

Next: [how it works](docs/ARCHITECTURE.md) · [what to build](docs/ROADMAP.md)

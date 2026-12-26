# How it works

```mermaid
flowchart LR
    P[Position + your move] --> E[engine.py<br>Stockfish: lines, threats]
    E --> F[facts.py<br>Python: checked reasons]
    F --> B[Board<br>shown at once]
    F --> T[tutor.py<br>Ollama: plain words]
    T --> C{Says only<br>what's in the facts?}
    C -- yes --> B
    C -- no --> R[Ask again, then<br>drop those sentences]
    R --> B
```

**The one rule:** the language model never sees the board and never picks a move. Small models are bad at chess and sound sure of themselves.

| File | Job |
|---|---|
| `engine.py` | Best lines, a label for your move, threats |
| `facts.py` | Forks, pins, skewers, threats, king safety, pawns... |
| `tutor.py` | Notes for the model, and the check on what it writes |
| `game.py` | The tutor's own moves by level, and the game review |
| `server.py` | JSON for the page. Keeps no state |
| `static/app.js` | The board |

**Threats:** give the other side a free move and see what Stockfish does with it.

**Labels** use lost winning chances, not pawns. A pawn matters when equal, not when a queen up.

**Known gap:** the check catches moves, squares, pieces and ideas that aren't in the facts. It can't catch the right words put together wrongly ("Black takes" when White does). The checked facts are one click below each explanation.

**Licenses:** python-chess is GPL-3.0, so an app you share needs a compatible license. The board is MIT, and its pieces are CC BY-SA 3.0.

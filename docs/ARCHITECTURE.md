# How it works

```mermaid
flowchart LR
    P[Position + your move] --> E[engine.py<br>Stockfish: best lines]
    E --> F[facts.py<br>Python: verified reasons]
    F --> T[tutor.py<br>Ollama: plain words]
    T --> C{Invented<br>a move?}
    C -- no --> S[Lesson]
    C -- "yes, twice" --> R[Show the plain facts]
```

**The one rule:** the language model never sees the raw position and never picks a move. Small models are bad at chess and sound sure of themselves.

| File | Job |
|---|---|
| `engine.py` | Best lines, and a label for your move |
| `facts.py` | Forks, pins, captures, mates, material won |
| `tutor.py` | Prompt, and the check for invented moves |
| `server.py` | JSON for the board: one frame per move |
| `game.py` | Full games (outline) |

**Move labels** use lost winning chances, not pawns. Dropping a pawn matters when equal, not when a queen up.

**Known gap:** the check catches invented *moves*, not invented *ideas* ("this controls the center"). Better facts are the fix.

**License:** python-chess is GPL-3.0. If you share the app, it needs a compatible license.

# What to build

- [x] **1. Engine:** position in, best lines out
- [x] **2. Explanation:** first version works
- [ ] **2b. More facts** ← *start here; this decides how good the tutor is*
- [ ] **3. Board:** play back lines with arrows
- [ ] **4. Full games**

## 2b. More facts

Each is one small function in `facts.py`, added to `DETECTORS`, with one test.

1. **Threats:** what would the opponent do if you passed? (`board.push(chess.Move.null())`, then ask Stockfish.) Explains quiet and defensive moves.
2. Discovered attacks
3. Skewers, and pins to the queen
4. King safety: open files, missing pawns
5. Pawns: passed, doubled, isolated

Find gaps by running your own games with `--facts`. A best move with no facts is a missing detector.

## 3. Board

Steps are in `static/index.html`. `/api/explain` already returns every frame, note and arrow.

## 4. Full games

Outline is in `game.py`. Use two Stockfish processes: a weak one to play, a strong one to judge.

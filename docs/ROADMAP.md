# What to build

- [x] **1. Engine:** position in, best lines out
- [x] **2. Explanations:** checked facts, then plain words
- [x] **3. Board:** play, set up positions, watch lines
- [x] **4. Full games:** six levels, take-backs, review
- [ ] **5. Better reasons** ← *start here; this decides how good the tutor is*

## 5. Better reasons

Each one is a small function in `facts.py`, plus a line in `LESSONS` and a test.

1. Outposts: a knight that no pawn can chase away
2. Trapped pieces
3. Removing the defender
4. Trading when ahead
5. Rook behind a passed pawn

**Find gaps:** play your own games. "No checked reason for it yet" means that a detector is missing.

## Later

- Load a game from a PGN file
- Remember which mistakes you repeat, and drill them

"""Step 3. Serve the board. Run: uvicorn chessai.server:app --reload

/api/explain works. The page in static/ is still to build.
"""

from pathlib import Path

import ollama
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .engine import Engine, Line, parse_move, parse_position
from .facts import Fact
from .tutor import teach


class Question(BaseModel):
    fen: str
    move: str | None = None
    use_model: bool = True


app = FastAPI(title="chessai")


@app.post("/api/explain")
def explain(question: Question) -> dict:
    """A lesson, with every line as frames that the page can play back."""
    try:
        board = parse_position(question.fen)
        move = parse_move(board, question.move) if question.move else None
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        with Engine() as engine:
            lesson = teach(engine, board, move, question.use_model)
    except (ConnectionError, ollama.ResponseError) as error:
        raise HTTPException(503, f"Ollama: {error}") from error

    played = lesson.judgement
    return {
        "text": lesson.text,
        "from_model": lesson.from_model,
        "label": played.label if played else None,
        "lines": [to_frames(line, facts) for line, facts in zip(lesson.lines, lesson.facts)],
        "played": to_frames(played.played, lesson.played_facts) if played else None,
    }


def to_frames(line: Line, facts: list[Fact]) -> dict:
    """One frame per move: the position after it, plus its notes and arrows."""
    board, frames = line.board.copy(), []
    for ply, move in enumerate(line.moves):
        san = board.san(move)
        board.push(move)
        here = [fact for fact in facts if fact.ply == ply]
        frames.append(
            {
                "san": san,
                "uci": move.uci(),
                "fen": board.fen(),
                "notes": [fact.text for fact in here],
                "arrows": [arrow for fact in here for arrow in fact.arrows],
            }
        )
    return {"verdict": line.verdict, "start": line.board.fen(), "frames": frames}


# TODO step 4: POST /api/game and POST /api/game/{id}/move, built on game.Game.

app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))

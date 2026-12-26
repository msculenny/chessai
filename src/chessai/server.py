"""The web app. Run `chessai`, or: uvicorn chessai.server:app --reload

The server keeps no state: the page sends the whole game (start position plus
moves) with each request. That makes take-backs and reloads free.
"""

from pathlib import Path

import chess
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, game
from .engine import Engine, Line, parse_move, parse_position, require_playable
from .facts import Fact, side
from .tutor import ModelUnavailable, explain, teach

PLIES_TO_SHOW = 10  # further ahead, a line is only a guess

app = FastAPI(title="chessai")
questions_asked = 0  # lets a new question cancel the explanation of the last one


class Game(BaseModel):
    start: str = chess.STARTING_FEN
    moves: list[str] = []  # such as e2e4

    def replay(self) -> chess.Board:
        board = parse_position(self.start)
        for text in self.moves:
            board.push(parse_move(board, text))
        return board


class Question(Game):
    move: str | None = None  # the move to judge, if any


class Turn(Game):
    level: str = "Club"


class Review(Game):
    student: str = "white"


class Brief(BaseModel):
    brief: str


@app.exception_handler(ValueError)
def bad_input(_: Request, error: ValueError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(FileNotFoundError)
def not_installed(_: Request, error: FileNotFoundError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 503)


@app.get("/api/config")
def settings() -> dict:
    return {"levels": list(game.LEVELS), "model": config.MODEL}


@app.post("/api/position")
def position(request: Game) -> dict:
    """Everything the page needs to draw the game and allow only legal moves."""
    board = request.replay()
    replayed, history = parse_position(request.start), []
    for move in board.move_stack:
        history.append(
            {"san": replayed.san(move), "number": replayed.fullmove_number, "white": replayed.turn}
        )
        replayed.push(move)
    return {
        "fen": board.fen(),
        "turn": side(board.turn).lower(),
        "legal": [move.uci() for move in board.legal_moves],
        "history": history,
        "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
        "over": how_it_ended(board),
    }


@app.post("/api/reply")
def reply(request: Turn) -> dict:
    """The tutor's own move."""
    board = request.replay()
    require_playable(board)
    if request.level not in game.LEVELS:
        raise ValueError(f"Unknown level: {request.level}")
    return {"move": game.choose_move(board, request.level).uci()}


@app.post("/api/analyze")
def analyze(request: Question) -> dict:
    """The verified lesson, with each line as frames that the page can play back."""
    global questions_asked
    questions_asked += 1
    board = request.replay()
    require_playable(board)
    move = parse_move(board, request.move) if request.move else None
    with Engine() as engine:
        lesson = teach(engine, board, move)
    judged = lesson.judgement
    played_facts = lesson.facts[0] if judged and judged.label == "best" else lesson.played_facts
    return {
        "label": judged.label if judged else None,
        "lines": [to_frames(line, facts) for line, facts in zip(lesson.lines, lesson.facts)],
        "played": to_frames(judged.played, played_facts) if judged else None,
        "brief": lesson.brief,
        "plain": lesson.plain,
    }


@app.post("/api/explain")
def put_into_words(request: Brief) -> dict:
    """The model's wording of a brief from /api/analyze. This is the slow part."""
    global questions_asked
    questions_asked += 1
    mine = questions_asked
    try:
        text = explain(request.brief, is_cancelled=lambda: mine != questions_asked)
    except ModelUnavailable as error:
        return {"text": None, "problem": str(error)}
    return {"text": text, "problem": None}


@app.post("/api/review")
def review(request: Review) -> dict:
    board = request.replay()
    with Engine() as engine:
        moments = game.review(
            engine, parse_position(request.start), list(board.move_stack), request.student == "white"
        )
    return {"moments": [vars(moment) for moment in moments]}


def how_it_ended(board: chess.Board) -> str | None:
    outcome = board.outcome(claim_draw=True)
    if not outcome:
        return None
    if outcome.winner is not None:
        return f"Checkmate. {side(outcome.winner)} wins."
    return f"Draw by {outcome.termination.name.lower().replace('_', ' ')}."


def to_frames(line: Line, facts: list[Fact]) -> dict:
    """The start position, then one frame per move, each with its notes and arrows."""
    board = line.board.copy()

    def frame(ply: int, san: str | None, uci: str | None) -> dict:
        here = [fact for fact in facts if fact.ply == ply]
        return {
            "san": san,
            "uci": uci,
            "fen": board.fen(),
            "notes": [fact.text for fact in here],
            "arrows": list(dict.fromkeys(arrow for fact in here for arrow in fact.arrows)),
        }

    frames = [frame(-1, None, None)]
    for ply, move in enumerate(line.moves[:PLIES_TO_SHOW]):
        number = f"{board.fullmove_number}." if board.turn else f"{board.fullmove_number}..."
        san = f"{number} {board.san(move)}"
        board.push(move)
        frames.append(frame(ply, san, move.uci()))
    white_chance = line.win_chance if line.board.turn else 1 - line.win_chance
    return {
        "move": line.first_move,
        "verdict": line.verdict,
        "white_chance": white_chance,
        "frames": frames,
    }


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))

"""Play against the student at a chosen level, and review the game afterwards."""

import math
import random
from dataclasses import dataclass

import chess
import chess.engine

from . import config
from .engine import Engine, label_for


@dataclass
class Level:
    """`spread` picks among the top moves at random. `elo` uses Stockfish's own limit.

    Stockfish's limit starts at 1320, so the two easiest levels need the other way.
    """

    spread: int | None = None  # centipawns: higher means wilder
    elo: int | None = None


LEVELS = {
    "Beginner": Level(spread=200),
    "Casual": Level(spread=70),
    "Club": Level(elo=1500),
    "Strong": Level(elo=2000),
    "Expert": Level(elo=2600),
    "Full strength": Level(),
}


def choose_move(board: chess.Board, level: str) -> chess.Move:
    """The tutor's move. It uses its own Stockfish, so the one that judges stays strong."""
    settings = LEVELS[level]
    with chess.engine.SimpleEngine.popen_uci(config.stockfish_path()) as engine:
        if settings.spread:
            infos = engine.analyse(board, chess.engine.Limit(depth=8), multipv=8)
            scores = [info["score"].pov(board.turn).score(mate_score=10_000) for info in infos]
            weights = [math.exp((score - scores[0]) / settings.spread) for score in scores]
            return random.choices([info["pv"][0] for info in infos], weights)[0]
        if settings.elo:
            engine.configure({"UCI_LimitStrength": True, "UCI_Elo": settings.elo})
        return engine.play(board, chess.engine.Limit(time=0.5)).move


@dataclass
class Moment:
    ply: int  # index of the move in the game
    san: str
    label: str
    drop: float  # winning chance given away


def review(
    engine: Engine, start: chess.Board, moves: list[chess.Move], student: chess.Color, count: int = 3
) -> list[Moment]:
    """The student's costliest moves, worst first."""
    board, moments = start.copy(), []
    before = engine.win_chance(board, 0.1)
    for ply, move in enumerate(moves):
        san, mover = board.san(move), board.turn
        board.push(move)
        after = engine.win_chance(board, 0.1)
        drop = before - after if student else after - before
        if mover == student and drop >= 0.05:
            moments.append(Moment(ply, san, label_for(drop), drop))
        before = after
    return sorted(moments, key=lambda moment: -moment.drop)[:count]

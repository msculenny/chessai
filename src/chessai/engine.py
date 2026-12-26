"""Step 1. Ask Stockfish for the best lines, and judge a student's move."""

from dataclasses import dataclass

import chess
import chess.engine

from . import config


@dataclass
class Line:
    """One line of play. `score` is from the side to move at the start."""

    board: chess.Board  # position before the first move
    moves: list[chess.Move]
    score: chess.engine.PovScore

    @property
    def first_move(self) -> str:
        return self.board.san(self.moves[0])

    @property
    def san(self) -> str:
        return self.board.variation_san(self.moves)

    @property
    def win_chance(self) -> float:
        """Expected result for the mover: 0 is lost, 0.5 is equal, 1 is won."""
        ply = self.board.ply()
        return self.score.pov(self.board.turn).wdl(model="lichess", ply=ply).expectation()

    @property
    def verdict(self) -> str:
        """The score in words, such as 'White is ahead by 1.3 pawns'."""
        score = self.score.white()
        if score.is_mate():
            # mate() is 0 when mate is already on the board, so compare scores instead.
            side = "White" if score > chess.engine.Cp(0) else "Black"
            return f"{side} mates in {abs(score.mate())}"
        pawns = score.score() / 100
        if abs(pawns) < 0.3:
            return "about equal"
        return f"{'White' if pawns > 0 else 'Black'} is ahead by {abs(pawns):.1f} pawns"


@dataclass
class Judgement:
    best: Line
    played: Line
    label: str  # best, good, inaccuracy, mistake or blunder


class Engine:
    """Use as `with Engine() as engine:` so that Stockfish always shuts down."""

    def __init__(self, path: str | None = None, seconds: float = config.THINK_SECONDS):
        self._engine = chess.engine.SimpleEngine.popen_uci(path or config.stockfish_path())
        self._limit = chess.engine.Limit(time=seconds)

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *_) -> None:
        self._engine.quit()

    @property
    def name(self) -> str:
        return self._engine.id["name"]

    def best_lines(self, board: chess.Board, count: int = config.LINES) -> list[Line]:
        """The top `count` lines, best first."""
        return self._analyse(board, count)

    def judge(self, board: chess.Board, move: chess.Move, best: Line | None = None) -> Judgement:
        """Compare the student's move with the best one."""
        best = best or self.best_lines(board, 1)[0]
        if move == best.moves[0]:
            return Judgement(best, best, "best")
        played = self._analyse(board, 1, [move])[0]
        return Judgement(best, played, label_for(best.win_chance - played.win_chance))

    def _analyse(self, board, count, only=None) -> list[Line]:
        infos = self._engine.analyse(board, self._limit, multipv=count, root_moves=only)
        return [Line(board.copy(), info["pv"], info["score"]) for info in infos if info.get("pv")]


def label_for(drop: float) -> str:
    """Name a move by how much winning chance it gave away (Lichess thresholds)."""
    if drop >= 0.15:
        return "blunder"
    if drop >= 0.10:
        return "mistake"
    if drop >= 0.05:
        return "inaccuracy"
    return "good"


def parse_position(fen: str) -> chess.Board:
    """Read a FEN, and reject positions that can't be analysed."""
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError(f"Not a legal chess position: {board.status()!r}")
    if board.is_game_over():
        raise ValueError(f"The game is already over: {board.result()}")
    return board


def parse_move(board: chess.Board, text: str) -> chess.Move:
    """Read a move written as Nf3 or g1f3."""
    try:
        return board.parse_san(text)
    except ValueError:
        try:
            return board.parse_uci(text.lower())
        except ValueError:
            raise ValueError(f"{text!r} is not a legal move here") from None

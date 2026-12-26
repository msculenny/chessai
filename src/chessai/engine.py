"""Ask Stockfish for the best lines, judge a move, and find threats."""

from dataclasses import dataclass

import chess
import chess.engine

from . import config

MIN_PLIES = 6  # lines shorter than this are no use to a student
THREAT_GAIN = 0.15  # winning chance a free move must gain to count as a threat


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
    def is_win_by_mate(self) -> bool:
        """The side that starts this line forces checkmate."""
        score = self.score.pov(self.board.turn)
        return score.is_mate() and score > chess.engine.Cp(0)

    @property
    def win_chance(self) -> float:
        """Expected result for the mover: 0 is lost, 0.5 is equal, 1 is won."""
        return chance(self.score, self.board.turn, self.board.ply())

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
        self._engine.configure({"Threads": config.THREADS, "Hash": config.HASH_MB})
        self._seconds = seconds

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *_) -> None:
        self._engine.quit()

    @property
    def name(self) -> str:
        return self._engine.id["name"]

    def best_lines(self, board: chess.Board, count: int = config.LINES) -> list[Line]:
        """The top `count` lines, best first."""
        return [self._extend(line) for line in self._analyse(board, count)]

    def judge(self, board: chess.Board, move: chess.Move, best: Line | None = None) -> Judgement:
        """Compare the student's move with the best one."""
        best = best or self.best_lines(board, 1)[0]
        if move == best.moves[0]:
            return Judgement(best, best, "best")
        played = self._extend(self.after(board, move))
        return Judgement(best, played, label_for(best.win_chance - played.win_chance))

    def after(self, board: chess.Board, move: chess.Move, share: float = 1.0) -> Line:
        """The best line that starts with this move."""
        return self._analyse(board, 1, share, [move])[0]

    def threat(self, board: chess.Board) -> Line | None:
        """What the side NOT to move would do with a free move, if that wins something."""
        if board.is_check() or board.is_game_over():
            return None
        free = board.copy(stack=False)
        free.push(chess.Move.null())
        free = free.copy(stack=False)  # the engine can't be sent a history with a null move
        if not any(free.legal_moves):
            return None
        now = self._analyse(board, 1, 0.3)[0]
        line = self._analyse(free, 1, 0.3)[0]
        return line if line.win_chance - (1 - now.win_chance) >= THREAT_GAIN else None

    def win_chance(self, board: chess.Board, seconds: float) -> float:
        """White's winning chance, from a quick look."""
        if outcome := board.outcome():
            return 0.5 if outcome.winner is None else float(outcome.winner)
        info = self._engine.analyse(board, chess.engine.Limit(time=seconds))
        return chance(info["score"], chess.WHITE, board.ply())

    def _extend(self, line: Line) -> Line:
        """Stockfish sometimes reports only a move or two, so ask how it would go on."""
        board = line.board.copy(stack=False)
        for move in line.moves:
            board.push(move)
        while len(line.moves) < MIN_PLIES and not board.is_game_over():
            more = self._analyse(board, 1, 0.1)[0].moves[: MIN_PLIES + 2]
            line.moves += more
            for move in more:
                board.push(move)
        return line

    def _analyse(self, board, count, share=1.0, only=None) -> list[Line]:
        limit = chess.engine.Limit(time=self._seconds * share)
        infos = self._engine.analyse(board, limit, multipv=count, root_moves=only)
        return [Line(board.copy(), info["pv"], info["score"]) for info in infos if info.get("pv")]


def chance(score: chess.engine.PovScore, color: chess.Color, ply: int) -> float:
    return score.pov(color).wdl(model="lichess", ply=ply).expectation()


def label_for(drop: float) -> str:
    """Name a move by how much winning chance it gave away (Lichess thresholds)."""
    if drop >= 0.15:
        return "blunder"
    if drop >= 0.10:
        return "mistake"
    if drop >= 0.05:
        return "inaccuracy"
    return "good"


PROBLEMS = {
    chess.STATUS_MISSING_KING: "each side needs a king",
    chess.STATUS_TOO_MANY_KINGS: "each side can have only one king",
    chess.STATUS_PAWNS_ON_BACKRANK: "pawns can't stand on the first or last rank",
    chess.STATUS_OPPOSITE_CHECK: "the side that just moved is still in check",
    chess.STATUS_IMPOSSIBLE_CHECK: "that check could not have arisen in a game",
    chess.STATUS_TOO_MUCH_MATERIAL: "one side has more pieces than it could have",
}


def parse_position(fen: str) -> chess.Board:
    """Read a FEN, and say in plain words what is wrong with it."""
    try:
        board = chess.Board(fen)
    except ValueError as error:
        raise ValueError(f"That is not a valid FEN: {error}") from None
    if not board.is_valid():
        found = [text for flag, text in PROBLEMS.items() if board.status() & flag]
        reason = "; ".join(found) or "the pieces could not be placed like this"
        raise ValueError(f"Not a legal chess position: {reason}.")
    return board


def require_playable(board: chess.Board) -> None:
    if board.is_game_over():
        raise ValueError(f"The game is already over: {board.result()}")


def parse_move(board: chess.Board, text: str) -> chess.Move:
    """Read a move written as Nf3 or g1f3."""
    try:
        return board.parse_san(text)
    except ValueError:
        try:
            return board.parse_uci(text.lower())
        except ValueError:
            raise ValueError(f"{text!r} is not a legal move here") from None

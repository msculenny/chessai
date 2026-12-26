"""Step 2a. Turn a line into facts that are true by construction.

The language model may only talk about what this file finds. To teach the tutor
a new idea, write a detector and add it to DETECTORS.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import chess

from .engine import Line

VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
PLIES_TO_DESCRIBE = 4  # how far into a line to look for tactics
PLIES_FOR_MATERIAL = 10  # how far into a line to count material


@dataclass
class Fact:
    text: str
    ply: int  # which move of the line it belongs to, from 0
    arrows: list[tuple[str, str]] = field(default_factory=list)  # for the board, step 3


Detector = Callable[[chess.Board, chess.Move, chess.Board], Iterator[tuple[str, list]]]


def name(board: chess.Board, square: chess.Square) -> str:
    piece = board.piece_at(square)
    return f"{chess.piece_name(piece.piece_type)} on {chess.square_name(square)}"


def side(color: chess.Color) -> str:
    return "White" if color else "Black"


def arrow(start: chess.Square, end: chess.Square) -> tuple[str, str]:
    return chess.square_name(start), chess.square_name(end)


# --- Detectors: (board before, move, board after) -> (text, arrows) ---------


def captures(before, move, after):
    if before.is_en_passant(move):
        yield "takes a pawn en passant", []
    elif before.is_capture(move):
        yield f"takes the {name(before, move.to_square)}", []


def promotes(before, move, after):
    if move.promotion:
        yield f"promotes to a {chess.piece_name(move.promotion)}", []


def castles(before, move, after):
    if before.is_castling(move):
        yield "castles, moving the king to safety and bringing out a rook", []


def checks(before, move, after):
    if after.is_checkmate():
        yield "is checkmate", []
    elif after.is_check():
        yield "gives check", [arrow(sq, after.king(after.turn)) for sq in after.checkers()]


def threats(before, move, after):
    """The moved piece is safe, and attacks something worth taking. Two or more is a fork."""
    if after.is_checkmate() or not is_safe(after, move.to_square):
        return
    attacker = VALUES[after.piece_type_at(move.to_square)]
    targets = [
        sq
        for sq in after.attacks(move.to_square) & after.occupied_co[after.turn]
        if VALUES[after.piece_type_at(sq)] > attacker or not after.is_attacked_by(after.turn, sq)
    ]
    # Two loose pawns are not worth calling a fork.
    if len(targets) >= 2 and any(after.piece_type_at(sq) != chess.PAWN for sq in targets):
        listed = " and the ".join(name(after, sq) for sq in targets)
        yield f"attacks the {listed} at once", [arrow(move.to_square, sq) for sq in targets]
    elif len(targets) == 1 and after.piece_type_at(targets[0]) not in (chess.PAWN, chess.KING):
        yield f"attacks the {name(after, targets[0])}", [arrow(move.to_square, targets[0])]


def pins(before, move, after):
    """Enemy pieces newly pinned to their king."""
    enemy = after.turn
    for sq in after.pieces(chess.KNIGHT, enemy) | after.pieces(chess.BISHOP, enemy) | (
        after.pieces(chess.ROOK, enemy) | after.pieces(chess.QUEEN, enemy)
    ):
        if after.is_pinned(enemy, sq) and not before.is_pinned(enemy, sq):
            yield f"pins the {name(after, sq)} to its king", [arrow(sq, after.king(enemy))]


DETECTORS: list[Detector] = [captures, promotes, castles, checks, threats, pins]


# --- Whole-line facts --------------------------------------------------------


def is_safe(board: chess.Board, square: chess.Square) -> bool:
    """Can the side to move not profitably take this piece? Looks one trade deep."""
    takers = [
        VALUES[board.piece_type_at(move.from_square)]
        for move in board.generate_legal_captures(to_mask=chess.BB_SQUARES[square])
    ]
    if not takers:
        return True
    defended = board.is_attacked_by(not board.turn, square)
    return defended and min(takers) >= VALUES[board.piece_type_at(square)]


def balance(board: chess.Board, color: chess.Color) -> int:
    """Material for `color` minus material for the other side."""
    return sum(
        value * (len(board.pieces(kind, color)) - len(board.pieces(kind, not color)))
        for kind, value in VALUES.items()
    )


def material_change(line: Line) -> tuple[int, int] | None:
    """(ply, points won by the mover) at the last quiet moment, or None.

    Quiet means that no trade is halfway through. Counting anywhere else would
    report a queen as won one move before it is taken back.
    """
    board, start, result = line.board.copy(), balance(line.board, line.board.turn), None
    moves = line.moves[:PLIES_FOR_MATERIAL]
    for ply, move in enumerate(moves):
        noisy = board.is_capture(move) or move.promotion
        board.push(move)
        if noisy or board.is_check() or ply + 1 == len(moves):
            continue
        following = moves[ply + 1]
        if not board.is_capture(following) and not following.promotion:
            result = ply, balance(board, line.board.turn) - start
    return result


def describe(line: Line) -> list[Fact]:
    """Every verified fact about a line, in the order that it is played."""
    facts, board = [], line.board.copy()
    for ply, move in enumerate(line.moves[:PLIES_TO_DESCRIBE]):
        after = board.copy()
        after.push(move)
        found = [item for detect in DETECTORS for item in detect(board, move, after)]
        who = f"{side(board.turn)}'s {board.san(move)}"
        facts += [Fact(f"{who} {text}.", ply, arrows) for text, arrows in found]
        board = after

    if not line.score.is_mate() and (change := material_change(line)):
        ply, points = change
        if points:
            winner = side(line.board.turn if points > 0 else not line.board.turn)
            unit = "point" if abs(points) == 1 else "points"
            number = (line.board.ply() + ply) // 2 + 1
            text = f"By move {number}, {winner} has won {abs(points)} {unit} of material."
            facts.append(Fact(text, ply))
    return facts

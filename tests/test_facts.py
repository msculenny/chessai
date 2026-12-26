import chess
import chess.engine
import pytest

from chessai.engine import Line
from chessai.facts import LESSONS, describe, lesson_for, material_change


def line(fen, *sans):
    board = chess.Board(fen)
    moves, scratch = [], board.copy()
    for san in sans:
        moves.append(scratch.push_san(san))
    return Line(board, moves, chess.engine.PovScore(chess.engine.Cp(100), board.turn))


def text(fen, *sans, label="best"):
    return " ".join(fact.text for fact in describe(line(fen, *sans), label))


FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"

FOUND = {
    "fork": (FORK, ["Nc7+"], "fork: it attacks the rook on a8 and the king on e8"),
    "pin to king": ("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", ["Bb5"], "pins the knight on c6 to its king"),
    "pin to queen": (
        "rnbqkb1r/pppp1ppp/5n2/4p3/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 3",
        ["Bg5"],
        "pins the knight on f6 to the queen on d8",
    ),
    "no skewer": ("3r2k1/8/3q4/8/8/6P1/6K1/2B5 w - - 0 1", ["Bf4"], None),
    "skewer": ("1r4k1/8/3q4/8/8/6P1/6K1/2B5 w - - 0 1", ["Bf4"], "skewers the queen on d6 to the rook on b8"),
    "discovered attack": (
        "3q2k1/8/8/8/3N4/8/8/3R2K1 w - - 0 1",
        ["Nf5"],
        "uncovers an attack by the rook on d1 on the queen on d8",
    ),
    "mate": ("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", ["Ra8#"], "is checkmate"),
    "castling": ("4k2r/8/8/8/8/8/8/4K2R w K - 0 1", ["O-O"], "castles"),
    "development": (chess.STARTING_FEN, ["Nf3"], "develops the knight"),
    "center": (chess.STARTING_FEN, ["e4"], "puts a pawn in the center"),
    "diagonal": (chess.STARTING_FEN, ["e4"], "opens a diagonal for the bishop on f1"),
    "open file": ("4k3/p6p/8/8/8/8/P6P/R3K3 w - - 0 30", ["Rd1"], "open d-file"),
    "seventh rank": ("4k3/p6p/8/8/8/8/P6P/3RK3 w - - 0 30", ["Rd7"], "seventh rank"),
    "passed pawn": ("4k3/p7/8/8/3P4/8/8/4K3 w - - 0 30", ["d5"], "advances a passed pawn"),
    "king in endgame": ("4k3/p7/8/8/3P4/8/8/4K3 w - - 0 30", ["Kd2"], "toward the center"),
    "rescue": ("4k3/8/8/3p4/4N3/8/8/4K3 w - - 0 1", ["Ng5"], "gets the knight on e4 out of danger"),
    "en passant": ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", ["exd6"], "takes a pawn en passant"),
    "promotion": ("8/P5k1/8/8/8/8/8/4K3 w - - 0 1", ["a8=Q"], "promotes to a queen"),
}


@pytest.mark.parametrize("case", FOUND, ids=str)
def test_finds(case):
    fen, moves, expected = FOUND[case]
    if expected is None:  # the bishop attacks the queen, but nothing stands behind it
        assert "skewers" not in text(fen, *moves)
    else:
        assert expected in text(fen, *moves)


def test_works_for_black():
    assert "fork" in text("4k3/8/8/8/1n6/8/8/R3K3 b - - 0 1", "Nc2+")


def test_no_fork_when_the_forking_piece_can_be_taken():
    assert "fork" not in text("r2qk3/8/8/1N6/8/8/8/4K3 w - - 0 1", "Nc7+")


def test_a_fork_has_arrows():
    fork = next(fact for fact in describe(line(FORK, "Nc7+")) if fact.idea == "fork")
    assert ("c7", "a8") in fork.arrows


def test_a_weak_move_gets_its_drawbacks_and_not_its_good_points():
    fen = "rnbqkbnr/pppp1ppp/8/4p3/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 0 2"
    good, bad = text(fen, "g4", "d5"), text(fen, "g4", "d5", label="blunder")
    assert "sheltering" not in good
    assert "opens a diagonal" not in bad


def test_a_piece_left_to_be_taken():
    fen = "4k3/8/8/2p5/8/5N2/8/4K3 w - - 0 1"
    found = text(fen, "Nd4", "cxd4", label="blunder")
    assert "puts the knight on d4 where it can be taken" in found


def test_material_counts_the_fork_as_a_won_rook():
    fork = line(FORK, "Nc7+", "Kd7", "Nxa8", "Kc6", "Ke2", "Kb7")
    assert material_change(fork)[1] == 5


def test_material_ignores_a_trade():
    trade = line("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1", "Qxd8+", "Kxd8", "Ke2", "Ke7")
    assert material_change(trade) is None
    assert material_change(line("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1", "Qxd8+")) is None


def test_material_ignores_a_pawn_that_is_won_back():
    pawn = line("4k3/8/4p3/3p4/4P3/8/8/4K3 w - - 0 1", "exd5", "exd5", "Ke2", "Ke7")
    assert material_change(pawn) is None


def test_advice_is_about_the_most_important_idea():
    assert lesson_for(describe(line(FORK, "Nc7+"))) == LESSONS["fork"]
    assert lesson_for([]) is None

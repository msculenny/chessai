import chess
import chess.engine

from chessai.engine import Line
from chessai.facts import describe, material_change


def line(fen, *sans):
    board = chess.Board(fen)
    moves, scratch = [], board.copy()
    for san in sans:
        moves.append(scratch.push_san(san))
    return Line(board, moves, chess.engine.PovScore(chess.engine.Cp(100), board.turn))


def text(*args):
    return " ".join(fact.text for fact in describe(line(*args)))


def test_fork():
    facts = describe(line("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "Nc7+"))
    fork = next(fact for fact in facts if "at once" in fact.text)
    assert "rook on a8" in fork.text and "king on e8" in fork.text
    assert ("c7", "a8") in fork.arrows


def test_no_fork_when_the_forking_piece_can_be_taken():
    assert "at once" not in text("r2qk3/8/8/1N6/8/8/8/4K3 w - - 0 1", "Nc7+")


def test_pin():
    assert "pins the knight on c6" in text("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", "Bb5")


def test_checkmate():
    assert "is checkmate" in text("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", "Ra8#")


def test_material_counts_the_fork_as_a_won_rook():
    fork = line("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "Nc7+", "Kd7", "Nxa8", "Kc6", "Ke2", "Kb7")
    assert material_change(fork)[1] == 5


def test_material_ignores_a_trade_that_is_halfway_through():
    # White has just taken a queen, but Black takes back next.
    trade = line("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1", "Qxd8+", "Kxd8", "Ke2", "Ke7")
    assert material_change(trade)[1] == 0
    assert material_change(line("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1", "Qxd8+")) is None


def test_attack_on_a_more_valuable_piece():
    fen = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3"
    assert "g6 attacks the queen on h5" in text(fen, "g6")

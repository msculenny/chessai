from types import SimpleNamespace

import pytest

from chessai import tutor
from chessai.engine import Engine, parse_move, parse_position

BRIEF = """The student plays White.
Best move: Nc7+ (White is ahead by 5.0 pawns).
- White's Nc7+ is a fork: it attacks the rook on a8 and the king on e8 at once.
- White's Nxa8 takes the rook on a8.
Advice: Look for one move that attacks two things at once."""
GOOD = "Nc7+ forks the king and the rook. Then Nxa8 wins the rook."


def fake_model(monkeypatch, *replies):
    queue = list(replies)

    def chat(**_):
        return [SimpleNamespace(message=SimpleNamespace(content=queue.pop(0)))]

    monkeypatch.setattr(tutor.client, "chat", chat)
    return queue


def test_accepts_what_the_notes_support(monkeypatch):
    fake_model(monkeypatch, GOOD)
    assert tutor.explain(BRIEF) == GOOD


@pytest.mark.parametrize(
    ("sentence", "problem"),
    [
        ("Qh5 wins at once.", "Qh5"),
        ("The knight heads for d4.", "d4"),
        ("This controls the center.", "the center"),
        ("It keeps the initiative.", "the initiative"),
        ("The bishop joins in.", "the bishop"),
        ("Then it is mate.", "checkmate"),
        ("It pins the king.", "a pin"),
    ],
)
def test_catches_what_the_notes_do_not_support(sentence, problem):
    assert problem in tutor.unsupported(sentence, BRIEF)


def test_writes_pawn_moves_in_lower_case(monkeypatch):
    fake_model(monkeypatch, "Exd5 wins. Bxd5 too.")
    assert tutor.ask([]) == "exd5 wins. Bxd5 too."


def test_nf7_and_nxf7_are_the_same_move():
    assert not tutor.unsupported("Na8 follows.", BRIEF)


def test_asks_again_after_an_invention(monkeypatch):
    left = fake_model(monkeypatch, "Qh5 wins at once.", GOOD)
    assert tutor.explain(BRIEF) == GOOD
    assert not left


def test_drops_only_the_invented_sentence(monkeypatch):
    invented = GOOD + " It also controls the center."
    fake_model(monkeypatch, invented, invented)
    assert tutor.explain(BRIEF) == GOOD


def test_gives_up_rather_than_mislead(monkeypatch):
    fake_model(monkeypatch, "Qh5 wins.", "Bxf7 wins.")
    assert tutor.explain(BRIEF) is None


def test_stops_when_cancelled(monkeypatch):
    left = fake_model(monkeypatch, "Qh5 wins.", GOOD)
    assert tutor.explain(BRIEF, is_cancelled=lambda: True) is None
    assert left  # it did not ask again


def test_does_not_ask_the_model_when_there_is_nothing_to_explain(monkeypatch):
    fake_model(monkeypatch)
    assert tutor.explain("The student plays White.\nBest move: Kf1 (about equal).") is None


def test_the_worked_example_passes_its_own_check():
    notes, answer = (message["content"] for message in tutor.EXAMPLE)
    assert not tutor.unsupported(answer, notes)


def test_a_whole_lesson():
    board = parse_position("r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3")
    try:
        with Engine(seconds=0.3) as engine:
            lesson = tutor.teach(engine, board, parse_move(board, "Nf6"))
    except FileNotFoundError:
        pytest.skip("Stockfish is not installed")
    assert "White is threatening Qxf7#, which is checkmate." in lesson.plain
    assert "Nf6 does not stop the threat of Qxf7#" in lesson.plain
    assert "Advice:" in lesson.brief

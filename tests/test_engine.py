import pytest

from chessai.engine import Engine, label_for, parse_move, parse_position

BEFORE_SCHOLARS_MATE = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3"


@pytest.fixture(scope="module")
def engine():
    try:
        engine = Engine(seconds=0.3)
    except FileNotFoundError:
        pytest.skip("Stockfish is not installed")
    with engine:
        yield engine


def test_finds_mate_for_black_too(engine):
    board = parse_position("r3k3/8/8/8/8/8/5PPP/6K1 b - - 0 1")
    best = engine.best_lines(board)[0]
    assert best.first_move == "Ra1#"
    assert best.verdict == "Black mates in 1"
    assert best.win_chance > 0.99


def test_blunder_shows_the_refutation(engine):
    board = parse_position(BEFORE_SCHOLARS_MATE)
    result = engine.judge(board, parse_move(board, "Nf6"))
    assert result.label == "blunder"
    assert "Qxf7#" in result.played.san


def test_best_move_is_labelled_best(engine):
    board = parse_position("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    assert engine.judge(board, parse_move(board, "a1a8")).label == "best"


def test_labels():
    assert [label_for(x) for x in (0, 0.06, 0.12, 0.4)] == [
        "good", "inaccuracy", "mistake", "blunder",
    ]


@pytest.mark.parametrize("fen", ["nonsense", "8/8/8/8/8/8/8/8 w - - 0 1", "R5k1/5ppp/8/8/8/8/8/4K3 b - - 0 1"])
def test_rejects_unusable_positions(fen):
    with pytest.raises(ValueError):
        parse_position(fen)


def test_rejects_illegal_moves():
    with pytest.raises(ValueError):
        parse_move(parse_position(BEFORE_SCHOLARS_MATE), "Ke4")

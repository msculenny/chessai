import pytest

from chessai.engine import Engine, label_for, parse_move, parse_position, require_playable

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
    assert best.is_win_by_mate
    assert best.win_chance > 0.99


def test_blunder_shows_the_refutation(engine):
    board = parse_position(BEFORE_SCHOLARS_MATE)
    result = engine.judge(board, parse_move(board, "Nf6"))
    assert result.label == "blunder"
    assert "Qxf7#" in result.played.san


def test_best_move_is_labelled_best(engine):
    board = parse_position("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    assert engine.judge(board, parse_move(board, "a1a8")).label == "best"


def test_sees_the_threat_of_mate(engine):
    assert engine.threat(parse_position(BEFORE_SCHOLARS_MATE)).first_move == "Qxf7#"


def test_sees_no_threat_in_the_starting_position(engine):
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert engine.threat(parse_position(start)) is None


def test_labels():
    drops = (-0.1, 0, 0.06, 0.12, 0.4)
    assert [label_for(x) for x in drops] == ["good", "good", "inaccuracy", "mistake", "blunder"]


@pytest.mark.parametrize(
    ("fen", "reason"),
    [
        ("nonsense", "FEN"),
        ("8/8/8/8/8/8/8/8 w - - 0 1", "needs a king"),
        ("4k3/8/8/8/8/8/8/K3R3 w - - 0 1", "still in check"),
    ],
)
def test_says_what_is_wrong_with_a_position(fen, reason):
    with pytest.raises(ValueError, match=reason):
        parse_position(fen)


def test_a_finished_game_cannot_be_analysed():
    with pytest.raises(ValueError, match="already over"):
        require_playable(parse_position("R5k1/5ppp/8/8/8/8/8/4K3 b - - 0 1"))


def test_rejects_illegal_moves():
    with pytest.raises(ValueError):
        parse_move(parse_position(BEFORE_SCHOLARS_MATE), "Ke4")

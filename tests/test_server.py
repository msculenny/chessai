import chess
import pytest
from fastapi.testclient import TestClient

from chessai import config, game
from chessai.server import app

client = TestClient(app)
BACK_RANK = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"


@pytest.fixture
def stockfish():
    try:
        config.stockfish_path()
    except FileNotFoundError:
        pytest.skip("Stockfish is not installed")


def post(path, **body):
    return client.post(f"/api/{path}", json=body)


def test_position_reports_the_game():
    body = post("position", moves=["e2e4", "e7e5"]).json()
    assert body["turn"] == "white"
    assert [move["san"] for move in body["history"]] == ["e4", "e5"]
    assert "g1f3" in body["legal"]
    assert body["over"] is None


def test_position_reports_checkmate():
    assert post("position", start=BACK_RANK, moves=["a1a8"]).json()["over"] == "Checkmate. White wins."


def test_analyze_returns_playable_frames(stockfish):
    body = post("analyze", start=BACK_RANK, move="Kd2").json()
    assert body["label"] in ("mistake", "blunder")
    frames = body["lines"][0]["frames"]
    assert frames[0]["fen"] == BACK_RANK
    assert frames[1]["san"] == "1. Ra8#"
    assert frames[1]["arrows"] == [["a8", "g8"]]
    assert body["played"]["frames"][1]["uci"] == "e1d2"
    assert "misses a forced checkmate" in body["plain"]


def test_errors_are_clear():
    assert "FEN" in post("position", start="nonsense").json()["detail"]
    assert post("position", moves=["e2e5"]).status_code == 422
    over = post("analyze", start=BACK_RANK, moves=["a1a8"])
    assert over.status_code == 422 and "already over" in over.json()["detail"]


def test_explain_survives_without_ollama(monkeypatch):
    def refuse(**_):
        raise ConnectionError("not running")

    monkeypatch.setattr("chessai.tutor.client.chat", refuse)
    body = post("explain", brief="Best move: e4 (equal).\n- White's e4 puts a pawn in the center.").json()
    assert body["text"] is None and "isn't running" in body["problem"]


@pytest.mark.parametrize("level", game.LEVELS)
def test_every_level_plays_a_legal_move(stockfish, level):
    move = post("reply", moves=["e2e4"], level=level).json()["move"]
    board = chess.Board()
    board.push_uci("e2e4")
    assert chess.Move.from_uci(move) in board.legal_moves


def test_review_finds_the_blunder(stockfish):
    moves = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6", "h5f7"]
    moments = post("review", moves=moves, student="black").json()["moments"]
    assert moments[0]["san"] == "Nf6" and moments[0]["label"] == "blunder"
    assert not any(moment["san"] == "Qxf7#" for moment in moments)


def test_page_and_its_parts_load():
    page = client.get("/").text
    assert "app.js" in page
    for path in ("app.js", "style.css", "vendor/cm-chessboard/assets/pieces/standard.svg"):
        assert client.get(f"/{path}").status_code == 200

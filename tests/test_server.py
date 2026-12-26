import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from chessai import config
from chessai.server import app

client = TestClient(app)


def test_explain_returns_playable_frames():
    try:
        config.stockfish_path()
    except FileNotFoundError:
        pytest.skip("Stockfish is not installed")
    question = {"fen": "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", "move": "Kd2", "use_model": False}
    body = client.post("/api/explain", json=question).json()
    assert body["label"] in ("mistake", "blunder")
    assert body["lines"][0]["frames"][0]["san"] == "Ra8#"
    assert body["played"]["frames"][0]["san"] == "Kd2"


def test_bad_position_is_a_clear_error():
    assert client.post("/api/explain", json={"fen": "nonsense"}).status_code == 422


def test_page_loads():
    assert client.get("/").status_code == 200

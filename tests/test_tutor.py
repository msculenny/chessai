import json
from types import SimpleNamespace

from chessai import tutor

BRIEF = "Best move: Nc7+ (White is ahead by 5.0 pawns).\nLine: 1. Nc7+ Kd7 2. Nxa8"


def fake_model(monkeypatch, *replies):
    queue = list(replies)

    def chat(**_):
        reply = {"why": queue.pop(0), "your_move": "", "takeaway": "Look for forks."}
        return SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)))

    monkeypatch.setattr(tutor.ollama, "chat", chat)


def test_accepts_moves_from_the_facts(monkeypatch):
    fake_model(monkeypatch, "Nc7+ forks, then Nxa8 wins the rook.")
    assert tutor.explain(BRIEF).endswith("Look for forks.")


def test_retries_after_an_invented_move(monkeypatch):
    fake_model(monkeypatch, "Qh5 wins at once.", "Nc7+ wins the rook.")
    assert "Qh5" not in tutor.explain(BRIEF)


def test_gives_up_rather_than_mislead(monkeypatch):
    fake_model(monkeypatch, "Qh5 wins.", "Bxf7 wins.")
    assert tutor.explain(BRIEF) is None

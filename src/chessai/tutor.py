"""Step 2b. Ask Ollama to put verified facts into plain words, then check it."""

import json
import re
from dataclasses import dataclass

import chess
import ollama

from . import config
from .engine import Engine, Judgement, Line
from .facts import Fact, describe, side

SYSTEM = """You are a friendly chess tutor talking to a club player.
Explain the facts you are given in plain words.
Rules:
- Use only the facts given. Never add a move, threat, piece or plan that is not listed.
- If the facts give no clear reason, say that the engine prefers the move and stop there.
- Use at most 90 words in total."""

SCHEMA = {
    "type": "object",
    "properties": {
        "why": {"type": "string", "description": "Why the best move is best"},
        "your_move": {
            "type": "string",
            "description": "What is good or bad about the student's move. Empty if none was given",
        },
        "takeaway": {"type": "string", "description": "One general lesson, in one sentence"},
    },
    "required": ["why", "your_move", "takeaway"],
}

# Piece moves, pawn captures and castling. A bare 'e4' is ignored, because it
# is as likely to be a square as a move.
MOVE = re.compile(r"\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|O-O(?:-O)?)")


@dataclass
class Lesson:
    lines: list[Line]
    facts: list[list[Fact]]  # facts[i] belongs to lines[i]
    judgement: Judgement | None
    played_facts: list[Fact]
    text: str
    from_model: bool  # False when the text is the plain list of facts


def teach(
    engine: Engine, board: chess.Board, move: chess.Move | None = None, use_model: bool = True
) -> Lesson:
    """The whole pipeline: position in, lesson out."""
    lines = engine.best_lines(board)
    facts = [describe(line) for line in lines]
    judgement = engine.judge(board, move, lines[0]) if move else None
    own = judgement is not None and judgement.label != "best"
    played_facts = describe(judgement.played) if own else []

    brief = write_brief(lines, facts, judgement, played_facts)
    text = explain(brief) if use_model else None
    return Lesson(lines, facts, judgement, played_facts, text or brief, text is not None)


def write_brief(lines, facts, judgement, played_facts) -> str:
    """Everything the model is allowed to know."""
    best = lines[0]
    parts = [
        f"{side(best.board.turn)} to move.",
        f"Best move: {best.first_move} ({best.verdict}).",
        f"Line: {best.san}",
        *(f"- {fact.text}" for fact in facts[0]),
    ]
    if judgement and judgement.label == "best":
        parts.append("The student played the best move.")
    elif judgement:
        played = judgement.played
        parts += [
            f"The student's move: {played.first_move} ({judgement.label}; {played.verdict}).",
            f"Line: {played.san}",
            *(f"- {fact.text}" for fact in played_facts),
        ]
    return "\n".join(parts)


def explain(brief: str, attempts: int = 2) -> str | None:
    """The model's explanation, or None if it kept inventing moves."""
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": brief}]
    for _ in range(attempts):
        reply = ollama.chat(
            model=config.MODEL,
            messages=messages,
            format=SCHEMA,
            think=False,
            options={"temperature": 0.3},
        ).message.content
        try:
            parts = json.loads(reply)
            text = "\n\n".join(
                parts[key].strip() for key in ("why", "your_move", "takeaway") if parts[key].strip()
            )
        except (ValueError, KeyError, AttributeError, TypeError):
            continue
        invented = invented_moves(text, brief)
        if text and not invented:
            return text
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": f"Not in the facts: {sorted(invented)}. Rewrite without them."},
        ]
    return None


def invented_moves(text: str, brief: str) -> set[str]:
    """Moves that the model mentions but was never given. Nf7 and Nxf7 count as the same."""
    allowed = {move.replace("x", "") for move in MOVE.findall(brief)}
    return {move for move in MOVE.findall(text) if move.replace("x", "") not in allowed}

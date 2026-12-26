"""Build a lesson from verified facts, and let Ollama put it into plain words.

`teach` needs only Stockfish and takes seconds. `explain` needs the model and is
slower. Everything the model writes is checked against the notes it was given.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

import chess
import httpx
import ollama

from . import config
from .engine import Engine, Judgement, Line
from .facts import Fact, arrow, describe, describe_threat, lesson_for, side

client = ollama.Client(timeout=180)  # so that a stuck model can't keep you waiting forever


class ModelUnavailable(Exception):
    """Ollama didn't answer. The lesson's plain text still works."""


SYSTEM = """You are a friendly chess tutor. Turn the notes you are given into a short lesson.

Write plain prose for the student, whom you call "you". No headings, lists or bold text.
First say why the best move is good. If the student played another move, then say what
goes wrong with it. End with the advice from the notes, in your own words.

Use only what is in the notes. Never add a move, square, threat or idea of your own.
Write 40 to 90 words."""

# One worked example teaches a small model the tone better than more rules do.
EXAMPLE = [
    {
        "role": "user",
        "content": """The student plays White.
Best move: Nc7+ (White is ahead by 4.8 pawns).
- White's Nc7+ gives check.
- White's Nc7+ is a fork: it attacks the rook on a8 and the king on e8 at once.
- White's Nxa8 takes the rook on a8.
The student played Nd6+, a blunder (Black is ahead by 1.2 pawns). Black answers Bxd6.
- White's Nd6+ puts the knight on d6 where it can be taken.
- Black's Bxd6 takes the knight on d6.
Advice: Look for one move that attacks two things at once.""",
    },
    {
        "role": "assistant",
        "content": """Nc7+ is a fork: your knight checks the king on e8 and attacks the rook on a8 \
at the same time. Black has to answer the check, so you win the rook with Nxa8. Your move, Nd6+, \
puts the knight where it can be taken, and Black simply replies Bxd6. Whenever you see a check, \
ask whether the same move could attack something else too.""",
    },
]


@dataclass
class Lesson:
    lines: list[Line]
    facts: list[list[Fact]]  # facts[i] belongs to lines[i]
    judgement: Judgement | None
    played_facts: list[Fact]
    brief: str  # the notes for the model
    plain: str  # the same lesson, without the model


def teach(engine: Engine, board: chess.Board, move: chess.Move | None = None) -> Lesson:
    """Position in, verified lesson out."""
    lines = engine.best_lines(board)
    best = lines[0]
    facts = [describe(line) for line in lines]
    threat = engine.threat(board)
    threats = threat_facts(engine, best, threat)
    if any(fact.ply == 0 and fact.idea == "threat" for fact in threats):
        facts[0] = [fact for fact in facts[0] if fact.ply or fact.idea != "attack"]  # said already
    facts[0] = threats + facts[0]

    judgement = engine.judge(board, move, best) if move else None
    played_facts = []
    if judgement and judgement.label != "best":
        played_facts = facts_about(judgement, threat)

    return Lesson(
        lines,
        facts,
        judgement,
        played_facts,
        write_brief(best, facts[0], judgement, played_facts),
        write_plain(best, facts[0], judgement, played_facts),
    )


def threat_facts(engine: Engine, best: Line, threat: Line | None) -> list[Fact]:
    """The opponent's threat, whether the best move stops it, and what it threatens itself."""
    board, move = best.board, best.moves[0]
    after = board.copy()
    after.push(move)
    who, facts = f"{side(board.turn)}'s {best.first_move}", []

    if threat and (danger := describe_threat(threat)):
        enemy, first = side(not board.turn), threat.moves[0]
        arrows = [arrow(first.from_square, first.to_square)]
        facts.append(Fact(f"{enemy} is threatening {danger}.", -1, arrows, "stops"))
        if not after.is_game_over():
            still_works = first in after.legal_moves and (
                engine.after(after, first, 0.3).win_chance >= threat.win_chance - 0.1
            )
            if not still_works:
                facts.append(Fact(f"{who} stops the threat of {threat.first_move}.", 0, [], "stops"))

    if (own := engine.threat(after)) and (aim := describe_threat(own)):
        first = own.moves[0]
        arrows = [arrow(first.from_square, first.to_square)]
        facts.append(Fact(f"{who} threatens {aim}.", 0, arrows, "threat"))
    return facts


def facts_about(judgement: Judgement, threat: Line | None) -> list[Fact]:
    """What the student's move does, or what is wrong with it."""
    best, played, facts = judgement.best, judgement.played, []
    bad = judgement.label in ("mistake", "blunder")
    who = f"{side(played.board.turn)}'s {played.first_move}"
    if best.is_win_by_mate and not played.is_win_by_mate:
        facts.append(Fact(f"{who} misses a forced checkmate that starts with {best.first_move}.", 0, [], "mate"))
    if bad and threat and describe_threat(threat) and played.moves[1:2] == threat.moves[:1]:
        text = f"{who} does not stop the threat of {threat.first_move}."
        facts.append(Fact(text, 0, [], "stops"))
    facts += describe(played, judgement.label)
    if judgement.label != "good" and not any(fact.ply <= 1 for fact in facts):
        facts.append(Fact(f"{who} misses the chance to play {best.first_move}.", 0))
    return facts


def advice(facts: list[Fact], judgement: Judgement | None, played_facts: list[Fact]) -> str | None:
    """After a bad move, teach from what went wrong. Otherwise teach from the best move."""
    if judgement and judgement.label in ("mistake", "blunder"):
        return lesson_for(played_facts) or lesson_for(facts)
    return lesson_for(facts)


def article(label: str) -> str:
    return f"{'an' if label[0] in 'aeiou' else 'a'} {label}"


def write_brief(best: Line, facts, judgement, played_facts) -> str:
    """Everything that the model is allowed to know."""
    parts = [f"The student plays {side(best.board.turn)}.", f"Best move: {best.first_move} ({best.verdict})."]
    parts += [f"- {fact.text}" for fact in facts]
    if judgement and judgement.label == "best":
        parts.append("The student played this best move. Praise it briefly.")
    elif judgement:
        played = judgement.played
        label = "a good move too" if judgement.label == "good" else article(judgement.label)
        line = f"The student played {played.first_move}, {label} ({played.verdict})."
        if len(played.moves) > 1:
            replies = played.board.copy()
            replies.push(played.moves[0])
            line += f" {side(replies.turn)} answers {replies.san(played.moves[1])}."
        parts += [line, *(f"- {fact.text}" for fact in played_facts)]
    if tip := advice(facts, judgement, played_facts):
        parts.append(f"Advice: {tip}")
    return "\n".join(parts)


def as_prose(facts: list[Fact]) -> str:
    """Join facts, saying 'It also' when two in a row are about the same move."""
    parts, last = [], None
    for fact in facts:
        words = fact.text.split(" ")
        subject = " ".join(words[:2]) if words[0].endswith("'s") else None
        same = subject and subject == last
        parts.append("It also " + " ".join(words[2:]) if same else fact.text)
        last = subject
    return " ".join(parts)


def write_plain(best: Line, facts, judgement, played_facts) -> str:
    """The lesson in fixed wording: always true, always available."""
    reasons = as_prose(facts)
    first = f"Best is {best.first_move}: {best.verdict}. {reasons}".strip()
    if not facts:
        first += " It is a quiet move, and chessai has no checked reason for it yet."
    parts = [first]
    if judgement and judgement.label == "best":
        parts.insert(0, "You found the best move.")
    elif judgement:
        played = judgement.played
        label = "also good" if judgement.label == "good" else article(judgement.label)
        reasons = as_prose(played_facts)
        parts.insert(0, f"Your {played.first_move} is {label}: {played.verdict}. {reasons}".strip())
    if tip := advice(facts, judgement, played_facts):
        parts.append(tip)
    return "\n\n".join(parts)


# --- The model ---------------------------------------------------------------


def explain(brief: str, is_cancelled: Callable[[], bool] = lambda: False) -> str | None:
    """The model's wording, or None if too little of it could be trusted."""
    if "\n- " not in brief:
        return None  # with no reasons to explain, it would make some up
    messages = [{"role": "system", "content": SYSTEM}, *EXAMPLE, {"role": "user", "content": brief}]
    for _ in range(2):
        reply = ask(messages, is_cancelled)
        if is_cancelled():
            return None
        checked = [(sentence, unsupported(sentence, brief)) for sentence in sentences(reply)]
        problems = sorted({problem for _, found in checked for problem in found})
        if checked and not problems:
            return reply
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": f"The notes don't mention: {', '.join(problems)}. Rewrite without that."},
        ]
    # Still not clean, so keep only the sentences that are.
    kept = [sentence for sentence, found in checked if not found]
    best = brief.split("Best move: ", 1)[-1].split(" ", 1)[0]
    return " ".join(kept) if len(kept) >= 2 and best in " ".join(kept) else None


def ask(messages: list[dict], is_cancelled: Callable[[], bool] = lambda: False) -> str:
    options = {"temperature": 0.2, "num_ctx": 2048, "num_predict": 250}
    try:
        words = []
        for part in client.chat(
            model=config.MODEL, messages=messages, think=False, options=options, stream=True
        ):
            words.append(part.message.content or "")
            if is_cancelled():
                break  # leaving the loop also makes Ollama stop
    except ConnectionError:
        raise ModelUnavailable("Ollama isn't running.") from None
    except httpx.TimeoutException:
        raise ModelUnavailable("Ollama took too long. A smaller model may help.") from None
    except (ollama.ResponseError, httpx.HTTPError) as error:
        raise ModelUnavailable(f"Ollama reported a problem: {error}") from None
    text = "".join(words).replace("**", "").strip()
    # A sentence may start with a pawn move, as in "Exd5 wins". Bxd5 stays: it may be a bishop.
    return re.sub(r"\b[AC-H](?=x[a-h][1-8])", lambda found: found.group().lower(), text)


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if part.strip()]


MOVE = re.compile(r"\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|O-O(?:-O)?)")
SQUARE = re.compile(r"[a-h][1-8](?![0-9])")

# Ideas that small models like to add. Each may be used only if the notes use it too.
CLAIMS = {
    "the center": r"\bcent(?:er|re|ral)",
    "development": r"\bdevelop",
    "castling": r"\bcastl",
    "king safety": r"\bking(?:'s)? (?:safety|exposed)|\b(?:expos|safety|shelter)",
    "a fork": r"\bfork",
    "a pin": r"\bpin(?:s|ned|ning)?\b",
    "a skewer": r"\bskewer",
    "a discovered attack": r"\bdiscover|\buncover",
    "checkmate": r"mate\b|\bmating",
    "check": r"\b(?:gives?|giving|in|with) check\b|\bchecks (?:the|your)",
    "a threat": r"\bthreat",
    "a sacrifice": r"\bsacrific",
    "a trade": r"\btrad(?:e|es|ing)\b|\bexchang",
    "promotion": r"\bpromot",
    "a passed pawn": r"\bpassed\b",
    "pawn structure": r"\bstructure|\bdoubled|\bisolated",
    "an open line": r"\bopen(?:s|ing)? (?:up |a |the )?(?:file|line|diagonal)",
    "the initiative": r"\binitiative|\btempo\b|\bpressure",
    "space": r"\bspace\b",
    "weaknesses": r"\bweak",
    "winning material": r"\bwin(?:s|ning)? (?:a |the |your )?(?:material|pawn|knight|bishop|rook|queen)",
}
# What in the notes makes a claim fair, where it isn't simply the same words.
SUPPORT = {
    "check": r"check|\+",
    "checkmate": r"mate|#",
    "king safety": r"king to safety|sheltering",
    "a threat": r"threat|attack",
    "weaknesses": r"weak|sheltering",
    "winning material": r"has won|takes the|taking the|can be taken|fork",
}
PIECES = {"queen": "Q", "rook": "R", "bishop": "B", "knight": "N"}


def unsupported(text: str, brief: str) -> set[str]:
    """Moves, squares, pieces and ideas in `text` that the notes never mention."""
    allowed = {move.replace("x", "") for move in MOVE.findall(brief)}
    moves = {move for move in MOVE.findall(text) if move.replace("x", "") not in allowed}
    squares = set(SQUARE.findall(text)) - set(SQUARE.findall(brief))
    pieces = {
        f"the {piece}"
        for piece, letter in PIECES.items()
        if re.search(rf"\b{piece}s?\b", text, re.I)
        and piece not in brief
        and not any(move.startswith(letter) for move in allowed)
    }
    ideas = {
        claim
        for claim, words in CLAIMS.items()
        if re.search(words, text, re.I) and not re.search(SUPPORT.get(claim, words), brief, re.I)
    }
    return moves | {sq for sq in squares if not any(sq in move for move in moves)} | pieces | ideas

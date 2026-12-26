"""Turn a line into facts that are true by construction.

The language model may only talk about what this file finds. To teach the tutor
a new idea: write a detector, add it to TACTICS or IDEAS, and add its advice to
LESSONS. A detector gets the board before the move, the move, and the board
after it. It yields (text, arrows, idea), where the text follows "White's Nf3".
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

import chess

from .engine import Line

VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
CENTER = [chess.D4, chess.E4, chess.D5, chess.E5]
PLIES_TO_DESCRIBE = 4  # how far into a line to look for tactics
PLIES_FOR_MATERIAL = 10  # how far into a line to count material

# Advice for each idea, most important first. The tutor ends on the first that applies.
LESSONS = {
    "mate": "Look at every check first, for both sides: one of them may be checkmate.",
    "fork": "Look for one move that attacks two things at once.",
    "skewer": "Look for two enemy pieces standing on the same line.",
    "discovered": "Look for a piece you can move out of the way of another.",
    "stops": "Before you move, ask what your opponent is threatening.",
    "pin": "Look for enemy pieces that can't move without exposing something bigger.",
    "loose": "Before you move, check that every piece you leave behind is safe.",
    "material": "Count the attackers and defenders before you capture.",
    "threat": "Prefer moves that make a threat, because your opponent has to answer.",
    "attack": "Prefer moves that make a threat, because your opponent has to answer.",
    "safety": "Before you move, check which of your pieces are under attack.",
    "promotion": "Push passed pawns: they get stronger with every step.",
    "passed": "Push passed pawns: they get stronger with every step.",
    "king": "Keep the pawns in front of your king where they are.",
    "castling": "Castle early, to keep your king safe.",
    "develop": "In the opening, bring out a new piece with each move.",
    "center": "In the opening, fight for the center.",
    "open": "Put your pieces on open lines.",
    "endgame": "In the endgame, use your king as a fighting piece.",
    "pawns": "Think before you break up your pawns, because they can't move back.",
}
DRAWBACKS = {"loose", "king", "pawns", "castling-lost"}


@dataclass
class Fact:
    text: str
    ply: int  # which move of the line it belongs to; -1 is before the first
    arrows: list[tuple[str, str]] = field(default_factory=list)
    idea: str = ""


Found = Iterator[tuple[str, list, str]]


# --- Helpers -----------------------------------------------------------------


def name(board: chess.Board, square: chess.Square) -> str:
    return f"{chess.piece_name(board.piece_type_at(square))} on {chess.square_name(square)}"


def side(color: chess.Color) -> str:
    return "White" if color else "Black"


def arrow(start: chess.Square, end: chess.Square) -> tuple[str, str]:
    return chess.square_name(start), chess.square_name(end)


def value(board: chess.Board, square: chess.Square) -> int:
    return VALUES[board.piece_type_at(square)]


def listing(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def is_safe(board: chess.Board, square: chess.Square) -> bool:
    """Can the side to move not profitably take this piece? Looks one trade deep."""
    takers = [
        value(board, move.from_square)
        for move in board.generate_legal_captures(to_mask=chess.BB_SQUARES[square])
    ]
    if not takers:
        return True
    defended = board.is_attacked_by(not board.turn, square)
    return defended and min(takers) >= value(board, square)


def in_danger(board: chess.Board, color: chess.Color) -> set[chess.Square]:
    """Pieces of `color` that the other side could profitably take."""
    if board.turn == color:
        board = board.copy(stack=False)
        board.turn = not color
    return {
        sq
        for sq in chess.SquareSet(board.occupied_co[color])
        if board.piece_type_at(sq) != chess.KING and not is_safe(board, sq)
    }


def worth_taking(board: chess.Board, attacker: chess.Square, target: chess.Square) -> bool:
    enemy = board.color_at(target)
    return value(board, target) > value(board, attacker) or not board.is_attacked_by(enemy, target)


def beyond(board: chess.Board, slider: chess.Square, target: chess.Square) -> chess.Square | None:
    """The next piece on the line from `slider` through `target`."""
    step_file = chess.square_file(target) - chess.square_file(slider)
    step_rank = chess.square_rank(target) - chess.square_rank(slider)
    step_file, step_rank = (step_file > 0) - (step_file < 0), (step_rank > 0) - (step_rank < 0)
    file, rank = chess.square_file(target) + step_file, chess.square_rank(target) + step_rank
    while 0 <= file < 8 and 0 <= rank < 8:
        if board.piece_at(square := chess.square(file, rank)):
            return square
        file, rank = file + step_file, rank + step_rank
    return None


def is_slider(board: chess.Board, square: chess.Square) -> bool:
    return board.piece_type_at(square) in (chess.BISHOP, chess.ROOK, chess.QUEEN)


def is_opening(board: chess.Board) -> bool:
    return board.fullmove_number <= 12 and len(board.piece_map()) > 22


def pawns_on_file(board: chess.Board, color: chess.Color, file: int) -> int:
    return len(board.pieces(chess.PAWN, color) & chess.BB_FILES[file])


def is_passed(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    """No enemy pawn can block this pawn or take it on its way."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    return not any(
        abs(chess.square_file(sq) - file) <= 1
        and (chess.square_rank(sq) > rank if color else chess.square_rank(sq) < rank)
        for sq in board.pieces(chess.PAWN, not color)
    )


# --- Tactics: looked for in every move of a line -----------------------------


def captures(before, move, after) -> Found:
    if before.is_en_passant(move):
        yield "takes a pawn en passant", [], "capture"
    elif before.is_capture(move):
        yield f"takes the {name(before, move.to_square)}", [], "capture"


def promotes(before, move, after) -> Found:
    if move.promotion:
        yield f"promotes to a {chess.piece_name(move.promotion)}", [], "promotion"


def checks(before, move, after) -> Found:
    king = after.king(after.turn)
    arrows = [arrow(sq, king) for sq in after.checkers()]
    if after.is_checkmate():
        yield "is checkmate", arrows, "mate"
    elif after.is_check():
        yield "gives check", arrows, "check"


def attacks(before, move, after) -> Found:
    """The moved piece is safe and attacks something worth taking. Two or more is a fork."""
    square, enemy = move.to_square, after.turn
    if after.is_checkmate() or not is_safe(after, square):
        return
    targets = [
        sq
        for sq in after.attacks(square) & after.occupied_co[enemy]
        if worth_taking(after, square, sq)
    ]
    big = [sq for sq in targets if after.piece_type_at(sq) != chess.PAWN]
    arrows = [arrow(square, sq) for sq in targets]
    if len(targets) >= 2 and big:
        listed = listing([f"the {name(after, sq)}" for sq in targets])
        yield f"is a fork: it attacks {listed} at once", arrows, "fork"
    elif len(targets) == 1 and big and not after.is_check():
        yield f"attacks the {name(after, targets[0])}", arrows, "attack"


def lines_up(before, move, after) -> Found:
    """Pins to the queen, and skewers. Pins to the king are in `pins`."""
    square, enemy = move.to_square, after.turn
    if after.is_checkmate() or not is_slider(after, square) or not is_safe(after, square):
        return
    for front in after.attacks(square) & after.occupied_co[enemy]:
        back = beyond(after, square, front)
        if back is None or after.color_at(back) != enemy or after.piece_type_at(back) == chess.KING:
            continue
        arrows = [arrow(square, back)]
        front_value, back_value = value(after, front), value(after, back)
        if front_value >= 5 and front_value > back_value and back_value >= 3:
            if front_value > value(after, square) and worth_taking(after, square, back):
                text = f"skewers the {name(after, front)} to the {name(after, back)} behind it"
                yield text, arrows, "skewer"
        elif after.piece_type_at(back) == chess.QUEEN and 3 <= front_value:
            if value(after, square) < back_value:
                text = f"pins the {name(after, front)} to the {name(after, back)}"
                yield text, arrows, "pin"


def pins(before, move, after) -> Found:
    """Enemy pieces newly pinned to their king."""
    enemy = after.turn
    for sq in chess.SquareSet(after.occupied_co[enemy] & ~after.pawns & ~after.kings):
        if after.is_pinned(enemy, sq) and not before.is_pinned(enemy, sq):
            pinner = next(iter(after.pin(enemy, sq) & after.occupied_co[not enemy]), sq)
            yield f"pins the {name(after, sq)} to its king", [arrow(pinner, after.king(enemy))], "pin"


def discovers(before, move, after) -> Found:
    """Moving away uncovers an attack by a piece behind."""
    if before.is_castling(move) or after.is_checkmate():
        return
    mover, enemy = before.turn, after.turn
    for slider in chess.SquareSet(after.occupied_co[mover]):
        if slider == move.to_square or not is_slider(after, slider):
            continue
        new = after.attacks(slider) & ~before.attacks(slider) & after.occupied_co[enemy]
        for target in new:
            if after.piece_type_at(target) == chess.PAWN or not worth_taking(after, slider, target):
                continue
            text = f"uncovers an attack by the {name(after, slider)} on the {name(after, target)}"
            yield text, [arrow(slider, target)], "discovered"


def rescues(before, move, after) -> Found:
    """Pieces that were in danger and no longer are."""
    if before.is_check() or after.is_check():
        return  # a check limits the replies, so nothing can be compared
    color = before.turn
    was, now = in_danger(before, color), in_danger(after, color)
    if move.from_square in was and move.to_square not in now:
        if value(before, move.from_square) > 1:
            text = f"gets the {name(before, move.from_square)} out of danger"
            yield text, [], "safety"
    for sq in was - now - {move.from_square}:
        if after.piece_at(sq):
            yield f"keeps the {name(after, sq)} safe", [], "safety"


# --- Ideas: looked for only in the first move of a line ----------------------


def castles(before, move, after) -> Found:
    if before.is_castling(move):
        yield "castles, which moves the king to safety and brings out a rook", [], "castling"
    elif is_opening(before) and before.piece_type_at(move.from_square) == chess.KING:
        if before.has_castling_rights(before.turn):
            yield "gives up the right to castle", [], "castling-lost"


def develops(before, move, after) -> Found:
    home = chess.BB_RANK_1 if before.turn else chess.BB_RANK_8
    minor = before.piece_type_at(move.from_square) in (chess.KNIGHT, chess.BISHOP)
    if is_opening(before) and minor and chess.BB_SQUARES[move.from_square] & home:
        if not chess.BB_SQUARES[move.to_square] & home:
            piece = chess.piece_name(before.piece_type_at(move.from_square))
            yield f"develops the {piece} from its starting square", [], "develop"


def fights_for_center(before, move, after) -> Found:
    if not is_opening(before):
        return
    kind = before.piece_type_at(move.from_square)
    if kind == chess.PAWN and move.to_square in CENTER:
        yield "puts a pawn in the center", [], "center"
    elif kind in (chess.PAWN, chess.KNIGHT, chess.BISHOP):
        seen, had = after.attacks(move.to_square), before.attacks(move.from_square)
        if new := [sq for sq in CENTER if sq in seen and sq not in had]:
            squares = listing([chess.square_name(sq) for sq in new])
            word = "squares" if len(new) > 1 else "square"
            yield f"controls the center {word} {squares}", [], "center"


def opens_lines(before, move, after) -> Found:
    color = before.turn
    kind = before.piece_type_at(move.from_square)
    if kind == chess.PAWN:
        for sq in after.pieces(chess.BISHOP, color):
            if len(after.attacks(sq)) - len(before.attacks(sq)) >= 3:
                yield f"opens a diagonal for the {name(after, sq)}", [], "open"
    if kind == chess.ROOK and not before.is_capture(move):
        file, old = chess.square_file(move.to_square), chess.square_file(move.from_square)
        if file != old and not pawns_on_file(after, color, file) and not pawns_on_file(after, not color, file):
            yield f"puts the rook on the open {chess.FILE_NAMES[file]}-file", [], "open"
        seventh = 6 if color else 1
        if chess.square_rank(move.to_square) == seventh != chess.square_rank(move.from_square):
            yield "brings the rook to the seventh rank, close to the enemy pawns", [], "open"


def pushes_passed_pawn(before, move, after) -> Found:
    if before.piece_type_at(move.from_square) == chess.PAWN and not move.promotion:
        if is_passed(after, move.to_square, before.turn):
            yield "advances a passed pawn, which no enemy pawn can stop", [], "passed"


def activates_king(before, move, after) -> Found:
    def distance(square):
        return min(chess.square_distance(square, center) for center in CENTER)

    pieces = before.occupied & ~before.pawns & ~before.kings
    is_endgame = not before.queens and chess.popcount(pieces) <= 4
    if is_endgame and before.piece_type_at(move.from_square) == chess.KING:
        if distance(move.to_square) < distance(move.from_square):
            yield "brings the king toward the center for the endgame", [], "endgame"


def weakens(before, move, after) -> Found:
    color = before.turn
    if before.piece_type_at(move.from_square) != chess.PAWN:
        return
    king = before.king(color)
    if before.queens & before.occupied_co[not color] and king is not None:
        home = chess.BB_RANK_1 if color else chess.BB_RANK_8
        beside = chess.square_distance(king, move.from_square) == 1
        central = chess.square_file(move.from_square) in (3, 4)
        if chess.BB_SQUARES[king] & home and beside and not central:
            yield "moves a pawn that was sheltering its own king", [], "king"
    file = chess.square_file(move.to_square)
    if before.is_capture(move) and pawns_on_file(after, color, file) > max(1, pawns_on_file(before, color, file)):
        yield f"leaves doubled pawns on the {chess.FILE_NAMES[file]}-file", [], "pawns"


TACTICS = [checks, attacks, lines_up, pins, discovers, captures, promotes, rescues]
IDEAS = [
    castles,
    pushes_passed_pawn,
    develops,
    fights_for_center,
    opens_lines,
    activates_king,
    weakens,
]


# --- Whole lines -------------------------------------------------------------


def balance(board: chess.Board, color: chess.Color) -> int:
    """Material for `color` minus material for the other side."""
    return sum(
        worth * (len(board.pieces(kind, color)) - len(board.pieces(kind, not color)))
        for kind, worth in VALUES.items()
    )


def material_change(line: Line) -> tuple[int, int] | None:
    """(ply, points won by the mover), or None if nothing lasting is won.

    Counts only at quiet moments, when no trade is halfway through. Otherwise a
    queen would count as won one move before it is taken back. The gain must also
    still be there at the last quiet moment of the whole line.
    """
    board, start, quiet = line.board.copy(), balance(line.board, line.board.turn), []
    for ply, move in enumerate(line.moves[:-1]):
        noisy = board.is_capture(move) or move.promotion
        board.push(move)
        following = line.moves[ply + 1]
        if not (noisy or board.is_check() or board.is_capture(following) or following.promotion):
            quiet.append((ply, balance(board, line.board.turn) - start))
    early = [moment for moment in quiet if moment[0] < PLIES_FOR_MATERIAL]
    if not early or early[-1][1] * quiet[-1][1] <= 0:
        return None
    points = min(early[-1][1], quiet[-1][1], key=abs)
    return next((ply, points) for ply, change in early if abs(change) >= abs(points) and change * points > 0)


def left_loose(before, move, after, reply: chess.Move | None) -> Found:
    """A piece newly in danger, reported only if the reply really takes it."""
    if not reply or before.is_capture(move) or before.is_check() or not after.is_capture(reply):
        return
    target = reply.to_square
    if target in in_danger(after, before.turn) - in_danger(before, before.turn):
        where = name(after, target)
        verb = "puts" if target == move.to_square else "leaves"
        yield f"{verb} the {where} where it can be taken", [arrow(reply.from_square, target)], "loose"


def describe(line: Line, label: str = "best") -> list[Fact]:
    """The verified facts about a line that are worth saying, in the order of play.

    The good points of a weak move are true but beside the point, so they are left
    out. So are the drawbacks of a good one.
    """
    good = label in ("best", "good")
    facts, board = [], line.board.copy()
    for ply, move in enumerate(line.moves[:PLIES_TO_DESCRIBE]):
        after = board.copy()
        after.push(move)
        found = [item for detect in TACTICS for item in detect(board, move, after)]
        if ply == 0:
            reply = line.moves[1] if len(line.moves) > 1 else None
            found += [item for detect in IDEAS for item in detect(board, move, after)]
            found += left_loose(board, move, after, reply)
            if good:
                found = [item for item in found if item[2] not in DRAWBACKS]
            else:
                found = [item for item in found if item[2] in DRAWBACKS | {"capture", "check"}]
        else:
            minor = {"safety", "check"} if ply == 1 and not good else {"safety", "check", "attack"}
            found = [item for item in found if item[2] not in minor]
        if after.is_checkmate():
            found = [item for item in found if item[2] == "mate"]
        who = f"{side(board.turn)}'s {board.san(move)}"
        facts += [Fact(f"{who} {text}.", ply, arrows, idea) for text, arrows, idea in found]
        board = after

    if not line.score.is_mate() and (change := material_change(line)):
        ply, points = change
        winner = side(line.board.turn if points > 0 else not line.board.turn)
        unit = "point" if abs(points) == 1 else "points"
        number = (line.board.ply() + ply) // 2 + 1
        text = f"By move {number}, {winner} has won {abs(points)} {unit} of material."
        facts.append(Fact(text, ply, [], "material"))
    return facts


def describe_threat(threat: Line) -> str | None:
    """Such as 'Qxf7#, which is checkmate'. None if the point of it can't be named."""
    board, move, san = threat.board, threat.moves[0], threat.first_move
    after = board.copy()
    after.push(move)
    if after.is_checkmate():
        return f"{san}, which is checkmate"
    if threat.is_win_by_mate and threat.score.pov(board.turn).mate() <= 5:
        return f"{san}, which forces checkmate"
    if board.is_capture(move) and not board.is_en_passant(move):
        return f"{san}, taking the {name(board, move.to_square)}"
    for text, _, _ in attacks(board, move, after):
        return f"{san}, which {text}"
    return f"{san}, making a new {chess.piece_name(move.promotion)}" if move.promotion else None


def lesson_for(facts: list[Fact]) -> str | None:
    """The advice for the most important idea among these facts."""
    ideas = {fact.idea for fact in facts}
    return next((advice for idea, advice in LESSONS.items() if idea in ideas), None)

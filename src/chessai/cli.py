"""Command line: chessai "FEN" --move Nf3"""

import argparse
import sys

import chess
import ollama

from .engine import Engine, parse_move, parse_position
from .tutor import teach


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the tutor about a chess position.")
    parser.add_argument("fen", nargs="?", default=chess.STARTING_FEN, help="position as a FEN")
    parser.add_argument("--move", help="the move you want judged, such as Nf3")
    parser.add_argument("--facts", action="store_true", help="show the raw facts, without Ollama")
    args = parser.parse_args()

    try:
        board = parse_position(args.fen)
        move = parse_move(board, args.move) if args.move else None
        with Engine() as engine:
            lesson = teach(engine, board, move, use_model=not args.facts)
    except (ValueError, FileNotFoundError, ConnectionError, ollama.ResponseError) as error:
        sys.exit(f"Error: {error}")

    print(board, "\n")
    for line in lesson.lines:
        print(f"{line.first_move:8}{line.verdict:32}{line.san}")
    if lesson.judgement:
        print(f"\nYour move, {args.move}: {lesson.judgement.label}")
    print(f"\n{lesson.text}")
    if not args.facts and not lesson.from_model:
        print("\n(The model kept inventing moves, so these are the plain facts.)")


if __name__ == "__main__":
    main()

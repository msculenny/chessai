"""Command line.

chessai                       open the board in the browser
chessai "FEN" --move Nf3      explain a position in the terminal
"""

import argparse
import sys
import threading
import webbrowser

import uvicorn

from .engine import Engine, parse_move, parse_position, require_playable
from .tutor import ModelUnavailable, explain, teach


def main() -> None:
    parser = argparse.ArgumentParser(description="A local chess tutor.")
    parser.add_argument("fen", nargs="?", help="a position to explain; leave out to open the board")
    parser.add_argument("--move", help="the move you want judged, such as Nf3")
    parser.add_argument("--facts", action="store_true", help="skip Ollama and show the checked facts")
    parser.add_argument("--port", type=int, default=8000, help="port for the board (default 8000)")
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args()

    if args.fen:
        explain_in_terminal(args)
        return
    url = f"http://127.0.0.1:{args.port}"
    print(f"chessai is at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run("chessai.server:app", host="127.0.0.1", port=args.port, log_level="warning")


def explain_in_terminal(args: argparse.Namespace) -> None:
    try:
        board = parse_position(args.fen)
        require_playable(board)
        move = parse_move(board, args.move) if args.move else None
        with Engine() as engine:
            lesson = teach(engine, board, move)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(f"Error: {error}")

    print(board, "\n")
    for line in lesson.lines:
        print(f"{line.first_move:8}{line.verdict:32}{line.board.variation_san(line.moves[:10])}")
    if lesson.judgement:
        print(f"\nYour move, {args.move}: {lesson.judgement.label}")
    text = None
    if not args.facts:
        try:
            text = explain(lesson.brief)
        except ModelUnavailable as error:
            print(f"\n({error})")
    print(f"\n{text or lesson.plain}")


if __name__ == "__main__":
    main()

"""Step 4. Play a full game against the tutor. Outline only."""

import chess

from .engine import Judgement


class Game:
    """One game between a student and Stockfish at reduced strength."""

    def __init__(self, student: chess.Color = chess.WHITE, elo: int = 1400):
        self.board = chess.Board()
        self.student = student
        self.elo = elo

    def student_move(self, text: str) -> Judgement:
        """Judge the move, then play it.

        TODO: parse_move, then Engine.judge BEFORE pushing the move.
        TODO: speak up only for a mistake or a blunder, and offer a take-back.
        """
        raise NotImplementedError

    def tutor_move(self) -> chess.Move:
        """Reply at the chosen strength.

        TODO: use a second Stockfish process with UCI_LimitStrength and UCI_Elo.
        Never weaken the one that judges, or the advice gets weaker too.
        TODO: Stockfish's UCI_Elo has a floor (1320 in version 16). For a
        weaker opponent, pick at random among its top moves.
        """
        raise NotImplementedError

    def review(self) -> list[Judgement]:
        """TODO: after the game, return the three costliest moves to study."""
        raise NotImplementedError

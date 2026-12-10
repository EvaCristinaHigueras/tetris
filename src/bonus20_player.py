from random import Random

from board import Board
from learning_data import possible_moves
from piece import BODIES, Piece

CAP = 5000
LINE_BONUS = 20


def piece_sequence(seed):
    rng = Random(seed)
    return (rng.choice(BODIES) for _ in range(CAP))


def reward(move, line_bonus):
    _, _, features, board = move
    lines, holes, total_height, unevenness = features

    return (
        line_bonus * lines**2
        - 2.5 * holes
        - 0.35 * total_height
        - 0.75 * max(board.heights)
        - 0.25 * unevenness
        - 100 * board.top_filled()
    )


def play(sequence, line_bonus=LINE_BONUS, on_move=None):
    board = Board()
    pieces = 0
    rows = 0

    for body, color in sequence:
        moves = possible_moves(board, Piece(body, color))
        if not moves:
            return pieces, rows, "no legal move"

        _, _, features, board = max(
            moves, key=lambda move: reward(move, line_bonus)
        )
        pieces += 1
        rows += features[0]

        if on_move is not None:
            on_move(board, pieces, rows)

        if board.top_filled():
            return pieces, rows, "top filled"

    return pieces, rows, "hit cap"

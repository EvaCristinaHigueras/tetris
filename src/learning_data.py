import csv
import random
from copy import deepcopy

from board import Board
from piece import BODIES, Piece

FEATURES = ["rows_cleared", "holes", "total_height", "bumpiness"]


def clear_lines(board):
    # Remove all completed rows together.
    keep = [i for i, row in enumerate(board.board) if not all(row)]
    cleared = len(board.board) - len(keep)

    board.board = (
        [board.board[i] for i in keep]
        + [[False] * board.width for _ in range(cleared)]
    )
    board.colors = (
        [board.colors[i] for i in keep]
        + [[False] * board.width for _ in range(cleared)]
    )
    board.widths = [sum(row) for row in board.board]
    board.heights = [
        max(
            (y + 1 for y, row in enumerate(board.board) if row[x]),
            default=0,
        )
        for x in range(board.width)
    ]
    return cleared


def possible_moves(board, piece):
    moves = []
    seen = set()

    for rotation in range(4):
        shape = tuple(sorted(piece.body))

        if shape not in seen:
            seen.add(shape)

            for column in range(board.width - len(piece.skirt) + 1):
                trial = deepcopy(board)
                height = trial.drop_height(piece, column)

                if trial.place(column, height, piece) != 0:
                    continue

                cleared = clear_lines(trial)
                holes = sum(trial.heights) - sum(trial.widths)
                bumpiness = sum(
                    abs(a - b)
                    for a, b in zip(trial.heights, trial.heights[1:])
                )
                features = [
                    cleared,
                    holes,
                    sum(trial.heights),
                    bumpiness,
                ]
                moves.append((column, rotation, features, trial))

        piece = piece.get_next_rotation()

    return moves


def future_value(board, future_pieces, rng):
    board = deepcopy(board)
    value = 0.0

    for piece in future_pieces:
        if board.top_filled():
            return value - 5

        moves = possible_moves(board, piece)
        if not moves:
            return value - 5

        _, _, features, board = rng.choice(moves)
        value += features[0] + 0.1

    return value - 5 * board.top_filled()


def make_dataset(path, games=4, turns=20, horizon=4):
    count = 0

    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "game_id",
            "turn",
            "column",
            "rotation",
            *FEATURES,
            "target_value",
        ])

        for game_id in range(games):
            rng = random.Random(100 + game_id)
            board = Board()

            for turn in range(turns):
                if board.top_filled():
                    break

                piece = Piece(*rng.choice(BODIES))
                moves = possible_moves(board, piece)
                if not moves:
                    break

                # Compare candidates using the same future pieces.
                future = [
                    Piece(*rng.choice(BODIES))
                    for _ in range(horizon)
                ]
                rollout_seed = rng.randrange(10**9)

                for column, rotation, features, trial in moves:
                    target = features[0] + future_value(
                        trial,
                        future,
                        random.Random(rollout_seed),
                    )
                    writer.writerow([
                        game_id,
                        turn,
                        column,
                        rotation,
                        *features,
                        target,
                    ])
                    count += 1

                # Explore another board situation.
                _, _, _, board = rng.choice(moves)

            print(f"Game {game_id + 1}/{games} complete", flush=True)

    print(f"Saved {count} candidate placements to {path}")


if __name__ == "__main__":
    import sys
    make_dataset(sys.argv[1])

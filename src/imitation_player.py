import csv
import random
from pathlib import Path

from board import Board
from game import Game
from learning_data import FEATURES, possible_moves
from piece import BODIES, Piece

PROJECT = Path.home() / "Project_6"
COLUMNS = [*FEATURES, "max_height"]


def move_features(move):
    _, _, features, next_board = move
    return [*features, max(next_board.heights)]


def teacher_index(board, piece, moves, teacher):
    column, chosen_piece = teacher.get_best_move(board, piece)
    chosen_shape = sorted(chosen_piece.body)

    shape = piece
    for rotation in range(4):
        if sorted(shape.body) == chosen_shape:
            for index, move in enumerate(moves):
                if move[0] == column and move[1] == rotation:
                    return index
        shape = shape.get_next_rotation()

    raise ValueError("Could not match the starter bot's choice to a legal move.")


def collect_examples():
    teacher = Game("greedy").ai
    path = PROJECT / "tetris_teacher_moves.csv"
    temporary = path.with_suffix(".tmp")
    examples = 0
    decisions = 0

    with temporary.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["game", "turn", *COLUMNS, "chosen"])

        for seed in range(700, 706):
            rng = random.Random(seed)
            board = Board()

            for turn in range(100):
                piece = Piece(*rng.choice(BODIES))
                moves = possible_moves(board, piece)
                if not moves:
                    break

                chosen = teacher_index(board, piece, moves, teacher)
                for index, move in enumerate(moves):
                    writer.writerow([
                        seed, turn, *move_features(move), int(index == chosen)
                    ])

                examples += len(moves)
                decisions += 1
                board = moves[chosen][3]

                if board.top_filled():
                    break

            print(f"Finished training game {seed}", flush=True)

    temporary.replace(path)
    print(f"Saved {examples} placements from {decisions} decisions to {path}")


if __name__ == "__main__":
    collect_examples()

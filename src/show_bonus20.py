import argparse

import pygame

from board import Board
from bonus20_player import piece_sequence, play


def main(seed=904):
    pygame.init()
    try:
        empty_board = Board()
        cell = 24
        header = 64
        width = max(340, empty_board.width * cell + 24)
        height = header + len(empty_board.board) * cell + 12

        window = pygame.display.set_mode((width, height))
        pygame.display.set_caption(f"Automated Tetris | Bonus 20 | Seed {seed}")
        font = pygame.font.Font(None, 28)
        clock = pygame.time.Clock()

        def check_close():
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    raise SystemExit

        def draw_board(board, pieces, rows):
            check_close()
            window.fill((17, 23, 34))

            stats = font.render(
                f"Rows: {rows}     Pieces: {pieces}", True, "white"
            )
            window.blit(stats, (12, 20))

            left = (width - board.width * cell) // 2
            for y, row in enumerate(reversed(board.board)):
                for x, filled in enumerate(row):
                    color = (72, 194, 238) if filled else (40, 52, 68)
                    square = (
                        left + x * cell,
                        header + y * cell,
                        cell - 1,
                        cell - 1,
                    )
                    pygame.draw.rect(window, color, square)

            pygame.display.flip()
            clock.tick(20)

        draw_board(empty_board, 0, 0)

        # Step 7A chooses each move and sends the updated board to draw_board.
        pieces, rows, ending = play(piece_sequence(seed), on_move=draw_board)

        result = f"{rows} rows | {pieces} pieces | {ending}"
        print(f"Seed {seed} | {result}", flush=True)
        pygame.display.set_caption(f"Finished | {result}")

        # Keep the final score visible until the window is closed.
        while True:
            check_close()
            clock.tick(15)
    finally:
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=904)
    main(parser.parse_args().seed)

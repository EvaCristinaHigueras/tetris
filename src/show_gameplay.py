"""
Watch the Bonus 20 bot play Tetris with full animation.

Works in two places:
  * On a computer with a screen (Mac/Windows/Linux desktop) it opens a
    pygame window and plays live.
  * On a server with no screen (like the JupyterLab server) it plays the
    same game off-screen and saves it as a GIF (default: the first 60 seconds)
    that the notebook can show.

Each piece spawns at the top, rotates, slides to the column the bot picked,
and falls into place. Full rows flash before they clear.

The bot's decisions are exactly the same as show_bonus20.py / bonus20_player.py
(same seed -> same game), only the display is different.

Run from the src folder:
    python show_gameplay.py              # seed 904, normal speed
    python show_gameplay.py --seed 7     # a different game
    python show_gameplay.py --fps 120    # start faster
    python show_gameplay.py --record     # force GIF mode (even with a screen)
    python show_gameplay.py --record --seconds 90 --gif my_game.gif

Controls while it runs:
    SPACE       pause / resume
    UP / DOWN   speed up / slow down
    ESC or X    quit
"""

import argparse
import os
import sys
from pathlib import Path

import pygame

from board import Board
from bonus20_player import LINE_BONUS, piece_sequence, reward
from learning_data import clear_lines, possible_moves
from piece import Piece

CELL = 32
VISIBLE_ROWS = 20
SIDE_PANEL = 190
MARGIN = 16
HEADER = 56

BG = (14, 18, 28)
EMPTY = (30, 38, 52)
GRID = (22, 28, 40)
TEXT = (235, 238, 245)
DIM = (140, 150, 170)
FLASH = (255, 255, 255)
GOOD = (90, 220, 120)
BAD = (240, 90, 90)

SPEEDS = [10, 20, 30, 45, 60, 90, 120, 180, 240, 400]


class StopRecording(Exception):
    pass


def has_screen():
    if sys.platform in ("darwin", "win32"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class Display:
    def __init__(self, seed, fps, record=None):
        # record = None for a live window, or a dict of GIF settings
        self.record = record
        self.frames = []
        self.frame_count = 0
        if record:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
        pygame.init()
        self.board_w = 10 * CELL
        self.board_h = VISIBLE_ROWS * CELL
        width = MARGIN * 3 + self.board_w + SIDE_PANEL
        height = HEADER + self.board_h + MARGIN
        self.window = pygame.display.set_mode((width, height))
        pygame.display.set_caption(f"Tetris AI | Bonus 20 | Seed {seed}")
        self.big = pygame.font.Font(None, 36)
        self.font = pygame.font.Font(None, 28)
        self.small = pygame.font.Font(None, 22)
        self.clock = pygame.time.Clock()
        self.left = MARGIN
        self.top = HEADER
        self.seed = seed
        self.speed_i = min(range(len(SPEEDS)), key=lambda i: abs(SPEEDS[i] - fps))
        self.paused = False
        self.elapsed_ms = 0
        self.passed_minute_at = None

    #input and timing
    def tick(self):
        """Handle keys, then wait one frame. Time does not count while paused."""
        if self.record:
            # No real waiting: each frame counts as 1/fps seconds of game time.
            self.elapsed_ms += 1000 / SPEEDS[self.speed_i]
            if self.passed_minute_at is None and self.elapsed_ms >= 60_000:
                self.passed_minute_at = self.elapsed_ms
            if self.frame_count % self.record["every"] == 0:
                self.capture()
            self.frame_count += 1
            if self.elapsed_ms >= self.record["stop_ms"]:
                raise StopRecording
            return
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    raise SystemExit
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        raise SystemExit
                    if event.key == pygame.K_SPACE:
                        self.paused = not self.paused
                    if event.key == pygame.K_UP:
                        self.speed_i = min(self.speed_i + 1, len(SPEEDS) - 1)
                    if event.key == pygame.K_DOWN:
                        self.speed_i = max(self.speed_i - 1, 0)
            dt = self.clock.tick(SPEEDS[self.speed_i])
            if not self.paused:
                self.elapsed_ms += dt
                if self.passed_minute_at is None and self.elapsed_ms >= 60_000:
                    self.passed_minute_at = self.elapsed_ms
                return
            self.draw_paused_label()
            pygame.display.flip()

    #drawing
    def capture(self):
        size = self.window.get_size()
        small = (int(size[0] * self.record["scale"]), int(size[1] * self.record["scale"]))
        surf = pygame.transform.smoothscale(self.window, small)
        to_bytes = getattr(pygame.image, "tobytes", None) or pygame.image.tostring
        self.frames.append((small, to_bytes(surf, "RGB")))

    def save_gif(self, path):
        from PIL import Image
        images = [Image.frombytes("RGB", size, data) for size, data in self.frames]
        ms = round(1000 * self.record["every"] / SPEEDS[self.speed_i])
        images[0].save(path, save_all=True, append_images=images[1:],
                       duration=ms, loop=0)
        return len(images)

    def cell_rect(self, col, row):
        x = self.left + col * CELL
        y = self.top + (VISIBLE_ROWS - 1 - row) * CELL
        return pygame.Rect(x, y, CELL, CELL)

    def draw_cell(self, col, row, color, outline_only=False):
        if row < 0 or row >= VISIBLE_ROWS or col < 0 or col >= 10:
            return
        r = self.cell_rect(col, row)
        if outline_only:
            pygame.draw.rect(self.window, color, r.inflate(-4, -4), 2, border_radius=4)
            return
        pygame.draw.rect(self.window, color, r.inflate(-2, -2), border_radius=4)
        # small highlight so blocks look 3D
        light = tuple(min(255, c + 60) for c in color)
        pygame.draw.line(self.window, light, (r.x + 4, r.y + 4), (r.right - 6, r.y + 4), 2)

    def draw_frame(self, board, piece=None, px=0, py=0, ghost_y=None,
                   flash_rows=(), next_piece=None, stats=None, game_over=None):
        w = self.window
        w.fill(BG)

        # board background + grid
        area = pygame.Rect(self.left, self.top, self.board_w, self.board_h)
        pygame.draw.rect(w, EMPTY, area)
        for c in range(1, 10):
            x = self.left + c * CELL
            pygame.draw.line(w, GRID, (x, self.top), (x, self.top + self.board_h))
        for r in range(1, VISIBLE_ROWS):
            y = self.top + r * CELL
            pygame.draw.line(w, GRID, (self.left, y), (self.left + self.board_w, y))

        # placed blocks
        for row in range(VISIBLE_ROWS):
            for col in range(board.width):
                if board.board[row][col]:
                    color = FLASH if row in flash_rows else (board.colors[row][col] or DIM)
                    self.draw_cell(col, row, color)

        # ghost (where the piece will land) and the falling piece
        if piece is not None:
            if ghost_y is not None and ghost_y != py:
                for bx, by in piece.body:
                    self.draw_cell(px + bx, ghost_y + by, piece.color, outline_only=True)
            for bx, by in piece.body:
                self.draw_cell(px + bx, py + by, piece.color)

        pygame.draw.rect(w, DIM, area.inflate(4, 4), 2)

        # header
        title = self.big.render("Tetris AI", True, TEXT)
        w.blit(title, (MARGIN, 16))
        speed = self.small.render(f"speed {SPEEDS[self.speed_i]} fps", True, DIM)
        w.blit(speed, (w.get_width() - speed.get_width() - MARGIN, 24))

        # side panel
        x = self.left + self.board_w + MARGIN * 2
        y = self.top
        w.blit(self.small.render("NEXT", True, DIM), (x, y))
        if next_piece is not None:
            mini = 22
            for bx, by in next_piece.body:
                r = pygame.Rect(x + 10 + bx * mini, y + 30 + (3 - by) * mini, mini - 2, mini - 2)
                pygame.draw.rect(w, next_piece.color, r, border_radius=3)
        y += 140

        if stats:
            secs = self.elapsed_ms / 1000
            lines = [
                ("TIME", f"{int(secs // 60)}:{secs % 60:04.1f}"),
                ("ROWS", str(stats["rows"])),
                ("PIECES", str(stats["pieces"])),
                ("SEED", str(self.seed)),
            ]
            for label, value in lines:
                w.blit(self.small.render(label, True, DIM), (x, y))
                w.blit(self.font.render(value, True, TEXT), (x, y + 18))
                y += 56

            if self.passed_minute_at is not None:
                w.blit(self.font.render("1:00 survived!", True, GOOD), (x, y))
                y += 34

        help_lines = ["SPACE pause", "UP/DOWN speed", "ESC quit"]
        hy = self.top + self.board_h - len(help_lines) * 20
        for line in help_lines:
            w.blit(self.small.render(line, True, DIM), (x, hy))
            hy += 20

        if game_over:
            shade = pygame.Surface(area.size, pygame.SRCALPHA)
            shade.fill((0, 0, 0, 170))
            w.blit(shade, area.topleft)
            msg = self.big.render("GAME OVER", True, BAD)
            sub = self.small.render(game_over, True, TEXT)
            cx = area.centerx
            w.blit(msg, (cx - msg.get_width() // 2, area.centery - 30))
            w.blit(sub, (cx - sub.get_width() // 2, area.centery + 10))

        if self.paused:
            self.draw_paused_label()
        pygame.display.flip()

    def draw_paused_label(self):
        label = self.big.render("PAUSED", True, TEXT)
        area = pygame.Rect(self.left, self.top, self.board_w, self.board_h)
        bg = label.get_rect(center=area.center).inflate(24, 14)
        pygame.draw.rect(self.window, BG, bg, border_radius=8)
        self.window.blit(label, label.get_rect(center=area.center))


def piece_height(piece):
    return max(by for _, by in piece.body) + 1


def main(seed=904, fps=60, record=False, seconds=60, gif="gameplay.gif"):
    pieces_list = [Piece(body, color) for body, color in piece_sequence(seed)]
    settings = None
    if record:
        # capture every 4th frame at half size -> a GIF that plays in real time
        settings = {"every": 4, "scale": 0.5, "stop_ms": seconds * 1000}
        print(f"No screen (or --record): saving the first {seconds} s to {gif}", flush=True)
    view = Display(seed, fps, settings)
    board = Board()
    stats = {"rows": 0, "pieces": 0}
    ending = "hit cap"

    try:
        for i, piece in enumerate(pieces_list):
            nxt = pieces_list[i + 1] if i + 1 < len(pieces_list) else None

            moves = possible_moves(board, piece)
            if not moves:
                ending = "no legal move"
                break

            # Same choice as bonus20_player.play()
            column, rotation, features, _ = max(
                moves, key=lambda move: reward(move, LINE_BONUS)
            )

            #animate the spawn, rotate, slide, fall
            shape = piece
            spawn_y = VISIBLE_ROWS - piece_height(shape)
            x = 5 - len(shape.skirt) // 2
            y = max(spawn_y, max(board.heights))

            def frame(p, px, py):
                ghost = board.drop_height(p, px)
                view.draw_frame(board, p, px, py, ghost_y=ghost,
                                next_piece=nxt, stats=stats)
                view.tick()

            frame(shape, x, y)
            for _ in range(rotation):
                shape = shape.get_next_rotation()
                x = min(x, board.width - len(shape.skirt))
                y = max(y, max(board.heights))
                frame(shape, x, y)

            while x != column:
                x += 1 if column > x else -1
                frame(shape, x, y)

            land_y = board.drop_height(shape, column)
            while y > land_y:
                y -= 1
                frame(shape, x, y)

            #lock the piece, flash full rows, clear them 
            board.place(column, land_y, shape)
            full = [r for r in range(VISIBLE_ROWS) if all(board.board[r])]
            if full:
                for k in range(6):
                    view.draw_frame(board, next_piece=nxt, stats=stats,
                                    flash_rows=full if k % 2 == 0 else ())
                    view.tick()
            stats["rows"] += clear_lines(board)
            stats["pieces"] += 1

            if board.top_filled():
                ending = "top filled"
                break
    except SystemExit:
        pygame.quit()
        return
    except StopRecording:
        ending = f"still playing at {seconds} s"

    secs = view.elapsed_ms / 1000
    result = (f"{stats['rows']} rows | {stats['pieces']} pieces | "
              f"{int(secs // 60)}:{secs % 60:04.1f}")
    print(f"Seed {seed} | {result} | {ending}", flush=True)
    if view.passed_minute_at is not None:
        print("Survived 1:00 without losing.", flush=True)

    if record:
        # show the final board for 2 more seconds, then write the GIF
        if ending.startswith("still playing"):
            view.draw_frame(board, stats=stats)
            view.capture()
        else:
            view.record["stop_ms"] = view.elapsed_ms + 2000
            try:
                while True:
                    view.draw_frame(board, stats=stats, game_over=result)
                    view.tick()
            except StopRecording:
                pass
        pygame.quit()
        count = view.save_gif(gif)
        print(f"Saved {count} frames to {Path(gif).resolve()}", flush=True)
        return

    # keep the final board on screen until the window is closed
    try:
        while True:
            view.draw_frame(board, stats=stats, game_over=result)
            view.tick()
    except SystemExit:
        pass
    finally:
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=904)
    parser.add_argument("--fps", type=int, default=60,
                        help="animation frames per second (higher = faster)")
    parser.add_argument("--record", action="store_true",
                        help="save a GIF instead of opening a window")
    parser.add_argument("--seconds", type=int, default=60,
                        help="how many seconds of play to put in the GIF")
    parser.add_argument("--gif", default="gameplay.gif")
    args = parser.parse_args()
    record = args.record or not has_screen()
    main(args.seed, args.fps, record, args.seconds, args.gif)

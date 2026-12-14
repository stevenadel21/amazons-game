"""
Game of the Amazons - Pygame UI, animated build

This file is the animated version of the submitted interface (amazons_ui_v4.py).
Nothing about the game changed: same engine, same search, same rules, same clicks,
same difficulty time limits. The only difference is presentation - when a move is
played, the amazon glides to its square and the arrow flies across the board and
sticks, instead of the pieces jumping to their new squares in one frame.

Run it:
    pip install -r requirements.txt
    python amazons_ui_animated.py

Left click an amazon, click where it moves, click where the arrow lands.
Right click or Esc steps back one click, "Undo" takes back your move and the AI's
reply, and Easy / Medium / Hard change how long the AI may think.

The same file also runs in a browser (pygbag / CPython-WASM): the main loop is
async, and on the web there are no worker threads, so the AI search runs inline
right after a "thinking" frame is painted. On the desktop the search still runs in
its own thread, exactly like the submitted version.
"""

from __future__ import annotations

import asyncio
import copy
import math
import os
import queue
import random
import sys
import threading
import traceback

import pygame


# ---------------------------------------------------------------------------
# Game constants and integration
# ---------------------------------------------------------------------------

N = 10
EMPTY, WHITE, BLACK, ARROW = 0, 1, 2, 3
DIRS = (
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),            (0, 1),
    (1, -1),  (1, 0),   (1, 1),
)

IS_WEB = sys.platform == "emscripten"
USE_STUBS = os.getenv("AMAZONS_USE_STUBS", "0").strip() == "1"


class StubBoard:
    """Small fallback board for UI testing only; not the final engine."""

    def __init__(self):
        self.g = [[EMPTY] * N for _ in range(N)]
        for r, c in ((9, 3), (9, 6), (6, 0), (6, 9)):
            self.g[r][c] = WHITE
        for r, c in ((0, 3), (0, 6), (3, 0), (3, 9)):
            self.g[r][c] = BLACK
        self.hist = []

    def reach(self, sq, ignore=None):
        out = []
        for dr, dc in DIRS:
            r, c = sq[0] + dr, sq[1] + dc
            while 0 <= r < N and 0 <= c < N:
                if self.g[r][c] != EMPTY and (r, c) != ignore:
                    break
                out.append((r, c))
                r += dr
                c += dc
        return out

    def legal_moves(self, player):
        moves = []
        for r in range(N):
            for c in range(N):
                if self.g[r][c] == player:
                    source = (r, c)
                    for dest in self.reach(source):
                        for arrow in self.reach(dest, ignore=source):
                            moves.append((source, dest, arrow))
        return moves

    def apply(self, move):
        source, dest, arrow = move
        player = self.g[source[0]][source[1]]
        if player not in (WHITE, BLACK):
            raise ValueError("Invalid source square")
        self.g[source[0]][source[1]] = EMPTY
        self.g[dest[0]][dest[1]] = player
        self.g[arrow[0]][arrow[1]] = ARROW
        self.hist.append((move, player))

    def undo(self):
        if not self.hist:
            return
        (source, dest, arrow), player = self.hist.pop()
        self.g[arrow[0]][arrow[1]] = EMPTY
        self.g[dest[0]][dest[1]] = EMPTY
        self.g[source[0]][source[1]] = player


def stub_best_move(board, player, time_limit):
    """Random fallback; never represents the final AI/search implementation."""
    moves = board.legal_moves(player)
    return random.choice(moves) if moves else None


if USE_STUBS:
    Board = StubBoard
    best_move = stub_best_move
    USING_STUBS = True
else:
    try:
        PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
        SEARCH_DIR = os.path.join(PROJECT_ROOT, "Search")

        if SEARCH_DIR not in sys.path:
            sys.path.insert(0, SEARCH_DIR)

        from ui_adapter import UIBoardAdapter
        from engine_config import PLAYERS
        from amazons.adapters import EngineAdapter
        from amazons.search import best_move
        from heuristics.search_evaluator import search_evaluate

        Board = UIBoardAdapter
        USING_STUBS = False

    except ImportError as exc:
        raise ImportError(
            "Could not import the project modules. Put the engine and search "
            "packages beside this file, or set AMAZONS_USE_STUBS=1 to test the UI "
            "with the temporary random AI."
        ) from exc


# ---------------------------------------------------------------------------
# Visual theme
# ---------------------------------------------------------------------------

BG = (20, 24, 33)
PANEL = (31, 37, 50)
INK = (236, 240, 246)
MUTED = (130, 142, 162)
LIGHT_SQ = (126, 146, 172)
DARK_SQ = (84, 102, 130)
WHITE_PC = (248, 250, 252)
BLACK_PC = (18, 20, 28)
ARROW_C = (255, 99, 110)
SELECT_C = (56, 189, 248)
DOT_C = (56, 189, 248)
AI_FROM = (250, 204, 21)
AI_ARROW = (251, 146, 60)
BTN = (45, 53, 70)
BTN_ON = (56, 189, 248)
HOVER = (60, 70, 92)

CELL, BX, BY = 64, 50, 60
W, H = 1060, 760
PX = BX + CELL * N + 40

DIFFICULTY = {"Easy": 0.2, "Medium": 1.0, "Hard": 3.0}

SELECT, MOVE, SHOOT, AI_TURN, OVER = "select", "move", "shoot", "ai", "over"
MSG_PICK = "Your turn: pick an amazon"

# Animation timings (milliseconds). Longer slides take a little longer to read.
GLIDE_BASE, GLIDE_PER_SQUARE = 170, 13
SHOOT_BASE, SHOOT_PER_SQUARE = 190, 15
SETTLE_MS = 170


def rrect(surface, color, rect, radius=12, **kwargs):
    pygame.draw.rect(surface, color, rect, border_radius=radius, **kwargs)


_tint_cache = {}


def tint(rgba, size=(CELL, CELL)):
    key = (rgba, size)
    if key not in _tint_cache:
        layer = pygame.Surface(size, pygame.SRCALPHA)
        layer.fill(rgba)
        _tint_cache[key] = layer
    return _tint_cache[key]


def in_bounds(sq):
    return (
        isinstance(sq, (tuple, list))
        and len(sq) == 2
        and all(isinstance(v, int) for v in sq)
        and 0 <= sq[0] < N
        and 0 <= sq[1] < N
    )


def normalize_move(move):
    """Return a normalized 3-square move, or None if its shape is invalid."""
    try:
        source, dest, arrow = move
        if not all(in_bounds(sq) for sq in (source, dest, arrow)):
            return None
        return (tuple(source), tuple(dest), tuple(arrow))
    except (TypeError, ValueError):
        return None


def move_is_legal(board, move, player):
    """Validate an AI result against the current, untouched live board."""
    normalized = normalize_move(move)
    if normalized is None:
        return False
    try:
        source, dest, arrow = normalized
        if board.g[source[0]][source[1]] != player:
            return False
        return dest in board.reach(source) and arrow in board.reach(dest, ignore=source)
    except (AttributeError, IndexError, TypeError):
        return False


def search_to_rc(engine, search):
    """Turn a search result into the interface's (row, col) triple.

    The search answers with engine square numbers and wraps them in a SearchResult;
    the interface works in (row, col) coordinates, so the chosen move is taken out of
    the result and converted here. Without this the interface would reject every
    searched move and fall back to a random legal one.
    """
    move = getattr(search, "move", search)
    if move is None:
        return None
    return engine.move_to_rc(move)


def square_rect(sq):
    return pygame.Rect(BX + sq[1] * CELL, BY + sq[0] * CELL, CELL, CELL)


def square_name(sq):
    return "abcdefghij"[sq[1]] + str(N - sq[0])


def make_buttons():
    result = {}
    for i, level in enumerate(DIFFICULTY):
        result[level] = pygame.Rect(PX + i * 100, 164, 92, 42)
    result["New game"] = pygame.Rect(PX, 600, 292, 48)
    result["Undo"] = pygame.Rect(PX, 660, 292, 48)
    return result


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def now_ms():
    return pygame.time.get_ticks()


# ---------------------------------------------------------------------------
# Move animation (presentation only)
# ---------------------------------------------------------------------------

class MoveAnimation:
    """Animates one played move: the amazon glides, then the arrow flies and sticks.

    The board itself is already updated when this starts, so drawing skips the
    moving piece's destination and the arrow square while the animation plays.
    """

    GLIDE, SHOOT, SETTLE = "glide", "shoot", "settle"

    def __init__(self, move, player, start):
        self.move = tuple(tuple(sq) for sq in move)
        self.player = player
        self.start = start
        source, dest, arrow = self.move
        glide_dist = max(abs(dest[0] - source[0]), abs(dest[1] - source[1]))
        shoot_dist = max(abs(arrow[0] - dest[0]), abs(arrow[1] - dest[1]))
        self.glide_ms = GLIDE_BASE + GLIDE_PER_SQUARE * glide_dist
        self.shoot_ms = SHOOT_BASE + SHOOT_PER_SQUARE * shoot_dist
        self.total_ms = self.glide_ms + self.shoot_ms + SETTLE_MS

    @property
    def source(self):
        return self.move[0]

    @property
    def dest(self):
        return self.move[1]

    @property
    def arrow(self):
        return self.move[2]

    def finished(self, now):
        return now - self.start >= self.total_ms

    def stage(self, now):
        """Return (stage name, progress 0..1)."""
        elapsed = now - self.start
        if elapsed < self.glide_ms:
            return self.GLIDE, elapsed / self.glide_ms
        elapsed -= self.glide_ms
        if elapsed < self.shoot_ms:
            return self.SHOOT, elapsed / self.shoot_ms
        elapsed -= self.shoot_ms
        return self.SETTLE, min(1.0, elapsed / SETTLE_MS)


class Game:
    """Owns game state. The worker thread never mutates this object."""

    def __init__(self):
        self.level = "Medium"
        self._generation = 0
        self._ai_queue = queue.Queue()
        self._inline_pending = None
        self.new_game()

    def new_game(self):
        # Invalidates any result still being calculated for the old position.
        self._generation += 1
        self.board = Board()
        self.phase = SELECT
        self.selected = None
        self.destination = None
        self.last_ai = None
        self.last_human = None
        self.winner = None
        self.message = MSG_PICK
        self.ai_error = None
        self.anim = None
        self._inline_pending = None
        self._drain_ai_queue()

    def _drain_ai_queue(self):
        try:
            while True:
                self._ai_queue.get_nowait()
        except queue.Empty:
            pass

    def active_anim(self, now):
        """The running animation, or None when the board should be drawn settled."""
        if self.anim is not None and self.anim.finished(now):
            self.anim = None
        return self.anim

    def animating(self, now):
        return self.active_anim(now) is not None

    def targets(self):
        if self.phase == MOVE and self.selected is not None:
            return self.board.reach(self.selected)
        if self.phase == SHOOT and self.destination is not None:
            return self.board.reach(self.destination, ignore=self.selected)
        return []

    def finish(self, winner):
        self.winner = winner
        self.phase = OVER
        self.message = "You win!" if winner == "you" else "AI wins"

    def click_square(self, sq):
        if not in_bounds(sq) or self.phase not in (SELECT, MOVE, SHOOT):
            return

        board = self.board
        value = board.g[sq[0]][sq[1]]

        if self.phase == SELECT:
            if value == WHITE and board.reach(sq):
                self.selected = sq
                self.phase = MOVE
                self.message = "Choose where to move"
            return

        if self.phase == MOVE:
            if sq in self.targets():
                self.destination = sq
                self.phase = SHOOT
                self.message = "Choose an arrow square"
            elif value == WHITE and board.reach(sq):
                self.selected = sq
            else:
                self.selected = None
                self.phase = SELECT
                self.message = MSG_PICK
            return

        if self.phase == SHOOT and sq in self.targets():
            move = (self.selected, self.destination, sq)
            board.apply(move)
            self.last_human = move
            self.selected = self.destination = None
            self.anim = MoveAnimation(move, WHITE, now_ms())

            if not board.legal_moves(BLACK):
                self.finish("you")
            else:
                self.phase = AI_TURN
                self.message = "AI is thinking"
                self.start_ai()

    def cancel(self):
        if self.phase == SHOOT:
            self.phase = MOVE
            self.destination = None
            self.message = "Choose where to move"
        elif self.phase == MOVE:
            self.phase = SELECT
            self.selected = None
            self.message = MSG_PICK

    def start_ai(self):
        self._generation += 1
        generation = self._generation

        if IS_WEB:
            # No worker threads in the browser build: the search runs inline,
            # right after the "AI is thinking" frame has been painted.
            self._inline_pending = generation
            return

        snapshot = copy.deepcopy(self.board)
        time_limit = DIFFICULTY[self.level]

        def worker():
            result = None
            error = None
            try:
                search_board = EngineAdapter(
                    snapshot.engine,
                    players=PLAYERS
                )
                search = best_move(
                    search_board,
                    BLACK,
                    time_limit,
                    evaluate=search_evaluate
                )
                result = search_to_rc(snapshot.engine, search)
            except Exception:
                error = traceback.format_exc()

            # Only the main/UI thread consumes this result and changes game state.
            self._ai_queue.put((generation, result, error))

        threading.Thread(
            target=worker,
            name="AmazonsAI",
            daemon=True,
        ).start()

    def poll_ai(self):
        if self.phase != AI_TURN:
            return

        try:
            generation, result, error = self._ai_queue.get_nowait()
        except queue.Empty:
            return

        if generation != self._generation:
            return

        self._apply_ai_result(result, error)

    def run_inline_ai(self):
        """Browser build only: search on the main thread for the pending AI turn."""
        if self.phase != AI_TURN or self._inline_pending is None:
            return

        generation = self._inline_pending
        self._inline_pending = None

        result = None
        error = None
        try:
            search_board = EngineAdapter(self.board.engine, players=PLAYERS)
            search = best_move(
                search_board,
                BLACK,
                DIFFICULTY[self.level],
                evaluate=search_evaluate
            )
            result = search_to_rc(self.board.engine, search)
        except Exception:
            error = traceback.format_exc()

        if generation != self._generation:
            return

        self._apply_ai_result(result, error)

    def _apply_ai_result(self, result, error):
        if error:
            self.ai_error = error
            # Keep the game playable if the search module fails.
            legal = self.board.legal_moves(BLACK)
            result = random.choice(legal) if legal else None

        if result is None:
            self.finish("you")
            return

        if not move_is_legal(self.board, result, BLACK):
            # Never let a malformed or stale AI move corrupt the real board.
            legal = self.board.legal_moves(BLACK)
            if not legal:
                self.finish("you")
                return
            result = random.choice(legal)

        result = normalize_move(result)
        self.board.apply(result)
        self.last_ai = result
        self.anim = MoveAnimation(result, BLACK, now_ms())

        if not self.board.legal_moves(WHITE):
            self.finish("ai")
        else:
            self.phase = SELECT
            self.message = MSG_PICK

    def undo_round(self):
        # Undo is intentionally unavailable while the AI is thinking.
        if self.phase not in (SELECT, OVER):
            return

        if self.phase == OVER and self.winner == "you":
            count = 1
        elif self.phase == OVER and self.winner == "ai":
            count = 2
        else:
            count = 2

        history = getattr(self.board, "hist", None)
        if history is None or len(history) < count:
            return

        for _ in range(count):
            self.board.undo()

        self._generation += 1
        self._drain_ai_queue()
        self._inline_pending = None
        self.last_ai = None
        self.last_human = None
        self.winner = None
        self.selected = self.destination = None
        self.phase = SELECT
        self.message = MSG_PICK
        self.ai_error = None
        self.anim = None


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def draw_piece(surface, cx, cy, value):
    cx, cy = int(cx), int(cy)
    pygame.draw.circle(surface, (10, 14, 22), (cx + 2, cy + 4), 22)
    fill = WHITE_PC if value == WHITE else BLACK_PC
    ring = (170, 180, 195) if value == WHITE else (96, 108, 130)
    pygame.draw.circle(surface, fill, (cx, cy), 22)
    pygame.draw.circle(surface, ring, (cx, cy), 22, 2)
    pygame.draw.circle(surface, ring, (cx, cy), 8, 2)


def draw_arrow_mark(surface, cx, cy, scale=1.0, width=6):
    half = int(round(13 * scale))
    cx, cy = int(cx), int(cy)
    pygame.draw.line(surface, ARROW_C, (cx - half, cy - half), (cx + half, cy + half), width)
    pygame.draw.line(surface, ARROW_C, (cx - half, cy + half), (cx + half, cy - half), width)


def _trail_dot(surface, x, y, radius, alpha):
    if radius < 1 or alpha <= 0:
        return
    layer = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    pygame.draw.circle(layer, (*SELECT_C, alpha), (radius, radius), radius)
    surface.blit(layer, (x - radius, y - radius))


def draw_move_animation(surface, anim, now):
    """Draw the piece and arrow in flight for the move being animated."""
    source, dest, arrow = anim.move
    sx, sy = square_rect(source).center
    dx, dy = square_rect(dest).center
    ax, ay = square_rect(arrow).center
    stage, t = anim.stage(now)
    eased = smoothstep(t)

    if stage == MoveAnimation.GLIDE:
        # A short fading trail behind the sliding amazon.
        for i, (back, alpha, radius) in enumerate(((0.10, 70, 9), (0.20, 45, 7), (0.31, 24, 5))):
            tt = max(0.0, eased - back)
            _trail_dot(surface,
                       int(sx + (dx - sx) * tt),
                       int(sy + (dy - sy) * tt),
                       radius, alpha)
        draw_piece(surface,
                   int(sx + (dx - sx) * eased),
                   int(sy + (dy - sy) * eased),
                   anim.player)
        return

    # The amazon has arrived; it stays put while the arrow flies.
    draw_piece(surface, dx, dy, anim.player)

    if stage == MoveAnimation.SHOOT:
        tipx = dx + (ax - dx) * eased
        tipy = dy + (ay - dy) * eased
        pygame.draw.line(surface, ARROW_C, (dx, dy), (tipx, tipy), 5)
        length = math.hypot(tipx - dx, tipy - dy)
        if length > 1:
            ux, uy = (tipx - dx) / length, (tipy - dy) / length
            nx, ny = -uy, ux
            tip = (tipx + ux * 9, tipy + uy * 9)
            left = (tipx - ux * 5 + nx * 8, tipy - uy * 5 + ny * 8)
            right = (tipx - ux * 5 - nx * 8, tipy - uy * 5 - ny * 8)
            pygame.draw.polygon(surface, ARROW_C, (tip, left, right))
        return

    # SETTLE: the arrow has landed and sticks, with a quick impact ring.
    draw_arrow_mark(surface, ax, ay, scale=1.0 + 0.35 * (1.0 - eased), width=6)
    ring_r = int(12 + 16 * eased)
    ring_alpha = int(150 * (1.0 - eased))
    if ring_alpha > 0:
        size = ring_r * 2 + 4
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(layer, (*ARROW_C, ring_alpha), (size // 2, size // 2), ring_r, 3)
        surface.blit(layer, (ax - size // 2, ay - size // 2))


def draw(surface, game, fonts, mouse, now):
    normal, bold, small, heading = fonts
    anim = game.active_anim(now)
    surface.fill(BG)
    surface.blit(heading.render("Game of the Amazons", True, INK), (BX, 14))

    # Board and squares
    rrect(surface, (10, 12, 18), (BX - 2, BY - 2, CELL * N + 4, CELL * N + 10), 14)
    for row in range(N):
        for col in range(N):
            color = LIGHT_SQ if (row + col) % 2 == 0 else DARK_SQ
            pygame.draw.rect(surface, color, square_rect((row, col)))

    # Last moves
    if game.last_ai:
        source, dest, arrow = game.last_ai
        for sq, color in ((source, AI_FROM), (dest, AI_FROM), (arrow, AI_ARROW)):
            surface.blit(tint((*color, 190)), square_rect(sq).topleft)

    if game.last_human:
        for sq in game.last_human:
            pygame.draw.rect(surface, SELECT_C, square_rect(sq).inflate(-6, -6), 2, border_radius=6)

    # Hover feedback
    bx, by = mouse[0] - BX, mouse[1] - BY
    if game.phase in (SELECT, MOVE, SHOOT) and 0 <= bx < CELL * N and 0 <= by < CELL * N:
        sq = (by // CELL, bx // CELL)
        can_select = (
            game.phase != SHOOT
            and game.board.g[sq[0]][sq[1]] == WHITE
            and bool(game.board.reach(sq))
        )
        if can_select or sq in game.targets():
            surface.blit(tint((255, 255, 255, 45)), square_rect(sq).topleft)

    # Coordinates
    for i in range(N):
        surface.blit(small.render("abcdefghij"[i], True, MUTED),
                     (BX + i * CELL + CELL // 2 - 4, BY + CELL * N + 2))
        surface.blit(small.render(str(N - i), True, MUTED),
                     (BX - 18, BY + i * CELL + CELL // 2 - 8))

    # Pieces and arrows. While a move is animating, the moving piece's square and
    # the arrow square are left to draw_move_animation so nothing jumps.
    moving_dest = anim.dest if anim else None
    moving_arrow = anim.arrow if anim else None
    for row in range(N):
        for col in range(N):
            value = game.board.g[row][col]
            cx, cy = square_rect((row, col)).center
            if value == ARROW:
                if anim and (row, col) == moving_arrow:
                    continue
                draw_arrow_mark(surface, cx, cy)
            elif value in (WHITE, BLACK):
                if anim and (row, col) == moving_dest:
                    continue
                if game.phase == SHOOT and (row, col) == game.selected:
                    continue
                draw_piece(surface, cx, cy, value)

    if anim:
        draw_move_animation(surface, anim, now)

    # Selection and movement preview
    if game.selected is not None:
        pygame.draw.rect(surface, SELECT_C, square_rect(game.selected), 4, border_radius=6)
    if game.destination is not None:
        pygame.draw.rect(surface, SELECT_C, square_rect(game.destination), 4, border_radius=6)
        cx, cy = square_rect(game.destination).center
        draw_piece(surface, cx, cy, WHITE)
        pygame.draw.circle(surface, SELECT_C, (cx, cy), 22, 3)

    # Legal targets
    for sq in game.targets():
        cx, cy = square_rect(sq).center
        pygame.draw.circle(surface, DOT_C, (cx, cy), 9 if game.phase == MOVE else 7)
        if game.phase == SHOOT:
            pygame.draw.circle(surface, DOT_C, (cx, cy), 17, 2)

    # Game-over overlay (held back until the last arrow has landed)
    if game.phase == OVER and anim is None:
        surface.blit(tint((10, 12, 18, 150), (CELL * N, CELL * N)), (BX, BY))
        center = (BX + CELL * N // 2, BY + CELL * N // 2)
        title = heading.render(game.message, True, INK)
        surface.blit(title, title.get_rect(center=(center[0], center[1] - 14)))
        hint = normal.render("New game to play again  |  Undo to take back", True, MUTED)
        surface.blit(hint, hint.get_rect(center=(center[0], center[1] + 22)))

    # Side panel
    rrect(surface, PANEL, (PX - 16, BY - 2, 324, CELL * N + 10), 18)
    surface.blit(bold.render("Status", True, MUTED), (PX, 80))
    status = game.message
    if game.phase == AI_TURN:
        status += "." * (pygame.time.get_ticks() // 400 % 4)
    surface.blit(normal.render(status, True, INK), (PX, 100))
    surface.blit(bold.render("Difficulty", True, MUTED), (PX, 134))

    for label, rect in make_buttons().items():
        active = label == game.level
        hovered = rect.collidepoint(mouse)
        if label in DIFFICULTY:
            color = BTN_ON if active else (HOVER if hovered else BTN)
            text_color = (12, 18, 28) if active else INK
        elif label == "New game":
            color, text_color = (14, 165, 233) if hovered else SELECT_C, (12, 18, 28)
        else:
            color, text_color = (HOVER if hovered else BTN), INK
        rrect(surface, color, rect, 21 if label in DIFFICULTY else 24)
        rendered = bold.render(label, True, text_color)
        surface.blit(rendered, rendered.get_rect(center=rect.center))

    surface.blit(bold.render("Last AI move", True, MUTED), (PX, 232))
    if game.last_ai:
        source, dest, arrow = game.last_ai
        surface.blit(normal.render(f"{square_name(source)} -> {square_name(dest)}", True, INK),
                     (PX, 256))
        surface.blit(normal.render(f"Arrow at {square_name(arrow)}", True, INK),
                     (PX, 284))
    else:
        surface.blit(normal.render("-", True, INK), (PX, 256))

    surface.blit(bold.render("Legend", True, MUTED), (PX, 340))
    legend = (
        (AI_FROM, "AI from / to", True),
        (AI_ARROW, "AI arrow", True),
        (SELECT_C, "Selection / legal squares", True),
        (SELECT_C, "Your last move", False),
    )
    for i, (color, label, filled) in enumerate(legend):
        rect = (PX, 372 + i * 30, 22, 22)
        if filled:
            rrect(surface, color, rect, 6)
        else:
            rrect(surface, color, rect, 6, width=2)
        surface.blit(small.render(label, True, INK), (PX + 34, 374 + i * 30))

    surface.blit(small.render("Right click / Esc = go back one step", True, MUTED), (PX, 500))
    surface.blit(small.render("White = you (bottom)   Black = AI", True, MUTED), (PX, 524))
    if USING_STUBS:
        surface.blit(small.render("TEST MODE: random AI", True, (255, 190, 90)), (PX, 550))


def handle_click(game, position, now):
    """Process a panel button first; board clicks are handled only if no button hit."""
    for label, rect in make_buttons().items():
        if rect.collidepoint(position):
            if label in DIFFICULTY:
                game.level = label
            elif label == "New game":
                game.new_game()
            elif label == "Undo":
                game.undo_round()
            return

    # A move that is still animating is presentation only; the board is already
    # updated, so clicks wait until the pieces have landed.
    if game.animating(now):
        return

    bx, by = position[0] - BX, position[1] - BY
    if 0 <= bx < CELL * N and 0 <= by < CELL * N:
        game.click_square((by // CELL, bx // CELL))


def make_fonts():
    def load(size, bold=False):
        try:
            font = pygame.font.SysFont("arial", size, bold=bold)
            if font is not None:
                return font
        except Exception:
            pass
        return pygame.font.Font(None, int(size * 1.2))

    return (load(20), load(18, True), load(15), load(30, True))


async def main_async():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Game of the Amazons")
    fonts = make_fonts()
    game = Game()
    clock = pygame.time.Clock()
    running = True

    while running:
        now = pygame.time.get_ticks()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                game.cancel()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 3:
                    game.cancel()
                elif event.button == 1:
                    handle_click(game, event.pos, now)

        game.poll_ai()
        draw(screen, game, fonts, pygame.mouse.get_pos(), now)
        pygame.display.flip()

        if IS_WEB and game.phase == AI_TURN and game._inline_pending is not None:
            # The "AI is thinking" frame is on screen; let the browser paint it,
            # then run the search on this thread.
            await asyncio.sleep(0)
            game.run_inline_ai()

        clock.tick(60)
        await asyncio.sleep(0)

    pygame.quit()


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()

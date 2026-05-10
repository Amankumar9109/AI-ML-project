import random
import sys

import pygame


CELL_SIZE = 20
GRID_W = 30
GRID_H = 30

WIDTH = GRID_W * CELL_SIZE
HEIGHT = GRID_H * CELL_SIZE

BOARD_BG = (245, 248, 252)
GRID_LINE = (210, 220, 232)

SNAKE_BODY = (255, 80, 80)
SNAKE_HEAD = (235, 30, 30)
SNAKE_OUTLINE = (110, 0, 0)

OBSTACLE_STATIC = (120, 120, 130)
OBSTACLE_MOVING = (80, 80, 90)
OBSTACLE_TIMED = (155, 120, 180)

APPLE_NORMAL = (30, 200, 70)
APPLE_GOLD = (255, 190, 30)
APPLE_FREEZE = (130, 210, 255)

TEXT = (20, 25, 35)

DIR_UP = (0, -1)
DIR_DOWN = (0, 1)
DIR_LEFT = (-1, 0)
DIR_RIGHT = (1, 0)
ALL_DIRS = [DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT]


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def to_px(cell_pos):
    return (cell_pos[0] * CELL_SIZE, cell_pos[1] * CELL_SIZE)


def in_bounds(pos):
    return 0 <= pos[0] < GRID_W and 0 <= pos[1] < GRID_H


def wrap_pos(pos):
    return (pos[0] % GRID_W, pos[1] % GRID_H)


class SnakeGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Snake Game")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Arial", 16)

        self.wrap_walls = False
        self.show_grid = True
        self.highscore_path = "snake_highscore.txt"
        self.highscore = self._load_highscore()

        # Timing / difficulty
        self.base_fps = 8
        self.max_fps = 25
        self.speed_boost_fps = 7
        self.freeze_seconds = 1.4
        self.gold_seconds = 1.8

        self.reset()

    def _load_highscore(self):
        try:
            with open(self.highscore_path, "r", encoding="utf-8") as f:
                raw = f.read().strip()
            return int(raw) if raw else 0
        except (FileNotFoundError, ValueError):
            return 0

    def _save_highscore(self):
        try:
            with open(self.highscore_path, "w", encoding="utf-8") as f:
                f.write(str(self.highscore))
        except OSError:
            # If file write fails, game should still run.
            pass

    def reset(self):
        center = (GRID_W // 2, GRID_H // 2)
        self.snake = [
            (center[0], center[1]),
            (center[0], center[1] - 1),
            (center[0], center[1] - 2),
        ]

        self.dir = DIR_DOWN
        self.pending_dir = self.dir

        self.score = 0
        self.level = 1

        # Obstacles: static blocks + moving blocks + timed (spike-like) blocks
        self.static_obstacles = set()
        self.moving_obstacles = []  # list of {"pos": (x,y), "dir": (dx,dy)}
        self.timed_obstacles = {}  # dict[pos] = expiry_tick

        # Power-ups / effects
        self.apple = None
        self.freeze_ticks = 0
        self.speed_boost_ticks = 0

        # Game loop state
        self.state = "playing"  # playing | paused | game_over
        self.ticks = 0

        self._spawn_initial_world()

    def _spawn_initial_world(self):
        self._spawn_apple()
        self.static_obstacles.clear()
        self.moving_obstacles.clear()
        self.timed_obstacles.clear()
        self._ensure_difficulty_targets(force=True)

    def _effective_fps(self):
        fps = self.base_fps + (self.level - 1)
        if self.speed_boost_ticks > 0:
            fps += self.speed_boost_fps
        return min(self.max_fps, max(1, fps))

    def _ensure_difficulty_targets(self, force=False):
        # Difficulty scaling: add more obstacles as level increases.
        target_static = 3 + (self.level - 1) * 2
        target_moving = min(2 + (self.level - 1), 9)
        target_timed = min((self.level - 1) // 2, 6)

        if force:
            self.static_obstacles.clear()
            self.moving_obstacles.clear()
            self.timed_obstacles.clear()

        # Static obstacles
        self._spawn_static_obstacles(max(0, target_static - len(self.static_obstacles)))

        # Moving obstacles
        self._spawn_moving_obstacles(max(0, target_moving - len(self.moving_obstacles)))

        # Timed obstacles (spikes)
        while len(self.timed_obstacles) < target_timed:
            self._spawn_timed_obstacle()

    def _occupied_cells(self):
        cells = set(self.snake)
        cells |= self.static_obstacles
        cells |= set(self.timed_obstacles.keys())
        for o in self.moving_obstacles:
            cells.add(o["pos"])
        if self.apple and "pos" in self.apple:
            cells.add(self.apple["pos"])
        return cells

    def _empty_cells(self):
        blocked = self._occupied_cells()
        empty = []
        for x in range(GRID_W):
            for y in range(GRID_H):
                p = (x, y)
                if p not in blocked:
                    empty.append(p)
        return empty

    def _spawn_static_obstacles(self, count):
        if count <= 0:
            return
        empty = self._empty_cells()
        if not empty:
            return
        count = min(count, len(empty))
        for p in random.sample(empty, count):
            self.static_obstacles.add(p)

    def _spawn_moving_obstacles(self, count):
        if count <= 0:
            return
        empty = self._empty_cells()
        if not empty:
            return
        count = min(count, len(empty))
        for p in random.sample(empty, count):
            self.moving_obstacles.append({"pos": p, "dir": random.choice(ALL_DIRS)})

    def _spawn_timed_obstacle(self):
        empty = self._empty_cells()
        if not empty:
            return False
        p = random.choice(empty)
        # Timed obstacle lasts longer on lower levels, shorter on higher levels.
        duration_ticks = max(35, 80 - self.level * 5)
        self.timed_obstacles[p] = self.ticks + duration_ticks
        return True

    def _spawn_apple(self):
        empty = self._empty_cells()
        if not empty:
            # Map is full; keep game stable.
            self.apple = {"pos": (0, 0), "type": "normal"}
            return

        # Rarer power-ups as level increases.
        r = random.random()
        freeze_prob = min(0.08 + self.level * 0.008, 0.22)
        gold_prob = min(0.12 + self.level * 0.006, 0.28)

        if r < freeze_prob:
            self.apple = {"pos": random.choice(empty), "type": "freeze"}
        elif r < freeze_prob + gold_prob:
            self.apple = {"pos": random.choice(empty), "type": "gold"}
        else:
            self.apple = {"pos": random.choice(empty), "type": "normal"}

    def _update_timed_obstacles(self):
        # Remove expired timed obstacles.
        if not self.timed_obstacles:
            return
        expired = [p for p, expiry in self.timed_obstacles.items() if expiry <= self.ticks]
        for p in expired:
            del self.timed_obstacles[p]

    def _toggle_pause(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    def _request_restart(self):
        self.reset()

    def _set_dir_from_keys(self):
        keys = pygame.key.get_pressed()
        # Only allow turns when not trying to reverse direction.
        if keys[pygame.K_UP] and self.dir != DIR_DOWN:
            self.dir = DIR_UP
        elif keys[pygame.K_DOWN] and self.dir != DIR_UP:
            self.dir = DIR_DOWN
        elif keys[pygame.K_LEFT] and self.dir != DIR_RIGHT:
            self.dir = DIR_LEFT
        elif keys[pygame.K_RIGHT] and self.dir != DIR_LEFT:
            self.dir = DIR_RIGHT

    def _step_snake(self):
        head = self.snake[0]
        new_head = add(head, self.dir)

        if self.wrap_walls:
            new_head = wrap_pos(new_head)
        else:
            if not in_bounds(new_head):
                self.state = "game_over"
                return

        snake_set = set(self.snake)
        if new_head in snake_set:
            self.state = "game_over"
            return

        # Collide with any obstacle type.
        obstacle_cells = set(self.static_obstacles)
        obstacle_cells |= set(self.timed_obstacles.keys())
        obstacle_cells |= {o["pos"] for o in self.moving_obstacles}
        if new_head in obstacle_cells:
            self.state = "game_over"
            return

        self.snake.insert(0, new_head)

        if self.apple and new_head == self.apple["pos"]:
            self._on_apple_eaten()
            # Do not pop tail when we grow.
        else:
            self.snake.pop()

    def _on_apple_eaten(self):
        t = self.apple.get("type", "normal")
        if t == "gold":
            self.score += 3
            self.speed_boost_ticks = int(self.gold_seconds * self._effective_fps())
        elif t == "freeze":
            self.score += 1
            self.freeze_ticks = int(self.freeze_seconds * self._effective_fps())
        else:
            self.score += 1
        self._spawn_apple()

    def _level_progression(self):
        # Levels increase every 5 points.
        new_level = self.score // 5 + 1
        if new_level > self.level:
            self.level = new_level
            self._ensure_difficulty_targets(force=False)

    def _update_moving_obstacles(self):
        if not self.moving_obstacles:
            return

        snake_cells = set(self.snake)
        static_cells = set(self.static_obstacles)
        timed_cells = set(self.timed_obstacles.keys())

        occupied_after = set()
        moving_positions_now = {o["pos"] for o in self.moving_obstacles}

        for obs in self.moving_obstacles:
            pos = obs["pos"]
            dx, dy = obs["dir"]

            # Try moving; if blocked, bounce (reverse direction) and retry once.
            chosen = pos
            chosen_dir = (dx, dy)

            for _ in range(2):
                candidate = (pos[0] + chosen_dir[0], pos[1] + chosen_dir[1])

                if self.wrap_walls:
                    candidate = wrap_pos(candidate)
                else:
                    if not in_bounds(candidate):
                        chosen_dir = (-chosen_dir[0], -chosen_dir[1])
                        continue

                if candidate in snake_cells or candidate in static_cells or candidate in timed_cells:
                    chosen_dir = (-chosen_dir[0], -chosen_dir[1])
                    continue

                # Prevent collisions with other moving obstacles.
                if candidate in occupied_after:
                    chosen_dir = (-chosen_dir[0], -chosen_dir[1])
                    continue

                # Avoid stepping into a cell occupied by a moving obstacle that hasn't moved yet.
                # (This is a conservative rule; it reduces chaotic overlaps.)
                if candidate in moving_positions_now and candidate != pos:
                    chosen_dir = (-chosen_dir[0], -chosen_dir[1])
                    continue

                chosen = candidate
                break

            obs["pos"] = chosen
            obs["dir"] = chosen_dir
            occupied_after.add(chosen)

        # If any moving obstacle ends up on the snake, snake dies.
        for obs in self.moving_obstacles:
            if obs["pos"] in snake_cells:
                self.state = "game_over"
                return

    def _update_world(self):
        if self.state != "playing":
            return

        self.ticks += 1

        # Timed obstacles keep counting down even while the snake is frozen.
        self._update_timed_obstacles()

        # Periodically add new timed obstacles (spikes appearing).
        if self.level >= 2 and self.ticks % max(100, 150 - self.level * 10) == 0:
            # Spawn 1-2 timed obstacles as level increases.
            for _ in range(1 + (self.level // 5)):
                self._spawn_timed_obstacle()

        # Apply effects and move entities.
        if self.freeze_ticks > 0:
            self.freeze_ticks -= 1
            # Freeze pauses snake + moving obstacles to make dodging possible.
        else:
            self._step_snake()
            if self.state != "playing":
                return
            self._update_moving_obstacles()

        if self.speed_boost_ticks > 0:
            self.speed_boost_ticks -= 1

        if self.state != "playing":
            return

        self._level_progression()
        if self.state == "playing":
            # Extra safety: if something moved into the snake after we checked earlier.
            head = self.snake[0]
            if head in self.static_obstacles or head in self.timed_obstacles or any(o["pos"] == head for o in self.moving_obstacles):
                self.state = "game_over"

        if self.state == "game_over":
            if self.score > self.highscore:
                self.highscore = self.score
                self._save_highscore()

    def _draw_cell(self, pos, color, inset=0):
        x, y = to_px(pos)
        if inset:
            r = pygame.Rect(x + inset, y + inset, CELL_SIZE - 2 * inset, CELL_SIZE - 2 * inset)
            pygame.draw.rect(self.screen, color, r)
        else:
            pygame.draw.rect(self.screen, color, (x, y, CELL_SIZE, CELL_SIZE))

    def draw(self):
        self.screen.fill(BOARD_BG)

        if self.show_grid:
            for x in range(GRID_W + 1):
                px = x * CELL_SIZE
                pygame.draw.line(self.screen, GRID_LINE, (px, 0), (px, HEIGHT), 1)
            for y in range(GRID_H + 1):
                py = y * CELL_SIZE
                pygame.draw.line(self.screen, GRID_LINE, (0, py), (WIDTH, py), 1)

        # Timed obstacles: blink near expiry.
        for p, expiry in self.timed_obstacles.items():
            remaining = expiry - self.ticks
            blink = remaining <= 15
            base = OBSTACLE_TIMED
            color = (base[0], base[1], base[2]) if (not blink or self.ticks % 2 == 0) else (200, 80, 220)
            self._draw_cell(p, color, inset=2)

        # Static obstacles
        for p in self.static_obstacles:
            self._draw_cell(p, OBSTACLE_STATIC)

        # Moving obstacles
        for obs in self.moving_obstacles:
            self._draw_cell(obs["pos"], OBSTACLE_MOVING, inset=1)

        # Apple
        if self.apple:
            apple_color = APPLE_NORMAL
            if self.apple["type"] == "gold":
                apple_color = APPLE_GOLD
            elif self.apple["type"] == "freeze":
                apple_color = APPLE_FREEZE
            self._draw_cell(self.apple["pos"], apple_color, inset=3)

        # Snake
        for i, s in enumerate(self.snake):
            if i == 0:
                self._draw_cell(s, SNAKE_HEAD)
                # Outline gives better visibility even on top of grid lines.
                pygame.draw.rect(self.screen, SNAKE_OUTLINE, (*to_px(s), CELL_SIZE, CELL_SIZE), 2)
            else:
                self._draw_cell(s, SNAKE_BODY)

        # HUD
        status_txt = f"Score: {self.score}   Level: {self.level}   High: {self.highscore}"
        eff = " | PAUSED" if self.state == "paused" else ""
        if self.state == "game_over":
            eff = " | GAME OVER"
        if self.freeze_ticks > 0 and self.state == "playing":
            eff += " | FROZEN"
        if self.speed_boost_ticks > 0 and self.state == "playing":
            eff += " | BOOST"

        text_surface = self.font.render(status_txt + eff, True, TEXT)
        self.screen.blit(text_surface, (8, 6))

        hint = "P: Pause   R: Restart   W: Wrap"
        if self.state == "game_over":
            hint = "Press R to restart"
        elif self.state == "paused":
            hint = "Press P to resume"
        hint_surface = self.font.render(hint, True, TEXT)
        self.screen.blit(hint_surface, (8, 26))

        pygame.display.update()

    def _handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit(0)
                if e.key == pygame.K_p:
                    self._toggle_pause()
                elif e.key == pygame.K_r:
                    self._request_restart()
                elif e.key == pygame.K_w:
                    self.wrap_walls = not self.wrap_walls

    def run(self):
        while True:
            self._handle_events()

            # Keep the frame-rate consistent; entity movement happens once per frame.
            fps = self._effective_fps()
            self.clock.tick(fps)

            if self.state == "playing":
                self._set_dir_from_keys()
            self._update_world()
            self.draw()


if __name__ == "__main__":
    SnakeGame().run()

import os
import math
import random
import sys
import pygame

CELL_SIZE = 20
GRID_W = 30
GRID_H = 30
WIDTH = GRID_W * CELL_SIZE
HEIGHT = GRID_H * CELL_SIZE

BOARD_BG = (245, 248, 252)
GRID_LINE = (210, 220, 232)

SNAKE_BODY = (255, 80, 80)
SNAKE_HEAD = (235, 30, 30)
SNAKE_OUTLINE = (110, 0, 0)

OBSTACLE = (120, 120, 130)
OBSTACLE_DARK = (80, 80, 90)

APPLE_NORMAL = (30, 200, 70)
APPLE_GOLD = (255, 190, 30)
APPLE_FREEZE = (130, 210, 255)
TEXT = (20, 25, 35)

FPS = 60

DIR_UP = (0, -1)
DIR_DOWN = (0, 1)
DIR_LEFT = (-1, 0)
DIR_RIGHT = (1, 0)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def clamp_grid(pos):
    return (max(0, min(GRID_W - 1, pos[0])), max(0, min(GRID_H - 1, pos[1])))


def to_px(cell_pos):
    return (cell_pos[0] * CELL_SIZE, cell_pos[1] * CELL_SIZE)


class SnakeGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Snake Game")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        self.wrap_walls = False
        self.highscore_path = "snake_highscore.txt"

        self.reset()

    def reset(self):
        center = (GRID_W // 2, GRID_H // 2)

        self.snake = [
            (center[0], center[1]),
            (center[0], center[1] - 1),
            (center[0], center[1] - 2),
        ]

        self.dir = DIR_DOWN
        self.pending_dir = self.dir

        self.score = 0
        self.level = 1

        self.obstacles = set()

        # ✅ FIX: apple before obstacles
        self.apple = None
        self.spawn_apple()

        self.spawn_obstacles(3)

        self.state = "playing"

    def _empty_cells(self):
        all_cells = [(x, y) for x in range(GRID_W) for y in range(GRID_H)]
        blocked = set(self.snake) | set(self.obstacles)

        # ✅ SAFE CHECK
        if hasattr(self, "apple") and self.apple:
            blocked.add(self.apple["pos"])

        return [c for c in all_cells if c not in blocked]

    def spawn_obstacles(self, count):
        empty = self._empty_cells()
        while len(self.obstacles) < count and empty:
            c = random.choice(empty)
            self.obstacles.add(c)
            empty.remove(c)

    def spawn_apple(self):
        empty = self._empty_cells()
        if not empty:
            self.apple = {"pos": (0, 0)}
            return
        self.apple = {"pos": random.choice(empty)}

    def move(self):
        head = self.snake[0]
        new_head = add(head, self.dir)

        if not self.wrap_walls:
            if new_head[0] < 0 or new_head[0] >= GRID_W or new_head[1] < 0 or new_head[1] >= GRID_H:
                self.state = "game_over"
                return

        if new_head in self.snake or new_head in self.obstacles:
            self.state = "game_over"
            return

        self.snake.insert(0, new_head)

        if new_head == self.apple["pos"]:
            self.score += 1
            self.spawn_apple()
        else:
            self.snake.pop()

    def handle_input(self):
        keys = pygame.key.get_pressed()

        if keys[pygame.K_UP] and self.dir != DIR_DOWN:
            self.dir = DIR_UP
        elif keys[pygame.K_DOWN] and self.dir != DIR_UP:
            self.dir = DIR_DOWN
        elif keys[pygame.K_LEFT] and self.dir != DIR_RIGHT:
            self.dir = DIR_LEFT
        elif keys[pygame.K_RIGHT] and self.dir != DIR_LEFT:
            self.dir = DIR_RIGHT

    def draw(self):
        self.screen.fill(BOARD_BG)

        # snake
        for s in self.snake:
            pygame.draw.rect(self.screen, SNAKE_BODY, (*to_px(s), CELL_SIZE, CELL_SIZE))

        # apple
        pygame.draw.rect(self.screen, APPLE_NORMAL, (*to_px(self.apple["pos"]), CELL_SIZE, CELL_SIZE))

        # obstacles
        for o in self.obstacles:
            pygame.draw.rect(self.screen, OBSTACLE, (*to_px(o), CELL_SIZE, CELL_SIZE))

        pygame.display.update()

    def run(self):
        while True:
            self.clock.tick(10)

            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

            if self.state == "playing":
                self.handle_input()
                self.move()

            self.draw()


if __name__ == "__main__":
    game = SnakeGame()
    game.run()

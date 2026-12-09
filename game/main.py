"""
A Simple Game - Cat Obby
========================
A cute cat jumps up a floating obstacle course to reach a mail envelope.
Pick it up and a bouquet of flowers pops out!

INSTALL:  pip install pygame
RUN (desktop): python main.py
WEB BUILD:    pygbag web   (see README)

CONTROLS
  Mouse / touch : on-screen joystick (bottom-left), Jump (bottom-right),
                  Pick Up (right side, active near the envelope), Restart (top)
  Keyboard      : A/D or Left/Right = walk,  Space/W/Up = jump,
                  E = pick up,  R = restart,  Enter/Space = start,  Esc = quit
"""

import asyncio
import math
import random
import sys

import pygame

# =====================================================================
# SETTINGS  (edit these to tweak the game)
# =====================================================================
WIDTH, HEIGHT = 800, 600
FPS = 60
TITLE = "A Simple Game"

USE_JOYSTICK = True          # False -> show Left / Right arrow buttons instead

# --- Physics (units: pixels and frames) ---
GRAVITY = 0.6
JUMP_SPEED = -13.0           # more negative = higher jump
MOVE_SPEED = 4.5
MAX_FALL_SPEED = 14.0
COYOTE_FRAMES = 6            # ~0.1 s of "late jump" forgiveness
JUMP_BUFFER_FRAMES = 6       # remembers a jump press for a few frames

# --- Cat ---
CAT_W, CAT_H = 30, 32        # hitbox size
CAT_START = (175, 560)       # (center x, feet y) - left side, on the ground

# --- Pick up ---
PICKUP_DISTANCE = 70         # how close the cat must be to the envelope
ENV_X = 710                  # envelope x position (on the goal platform)

# --- Crumbling platform ---
CRUMBLE_DELAY = 35           # frames of shaking before it falls
CRUMBLE_RESPAWN = 150        # frames until it reappears

# --- Max jump numbers (computed from physics, used to check the level) ---
_EFFECTIVE_JUMP = abs(JUMP_SPEED) - GRAVITY
MAX_JUMP_HEIGHT = _EFFECTIVE_JUMP ** 2 / (2 * GRAVITY)
MAX_JUMP_DISTANCE = MOVE_SPEED * 2 * _EFFECTIVE_JUMP / GRAVITY
SAFE_FACTOR = 0.8            # level gaps should stay within 80% of the max

# --- LEVEL LAYOUT ---
# (x, y, width, height, kind, extra)
#   kind  : "ground", "static", "crumble", "moving", "goal"
#   extra : for "moving" -> (min_x, max_x, speed)
# The list is in path order (start -> goal) so the level checker can verify it.
LEVEL = [
    (0,   560, 230, 40, "ground",  None),
    (270, 510,  90, 18, "static",  None),
    (410, 462,  80, 18, "static",  None),
    (550, 415,  80, 18, "crumble", None),
    (380, 365,  80, 18, "moving",  (380, 520, 1.2)),
    (270, 318,  70, 18, "static",  None),
    (400, 270,  60, 18, "static",  None),
    (520, 222,  60, 18, "static",  None),
    (640, 150, 140, 20, "goal",    None),
]
GOAL_TOP = 150
ENV_BASE_Y = GOAL_TOP - 40   # envelope hovers about 40 px above the goal platform

# --- Colors ---
SKY_TOP = (150, 210, 250)
SKY_BOTTOM = (228, 242, 255)
TEXT_COLOR = (90, 60, 80)
WHITE = (255, 255, 255)
BTN_PINK = (255, 140, 170)
BTN_BLUE = (110, 180, 240)
BTN_ORANGE = (255, 170, 70)
BTN_DISABLED = (190, 190, 200)
PLATFORM_COLORS = {
    "ground":  (150, 210, 150),
    "static":  (170, 225, 205),
    "crumble": (255, 205, 160),
    "moving":  (205, 185, 245),
    "goal":    (255, 215, 130),
}

FLOWER_PINK = (255, 150, 190)
FLOWER_RED = (235, 70, 90)
FLOWER_YELLOW = (255, 220, 80)
FLOWER_PURPLE = (180, 130, 235)
# Flowers in the bouquet: (dx, dy, radius, petal color, center color)
BOUQUET_FLOWERS = [
    (0,   -30, 15, FLOWER_PINK,   FLOWER_YELLOW),
    (-30, -16, 14, FLOWER_RED,    FLOWER_YELLOW),
    (30,  -16, 14, FLOWER_YELLOW, FLOWER_RED),
    (-16,   0, 13, FLOWER_PURPLE, FLOWER_YELLOW),
    (16,    0, 13, FLOWER_PINK,   FLOWER_PURPLE),
    (-43,   2, 11, FLOWER_YELLOW, FLOWER_PINK),
    (43,    2, 11, FLOWER_PURPLE, FLOWER_YELLOW),
]


# =====================================================================
# SMALL HELPERS
# =====================================================================
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def shade(color, amount):
    """Lighten (+) or darken (-) a color."""
    return tuple(int(clamp(c + amount, 0, 255)) for c in color)


def ease_out_back(t):
    """Grows past 1 then settles back: a bouncy pop-in."""
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


_font_cache = {}


def get_font(size):
    if size not in _font_cache:
        # built-in font: works in the browser (system fonts are not available there)
        _font_cache[size] = pygame.font.Font(None, size)
    return _font_cache[size]


def draw_text(surf, text, size, center, color=TEXT_COLOR, shadow=True, alpha=255):
    font = get_font(size)
    img = font.render(text, True, color)
    rect = img.get_rect(center=center)
    if shadow:
        sh = font.render(text, True, (255, 255, 255))
        sh.set_alpha(alpha)
        surf.blit(sh, rect.move(2, 2))
    img.set_alpha(alpha)
    surf.blit(img, rect)


def draw_alpha_circle(surf, color, center, radius, width=0):
    """Draw a semi-transparent circle (color may have an alpha value)."""
    radius = max(1, int(radius))
    s = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(s, color, (radius + 2, radius + 2), radius, width)
    surf.blit(s, (int(center[0]) - radius - 2, int(center[1]) - radius - 2))


def draw_heart(surf, cx, cy, r, color):
    pygame.draw.circle(surf, color, (int(cx - r * 0.5), int(cy - r * 0.35)), int(r * 0.58))
    pygame.draw.circle(surf, color, (int(cx + r * 0.5), int(cy - r * 0.35)), int(r * 0.58))
    pygame.draw.polygon(surf, color, [(cx - r * 1.03, cy - r * 0.1),
                                      (cx + r * 1.03, cy - r * 0.1),
                                      (cx, cy + r)])


def draw_star(surf, cx, cy, size, color):
    """4-point sparkle."""
    pts = [(cx, cy - size), (cx + size * 0.25, cy - size * 0.25),
           (cx + size, cy), (cx + size * 0.25, cy + size * 0.25),
           (cx, cy + size), (cx - size * 0.25, cy + size * 0.25),
           (cx - size, cy), (cx - size * 0.25, cy - size * 0.25)]
    pygame.draw.polygon(surf, color, pts)


def draw_icon(surf, name, center, size, color):
    """Tiny icons drawn with shapes: up / left / right arrows and a mail."""
    cx, cy = center
    if name in ("up", "left", "right"):
        pts = [(0, -size), (size * 0.95, 0), (size * 0.4, 0), (size * 0.4, size),
               (-size * 0.4, size), (-size * 0.4, 0), (-size * 0.95, 0)]
        angle = {"up": 0, "right": math.pi / 2, "left": -math.pi / 2}[name]
        ca, sa = math.cos(angle), math.sin(angle)
        rotated = [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in pts]
        pygame.draw.polygon(surf, color, rotated)
    elif name == "mail":
        r = pygame.Rect(0, 0, size * 2, size * 1.45)
        r.center = (cx, cy)
        pygame.draw.rect(surf, color, r, border_radius=3)
        dark = shade(color, -90) if sum(color) > 600 else WHITE
        pygame.draw.lines(surf, (200, 120, 140), False,
                          [(r.left + 1, r.top + 1), (cx, cy + size * 0.1), (r.right - 1, r.top + 1)], 2)


# =====================================================================
# UI WIDGETS
# =====================================================================
class Button:
    """A rounded button. Use radius = width/2 for a round button."""

    def __init__(self, rect, text="", color=BTN_PINK, icon=None, radius=16, font_size=26):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.color = color
        self.icon = icon
        self.radius = radius
        self.font_size = font_size

    def is_hovered(self, pos):
        return pos is not None and self.rect.collidepoint(pos)

    def is_clicked(self, pos):
        """True if a press at `pos` lands on this button."""
        return self.rect.collidepoint(pos)

    def draw(self, surf, hovered=False, enabled=True, pressed=False,
             scale=1.0, offset=(0, 0)):
        base = self.color if enabled else BTN_DISABLED
        face_color = shade(base, 30) if (hovered and enabled) else base
        shadow_color = shade(base, -50)

        r = self.rect.move(offset)
        if scale != 1.0:
            c = r.center
            r = pygame.Rect(0, 0, int(r.w * scale), int(r.h * scale))
            r.center = c
        depth = 2 if pressed else 6
        face = r.move(0, 4 if pressed else 0)

        pygame.draw.rect(surf, shadow_color, r.move(0, depth), border_radius=self.radius)
        pygame.draw.rect(surf, face_color, face, border_radius=self.radius)
        pygame.draw.rect(surf, shade(face_color, 40), face, width=3, border_radius=self.radius)

        icon_color = WHITE if enabled else (230, 230, 235)
        if self.icon and self.text:
            draw_icon(surf, self.icon, (face.left + 30, face.centery), 11, icon_color)
            draw_text(surf, self.text, self.font_size, (face.centerx + 14, face.centery),
                      WHITE, shadow=False)
        elif self.icon:
            draw_icon(surf, self.icon, face.center, min(face.w, face.h) * 0.27, icon_color)
        else:
            draw_text(surf, self.text, self.font_size, face.center, WHITE, shadow=False)


class Joystick:
    """Virtual joystick. Only the horizontal axis is used (-1 .. 1)."""

    def __init__(self, center, base_radius=62, knob_radius=27):
        self.center = center
        self.base_radius = base_radius
        self.knob_radius = knob_radius
        self.pid = None            # which finger / mouse is holding it
        self.knob = center
        self.value = 0.0

    def grab(self, pid, pos):
        if self.pid is None and math.dist(pos, self.center) <= self.base_radius * 1.5:
            self.pid = pid
            self.move(pid, pos)
            return True
        return False

    def move(self, pid, pos):
        if pid != self.pid:
            return
        dx = pos[0] - self.center[0]
        dy = pos[1] - self.center[1]
        dist = math.hypot(dx, dy)
        if dist > self.base_radius:
            dx, dy = dx / dist * self.base_radius, dy / dist * self.base_radius
        self.knob = (self.center[0] + dx, self.center[1] + dy)
        raw = dx / self.base_radius
        # small dead zone so the cat doesn't creep
        self.value = 0.0 if abs(raw) < 0.15 else (abs(raw) - 0.15) / 0.85 * (1 if raw > 0 else -1)

    def release(self, pid=None):
        if pid is None or pid == self.pid:
            self.pid = None
            self.knob = self.center     # snap back
            self.value = 0.0

    def draw(self, surf):
        draw_alpha_circle(surf, (255, 255, 255, 90), self.center, self.base_radius)
        draw_alpha_circle(surf, (255, 255, 255, 190), self.center, self.base_radius, 3)
        draw_alpha_circle(surf, (255, 130, 165, 215), self.knob, self.knob_radius)
        draw_alpha_circle(surf, (255, 255, 255, 220), self.knob, self.knob_radius, 3)


class DPad:
    """Left / Right buttons (used when USE_JOYSTICK = False)."""

    def __init__(self):
        self.left = Button((25, 495, 80, 80), icon="left", radius=40, color=BTN_BLUE)
        self.right = Button((120, 495, 80, 80), icon="right", radius=40, color=BTN_BLUE)
        self.held = {}              # pid -> "left" / "right"

    def press(self, pid, pos):
        if self.left.is_clicked(pos):
            self.held[pid] = "left"
            return True
        if self.right.is_clicked(pos):
            self.held[pid] = "right"
            return True
        return False

    def release(self, pid=None):
        if pid is None:
            self.held.clear()
        else:
            self.held.pop(pid, None)

    @property
    def axis(self):
        vals = list(self.held.values())
        return (1 if "right" in vals else 0) - (1 if "left" in vals else 0)

    def draw(self, surf, mouse_pos):
        vals = list(self.held.values())
        self.left.draw(surf, self.left.is_hovered(mouse_pos), pressed="left" in vals)
        self.right.draw(surf, self.right.is_hovered(mouse_pos), pressed="right" in vals)


# =====================================================================
# PLATFORMS
# =====================================================================
class Platform:
    """A solid rectangle. Subclasses add moving / crumbling behaviour."""

    def __init__(self, x, y, w, h, kind="static", extra=None):
        self.start_rect = pygame.Rect(x, y, w, h)
        self.rect = self.start_rect.copy()
        self.kind = kind
        self.color = PLATFORM_COLORS.get(kind, PLATFORM_COLORS["static"])
        self.dx = 0                 # how far it moved this frame (carries the cat)

    @property
    def solid(self):
        return True

    def reset(self):
        self.rect = self.start_rect.copy()
        self.dx = 0

    def update(self):
        pass

    def on_stand(self):
        """Called every frame the cat is standing on it."""

    def draw(self, surf, rect=None):
        r = rect or self.rect
        radius = 8
        pygame.draw.rect(surf, self.color, r, border_radius=radius)
        pygame.draw.rect(surf, shade(self.color, -45), (r.x, r.y, r.w, 7),
                         border_top_left_radius=radius, border_top_right_radius=radius)
        pygame.draw.rect(surf, shade(self.color, -25), r, width=2, border_radius=radius)


class MovingPlatform(Platform):
    """Slides left and right between min_x and max_x."""

    def __init__(self, x, y, w, h, kind, extra):
        super().__init__(x, y, w, h, kind)
        self.min_x, self.max_x, self.speed = extra
        self.fx = float(x)
        self.dir = 1

    def reset(self):
        super().reset()
        self.fx = float(self.start_rect.x)
        self.dir = 1

    def update(self):
        old = self.rect.x
        self.fx += self.speed * self.dir
        if self.fx >= self.max_x:
            self.fx, self.dir = self.max_x, -1
        elif self.fx <= self.min_x:
            self.fx, self.dir = self.min_x, 1
        self.rect.x = round(self.fx)
        self.dx = self.rect.x - old


class CrumblingPlatform(Platform):
    """Shakes after being stepped on, falls, then reappears."""

    def __init__(self, x, y, w, h, kind, extra):
        super().__init__(x, y, w, h, kind)
        self.state = "idle"         # idle / shake / fallen
        self.timer = 0
        self.fall_offset = 0

    @property
    def solid(self):
        return self.state != "fallen"

    def reset(self):
        super().reset()
        self.state, self.timer, self.fall_offset = "idle", 0, 0

    def on_stand(self):
        if self.state == "idle":
            self.state = "shake"
            self.timer = CRUMBLE_DELAY

    def update(self):
        if self.state == "shake":
            self.timer -= 1
            if self.timer <= 0:
                self.state, self.timer, self.fall_offset = "fallen", CRUMBLE_RESPAWN, 0
        elif self.state == "fallen":
            self.fall_offset += 7
            self.timer -= 1
            if self.timer <= 0:
                self.state, self.fall_offset = "idle", 0

    def draw(self, surf, rect=None):
        if self.state == "fallen":
            if self.fall_offset < HEIGHT:
                super().draw(surf, self.rect.move(0, self.fall_offset))
            return
        r = self.rect
        if self.state == "shake":
            r = r.move(random.randint(-2, 2), random.randint(-1, 1))
        super().draw(surf, r)
        # little cracks
        for fx in (0.3, 0.65):
            x = r.x + int(r.w * fx)
            pygame.draw.lines(surf, shade(self.color, -70), False,
                              [(x, r.y + 8), (x + 4, r.y + 12), (x - 2, r.y + 16)], 2)


def make_platform(x, y, w, h, kind, extra):
    if kind == "moving":
        return MovingPlatform(x, y, w, h, kind, extra)
    if kind == "crumble":
        return CrumblingPlatform(x, y, w, h, kind, extra)
    return Platform(x, y, w, h, kind, extra)


def check_level():
    """Print a warning if a jump in LEVEL is harder than SAFE_FACTOR allows."""
    ok = True
    spans = []
    for (x, y, w, h, kind, extra) in LEVEL:
        if kind == "moving":
            spans.append(pygame.Rect(extra[0], y, extra[1] - extra[0] + w, h))
        else:
            spans.append(pygame.Rect(x, y, w, h))
    for i in range(1, len(spans)):
        a, b = spans[i - 1], spans[i]
        rise = a.top - b.top
        gap = max(0, b.left - a.right, a.left - b.right)
        if rise > MAX_JUMP_HEIGHT * SAFE_FACTOR or gap > MAX_JUMP_DISTANCE * SAFE_FACTOR:
            print(f"[level warning] jump {i - 1} -> {i}: rise {rise}px, gap {gap}px "
                  f"(limits {MAX_JUMP_HEIGHT * SAFE_FACTOR:.0f} / "
                  f"{MAX_JUMP_DISTANCE * SAFE_FACTOR:.0f})")
            ok = False
    return ok


# =====================================================================
# THE CAT
# =====================================================================
class Cat:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x, self.y = CAT_START      # x = center, y = feet
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.plat = None
        self.coyote = 0
        self.buffer = 0
        self.facing = 1
        self.anim = 0

    @property
    def rect(self):
        return pygame.Rect(round(self.x - CAT_W / 2), round(self.y - CAT_H), CAT_W, CAT_H)

    @property
    def center(self):
        return (self.x, self.y - CAT_H / 2)

    def update(self, platforms, axis, jump_pressed):
        self.anim += 1
        if jump_pressed:
            self.buffer = JUMP_BUFFER_FRAMES
        elif self.buffer > 0:
            self.buffer -= 1

        # --- horizontal movement (+ ride on moving platforms) ---
        carry = self.plat.dx if (self.on_ground and self.plat) else 0
        self.vx = axis * MOVE_SPEED
        if axis > 0.05:
            self.facing = 1
        elif axis < -0.05:
            self.facing = -1
        move = self.vx + carry
        self.x = clamp(self.x + move, CAT_W / 2, WIDTH - CAT_W / 2)

        r = self.rect
        for p in platforms:
            if p.solid and r.colliderect(p.rect):
                if move > 0:
                    self.x = p.rect.left - CAT_W / 2
                elif move < 0:
                    self.x = p.rect.right + CAT_W / 2
                else:
                    self.x = (p.rect.left - CAT_W / 2) if self.x < p.rect.centerx \
                        else (p.rect.right + CAT_W / 2)
                r = self.rect

        # --- jumping (with coyote time and jump buffer) ---
        self.coyote = COYOTE_FRAMES if self.on_ground else max(0, self.coyote - 1)
        if self.buffer > 0 and self.coyote > 0:
            self.vy = JUMP_SPEED
            self.coyote = 0
            self.buffer = 0

        # --- gravity + vertical collision ---
        self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)
        self.y += self.vy
        self.on_ground = False
        self.plat = None
        r = self.rect
        for p in platforms:
            if p.solid and r.colliderect(p.rect):
                if self.vy > 0:                       # landing on top
                    self.y = p.rect.top
                    self.vy = 0
                    self.on_ground = True
                    self.plat = p
                    p.on_stand()
                elif self.vy < 0:                     # bumping head
                    self.y = p.rect.bottom + CAT_H
                    self.vy = 0
                r = self.rect

        # --- fell off the bottom: respawn on the left ---
        if self.y - CAT_H > HEIGHT:
            self.reset()


# =====================================================================
# DRAWING: cat, envelope, bouquet
# =====================================================================
def draw_cat(surf, x, y, facing=1, t=0, walking=False, scale=1.0,
             airborne=False, happy=False):
    """Cartoon cat made of shapes. (x, y) = bottom-center (feet)."""
    s, f = scale, facing

    def P(dx, dy):
        return (x + dx * f * s, y + dy * s)

    fur, dark, light = (245, 175, 95), (212, 132, 58), (255, 228, 190)
    pink, line = (255, 140, 165), (120, 72, 45)
    lw = max(1, int(2 * s))

    # tail (wags)
    wag = math.sin(t * (0.4 if walking else 0.15)) * (4 if walking else 7)
    tail = [P(-14, -12), P(-22, -14), P(-27, -22), P(-26, -33 + wag)]
    pygame.draw.lines(surf, dark, False, tail, max(2, int(6 * s)))
    pygame.draw.circle(surf, dark, tail[-1], max(2, int(3.5 * s)))

    # legs (swing while walking, tuck while jumping)
    swing = math.sin(t * 0.4) * 4 if (walking and not airborne) else 0
    for lx, sign in ((-10, 1), (-4, -1), (8, -1), (14, 1)):
        off = swing * sign
        if airborne:
            off, lift = 2 * sign, 3
        else:
            lift = 0
        cx, cy = P(lx + off, -3 - lift)
        rect = pygame.Rect(0, 0, int(9 * s), int(8 * s))
        rect.center = (int(cx), int(cy))
        pygame.draw.ellipse(surf, fur, rect)
        pygame.draw.ellipse(surf, line, rect, 1)

    # body
    body = pygame.Rect(0, 0, int(38 * s), int(23 * s))
    body.center = tuple(int(v) for v in P(-1, -14))
    pygame.draw.ellipse(surf, fur, body)
    belly = pygame.Rect(0, 0, int(24 * s), int(11 * s))
    belly.center = tuple(int(v) for v in P(0, -9))
    pygame.draw.ellipse(surf, light, belly)
    pygame.draw.ellipse(surf, line, body, lw)
    for sx in (-10, -5, 0):                       # back stripes
        pygame.draw.line(surf, dark, P(sx, -25), P(sx + 1, -20), max(1, int(2 * s)))

    # ears (behind head)
    for ear, inner in (([P(3, -31), P(4, -45), P(12, -34)], [P(5, -33), P(5.5, -41), P(10, -34)]),
                       ([P(10, -34), P(19, -45), P(20, -30)], [P(12, -34), P(18, -41), P(18.5, -32)])):
        pygame.draw.polygon(surf, fur, ear)
        pygame.draw.polygon(surf, line, ear, lw)
        pygame.draw.polygon(surf, pink, inner)

    # head
    hc = tuple(int(v) for v in P(11, -25))
    pygame.draw.circle(surf, fur, hc, int(11.5 * s))
    pygame.draw.circle(surf, line, hc, int(11.5 * s), lw)
    cheek = pygame.Rect(0, 0, int(14 * s), int(8 * s))
    cheek.center = tuple(int(v) for v in P(15, -21))
    pygame.draw.ellipse(surf, light, cheek)

    # eyes (blink every few seconds; happy = ^ ^)
    blink = int(t) % 200 < 7
    for ex in (7, 16):
        ec = P(ex, -27)
        if happy:
            pygame.draw.lines(surf, line, False,
                              [(ec[0] - 3 * s, ec[1] + 1.5 * s), (ec[0], ec[1] - 2 * s),
                               (ec[0] + 3 * s, ec[1] + 1.5 * s)], lw)
        elif blink:
            pygame.draw.line(surf, line, (ec[0] - 2.5 * s, ec[1]), (ec[0] + 2.5 * s, ec[1]), lw)
        else:
            pygame.draw.circle(surf, (40, 30, 30), (int(ec[0]), int(ec[1])), max(1, int(2.6 * s)))
            pygame.draw.circle(surf, WHITE, (int(ec[0] + s * 0.8), int(ec[1] - s * 0.8)), max(1, int(0.9 * s)))

    # nose + whiskers
    nose = P(20, -23)
    pygame.draw.circle(surf, pink, (int(nose[0]), int(nose[1])), max(1, int(2 * s)))
    for wy in (-3, 2):
        pygame.draw.line(surf, line, P(20, -22), P(31, -22 + wy * 1.6), 1)
        pygame.draw.line(surf, line, P(12, -22), P(2, -22 + wy * 1.6), 1)


def draw_envelope(surf, cx, cy, open_t=0.0):
    """Envelope made of shapes. open_t: 0 = closed, 1 = flap fully open."""
    w, h = 58, 40
    body = pygame.Rect(0, 0, w, h)
    body.center = (int(cx), int(cy))
    left, right, top = body.left, body.right, body.top
    apex_y = top + 24 * (1 - 2 * open_t)          # flap tip moves from inside to above
    flap = [(left, top), (right, top), (cx, apex_y)]
    flap_color = (255, 235, 240) if open_t >= 0.5 else (255, 255, 255)

    if open_t >= 0.5:                              # opened flap sits behind the body
        pygame.draw.polygon(surf, flap_color, flap)
        pygame.draw.polygon(surf, (225, 190, 200), flap, 2)
    pygame.draw.rect(surf, WHITE, body, border_radius=4)
    pygame.draw.rect(surf, (225, 190, 200), body, 2, border_radius=4)
    pygame.draw.lines(surf, (230, 205, 212), False,
                      [(left + 2, body.bottom - 2), (cx, cy + 1), (right - 2, body.bottom - 2)], 2)
    if open_t < 0.5:                               # closed flap + heart seal
        pygame.draw.polygon(surf, flap_color, flap)
        pygame.draw.polygon(surf, (225, 190, 200), flap, 2)
        draw_heart(surf, cx, apex_y - 2, 6.5, (230, 55, 85))


def draw_flower(surf, cx, cy, r, petal, center):
    for k in range(5):
        a = k * 2 * math.pi / 5 - math.pi / 2
        pygame.draw.circle(surf, petal, (int(cx + math.cos(a) * r * 0.62),
                                         int(cy + math.sin(a) * r * 0.62)), max(2, int(r * 0.5)))
    pygame.draw.circle(surf, center, (int(cx), int(cy)), max(2, int(r * 0.38)))


def draw_bouquet(surf, cx, cy, scale=1.0):
    """Bouquet of 7 flowers, green stems, wrapping paper and a ribbon bow."""
    s = scale
    if s < 0.03:
        return
    anchor = (cx, cy + 66 * s)
    for dx, dy, r, _, _ in BOUQUET_FLOWERS:                     # stems
        pygame.draw.line(surf, (70, 160, 85), (cx + dx * s, cy + dy * s), anchor, max(2, int(3 * s)))
    pygame.draw.ellipse(surf, (90, 185, 100),                    # a leaf on each side
                        (cx - 36 * s, cy + 12 * s, 22 * s, 10 * s))
    pygame.draw.ellipse(surf, (90, 185, 100),
                        (cx + 14 * s, cy + 12 * s, 22 * s, 10 * s))
    for dx, dy, r, petal, center in BOUQUET_FLOWERS:             # flowers
        draw_flower(surf, cx + dx * s, cy + dy * s, r * s, petal, center)
    paper = [(cx - 30 * s, cy + 24 * s), (cx + 30 * s, cy + 24 * s), anchor]   # paper
    pygame.draw.polygon(surf, (255, 240, 245), paper)
    pygame.draw.polygon(surf, (240, 190, 205), paper, max(1, int(2 * s)))
    bow = (cx, cy + 46 * s)                                      # ribbon bow
    pygame.draw.polygon(surf, (255, 90, 130),
                        [bow, (bow[0] - 18 * s, bow[1] - 9 * s), (bow[0] - 18 * s, bow[1] + 9 * s)])
    pygame.draw.polygon(surf, (255, 90, 130),
                        [bow, (bow[0] + 18 * s, bow[1] - 9 * s), (bow[0] + 18 * s, bow[1] + 9 * s)])
    pygame.draw.circle(surf, (235, 60, 105), (int(bow[0]), int(bow[1])), max(2, int(5 * s)))
    pygame.draw.line(surf, (255, 90, 130), bow, (bow[0] - 8 * s, bow[1] + 18 * s), max(2, int(3 * s)))
    pygame.draw.line(surf, (255, 90, 130), bow, (bow[0] + 8 * s, bow[1] + 18 * s), max(2, int(3 * s)))


# =====================================================================
# THE GAME
# =====================================================================
def make_gradient():
    surf = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        t = y / HEIGHT
        color = tuple(int(SKY_TOP[i] + (SKY_BOTTOM[i] - SKY_TOP[i]) * t) for i in range(3))
        pygame.draw.line(surf, color, (0, y), (WIDTH, y))
    return surf


def draw_cloud(surf, x, y, s):
    c = (255, 255, 255)
    pygame.draw.circle(surf, c, (int(x), int(y)), int(24 * s))
    pygame.draw.circle(surf, c, (int(x + 28 * s), int(y - 12 * s)), int(30 * s))
    pygame.draw.circle(surf, c, (int(x + 60 * s), int(y)), int(24 * s))
    pygame.draw.rect(surf, c, (int(x), int(y - 2 * s), int(60 * s), int(22 * s)), border_radius=int(10 * s))


class Game:
    def __init__(self):
        self.platforms = [make_platform(*d) for d in LEVEL]
        self.cat = Cat()
        self.joystick = Joystick((90, 505))
        self.dpad = DPad()

        self.restart_btn = Button((340, 10, 120, 42), "Restart", BTN_PINK, radius=14, font_size=24)
        self.jump_btn = Button((695, 495, 90, 90), icon="up", color=BTN_BLUE, radius=45)
        self.pick_btn = Button((655, 405, 130, 64), "Pick Up", BTN_ORANGE, icon="mail",
                               radius=18, font_size=24)
        # Title panel (centered) and its Start button
        self.panel_rect = pygame.Rect(0, 0, 480, 340)
        self.panel_rect.center = (WIDTH // 2, HEIGHT // 2)
        self.start_btn = Button((WIDTH // 2 - 85, self.panel_rect.top + 245, 170, 58),
                                "Start", BTN_PINK, radius=20, font_size=32)

        self.bg = make_gradient()
        self.clouds = [[90, 120, 1.1, 0.10], [430, 70, 0.8, 0.07], [620, 250, 1.0, 0.12],
                       [250, 400, 0.9, 0.08], [720, 360, 0.7, 0.09]]
        self.petals, self.sparkles = [], []
        self.t = 0
        self.title_t = 0
        self.jump_pid = None
        self.jump_request = False
        reset_game(self)
        self.state = "title"

    # ---------------- helpers ----------------
    def env_pos(self):
        return (ENV_X, ENV_BASE_Y + math.sin(self.t * 0.06) * 6)

    def near_envelope(self):
        return (not self.picked) and math.dist(self.cat.center, self.env_pos()) <= PICKUP_DISTANCE

    def pickup_active(self):
        return self.state == "playing" and self.near_envelope()

    def pickup(self):
        if self.pickup_active():
            self.state = "reward"
            self.picked = True
            self.reward_t = 0

    def start_game(self):
        reset_game(self)

    def input_axis(self):
        keys = pygame.key.get_pressed()
        kb = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        touch = self.joystick.value if USE_JOYSTICK else self.dpad.axis
        return clamp(kb + touch, -1.0, 1.0)

    # ---------------- pointer input (mouse + touch) ----------------
    def pointer_down(self, pid, pos):
        if self.state == "title":
            if self.title_t > 25 and self.start_btn.is_clicked(pos):
                self.start_game()
            return
        if self.restart_btn.is_clicked(pos):
            reset_game(self)
            return
        if self.state != "playing":
            return
        if self.pickup_active() and self.pick_btn.is_clicked(pos):
            self.pickup()
        elif self.jump_btn.is_clicked(pos):
            self.jump_pid = pid
            self.jump_request = True
        elif USE_JOYSTICK:
            self.joystick.grab(pid, pos)
        else:
            self.dpad.press(pid, pos)

    def pointer_move(self, pid, pos):
        if USE_JOYSTICK:
            self.joystick.move(pid, pos)

    def pointer_up(self, pid):
        self.joystick.release(pid)
        self.dpad.release(pid)
        if self.jump_pid == pid:
            self.jump_pid = None

    def handle_event(self, e):
        finger_down = getattr(pygame, "FINGERDOWN", None)
        finger_up = getattr(pygame, "FINGERUP", None)
        finger_motion = getattr(pygame, "FINGERMOTION", None)
        is_touch_mouse = getattr(e, "touch", False)    # mouse events faked from touch

        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not is_touch_mouse:
            self.pointer_down("mouse", e.pos)
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1 and not is_touch_mouse:
            self.pointer_up("mouse")
        elif e.type == pygame.MOUSEMOTION and not is_touch_mouse:
            self.pointer_move("mouse", e.pos)
        elif finger_down is not None and e.type == finger_down:
            self.pointer_down(("f", e.finger_id), (e.x * WIDTH, e.y * HEIGHT))
        elif finger_motion is not None and e.type == finger_motion:
            self.pointer_move(("f", e.finger_id), (e.x * WIDTH, e.y * HEIGHT))
        elif finger_up is not None and e.type == finger_up:
            self.pointer_up(("f", e.finger_id))
        elif e.type == pygame.KEYDOWN:
            if self.state == "title":
                if e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER) and self.title_t > 25:
                    self.start_game()
                return
            if e.key == pygame.K_r:
                reset_game(self)
            elif self.state == "playing":
                if e.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    self.jump_request = True
                elif e.key == pygame.K_e:
                    self.pickup()

    # ---------------- update ----------------
    def update(self):
        self.t += 1
        for c in self.clouds:
            c[0] += c[3]
            if c[0] > WIDTH + 80:
                c[0] = -120
        for p in self.platforms:
            p.update()

        if self.state == "title":
            self.title_t += 1
            self.cat.anim += 1
            return

        if self.state == "playing":
            self.hint_t += 1
            self.cat.update(self.platforms, self.input_axis(), self.jump_request)
        else:  # reward: the cat hops happily
            self.reward_t += 1
            hop = self.reward_t > 45 and self.reward_t % 55 == 0
            self.cat.update(self.platforms, 0, hop)
            self.update_effects()
        self.jump_request = False

    def update_effects(self):
        # falling petals
        if random.random() < 0.45 and len(self.petals) < 90:
            self.petals.append([random.uniform(0, WIDTH), -10, random.uniform(-0.4, 0.4),
                                random.uniform(1.0, 2.2), random.uniform(0, 6.28),
                                random.uniform(-0.08, 0.08),
                                random.choice([FLOWER_PINK, FLOWER_RED, FLOWER_YELLOW, FLOWER_PURPLE, WHITE]),
                                random.uniform(4, 7)])
        for p in self.petals:
            p[0] += p[2] + math.sin(self.t * 0.05 + p[4]) * 0.6
            p[1] += p[3]
            p[4] += p[5]
        self.petals = [p for p in self.petals if p[1] < HEIGHT + 20]
        # sparkles around the bouquet
        if self.reward_t > 20 and random.random() < 0.6:
            bx, by = self.bouquet_pos()
            a, d = random.uniform(0, 6.28), random.uniform(25, 75)
            self.sparkles.append([bx + math.cos(a) * d, by + math.sin(a) * d - 10, 0, random.randint(30, 50),
                                  random.uniform(3, 7)])
        for s in self.sparkles:
            s[1] -= 0.4
            s[2] += 1
        self.sparkles = [s for s in self.sparkles if s[2] < s[3]]

    def bouquet_scale(self):
        return ease_out_back((self.reward_t - 20) / 45)

    def bouquet_pos(self):
        rise = 30 * ease_out_cubic((self.reward_t - 20) / 60)
        bob = math.sin(self.t * 0.08) * 4 if self.reward_t > 80 else 0
        return (ENV_X, ENV_BASE_Y - 20 - rise + bob)

    # ---------------- draw ----------------
    def draw_world(self, surf):
        surf.blit(self.bg, (0, 0))
        for c in self.clouds:
            draw_cloud(surf, c[0], c[1], c[2])
        for p in self.platforms:
            p.draw(surf)

        # envelope (floating, with shadow / glow / arrow) or the opened one
        ex, ey = self.env_pos()
        if not self.picked:
            shadow_w = 46 + (ey - ENV_BASE_Y) * 1.5
            sh = pygame.Surface((120, 24), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (60, 50, 80, 70),
                                (60 - shadow_w / 2, 6, shadow_w, 12))
            surf.blit(sh, (ENV_X - 60, GOAL_TOP - 14))
            glow = 44 + math.sin(self.t * 0.08) * 5
            draw_alpha_circle(surf, (255, 240, 150, 70), (ex, ey), glow)
            draw_alpha_circle(surf, (255, 240, 150, 60), (ex, ey), glow - 12)
            draw_envelope(surf, ex, ey, 0)
            ay = ey - 46 + abs(math.sin(self.t * 0.12)) * -9        # bouncing arrow
            pygame.draw.polygon(surf, (255, 110, 140), [(ex - 9, ay - 8), (ex + 9, ay - 8), (ex, ay + 4)])
            pygame.draw.polygon(surf, WHITE, [(ex - 9, ay - 8), (ex + 9, ay - 8), (ex, ay + 4)], 2)
        else:
            draw_envelope(surf, ENV_X, ENV_BASE_Y, ease_out_cubic(self.reward_t / 25))
            bx, by = self.bouquet_pos()
            draw_bouquet(surf, bx, by, self.bouquet_scale())

        # cat
        c = self.cat
        walking = c.on_ground and abs(c.vx) > 0.1
        draw_cat(surf, c.x, c.y, c.facing, c.anim, walking, 1.0,
                 airborne=not c.on_ground, happy=(self.state == "reward"))

        # celebration effects
        for x, y, vx, vy, rot, rs, color, size in self.petals:
            pts = []
            for k in range(8):
                a = k * math.pi / 4
                px, py = math.cos(a) * size, math.sin(a) * size * 0.5
                pts.append((x + px * math.cos(rot) - py * math.sin(rot),
                            y + px * math.sin(rot) + py * math.cos(rot)))
            pygame.draw.polygon(surf, color, pts)
        for x, y, age, life, size in self.sparkles:
            k = 1 - age / life
            draw_star(surf, x, y, size * k, (255, 245, 150))

    def draw_ui(self, surf):
        mouse = pygame.mouse.get_pos()
        self.restart_btn.draw(surf, self.restart_btn.is_hovered(mouse))

        if self.state == "playing":
            # on-screen controls
            if USE_JOYSTICK:
                self.joystick.draw(surf)
            else:
                self.dpad.draw(surf, mouse)
            jump_down = self.jump_pid is not None or pygame.key.get_pressed()[pygame.K_SPACE]
            self.jump_btn.draw(surf, self.jump_btn.is_hovered(mouse), pressed=jump_down)

            active = self.pickup_active()
            if active:
                pulse = 1 + math.sin(self.t * 0.2) * 0.06
                self.pick_btn.draw(surf, self.pick_btn.is_hovered(mouse), True, scale=pulse)
            else:
                self.pick_btn.draw(surf, False, enabled=False)

            if self.hint_t < 300:
                alpha = 255 if self.hint_t < 240 else int(255 * (300 - self.hint_t) / 60)
                draw_text(surf, "Jump up the platforms to reach the mail!", 26,
                          (WIDTH // 2, 82), alpha=alpha)
        elif self.state == "reward":
            draw_text(surf, "You got flowers!", 46, (WIDTH // 2, 86), color=(215, 60, 110))
            draw_text(surf, "Press Restart to play again", 22, (WIDTH // 2, 126))

    def draw_title_screen(self, surf):
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((40, 30, 70, 110))
        surf.blit(dim, (0, 0))

        # draw the panel on its own surface, then scale it for the pop-in
        pw, ph = self.panel_rect.size
        panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pygame.draw.rect(panel, (255, 248, 240), (0, 0, pw, ph), border_radius=32)
        pygame.draw.rect(panel, (255, 170, 195), (0, 0, pw, ph), width=8, border_radius=32)
        for i in range(6):                                    # little decorative dots
            pygame.draw.circle(panel, shade((255, 200, 215), -i * 4), (40 + i * 80, 28), 6)
        draw_cat(panel, pw // 2, 140, 1, self.t, False, 1.9)
        draw_text(panel, "A Simple Game", 52, (pw // 2, 182), color=(200, 70, 110))
        mouse = pygame.mouse.get_pos()
        pulse = 1 + math.sin(self.t * 0.12) * 0.05
        self.start_btn.draw(panel, self.start_btn.is_hovered(mouse), scale=pulse,
                            offset=(-self.panel_rect.x, -self.panel_rect.y))

        k = max(0.05, ease_out_back(self.title_t / 28))
        scaled = pygame.transform.smoothscale(panel, (max(1, int(pw * k)), max(1, int(ph * k))))
        surf.blit(scaled, scaled.get_rect(center=self.panel_rect.center))

    def draw(self, surf):
        self.draw_world(surf)
        if self.state == "title":
            self.draw_title_screen(surf)
        else:
            self.draw_ui(surf)


def reset_game(g):
    """Put everything back at the start and begin playing."""
    g.cat.reset()
    for p in g.platforms:
        p.reset()
    g.joystick.release()
    g.dpad.release()
    g.jump_pid = None
    g.jump_request = False
    g.picked = False
    g.reward_t = 0
    g.hint_t = 0
    g.petals.clear()
    g.sparkles.clear()
    g.state = "playing"


async def main():
    pygame.init()
    pygame.display.set_caption(TITLE)
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()
    check_level()
    game = Game()

    while True:
        for event in pygame.event.get():
            game.handle_event(event)
        game.update()
        game.draw(screen)
        pygame.display.flip()
        await asyncio.sleep(0)      # REQUIRED for the browser: lets the page breathe
        clock.tick(FPS)


asyncio.run(main())

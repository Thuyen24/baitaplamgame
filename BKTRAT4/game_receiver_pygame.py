import argparse
import json
import math
import os
import queue
import random
import socket
import threading
import time
from typing import Any, Dict, Optional

import numpy as np
import pygame

# Vạch biên dưới: súng / người chơi chỉ trượt trái–phải theo hàng này.
GROUND_LINE_Y_FRAC = 0.8

# Vàng cần để mở khóa Man 2 / Man 3 (trừ một lần từ kho).
GOLD_COST_UNLOCK_MAP2 = 500
GOLD_COST_UNLOCK_MAP3 = 2000

PROGRESS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "save_progress.json")

# Thời lượng màn (giây). Màn 2: 3 phút; màn 3: 4 phút 30 giây.
STAGE_DURATION_MAP1_S = 90.0
STAGE_DURATION_MAP2_S = 180.0
STAGE_DURATION_MAP3_S = 240.0
BOSS_SPAWN_MAP1_S = 30.0
# Boss giữa/khúc sau màn để kịp spawn quái thường (tỉ lệ gần ~40–50% thời màn).
BOSS_SPAWN_MAP2_S = 80.0
BOSS_SPAWN_MAP3_S = 105.0
ZOMBIE_EASY_PHASE_S = 20.0  # Đoạn đầu zombie chậm hơn (trước khi boss ra)
# Khoảng spawn ngắn hơn → nhiều zombie thường hơn (map 2–3, trước khi boss còn sống).
SPAWN_GAP_MULT_MAP2 = 0.52
SPAWN_GAP_MULT_MAP3 = 0.46


def stage_duration_s(map_id: int) -> float:
    if map_id <= 1:
        return STAGE_DURATION_MAP1_S
    if map_id == 2:
        return STAGE_DURATION_MAP2_S
    return STAGE_DURATION_MAP3_S


def boss_spawn_at_s(map_id: int) -> float:
    if map_id <= 1:
        return BOSS_SPAWN_MAP1_S
    if map_id == 2:
        return BOSS_SPAWN_MAP2_S
    return BOSS_SPAWN_MAP3_S

ZOMBIE_HP_NORMAL = 10
BOSS_HP_MIN = 100
BOSS_HP_MAX = 150

# Cảnh báo khi zombie gần (pixel, tâm–tâm).
ZOMBIE_WARN_DIST = 200.0
ZOMBIE_DANGER_DIST = 120.0

# Ngắm: mượt hơn + hút nhẹ về đầu zombie khi tâm gần (dễ “ghim đầu”).
AIM_SMOOTH_K = 0.68
AIM_ASSIST_RADIUS = 165.0
AIM_ASSIST_STRENGTH = 0.68
# Sát thương khi trúng vùng đầu (hitbox nhỏ phía trên thân).
HEADSHOT_DAMAGE_MULT = 2.0

# Boss: “nhỏ dịch” — đã giảm tốc / bước để dễ hơn (nerf).
BOSS_INCH_INTERVAL_S = 0.21
BOSS_INCH_STEP_MIN = 12.0
BOSS_INCH_STEP_MAX = 28.0
BOSS_INCH_SIDE_FRAC = 0.14
ZOMBIE_BITE_DAMAGE = 10
BOSS_CONTACT_DAMAGE = 17


def boss_interval_for_map(map_id: int) -> float:
    """Return boss step interval per map. Higher = slower."""
    map_id = max(1, min(3, map_id))
    if map_id == 3:
        return 0.35  # Boss 3: slower (increased from 0.21)
    else:
        return 0.21  # Boss 1, 2: normal speed


# UDP WRIST: cổ tay x (0–1) → vị trí ngang trên vạch (sender chỉ 1 tay); mượt để bớt rung.
WRIST_MARGIN_PX = 10
WRIST_FOLLOW_K = 0.58
WRIST_NORM_SMOOTH_K = 0.45
# Legacy: UDP STRAFE (-1..1) = vận tốc trượt (sender cũ).
STRAFE_SMOOTH_K = 0.58
STRAFE_GAIN = 1.22


def load_progress() -> Dict[str, Any]:
    d = {
        "gold": 0, "map2_unlocked": False, "map3_unlocked": False,
        "shop": {
            "unlocked_colors": ["default"], "eq_color": "default",
            "unlocked_types": ["default"], "eq_type": "default",
            "unlocked_barrels": ["default"], "eq_barrel": "default"
        }
    }
    try:
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        d["gold"] = max(0, int(raw.get("gold", 0)))
        d["map2_unlocked"] = bool(raw.get("map2_unlocked", False))
        d["map3_unlocked"] = bool(raw.get("map3_unlocked", False))
        if "shop" in raw:
            s_raw = raw["shop"]
            d["shop"]["unlocked_colors"] = s_raw.get("unlocked_colors", ["default"])
            d["shop"]["eq_color"] = s_raw.get("eq_color", "default")
            d["shop"]["unlocked_types"] = s_raw.get("unlocked_types", ["default"])
            d["shop"]["eq_type"] = s_raw.get("eq_type", "default")
            d["shop"]["unlocked_barrels"] = s_raw.get("unlocked_barrels", ["default"])
            d["shop"]["eq_barrel"] = s_raw.get("eq_barrel", "default")
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass
    return d


def save_progress(data: Dict[str, Any]) -> None:
    try:
        out = {
            "gold": max(0, int(data.get("gold", 0))),
            "map2_unlocked": bool(data.get("map2_unlocked", False)),
            "map3_unlocked": bool(data.get("map3_unlocked", False)),
            "shop": data.get("shop", {
                "unlocked_colors": ["default"], "eq_color": "default",
                "unlocked_types": ["default"], "eq_type": "default",
                "unlocked_barrels": ["default"], "eq_barrel": "default"
            })
        }
        with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def weapon_config(stage: int, shop: dict = None):
    """Màn 1: lục 30 viên | Màn 2: tảng 25 viên (3 hạt/lần) | Màn 3: liên thanh 150 viên."""
    if shop is None: shop = {}
    stage = max(1, min(3, stage))
    eq_b = shop.get("eq_barrel", "default")
    if stage == 1:
        cfg = {"name": "Súng lục (30 viên)", "mag": 30, "reload_s": 1.15, "fire_cd": 0.52, "pellets": 1, "spread_deg": 0.0, "bullet_speed": 620.0, "bullet_r": 4, "damage": 10}
        if eq_b == "bar1":
            cfg["damage"] += 5
            cfg["name"] += " [Chiến Thuật]"
        elif eq_b == "bar1_pro":
            cfg["damage"] += 12
            cfg["name"] += " [Hủy Diệt]"
        return cfg
    if stage == 2:
        cfg = {"name": "Súng tảng (25 viên)", "mag": 25, "reload_s": 1.65, "fire_cd": 0.62, "pellets": 3, "spread_deg": 7.0, "bullet_speed": 780.0, "bullet_r": 4, "damage": 10}
        if eq_b == "bar2":
            cfg["pellets"] += 1
            cfg["name"] += " [Bạo Chúa]"
        elif eq_b == "bar2_pro":
            cfg["pellets"] += 2
            cfg["name"] += " [Huyết Nguyệt]"
        return cfg
    
    cfg = {"name": "Liên thanh (150 viên)", "mag": 150, "reload_s": 2.0, "fire_cd": 0.085, "pellets": 1, "spread_deg": 2.2, "bullet_speed": 1050.0, "bullet_r": 3, "damage": 8}
    if eq_b == "bar3":
        cfg["reload_s"] *= 0.6
        cfg["name"] += " [Vàng]"
    elif eq_b == "bar3_pro":
        cfg["reload_s"] *= 0.3
        cfg["name"] += " [Bạc]"
    return cfg


def boss_hp_for_map(map_id: int):
    """Return boss HP range for each map."""
    map_id = max(1, min(3, map_id))
    if map_id == 1:
        return 100, 150  # Map 1: 100-150 HP
    elif map_id == 2:
        return 400, 400  # Map 2: 200 HP fixed
    else:  # map_id == 3
        return 600, 600  # Map 3: 300 HP fixed


class Player:
    def __init__(self, x, y, width=42, height=60, shop=None):
        self.x = x
        self.y = y
        self.w = width
        self.h = height
        self.speed = 480.0
        self.shop = shop if shop else {}

        self.stage = 1
        cfg = weapon_config(self.stage, self.shop)
        self.mag_size = cfg["mag"]
        self.ammo = self.mag_size
        self.reload_duration = cfg["reload_s"]
        self.reloading = False
        self.reload_end_t = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)

    def apply_stage(self, stage: int):
        stage = max(1, min(3, stage))
        if stage == self.stage:
            return
        self.stage = stage
        cfg = weapon_config(stage, self.shop)
        self.mag_size = cfg["mag"]
        self.reload_duration = cfg["reload_s"]
        self.ammo = self.mag_size
        self.reloading = False

    def start_reload(self, now):
        if self.reloading:
            return
        if self.ammo == self.mag_size:
            return
        self.reloading = True
        self.reload_end_t = now + self.reload_duration

    def update_reload(self, now):
        if self.reloading and now >= self.reload_end_t:
            self.reloading = False
            self.ammo = self.mag_size


class Bullet:
    def __init__(self, x, y, vx, vy, radius=4, color=(255, 230, 120), damage=10, is_glow=False):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.r = radius
        self.color = color
        self.damage = int(damage)
        self.alive = True
        self.is_glow = is_glow

    def update(self, dt, w, h):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < -80 or self.x > w + 80 or self.y < -80 or self.y > h + 120:
            self.alive = False

    def draw(self, screen):
        cx, cy = int(self.x), int(self.y)
        if self.is_glow:
            pygame.draw.circle(screen, (min(255, self.color[0]+80), min(255, self.color[1]+80), min(255, self.color[2]+80)), (cx, cy), self.r + 4)
        pygame.draw.circle(screen, self.color, (cx, cy), self.r)


class GoldDrop:
    """Đồng vàng rơi khi zombie chết; chạm đất rồi tự bay về góc phải trên để cộng điểm."""

    def __init__(self, x: float, y: float, value: int):
        self.x = float(x)
        self.y = float(y)
        self.vx = random.uniform(-110.0, 110.0)
        self.vy = random.uniform(-160.0, -55.0)
        self.value = max(1, int(value))
        self.r = random.randint(5, 8)
        self.alive = True
        self.collecting = False

    def update(
        self,
        dt: float,
        ground_y: float,
        screen_w: int,
        screen_h: int,
        vault_x: float,
        vault_y: float,
    ) -> int:
        """Trả về điểm cộng khi đã bay tới kho; 0 nếu chưa."""
        if self.collecting:
            dx = vault_x - self.x
            dy = vault_y - self.y
            dist = math.hypot(dx, dy)
            if dist < 22.0:
                self.alive = False
                return self.value
            spd = 620.0
            self.x += (dx / dist) * spd * dt
            self.y += (dy / dist) * spd * dt
            self.x = max(4.0, min(self.x, float(screen_w - 4)))
            self.y = max(4.0, min(self.y, float(screen_h - 4)))
            return 0
        self.x += self.vx * dt
        self.vy += 720.0 * dt
        self.y += self.vy * dt
        if self.y + self.r >= ground_y:
            self.y = float(ground_y - self.r)
            self.vy = 0.0
            self.vx = 0.0
            self.collecting = True
        self.x = max(self.r, min(self.x, float(screen_w - self.r)))
        return 0

    def rect(self) -> pygame.Rect:
        d = self.r * 2
        return pygame.Rect(int(self.x - self.r), int(self.y - self.r), d, d)

    def draw(self, screen):
        cx, cy = int(self.x), int(self.y)
        pygame.draw.circle(screen, (255, 210, 55), (cx, cy), self.r)
        pygame.draw.circle(screen, (255, 245, 160), (cx - self.r // 3, cy - self.r // 3), max(2, self.r // 3))
        pygame.draw.circle(screen, (200, 140, 20), (cx, cy), self.r, 1)


def aim_assist_toward_heads(
    ax: float,
    ay: float,
    zombies,
    assist_radius: float,
    strength: float,
) -> tuple[float, float]:
    """Kéo nhẹ tâm ngắm về điểm đầu zombie gần nhất trong bán kính."""
    best_d = assist_radius
    tx, ty = ax, ay
    for z in zombies:
        if not z.alive:
            continue
        hx, hy = z.head_center()
        d = math.hypot(hx - ax, hy - ay)
        if d < best_d:
            best_d = d
            tx, ty = hx, hy
    if best_d >= assist_radius:
        return ax, ay
    return ax + (tx - ax) * strength, ay + (ty - ay) * strength


def spawn_gold_for_kill(z: "Zombie", gold_drops: list) -> None:
    if z.is_boss:
        n = random.randint(18, 30)
        for _ in range(n):
            ox = z.x + z.w * 0.5 + random.uniform(-28.0, 28.0)
            oy = z.y + z.h * 0.14 + random.uniform(-10.0, 18.0)
            gold_drops.append(GoldDrop(ox, oy, random.randint(6, 14)))
    else:
        n = random.randint(4, 9)
        for _ in range(n):
            ox = z.x + z.w * 0.5 + random.uniform(-16.0, 16.0)
            oy = z.y + z.h * 0.18 + random.uniform(-8.0, 14.0)
            gold_drops.append(GoldDrop(ox, oy, random.randint(5, 15)))


class Zombie:
    sprite = None  # Fallback single sprite
    sprites = []  # List of multiple zombie sprites
    boss_sprites = {}  # Dict of boss sprites per map: {1: sprite, 2: sprite, 3: sprite}

    def __init__(self, x, y, speed, hp=None, is_boss=False, map_id: int = 1):
        self.x = x
        self.y = y
        self.is_boss = is_boss
        self.map_id = max(1, min(3, int(map_id)))
        if is_boss:
            self.w = 72
            self.h = 88
        else:
            self.w = 34
            self.h = 50
        self.speed = speed
        if hp is None:
            if is_boss:
                # Get boss HP based on map
                hp_min, hp_max = boss_hp_for_map(map_id)
                hp = random.randint(hp_min, hp_max)
            else:
                hp = ZOMBIE_HP_NORMAL
        self.hp = int(hp)
        self.max_hp = max(1, self.hp)
        self.alive = True
        self._boss_step_t = 0.0
        # Randomly pick a sprite variant for this zombie
        if self.is_boss:
            # Use boss sprite for this map if available
            self.sprite_variant = Zombie.boss_sprites.get(self.map_id)
        else:
            self.sprite_variant = random.choice(Zombie.sprites) if Zombie.sprites else Zombie.sprite

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)

    def head_rect(self) -> pygame.Rect:
        """Vùng đầu (trên sprite) — dùng cho headshot & aim-assist."""
        if self.is_boss:
            hh = max(18, int(self.h * 0.34))
            w2 = int(self.w * 0.62)
        else:
            hh = max(12, int(self.h * 0.34))
            w2 = int(self.w * 0.68)
        x0 = int(self.x + (self.w - w2) * 0.5)
        return pygame.Rect(x0, int(self.y), w2, hh)

    def head_center(self) -> tuple[float, float]:
        hr = self.head_rect()
        return float(hr.centerx), float(hr.centery)

    def update(self, dt, player_x, player_cy, screen_w: int, screen_h: int):
        zcx = self.x + self.w * 0.5
        zcy = self.y + self.h * 0.5

        if self.is_boss:
            # Mỗi nhịp: một bước ngắn về phía người chơi + chút lệch ngang.
            # Boss 3 moves slower than Boss 1/2
            interval = boss_interval_for_map(self.map_id)
            self._boss_step_t += dt
            max_steps = 6
            while self._boss_step_t >= interval and max_steps > 0:
                max_steps -= 1
                self._boss_step_t -= BOSS_INCH_INTERVAL_S
                zcx = self.x + self.w * 0.5
                zcy = self.y + self.h * 0.5
                dx = float(player_x) - zcx
                dy = float(player_cy) - zcy
                dist = math.hypot(dx, dy)
                if dist < 6.0:
                    break
                nx, ny = dx / (dist + 1e-6), dy / (dist + 1e-6)
                spd_k = max(0.62, min(0.92, float(self.speed) / 42.0))
                step = random.uniform(BOSS_INCH_STEP_MIN, BOSS_INCH_STEP_MAX) * spd_k * 0.88
                step = min(step, max(0.0, dist - 4.0))
                if step <= 0.5:
                    break
                px, py = -ny, nx
                side = random.uniform(-1.0, 1.0) * BOSS_INCH_SIDE_FRAC * step
                self.x += nx * step + px * side
                self.y += ny * step + py * side
            self.x = max(0.0, min(self.x, float(screen_w - self.w)))
            self.y = max(-120.0, min(self.y, float(screen_h - self.h + 40)))
            return

        # Zombie thường: rơi từ trên; lệch ngang về người chơi.
        self.y += self.speed * dt
        zcx = self.x + self.w * 0.5
        zcy = self.y + self.h * 0.5
        err_x = player_x - zcx
        lat = 0.55
        max_step = self.speed * lat * dt
        row_pull = 1.0
        if zcy > player_cy - 70:
            row_pull = 2.35
        lat_k = 2.8 * row_pull
        cap = max_step * row_pull
        self.x += max(-cap, min(cap, err_x * lat_k * dt))
        self.x = max(0.0, min(self.x, float(screen_w - self.w)))
        if self.y > screen_h + 200:
            if abs(zcx - player_x) > screen_w * 0.42:
                self.alive = False
        if self.y > screen_h + 380:
            self.alive = False

    def _draw_hp_bar(self, screen):
        ratio = max(0.0, min(1.0, self.hp / float(self.max_hp)))
        bx, by = int(self.x), int(self.y) - 7
        bw, bh = self.w, 5
        pygame.draw.rect(screen, (28, 28, 32), (bx - 1, by - 1, bw + 2, bh + 2), border_radius=2)
        pygame.draw.rect(screen, (45, 45, 50), (bx, by, bw, bh), border_radius=1)
        fill_w = max(0, int(bw * ratio))
        if self.is_boss:
            col = (230, 70, 70) if self.map_id == 1 else (200, 90, 230) if self.map_id == 2 else (90, 200, 255)
        else:
            col = (90, 200, 110) if self.map_id == 1 else (160, 100, 200) if self.map_id == 2 else (100, 180, 220)
        if fill_w > 0:
            pygame.draw.rect(screen, col, (bx, by, fill_w, bh), border_radius=1)

    def draw(self, screen):
        self._draw_hp_bar(screen)
        body = self.rect
        mid = self.map_id

        # Try to show sprite first (both boss and zombie)
        if self.sprite_variant is not None:
            screen.blit(self.sprite_variant, self.rect.topleft)
            return

        # Fallback: draw as rectangles if no sprite available
        if self.is_boss:
            if mid == 1:
                pygame.draw.rect(screen, (140, 40, 40), body, border_radius=12)
                pygame.draw.rect(screen, (220, 80, 80), body, width=3, border_radius=12)
                eye_y = body.y + 22
                pygame.draw.circle(screen, (255, 240, 120), (body.x + 18, eye_y), 5)
                pygame.draw.circle(screen, (255, 240, 120), (body.x + body.w - 18, eye_y), 5)
            elif mid == 2:
                pygame.draw.rect(screen, (90, 35, 110), body, border_radius=12)
                pygame.draw.rect(screen, (200, 120, 240), body, width=4, border_radius=12)
                pygame.draw.polygon(
                    screen,
                    (160, 70, 200),
                    [
                        (body.x + body.w // 2, body.y - 8),
                        (body.x + body.w // 2 - 14, body.y + 12),
                        (body.x + body.w // 2 + 14, body.y + 12),
                    ],
                )
                eye_y = body.y + 24
                pygame.draw.circle(screen, (255, 220, 100), (body.x + 20, eye_y), 6)
                pygame.draw.circle(screen, (255, 220, 100), (body.x + body.w - 20, eye_y), 6)
                pygame.draw.circle(screen, (40, 20, 30), (body.x + 20, eye_y), 2)
                pygame.draw.circle(screen, (40, 20, 30), (body.x + body.w - 20, eye_y), 2)
            else:
                pygame.draw.rect(screen, (35, 55, 95), body, border_radius=10)
                pygame.draw.rect(screen, (70, 180, 255), body, width=4, border_radius=10)
                for ox in (16, body.w - 16):
                    pygame.draw.rect(
                        screen,
                        (50, 90, 140),
                        (body.x + ox - 10, body.y + 18, 20, 36),
                        border_radius=4,
                    )
                eye_y = body.y + 22
                pygame.draw.circle(screen, (255, 60, 60), (body.x + 20, eye_y), 5)
                pygame.draw.circle(screen, (255, 60, 60), (body.x + body.w - 20, eye_y), 5)
            return

        # Fallback: draw zombie as rectangle (if no sprite)
        if mid == 2:
            pygame.draw.rect(screen, (110, 55, 135), body, border_radius=8)
            pygame.draw.rect(screen, (180, 100, 210), body, width=2, border_radius=8)
            eye_y = body.y + 14
            pygame.draw.circle(screen, (255, 240, 255), (body.x + 10, eye_y), 3)
            pygame.draw.circle(screen, (255, 240, 255), (body.x + body.w - 10, eye_y), 3)
            pygame.draw.circle(screen, (60, 30, 80), (body.x + 10, eye_y), 1)
            pygame.draw.circle(screen, (60, 30, 80), (body.x + body.w - 10, eye_y), 1)
            pygame.draw.rect(screen, (70, 35, 95), (body.x + 8, body.y + 28, 18, 7), border_radius=2)
        else:  # mid == 1 or mid == 3
            if mid == 1:
                pygame.draw.rect(screen, (90, 190, 90), body, border_radius=8)
                eye_y = body.y + 14
                pygame.draw.circle(screen, (15, 15, 15), (body.x + 10, eye_y), 3)
                pygame.draw.circle(screen, (15, 15, 15), (body.x + body.w - 10, eye_y), 3)
                pygame.draw.rect(screen, (30, 130, 30), (body.x + 9, body.y + 28, 16, 6), border_radius=2)
            else:  # mid == 3
                pygame.draw.rect(screen, (75, 95, 115), body, border_radius=7)
                pygame.draw.rect(screen, (120, 160, 185), body, width=2, border_radius=7)
                eye_y = body.y + 13
                pygame.draw.circle(screen, (255, 200, 80), (body.x + 9, eye_y), 3)
                pygame.draw.circle(screen, (255, 200, 80), (body.x + body.w - 9, eye_y), 3)
                pygame.draw.rect(screen, (55, 70, 88), (body.x + 8, body.y + 27, 18, 8), border_radius=2)


def try_parse_cmd(s: str):
    s = s.strip()
    if not s:
        return None
    parts = s.split()
    cmd = parts[0].upper()
    if cmd == "AIM" and len(parts) >= 3:
        try:
            x = max(0.0, min(1.0, float(parts[1])))
            y = max(0.0, min(1.0, float(parts[2])))
            return "AIM", x, y
        except ValueError:
            return None
    conf = None
    if len(parts) >= 2:
        try:
            conf = float(parts[1])
        except ValueError:
            conf = None
    if cmd == "WRIST" and len(parts) >= 2:
        try:
            x = max(0.0, min(1.0, float(parts[1])))
            return "WRIST", x
        except ValueError:
            return None
    if cmd == "STRAFE" and len(parts) >= 2:
        try:
            v = max(-1.0, min(1.0, float(parts[1])))
            return "STRAFE", v
        except ValueError:
            return None
    if cmd in ("FIRE", "RELOAD"):
        return cmd, conf
    return None


def zombie_speed_for_stage_time(stage_t: float, weapon_level: int, stage_duration: float) -> float:
    """Phút đầu chậm; sau đó tăng dần tới cuối màn. weapon_level nhẹ nhàng tăng áp lực."""
    stage_t = max(0.0, min(stage_duration, stage_t))
    lvl = 1.0 + (weapon_level - 1) * 0.1
    if stage_t < ZOMBIE_EASY_PHASE_S:
        u = stage_t / max(1e-6, ZOMBIE_EASY_PHASE_S)
        lo, hi = 18.0, 28.0
        s = lo + (hi - lo) * u
    else:
        u = (stage_t - ZOMBIE_EASY_PHASE_S) / max(1e-6, stage_duration - ZOMBIE_EASY_PHASE_S)
        lo, hi = 28.0, 50.0
        s = lo + (hi - lo) * u
    return max(12.0, (s + random.uniform(-1.5, 2.5)) * lvl)


def spawn_gap_for_stage_time(stage_t: float, weapon_level: int, stage_duration: float, map_id: int) -> float:
    stage_t = max(0.0, min(stage_duration, stage_t))
    rush = 1.0 - (weapon_level - 1) * 0.06
    if stage_t < ZOMBIE_EASY_PHASE_S:
        u = stage_t / max(1e-6, ZOMBIE_EASY_PHASE_S)
        gap = (1.75 - u * 0.45) * rush
    else:
        u = (stage_t - ZOMBIE_EASY_PHASE_S) / max(1e-6, stage_duration - ZOMBIE_EASY_PHASE_S)
        gap = (1.3 - u * 0.72) * rush
    if map_id == 2:
        gap *= SPAWN_GAP_MULT_MAP2
    elif map_id == 3:
        gap *= SPAWN_GAP_MULT_MAP3
    return gap


def spawn_zombie(w, h, stage_t: float, weapon_level: int, map_id: int = 1):
    margin = 40
    zw = 34
    mk = 1.2 if map_id >= 2 else 1.0
    dur = stage_duration_s(map_id)
    speed = zombie_speed_for_stage_time(stage_t, weapon_level, dur) * mk
    x = random.uniform(margin, max(margin + 1.0, w - zw - margin))
    return Zombie(x, -margin, speed, hp=ZOMBIE_HP_NORMAL, is_boss=False, map_id=map_id)


def spawn_boss(w, stage_t: float, weapon_level: int, map_id: int = 1):
    margin = 40
    mk = 1.12 if map_id >= 2 else 1.0
    dur = stage_duration_s(map_id)
    spd = zombie_speed_for_stage_time(stage_t, weapon_level, dur) * 0.72 * mk
    x = w * 0.5 - 36
    x = max(20.0, min(x, w - 72 - 20))
    return Zombie(x, -margin - 20, spd, hp=None, is_boss=True, map_id=map_id)


def reset_game(w, h, map_id: int = 1, shop: dict = None):
    ground_y = int(h * GROUND_LINE_Y_FRAC)
    player_y = min(ground_y + 14, h - 50)
    player = Player((w - 42) / 2.0, float(player_y), shop=shop)
    if map_id == 1:
        player.apply_stage(1)
    elif map_id == 2:
        player.apply_stage(2)
    else:
        player.apply_stage(3)
    bullets = []
    zombies = []
    hp = 100
    score = 0
    level = 1
    spawn_timer = -1.5
    invuln_t = 0.0
    last_fire_t = 0.0
    boss_spawned = False
    gold_drops = []
    return player, bullets, zombies, hp, score, level, spawn_timer, invuln_t, last_fire_t, boss_spawned, gold_drops


def unpack_play_session(args_w: int, args_h: int, map_id: int, shop: dict = None):
    """Khởi tạo trạng thái khi vào chơi từ trang chủ / chơi lại."""
    t0 = time.time()
    player, bullets, zombies, hp, score, level, spawn_timer, invuln_t, last_fire_t, boss_spawned, gold_drops = reset_game(
        args_w, args_h, map_id, shop
    )
    ax, ay = args_w * 0.5, args_h * 0.5
    return (
        player,
        bullets,
        zombies,
        hp,
        score,
        level,
        spawn_timer,
        invuln_t,
        last_fire_t,
        boss_spawned,
        gold_drops,
        ax,
        ay,
        ax,
        ay,
        t0,
        t0,
        0.0,
        False,
    )  # start_t, stage_start_t, bite_flash_until, boss_was_alive


def shoot(player, bullets, aim_x, aim_y, gun_anchor=20.0, muzzle_extra=34.0):
    cfg = weapon_config(player.stage)
    origin_x = player.x + player.w / 2
    origin_y = player.y + player.h / 2
    dx = aim_x - origin_x
    dy = aim_y - origin_y
    n = (dx * dx + dy * dy) ** 0.5
    if n < 1e-3:
        # Mặc định bắn lên (trước mặt), không ép sang phải — cho phép ngắm mọi hướng kể cả sau lưng.
        dx, dy, n = 0.0, -1.0, 1.0
    ux, uy = dx / n, dy / n
    speed = cfg["bullet_speed"]
    pellets = int(cfg["pellets"])
    spread = float(cfg["spread_deg"])
    br = int(cfg["bullet_r"])
    dmg = int(cfg.get("damage", 10))
    eq_c = player.shop.get("eq_color", "default")
    if eq_c == "blue":
        colors_override = [(50, 150, 255), (100, 200, 255), (0, 120, 255)]
    elif eq_c == "red":
        colors_override = [(255, 50, 50), (255, 120, 120), (200, 0, 0)]
    elif eq_c == "purple":
        colors_override = [(180, 50, 255), (220, 100, 255), (140, 0, 200)]
    elif eq_c == "green":
        colors_override = [(0, 255, 80), (100, 255, 150), (0, 200, 50)]
    elif eq_c == "white":
        colors_override = [(255, 255, 255), (240, 240, 255), (255, 255, 240)]
    else:
        colors_override = None

    if colors_override:
        colors = colors_override
    else:
        if player.stage == 1:
            colors = [(255, 230, 120)]
        elif player.stage == 2:
            colors = [(180, 90, 240), (220, 140, 255), (140, 60, 200)]
        else:
            colors = [(120, 220, 255)]

    eq_t = player.shop.get("eq_type", "default")
    if eq_t == "large":
        br = int(br * 1.6)
    elif eq_t == "glow":
        br = int(br * 1.2)
    elif eq_t == "giant":
        br = int(br * 2.5)
        dmg = int(dmg * 2.5) # Giant bullets are crazy powerful
    elif eq_t == "pierce":
        speed = speed * 1.5 # Xuyên thấu is fast and deadly
        dmg = int(dmg * 2.0)

    def rot_vec(deg):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        rx = ux * c - uy * s
        ry = ux * s + uy * c
        rn = max(1e-6, (rx * rx + ry * ry) ** 0.5)
        return rx / rn, ry / rn

    if pellets <= 1:
        angles = [0.0]
    else:
        step = spread / max(1, pellets - 1)
        angles = [-spread / 2.0 + i * step for i in range(pellets)]

    is_glow = (eq_t == "glow")
    for i, ang in enumerate(angles):
        rx, ry = rot_vec(ang)
        vx = rx * speed
        vy = ry * speed
        spawn_x = origin_x + ux * (gun_anchor + muzzle_extra)
        spawn_y = origin_y + uy * (gun_anchor + muzzle_extra)
        col = colors[i % len(colors)]
        bullets.append(Bullet(spawn_x, spawn_y, vx, vy, radius=br, color=col, damage=dmg, is_glow=is_glow))

    # Mỗi lần kích hoạt bắn trừ 1 viên trong băng (kể cả loạt 3 đạn).
    player.ammo = max(0, player.ammo - 1)


def try_shoot(player, bullets, aim_x, aim_y, now, last_fire_t, gun_anchor, muzzle_extra, on_shoot=None):
    if player.reloading or player.ammo <= 0:
        return last_fire_t
    cfg = weapon_config(player.stage)
    if now - last_fire_t < cfg["fire_cd"]:
        return last_fire_t
    shoot(player, bullets, aim_x, aim_y, gun_anchor, muzzle_extra)
    if on_shoot is not None:
        on_shoot()
    return now


def draw_gradient_background(screen, w, h):
    top = (18, 21, 38)
    bottom = (10, 12, 20)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top[0] * (1 - t) + bottom[0] * t)
        g = int(top[1] * (1 - t) + bottom[1] * t)
        b = int(top[2] * (1 - t) + bottom[2] * t)
        pygame.draw.line(screen, (r, g, b), (0, y), (w, y))


def try_load_background(w, h):
    for p in ("assets/background.png", "assets/background.jpg", "background.png", "background.jpg"):
        try:
            img = pygame.image.load(p).convert()
            return pygame.transform.smoothscale(img, (w, h))
        except pygame.error:
            continue
        except FileNotFoundError:
            continue
    return None


def remove_flat_background(surface, tolerance=22):
    """
    Remove a flat light background by keying colors close to corner samples.
    Works for provided sprites with near-white/gray solid backgrounds.
    """
    surf = surface.convert_alpha()
    w, h = surf.get_size()
    corners = [
        surf.get_at((0, 0)),
        surf.get_at((w - 1, 0)),
        surf.get_at((0, h - 1)),
        surf.get_at((w - 1, h - 1)),
    ]

    def close_to_any_corner(c):
        for k in corners:
            if abs(c.r - k.r) <= tolerance and abs(c.g - k.g) <= tolerance and abs(c.b - k.b) <= tolerance:
                return True
        return False

    for y in range(h):
        for x in range(w):
            c = surf.get_at((x, y))
            if close_to_any_corner(c):
                surf.set_at((x, y), pygame.Color(c.r, c.g, c.b, 0))
    return surf


def try_load_boss_sprites(w, h):
    """Load boss sprites for each map from assets folder."""
    boss_dict = {}
    
    # Map boss files: 1 -> Boss1.png, 2 -> boos2.png, 3 -> boss3.png
    boss_files = {
        1: ["assets/Boss1.png", "assets/boss1.png"],
        2: ["assets/boos2.png", "assets/boss2.png"],
        3: ["assets/boss3.png"],
    }
    
    for map_id, file_paths in boss_files.items():
        for p in file_paths:
            try:
                img = pygame.image.load(p)
                # Scale boss larger than regular zombies
                target_h = max(88, int(h * 0.15))  # Boss is taller
                target_w = int(target_h * (img.get_width() / max(1, img.get_height())))
                scaled = pygame.transform.scale(img, (target_w, target_h))
                try:
                    scaled = scaled.convert_alpha()
                except:
                    pass
                boss_dict[map_id] = scaled
                print(f"✓ Loaded boss sprite for Map {map_id}: {p}")
                break
            except Exception as e:
                print(f"Warning: Could not load {p}: {e}")
                continue
    
    return boss_dict if boss_dict else {}


def try_load_zombie_sprites(w, h):
    """Load all zombie sprite variants from assets folder."""
    import glob
    
    sprite_list = []
    
    # Look for all zombie images in assets folder
    asset_dir = "assets"
    if os.path.isdir(asset_dir):
        # Sort to get consistent order
        zombie_files = sorted(glob.glob(os.path.join(asset_dir, "zombie*.png"))) + sorted(glob.glob(os.path.join(asset_dir, "zombie*.jpg")))
        for p in zombie_files:
            try:
                img = pygame.image.load(p)
                target_h = max(52, int(h * 0.11))
                target_w = int(target_h * (img.get_width() / max(1, img.get_height())))
                # Scale without convert_alpha - don't process yet
                scaled = pygame.transform.scale(img, (target_w, target_h))
                # Store raw scaled surface
                sprite_list.append(scaled)
                print(f"✓ Loaded zombie sprite: {p}")
            except Exception as e:
                print(f"Warning: Could not load {p}: {e}")
                continue
    
    # Post-process sprites after display is set up
    if sprite_list:
        processed = []
        for sprite in sprite_list:
            try:
                processed.append(remove_flat_background(sprite, tolerance=24))
            except:
                processed.append(sprite)
        return processed
    
    return sprite_list if sprite_list else None


def min_dist_player_to_zombies(player, zombies) -> float:
    pcx = player.rect.centerx
    pcy = player.rect.centery
    best = float("inf")
    for z in zombies:
        if not z.alive:
            continue
        zx = z.x + z.w * 0.5
        zy = z.y + z.h * 0.5
        best = min(best, math.hypot(zx - pcx, zy - pcy))
    return best


def try_load_gun_sprite(h):
    for p in ("assets/gun.png", "assets/gun.jpg", "gun.png", "gun.jpg"):
        try:
            img = pygame.image.load(p).convert_alpha()
            target_w = max(70, int(h * 0.22))
            target_h = int(target_w * (img.get_height() / max(1, img.get_width())))
            scaled = pygame.transform.smoothscale(img, (target_w, target_h))
            return remove_flat_background(scaled, tolerance=26)
        except pygame.error:
            continue
        except FileNotFoundError:
            continue
    return None


# Nền gradient khi không có ảnh — mỗi màn một tông màu.
MAP_SKY_COLORS = {
    1: ((18, 21, 38), (10, 12, 20)),
    2: ((55, 28, 72), (28, 14, 42)),
    3: ((15, 38, 52), (6, 12, 22)),
}


def make_gradient_surface(w: int, h: int, top_rgb: tuple, bottom_rgb: tuple) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    t0, b0 = top_rgb, bottom_rgb
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(t0[0] * (1 - t) + b0[0] * t)
        g = int(t0[1] * (1 - t) + b0[1] * t)
        b = int(t0[2] * (1 - t) + b0[2] * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (w, y))
    return surf


def try_load_background_for_map(w: int, h: int, map_id: int):
    paths = []
    if map_id == 1:
        paths += ["assets/background.png", "assets/background.jpg", "background.png", "background.jpg"]
    paths += [
        f"assets/hinhmap{map_id}.png",
        f"assets/hinhmap{map_id}.jpg",
        f"hinhmap{map_id}.png",
        f"assets/bg_map{map_id}.png",
        f"assets/bg_map{map_id}.jpg",
        f"assets/background_map{map_id}.png",
        f"assets/background_map{map_id}.jpg",
    ]
    for p in paths:
        try:
            img = pygame.image.load(p).convert()
            return pygame.transform.smoothscale(img, (w, h))
        except (pygame.error, FileNotFoundError):
            continue
    return None


def map_hud_theme(map_id: int) -> Dict[str, Any]:
    """Màu HUD / viền / tâm ngắm theo màn."""
    map_id = max(1, min(3, map_id))
    if map_id == 1:
        return {
            "panel": (10, 12, 22, 168),
            "panel_border": (60, 70, 100),
            "hud_accent": (210, 235, 255),
            "hud_muted": (192, 204, 224),
            "cross_inner": (255, 255, 255),
            "cross_ring": (255, 88, 88),
            "cross_tick": (255, 140, 130),
            "vault_outer": (55, 48, 28),
            "vault_mid": (230, 190, 55),
            "pip_border": (40, 48, 70),
            "ground_line": (55, 62, 78),
            "title": "MAN 1 — RUNG XANH",
        }
    if map_id == 2:
        return {
            "panel": (32, 14, 42, 175),
            "panel_border": (140, 80, 170),
            "hud_accent": (240, 200, 255),
            "hud_muted": (210, 180, 235),
            "cross_inner": (255, 220, 255),
            "cross_ring": (200, 100, 255),
            "cross_tick": (220, 160, 255),
            "vault_outer": (90, 50, 110),
            "vault_mid": (220, 150, 255),
            "pip_border": (120, 60, 150),
            "ground_line": (90, 50, 110),
            "title": "MAN 2 — DEM TIM",
        }
    return {
        "panel": (8, 22, 35, 175),
        "panel_border": (50, 140, 190),
        "hud_accent": (180, 235, 255),
        "hud_muted": (160, 200, 225),
        "cross_inner": (200, 245, 255),
        "cross_ring": (80, 200, 255),
        "cross_tick": (120, 220, 255),
        "vault_outer": (30, 70, 100),
        "vault_mid": (100, 200, 255),
        "pip_border": (40, 100, 130),
        "ground_line": (45, 95, 120),
        "title": "MAN 3 — BANG GIA",
    }


def _synth_tone(freq: float, ms: int, vol: float = 0.22) -> Optional[pygame.mixer.Sound]:
    try:
        sr = 22050
        n = max(2, int(sr * ms / 1000))
        t = np.arange(n, dtype=np.float64) / sr
        env = np.linspace(0.15, 1.0, n) * np.linspace(1.0, 0.02, n)
        w = (np.sin(2 * np.pi * freq * t) * env * 32767 * vol).astype(np.int16)
        stereo = np.column_stack((w, w))
        return pygame.sndarray.make_sound(stereo)
    except Exception:
        return None


def _synth_revolver_shot() -> Optional[pygame.mixer.Sound]:
    """Revolver/pistol shot - classic movie gun sound: quick pop + decay"""
    try:
        sr = 22050
        ms = 85
        n = int(sr * ms / 1000)
        t = np.arange(n, dtype=np.float64) / sr
        
        # Main tone: classic gun "pop" (lower frequency)
        freq1 = 380.0
        env1 = np.exp(-8 * t)  # Fast exponential decay (realistic pop)
        
        # Secondary tone: slightly higher for "crack" sound
        freq2 = 620.0
        env2 = np.exp(-12 * t)
        
        # Combine both
        w = (
            np.sin(2 * np.pi * freq1 * t) * env1 * 0.6 +
            np.sin(2 * np.pi * freq2 * t) * env2 * 0.4
        )
        w = (w * 32767 * 0.28).astype(np.int16)
        stereo = np.column_stack((w, w))
        return pygame.sndarray.make_sound(stereo)
    except Exception:
        return None


def _synth_shotgun_blast() -> Optional[pygame.mixer.Sound]:
    """Shotgun blast - deeper, wider, with pellet spread sound"""
    try:
        sr = 22050
        ms = 120
        n = int(sr * ms / 1000)
        t = np.arange(n, dtype=np.float64) / sr
        
        # Deep bass (main blast)
        freq_bass = 180.0
        env_bass = np.exp(-6 * t)  # Slower decay
        
        # Mid tone (body of the shot)
        freq_mid = 450.0
        env_mid = np.exp(-8 * t)
        
        # High frequency crackle (spread/pellets)
        freq_high = 980.0
        env_high = np.exp(-14 * t)
        
        w = (
            np.sin(2 * np.pi * freq_bass * t) * env_bass * 0.5 +
            np.sin(2 * np.pi * freq_mid * t) * env_mid * 0.35 +
            np.sin(2 * np.pi * freq_high * t) * env_high * 0.2
        )
        w = (w * 32767 * 0.30).astype(np.int16)
        stereo = np.column_stack((w, w))
        return pygame.sndarray.make_sound(stereo)
    except Exception:
        return None


def _synth_machinegun_burst() -> Optional[pygame.mixer.Sound]:
    """Machine gun rapid fire - sharp, staccato, machine-like"""
    try:
        sr = 22050
        ms = 45
        n = int(sr * ms / 1000)
        t = np.arange(n, dtype=np.float64) / sr
        
        # Sharp, bright tone (machine gun click)
        freq = 850.0
        env = np.exp(-15 * t)  # Very fast decay
        
        # Add some harmonic distortion for "mechanical" sound
        w = (
            np.sin(2 * np.pi * freq * t) * env * 0.6 +
            np.sin(4 * np.pi * freq * t) * env * 0.2
        )
        w = (w * 32767 * 0.26).astype(np.int16)
        stereo = np.column_stack((w, w))
        return pygame.sndarray.make_sound(stereo)
    except Exception:
        return None


def _load_or_tone(path: str, freq: float, ms: int) -> Optional[pygame.mixer.Sound]:
    if os.path.isfile(path):
        try:
            return pygame.mixer.Sound(path)
        except Exception:
            pass
    return _synth_tone(freq, ms, 0.22)


class SfxBank:
    """Âm thanh: ưu tiên file trong assets/sfx/; không có thì dùng beep sinh sẵn."""

    def __init__(self):
        self.ok = False
        self.shoot: list[Optional[pygame.mixer.Sound]] = [None, None, None]
        self.boss: list[Optional[pygame.mixer.Sound]] = [None, None, None]
        self.hurt: Optional[pygame.mixer.Sound] = None
        self.gold: Optional[pygame.mixer.Sound] = None
        self.reload: Optional[pygame.mixer.Sound] = None
        try:
            pygame.mixer.init(22050, -16, 2, 512)
            self.ok = True
        except pygame.error:
            return
        
        # Try to load sounds from assets/sounds/ folder first
        sounds_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "sounds")
        
        # Map 1 - Revolver: Try to load "sung lục.mp3" or similar
        self.shoot[0] = self._load_sound_file(sounds_dir, "sung lục") or self._load_sound_file(sounds_dir, "súng lục") or _synth_revolver_shot()
        # Reload sound: Try to load "nạp đạn súng lục.mp3"
        self.reload = self._load_sound_file(sounds_dir, "nạp") or self._load_sound_file(sounds_dir, "nạp đạn") or _load_or_tone(os.path.join(sounds_dir, "reload.wav"), 480, 85)
        
        # Map 2 - Shotgun: Load "shotgun.mp3"
        self.shoot[1] = self._load_sound_file(sounds_dir, "shotgun") or _synth_shotgun_blast()
        # Map 3 - Machine Gun: Load "sungman3.mp3"
        self.shoot[2] = self._load_sound_file(sounds_dir, "sungman3") or self._load_sound_file(sounds_dir, "man3") or _synth_machinegun_burst()
        
        # Boss and other sounds - fallback to synthesized
        self.boss[0] = _load_or_tone(os.path.join(sounds_dir, "boss1.wav"), 110, 250)
        self.boss[1] = _load_or_tone(os.path.join(sounds_dir, "boss2.wav"), 95, 280)
        self.boss[2] = _load_or_tone(os.path.join(sounds_dir, "boss3.wav"), 75, 300)
        self.hurt = _load_or_tone(os.path.join(sounds_dir, "hurt.wav"), 180, 130)
        self.gold = _load_or_tone(os.path.join(sounds_dir, "gold.wav"), 1400, 80)
    
    def _load_sound_file(self, sounds_dir, filename_prefix):
        """Try to load audio file with flexible naming (supports .mp3, .wav, .ogg, etc)."""
        if not os.path.isdir(sounds_dir):
            return None
        
        # Get all files in sounds directory
        try:
            files = os.listdir(sounds_dir)
        except:
            return None
        
        # Try multiple extensions for exact prefix match
        for ext in ['.mp3', '.wav', '.ogg', '.flac']:
            filepath = os.path.join(sounds_dir, f"{filename_prefix}{ext}")
            if os.path.isfile(filepath):
                try:
                    sound = pygame.mixer.Sound(filepath)
                    print(f"✓ Loaded sound: {filepath}")
                    return sound
                except pygame.error as e:
                    print(f"Warning: Could not load {filepath}: {e}")
        
        # If exact match not found, try substring matching
        for file in files:
            if filename_prefix.lower() in file.lower():
                filepath = os.path.join(sounds_dir, file)
                try:
                    sound = pygame.mixer.Sound(filepath)
                    print(f"✓ Loaded sound (fuzzy match): {filepath}")
                    return sound
                except pygame.error as e:
                    print(f"Warning: Could not load {filepath}: {e}")
        
        return None

    def play_shoot(self, map_id: int) -> None:
        if not self.ok:
            return
        i = max(0, min(2, int(map_id) - 1))
        s = self.shoot[i]
        if s:
            # Set volume per map: Map 1/2 = 1.0, Map 3 = 0.6 (nhỏ hơn)
            volume = 0.6 if map_id == 3 else 1.0
            s.set_volume(volume)
            s.play()
            #print(f"DEBUG: Playing shoot sound for map {map_id} with volume {volume}")

    def play_boss(self, map_id: int) -> None:
        if not self.ok:
            return
        i = max(0, min(2, int(map_id) - 1))
        s = self.boss[i]
        if s:
            s.play()

    def play_hurt(self) -> None:
        if self.ok and self.hurt:
            self.hurt.play()

    def play_gold(self) -> None:
        if self.ok and self.gold:
            self.gold.play()

    def play_reload(self) -> None:
        if self.ok and self.reload:
            self.reload.set_volume(1.0)
            self.reload.play()
            #print("DEBUG: Playing reload sound")


def _drain_cmd_strings(sock, cmd_queue: Optional[queue.Queue], max_n: int):
    out = []
    if cmd_queue is not None:
        for _ in range(max_n):
            try:
                out.append(cmd_queue.get_nowait())
            except queue.Empty:
                break
        return out
    if sock is None:
        return out
    for _ in range(max_n):
        try:
            data, _addr = sock.recvfrom(1024)
        except BlockingIOError:
            break
        out.append(data.decode("utf-8", errors="ignore"))
    return out


def run_game(
    args,
    *,
    cmd_queue: Optional[queue.Queue] = None,
    camera_options: Optional[Dict[str, Any]] = None,
    preview_dict=None,
    stop_event: Optional[threading.Event] = None,
    window_title: str = "Z-Hand Survival (demo) - UDP Receiver",
    pip_size=(320, 180),
    show_pip: bool = True,
    show_menu: bool = False,
):
    if camera_options is not None and cmd_queue is not None:
        raise ValueError("Dùng camera_options hoặc cmd_queue, không truyền cả hai.")

    sock = None
    if camera_options is not None:
        cmd_queue = queue.Queue()
    elif cmd_queue is None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", args.port))
        sock.setblocking(False)

    pygame.init()
    if not getattr(args, "windowed", False):
        try:
            # (0, 0) = pygame tự dùng độ phân giải native của màn hình → fullscreen thực sự
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN | pygame.DOUBLEBUF)
        except Exception as e:
            print(f"Warning: Fullscreen failed, fallback windowed 1280x720: {e}")
            screen = pygame.display.set_mode((1280, 720))
        # Cập nhật args.w/h từ kích thước màn hình thực tế
        args.w, args.h = screen.get_size()
        print(f"✓ Fullscreen mode: {args.w}x{args.h}")
    else:
        screen = pygame.display.set_mode((args.w, args.h))
    pygame.display.set_caption(window_title)
    clock = pygame.time.Clock()

    if camera_options is not None:
        import traceback

        def _hand_worker():
            from gesture_sender import hand_tracker_loop

            q = cmd_queue

            def sink(msg: str):
                q.put(msg)

            try:
                hand_tracker_loop(
                    sink,
                    stop_event=stop_event,
                    cam=int(camera_options.get("cam", 0)),
                    show_window=False,
                    preview_dict=preview_dict,
                    preview_size=tuple(camera_options.get("preview_size", (440, 248))),
                    cooldown_fire_ms=int(camera_options.get("cooldown_fire_ms", 85)),
                    cooldown_reload_ms=int(camera_options.get("cooldown_reload_ms", 700)),
                    smooth_k=int(camera_options.get("smooth_k", 7)),
                    aim_send_ms=int(camera_options.get("aim_send_ms", 33)),
                    allow_fist_shoot=bool(camera_options.get("allow_fist_shoot", False)),
                    swap_hands=bool(camera_options.get("swap_hands", False)),
                )
            except Exception:
                traceback.print_exc()
                print("[camera] Luồng tay đã dừng do lỗi ở trên — kiểm tra webcam / MediaPipe.")

        threading.Thread(target=_hand_worker, daemon=True).start()
    
    # Font setup — ưu tiên font hỗ trợ Unicode/tiếng Việt trên Windows
    def get_vn_font(size: int, bold: bool = False) -> pygame.font.Font:
        """Tìm font hỗ trợ tiếng Việt theo thứ tự ưu tiên."""
        candidates = ["segoeui", "arial", "tahoma", "verdana", "freesans", "dejavusans"]
        for name in candidates:
            try:
                f = pygame.font.SysFont(name, size, bold=bold)
                # Kiểm tra render thử ký tự có dấu
                f.render("ÀÁÂÃÈÉàáâãèé", True, (255,255,255))
                return f
            except Exception:
                continue
        return pygame.font.Font(None, size)  # fallback cuối cùng

    font       = get_vn_font(20)
    big_font   = get_vn_font(42, bold=True)
    small_font = get_vn_font(16)
    pip_font   = get_vn_font(13, bold=True)   # font nhãn camera PIP
    pip_label_font = get_vn_font(15, bold=True)
    bg_cache: Dict[tuple, pygame.Surface] = {}
    sfx = SfxBank()
    # Load all zombie sprite variants
    zombie_sprites = try_load_zombie_sprites(args.w, args.h)
    if zombie_sprites:
        Zombie.sprites = zombie_sprites
        Zombie.sprite = zombie_sprites[0]  # Fallback
        print(f"✓ Loaded {len(zombie_sprites)} zombie sprite variants")
    else:
        print("Warning: No zombie sprites found, will draw as rectangles")
    
    # Load boss sprites for each map
    boss_sprites = try_load_boss_sprites(args.w, args.h)
    if boss_sprites:
        Zombie.boss_sprites = boss_sprites
        print(f"✓ Loaded {len(boss_sprites)} boss sprites")
    else:
        print("Warning: No boss sprites found, will draw as rectangles")
    gun_sprite = try_load_gun_sprite(args.h)
    gun_anchor = 20.0
    muzzle_extra = (gun_sprite.get_width() * 0.45) if gun_sprite is not None else 34.0

    progress = load_progress()
    wallet_gold = progress["gold"]
    map2_unlocked = progress["map2_unlocked"]
    map3_unlocked = progress["map3_unlocked"]
    
    # Initialize music manager
    from music_manager import init_music, play_music_for_map, play_intro_music
    music_mgr = init_music()
    play_intro_music()
    
    # Show menu if requested
    selected_stage = None
    if show_menu:
        from menu_ui import show_menu as show_menu_ui
        selected_stage = show_menu_ui(
            screen, 
            current_gold=wallet_gold,
            map2_unlocked=map2_unlocked,
            map3_unlocked=map3_unlocked
        )
        if selected_stage == -1:  # Exit
            return
        if selected_stage is not None:
            play_map_id = selected_stage

    game_state = "play" if (show_menu and selected_stage is not None) else "hub"
    play_map_id = play_map_id if show_menu else 1
    hub_hint = ""
    hub_hint_until = 0.0
    last_cmd = "NONE"
    last_cmd_t = 0.0
    game_over = False

    if game_state == "play":
        (
            player, bullets, zombies, hp, score, level, spawn_timer,
            invuln_t, last_fire_t, boss_spawned, gold_drops, aim_x, aim_y,
            smoothed_aim_x, smoothed_aim_y, start_t, stage_start_t,
            bite_flash_until, boss_was_alive,
        ) = unpack_play_session(args.w, args.h, play_map_id, progress.get("shop"))
        play_music_for_map(play_map_id)
    else:
        player = None
        bullets = []
        zombies = []
        hp = 100
        score = 0
        level = 1
        spawn_timer = 0.0
        invuln_t = 0.0
        last_fire_t = 0.0
        boss_spawned = False
        gold_drops = []
        aim_x = args.w * 0.5
        aim_y = args.h * 0.5
        smoothed_aim_x = aim_x
        smoothed_aim_y = aim_y
        start_t = time.time()
        stage_start_t = start_t
        bite_flash_until = 0.0
        boss_was_alive = False
    hand_strafe_target = 0.0
    hand_strafe_smooth = 0.0
    wrist_norm_target = 0.5
    wrist_norm_smooth = 0.5
    wrist_active = False

    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        dt = min(dt, 0.1)  # Prevent teleportation bugs on lag spikes / entering level
        now = time.time()

        if game_state == "hub":
            play_intro_music()
            progress = load_progress()
            from menu_ui import show_menu as show_menu_ui
            selected_stage = show_menu_ui(
                screen, 
                current_gold=progress["gold"],
                map2_unlocked=progress["map2_unlocked"],
                map3_unlocked=progress["map3_unlocked"]
            )
            if selected_stage == -1:
                running = False
            elif selected_stage is not None:
                play_map_id = selected_stage
                progress = load_progress() # Reload in case shop updated gold
                (
                    player, bullets, zombies, hp, score, level, spawn_timer,
                    invuln_t, last_fire_t, boss_spawned, gold_drops, aim_x, aim_y,
                    smoothed_aim_x, smoothed_aim_y, start_t, stage_start_t,
                    bite_flash_until, boss_was_alive,
                ) = unpack_play_session(args.w, args.h, play_map_id, progress.get("shop"))
                last_cmd = "NONE"
                last_cmd_t = 0.0
                game_over = False
                game_state = "play"
                play_music_for_map(play_map_id)
            continue

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                running = False
            elif ev.type == pygame.KEYDOWN and game_over and ev.key == pygame.K_RETURN:
                (
                    player,
                    bullets,
                    zombies,
                    hp,
                    score,
                    level,
                    spawn_timer,
                    invuln_t,
                    last_fire_t,
                    boss_spawned,
                    gold_drops,
                    aim_x,
                    aim_y,
                    smoothed_aim_x,
                    smoothed_aim_y,
                    start_t,
                    stage_start_t,
                    bite_flash_until,
                    boss_was_alive,
                ) = unpack_play_session(args.w, args.h, play_map_id, progress.get("shop"))
                last_cmd = "NONE"
                last_cmd_t = 0.0
                game_over = False
                game_state = "play"
                play_music_for_map(play_map_id)
                hand_strafe_target = 0.0
                hand_strafe_smooth = 0.0
                wrist_norm_target = 0.5
                wrist_norm_smooth = 0.5
                wrist_active = False

        if game_over:
            for s in _drain_cmd_strings(sock, cmd_queue, 50):
                cmd = try_parse_cmd(s)
                if not cmd:
                    continue
                if cmd[0] == "AIM":
                    _, nx, ny = cmd
                    aim_x = nx * args.w
                    aim_y = ny * args.h
                    last_cmd = "AIM"
                elif cmd[0] == "WRIST":
                    last_cmd = f"WRIST({cmd[1]:.2f})"
                elif cmd[0] == "STRAFE":
                    last_cmd = f"STRAFE({cmd[1]:.2f})"
                else:
                    name, conf = cmd
                    last_cmd = f"{name}(conf={conf if conf is not None else 'na'})"
                last_cmd_t = now

            screen.fill((16, 12, 18))
            # Vignette đỏ cho màn Game Over
            go_vig = pygame.Surface((args.w, args.h), pygame.SRCALPHA)
            go_vig.fill((180, 10, 10, 60))
            screen.blit(go_vig, (0, 0))
            pygame.draw.rect(screen, (200, 40, 40), (0, 0, args.w, args.h), width=8)
            title = big_font.render("GAME OVER", True, (255, 80, 80))
            info1 = font.render(f"Điểm: {score}   Màn: {player.stage}", True, (235, 235, 235))
            info2 = font.render("ENTER — Chơi lại   |   ESC — Thoát", True, (220, 220, 160))
            info3 = font.render(f"Lệnh cuối: {last_cmd}", True, (180, 220, 255))
            screen.blit(title, (args.w // 2 - title.get_width() // 2, args.h // 2 - 90))
            screen.blit(info1, (args.w // 2 - info1.get_width() // 2, args.h // 2 - 20))
            screen.blit(info2, (args.w // 2 - info2.get_width() // 2, args.h // 2 + 16))
            if now - last_cmd_t < 2.0:
                screen.blit(info3, (args.w // 2 - info3.get_width() // 2, args.h // 2 + 52))
            pygame.display.flip()
            continue

        if game_state != "play":
            pygame.display.flip()
            continue

        # Keyboard A/D + UDP WRIST (1 tay) hoặc legacy STRAFE (vận tốc).
        keys = pygame.key.get_pressed()
        kx = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
        hand_strafe_smooth += (hand_strafe_target - hand_strafe_smooth) * STRAFE_SMOOTH_K
        hs = hand_strafe_smooth * STRAFE_GAIN
        wrist_norm_smooth += (wrist_norm_target - wrist_norm_smooth) * WRIST_NORM_SMOOTH_K
        if wrist_active:
            span = max(0.0, float(args.w - player.w) - 2.0 * WRIST_MARGIN_PX)
            desired_x = WRIST_MARGIN_PX + wrist_norm_smooth * span
            player.x += (desired_x - player.x) * WRIST_FOLLOW_K
            if kx:
                player.x += float(kx) * player.speed * dt
        else:
            combined = max(-1.0, min(1.0, float(kx) + hs))
            if combined:
                player.x += combined * player.speed * dt

        if keys[pygame.K_r]:
            _pr_am, _pr_rel = player.ammo, player.reloading
            player.start_reload(now)
            if player.reloading and not _pr_rel and _pr_am < player.mag_size:
                sfx.play_reload()
            last_cmd = "RELOAD(key)"
            last_cmd_t = now

        if keys[pygame.K_SPACE]:
            prev_fire = last_fire_t
            last_fire_t = try_shoot(
                player,
                bullets,
                smoothed_aim_x,
                smoothed_aim_y,
                now,
                last_fire_t,
                gun_anchor,
                muzzle_extra,
                on_shoot=lambda: sfx.play_shoot(play_map_id),
            )
            if last_fire_t != prev_fire:
                last_cmd = "FIRE(key)"
                last_cmd_t = now

        for s in _drain_cmd_strings(sock, cmd_queue, 50):
            cmd = try_parse_cmd(s)
            if not cmd:
                continue
            if cmd[0] == "AIM":
                _, nx, ny = cmd
                aim_x = nx * args.w
                aim_y = ny * args.h
                last_cmd = "AIM"
                last_cmd_t = now
            elif cmd[0] == "WRIST":
                wrist_norm_target = float(cmd[1])
                wrist_active = True
                last_cmd = f"WRIST({wrist_norm_target:.2f})"
                last_cmd_t = now
            elif cmd[0] == "STRAFE":
                hand_strafe_target = float(cmd[1])
                wrist_active = False
                last_cmd = f"STRAFE({hand_strafe_target:.2f})"
                last_cmd_t = now
            else:
                name, conf = cmd
                if name == "RELOAD":
                    _pr_am, _pr_rel = player.ammo, player.reloading
                    player.start_reload(now)
                    if player.reloading and not _pr_rel and _pr_am < player.mag_size:
                        sfx.play_reload()
                    last_cmd = f"RELOAD(conf={conf if conf is not None else 'na'})"
                    last_cmd_t = now
                elif name == "FIRE":
                    prev_fire = last_fire_t
                    last_fire_t = try_shoot(
                        player,
                        bullets,
                        smoothed_aim_x,
                        smoothed_aim_y,
                        now,
                        last_fire_t,
                        gun_anchor,
                        muzzle_extra,
                        on_shoot=lambda: sfx.play_shoot(play_map_id),
                    )
                    if last_fire_t != prev_fire:
                        last_cmd = f"FIRE(conf={conf if conf is not None else 'na'})"
                        last_cmd_t = now

        player.update_reload(now)
        smoothed_aim_x += (aim_x - smoothed_aim_x) * AIM_SMOOTH_K
        smoothed_aim_y += (aim_y - smoothed_aim_y) * AIM_SMOOTH_K
        smoothed_aim_x, smoothed_aim_y = aim_assist_toward_heads(
            smoothed_aim_x,
            smoothed_aim_y,
            zombies,
            AIM_ASSIST_RADIUS,
            AIM_ASSIST_STRENGTH,
        )

        # Giữ súng / hitbox trên hàng vạch biên dưới (chỉ lệch ngang).
        ground_y = int(args.h * GROUND_LINE_Y_FRAC)
        min_y = float(ground_y + 2)
        player.x = max(0.0, min(player.x, float(args.w - player.w)))
        player.y = min_y

        # Update bullets
        for b in bullets:
            b.update(dt, args.w, args.h)
        bullets = [b for b in bullets if b.alive]

        if not args.unlock_stages:
            player.apply_stage(play_map_id)

        stage_t = now - stage_start_t
        stage_dur = stage_duration_s(play_map_id)

        boss_time_reached = stage_t >= boss_spawn_at_s(play_map_id)

        if not boss_spawned and boss_time_reached:
            # Chờ người chơi tiêu diệt hết quái thường mới spawn boss
            if len([z for z in zombies if not z.is_boss]) == 0:
                zombies.append(spawn_boss(args.w, stage_t, player.stage, play_map_id))
                boss_spawned = True
                spawn_timer = 0.0
                sfx.play_boss(play_map_id)

        if stage_t >= stage_dur:
            stage_start_t = now
            boss_spawned = False
            if args.unlock_stages:
                player.apply_stage(min(3, player.stage + 1))

        stage_t2 = now - stage_start_t
        weapon_lv = player.stage
        boss_alive = any(z.alive and z.is_boss for z in zombies)
        if boss_was_alive and not boss_alive:
            spawn_timer = 0.0
            progress["gold"] = wallet_gold
            save_progress(progress)
            game_state = "hub"
            hub_hint = "🏆 Thắng màn! Trở về trang chủ — nhấn [1] / [2] / [3] chơi tiếp"
            hub_hint_until = now + 6.0
            boss_was_alive = False
        else:
            boss_was_alive = boss_alive
        spawn_gap = spawn_gap_for_stage_time(stage_t2, weapon_lv, stage_dur, play_map_id)
        if game_state == "play" and (not boss_alive) and (not boss_time_reached):
            spawn_timer += dt
            while spawn_timer >= spawn_gap:
                spawn_timer -= spawn_gap
                zombies.append(spawn_zombie(args.w, args.h, stage_t2, weapon_lv, play_map_id))

        if game_state != "play":
            pygame.display.flip()
            continue

        # Update zombies
        player_cx = player.x + player.w / 2
        player_cy = player.y + player.h / 2
        for z in zombies:
            z.update(dt, player_cx, player_cy, args.w, args.h)

        # Bullet–zombie: ưu tiên vùng đầu (headshot) — sát thương x2.
        for b in bullets:
            if not b.alive:
                continue
            b_rect = pygame.Rect(int(b.x - b.r), int(b.y - b.r), b.r * 2, b.r * 2)
            for z in zombies:
                if not z.alive:
                    continue
                hr = z.head_rect()
                head_hit = b_rect.colliderect(hr)
                body_hit = b_rect.colliderect(z.rect)
                if not head_hit and not body_hit:
                    continue
                dmg = int(b.damage * HEADSHOT_DAMAGE_MULT) if head_hit else b.damage
                b.alive = False
                z.hp -= dmg
                if z.hp <= 0:
                    z.alive = False
                    score += 300 if z.is_boss else 10
                    spawn_gold_for_kill(z, gold_drops)
                break
        bullets = [b for b in bullets if b.alive]
        zombies = [z for z in zombies if z.alive]

        vault_x = float(args.w) - 48.0
        vault_y = 48.0
        for g in gold_drops:
            if not g.alive:
                continue
            pts = g.update(dt, float(ground_y), args.w, args.h, vault_x, vault_y)
            if pts:
                score += pts
                wallet_gold += pts
                progress["gold"] = wallet_gold
                save_progress(progress)
                sfx.play_gold()
        gold_drops = [g for g in gold_drops if g.alive]

        # Zombie/boss va chạm — boss cắn mạnh hơn.
        if now >= invuln_t:
            p_rect = player.rect
            dmg = 0
            for z in zombies:
                if z.alive and z.rect.colliderect(p_rect):
                    dmg = BOSS_CONTACT_DAMAGE if z.is_boss else ZOMBIE_BITE_DAMAGE
                    break
            if dmg:
                hp -= dmg
                bite_flash_until = now + 0.42
                invuln_t = now + 0.45
                sfx.play_hurt()
                if hp <= 0:
                    hp = 0
                    game_over = True
                    if music_mgr:
                        music_mgr.stop(fade_out_ms=500)  # Stop music when game over

        # Draw — nền / HUD theo màn (play_map_id)
        theme = map_hud_theme(play_map_id)
        bk_key = (args.w, args.h, play_map_id)
        if bk_key not in bg_cache:
            img = try_load_background_for_map(args.w, args.h, play_map_id)
            if img is not None:
                bg_cache[bk_key] = img
            else:
                top_b, bot_b = MAP_SKY_COLORS.get(play_map_id, MAP_SKY_COLORS[1])
                bg_cache[bk_key] = make_gradient_surface(args.w, args.h, top_b, bot_b)
        screen.blit(bg_cache[bk_key], (0, 0))
        overlay = pygame.Surface((args.w, args.h), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 48 if play_map_id == 1 else 38 if play_map_id == 2 else 32))
        screen.blit(overlay, (0, 0))

        ground_y = int(args.h * GROUND_LINE_Y_FRAC)
        pygame.draw.line(screen, theme["ground_line"], (0, ground_y), (args.w, ground_y), 2)

        vault_x_draw = int(args.w) - 48
        vault_y_draw = 48
        pygame.draw.circle(screen, theme["vault_outer"], (vault_x_draw, vault_y_draw), 18)
        pygame.draw.circle(screen, theme["vault_mid"], (vault_x_draw, vault_y_draw), 13)
        pygame.draw.circle(screen, (255, 255, 240), (vault_x_draw - 4, vault_y_draw - 4), 4)

        # Only show weapon: hide player body, keep invisible hitbox for gameplay.
        # gun toward aim
        pcx = player.rect.centerx
        pcy = player.rect.centery
        gun_dx = smoothed_aim_x - pcx
        gun_dy = smoothed_aim_y - pcy
        gun_n = max(1e-3, (gun_dx * gun_dx + gun_dy * gun_dy) ** 0.5)
        gx = pcx + (gun_dx / gun_n) * gun_anchor
        gy = pcy + (gun_dy / gun_n) * gun_anchor
        if gun_sprite is not None:
            angle = -math.degrees(math.atan2(gun_dy, gun_dx))
            rotated = pygame.transform.rotate(gun_sprite, angle)
            gun_rect = rotated.get_rect(center=(int(gx), int(gy)))
            screen.blit(rotated, gun_rect.topleft)
        else:
            gl = theme["hud_accent"]
            pygame.draw.line(screen, gl, (pcx, pcy), (gx, gy), 5)
            pygame.draw.circle(screen, theme["cross_ring"], (int(gx), int(gy)), 5)

        for b in bullets:
            b.draw(screen)
        for z in zombies:
            z.draw(screen)
        for g in gold_drops:
            g.draw(screen)

        min_d = min_dist_player_to_zombies(player, zombies)
        if now < bite_flash_until:
            t = min(1.0, (bite_flash_until - now) / 0.42)
            flash = pygame.Surface((args.w, args.h), pygame.SRCALPHA)
            flash.fill((235, 40, 40, int(90 + 100 * t)))
            screen.blit(flash, (0, 0))
            pygame.draw.rect(screen, (255, 100, 100), (0, 0, args.w, args.h), width=14)
            bite_txt = font.render("BỊ CẮN!", True, (255, 255, 230))
            screen.blit(bite_txt, (args.w // 2 - bite_txt.get_width() // 2, args.h // 2 - 36))
        elif min_d < ZOMBIE_WARN_DIST:
            u = max(0.0, min(1.0, 1.0 - min_d / ZOMBIE_WARN_DIST))
            warn = pygame.Surface((args.w, args.h), pygame.SRCALPHA)
            warn.fill((200, 30, 30, int(30 + u * 90)))
            screen.blit(warn, (0, 0))
            edge = max(3, int(5 + u * 11))
            pygame.draw.rect(screen, (255, 70, 70), (0, 0, args.w, args.h), width=edge)
            if min_d < ZOMBIE_DANGER_DIST:
                gz = font.render("⚠ ZOMBIE RẤT GẦN! ⚠", True, (255, 220, 220))
                screen.blit(gz, (args.w // 2 - gz.get_width() // 2, args.h - 130))

        # HP bar
        bar_x, bar_y = 16, 90
        bar_w, bar_h = 220, 18
        pygame.draw.rect(screen, (60, 60, 60), (bar_x, bar_y, bar_w, bar_h), border_radius=6)
        hp_w = int(bar_w * (hp / 100.0))
        hp_color = (80, 210, 120) if hp > 55 else (245, 180, 70) if hp > 25 else (220, 70, 70)
        pygame.draw.rect(screen, hp_color, (bar_x, bar_y, hp_w, bar_h), border_radius=6)

        wcfg = weapon_config(player.stage)
        nap_txt = "Đang nạp..." if player.reloading else "Sẵn sàng"
        hud1 = f"{wcfg['name']}  •  Đạn: {player.ammo}/{player.mag_size}   [{nap_txt}]"
        hud2 = "Phím: A/D di chuyển  |  Tay: co cổ tay + trỏ ngắm/bắn, xoè tay nạp  |  SPACE bắn  R nạp  ESC thoát"
        hud3 = f"Lệnh cuối: {last_cmd}" if (now - last_cmd_t) < 2.0 else ""
        rem = max(0.0, stage_duration_s(play_map_id) - stage_t2)
        rm, rs = int(rem // 60), int(rem % 60)
        boss_alive = any(z.alive and z.is_boss for z in zombies)
        phase = "Làm quen" if stage_t2 < ZOMBIE_EASY_PHASE_S else "Tăng tốc"
        hud4 = f"❤ HP: {hp}   ★ Điểm: {score}   ♦ Vàng: {wallet_gold}   Màn {play_map_id}   Còn lại: {rm}:{rs:02d}   [{phase}]"
        hud5 = "⚠ BOSS XUẤT HIỆN!" if boss_alive else ""
        panel_h = 172 if hud5 else 150

        panel = pygame.Surface((args.w - 24, panel_h), pygame.SRCALPHA)
        panel.fill(theme["panel"])
        screen.blit(panel, (12, 8))
        pygame.draw.rect(screen, theme["panel_border"], (12, 8, args.w - 24, panel_h), width=1, border_radius=8)
        title_s = small_font.render(theme["title"], True, theme["hud_accent"])
        screen.blit(title_s, (22, 10))
        screen.blit(font.render(hud1, True, (240, 240, 240)), (22, 30))
        screen.blit(font.render(hud2, True, theme["hud_muted"]), (22, 56))
        screen.blit(font.render(hud3, True, (255, 220, 160)), (22, 82))
        screen.blit(font.render(hud4, True, theme["hud_accent"]), (22, 108))
        if hud5:
            screen.blit(font.render(hud5, True, (255, 100, 100)), (22, 134))

        if show_pip and preview_dict is not None:
            pw, ph = pip_size
            arr = None
            plock = preview_dict.get("lock")
            if plock is not None:
                with plock:
                    a = preview_dict.get("bgr")
                    if a is not None:
                        arr = a
            else:
                arr = preview_dict.get("bgr")

            # Tọa độ góc dưới trái
            bx = 14
            by = args.h - ph - 46  # thêm chỗ cho nhãn bên dưới

            # Lấy màu glow theo theme màn
            pip_border_col = theme["pip_border"]
            pip_accent     = theme["hud_accent"]

            # --- Vẻ glow ngoài (lớn hơn 6px mỗi phía) ---
            glow_s = pygame.Surface((pw + 20, ph + 20), pygame.SRCALPHA)
            gc = pip_accent if isinstance(pip_accent, tuple) else (120, 200, 255)
            glow_s.fill((*gc[:3], 35))
            screen.blit(glow_s, (bx - 10, by - 10))

            # --- Nền PIP (tối, nếu chưa có frame) ---
            bg_pip = pygame.Surface((pw, ph), pygame.SRCALPHA)
            bg_pip.fill((10, 12, 20, 220))
            screen.blit(bg_pip, (bx, by))

            if arr is not None and arr.size > 0:
                rgb = np.ascontiguousarray(arr[:, :, ::-1])
                ih, iw = rgb.shape[:2]
                surf = pygame.image.frombuffer(rgb.tobytes(), (iw, ih), "RGB")
                surf = pygame.transform.smoothscale(surf.copy(), (pw, ph))
                screen.blit(surf, (bx, by))

                # Overlay nhẹ tạo hiệu ứng vignette trong frame
                vig_pip = pygame.Surface((pw, ph), pygame.SRCALPHA)
                for edge_px in range(10):
                    alpha_e = int((1 - edge_px / 10) * 80)
                    pygame.draw.rect(vig_pip, (0, 0, 0, alpha_e),
                                     (edge_px, edge_px, pw - edge_px * 2, ph - edge_px * 2), width=1)
                screen.blit(vig_pip, (bx, by))

                # Badge trạng thái "Đang nhận diện"
                badge_txt = pip_font.render("●  Đang nhận diện...", True, (80, 255, 120))
                badge_bg = pygame.Surface((badge_txt.get_width() + 10, badge_txt.get_height() + 6), pygame.SRCALPHA)
                badge_bg.fill((0, 0, 0, 140))
                screen.blit(badge_bg, (bx + 6, by + ph - badge_txt.get_height() - 10))
                screen.blit(badge_txt, (bx + 11, by + ph - badge_txt.get_height() - 7))
            else:
                # Không có frame: hiện "Chờ tay..."
                wait_txt  = pip_font.render("▦  Chờ tay ...", True, (200, 180, 100))
                wait_bg   = pygame.Surface((pw, ph), pygame.SRCALPHA)
                wait_bg.fill((0, 0, 0, 160))
                screen.blit(wait_bg, (bx, by))
                # Biểu tượng nğn
                icon_txt = pip_label_font.render("👋", True, (80, 80, 100))
                screen.blit(icon_txt, (bx + pw // 2 - icon_txt.get_width() // 2,
                                       by + ph // 2 - icon_txt.get_height() // 2 - 8))
                screen.blit(wait_txt, (bx + pw // 2 - wait_txt.get_width() // 2,
                                       by + ph // 2 + 10))

            # Viền ngoài chính (2 lần để tạo hiệu ứng bờ sáng)
            pygame.draw.rect(screen, (30, 35, 50),
                             (bx - 3, by - 3, pw + 6, ph + 6), width=3, border_radius=8)
            pygame.draw.rect(screen, pip_border_col,
                             (bx - 2, by - 2, pw + 4, ph + 4), width=2, border_radius=8)

            # --- Nhãn tiêu đề phía trên góc trái ---
            label_txt = pip_label_font.render("📷 NHẬN DIỆN TAY", True, pip_accent)
            lbl_bg    = pygame.Surface((label_txt.get_width() + 14, label_txt.get_height() + 6),
                                       pygame.SRCALPHA)
            lbl_bg.fill((10, 12, 25, 195))
            lbl_x, lbl_y = bx, by - label_txt.get_height() - 10
            screen.blit(lbl_bg,   (lbl_x, lbl_y))
            screen.blit(label_txt, (lbl_x + 7, lbl_y + 3))
            pygame.draw.rect(screen, pip_border_col,
                             (lbl_x, lbl_y, label_txt.get_width() + 14,
                              label_txt.get_height() + 6), width=1, border_radius=4)

            # Nhãn phím tắt phía dưới
            hint_cam = pip_font.render("--no-pip ẩn  |  tay: cổ+ngay nhắm, xòe→nạp",
                                       True, (100, 110, 130))
            screen.blit(hint_cam, (bx, by + ph + 4))

        # Tâm ngắm vẽ sau PIP để luôn nổi trên khung camera.
        cx, cy = int(smoothed_aim_x), int(smoothed_aim_y)
        pygame.draw.circle(screen, theme["cross_inner"], (cx, cy), 3)
        pygame.draw.circle(screen, theme["cross_ring"], (cx, cy), 11, 2)
        pygame.draw.line(screen, theme["cross_tick"], (cx - 22, cy), (cx - 12, cy), 2)
        pygame.draw.line(screen, theme["cross_tick"], (cx + 12, cy), (cx + 22, cy), 2)
        pygame.draw.line(screen, theme["cross_tick"], (cx, cy - 22), (cx, cy - 12), 2)
        pygame.draw.line(screen, theme["cross_tick"], (cx, cy + 12), (cx, cy + 22), 2)

        pygame.display.flip()

    if stop_event is not None:
        stop_event.set()
    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass
    pygame.quit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5005)
    ap.add_argument(
        "--windowed",
        action="store_true",
        help="Chơi trong cửa sổ (--w / --h). Mặc định: toàn màn hình theo độ phân giải màn hình.",
    )
    ap.add_argument("--w", type=int, default=1280, help="Chỉ dùng kèm --windowed.")
    ap.add_argument("--h", type=int, default=720, help="Chỉ dùng kèm --windowed.")
    ap.add_argument(
        "--unlock-stages",
        action="store_true",
        help="Sau mỗi 1:30: lên loại súng màn 2–3 (mặc định chỉ lục màn 1, vẫn có boss + hết màn).",
    )
    args = ap.parse_args()
    run_game(args)


if __name__ == "__main__":
    main()

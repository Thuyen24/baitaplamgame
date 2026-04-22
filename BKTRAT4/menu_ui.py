"""
Professional Menu UI for Z-Hand Survival
- Màn hình trang chủ đẹp (particles, glow, animation)
- Màn cốt truyện trước khi chơi
- Chọn màn chơi
- Hỗ trợ font tiếng Việt
"""

import pygame
import math
import random
import time
from typing import Optional, Tuple, List


# ─── Tiện ích font Việt ─────────────────────────────────────────────────────

def _get_vn_font(size: int, bold: bool = False) -> pygame.font.Font:
    """Tìm font hỗ trợ tiếng Việt theo thứ tự ưu tiên."""
    for name in ["segoeui", "arial", "tahoma", "verdana", "freesans", "dejavusans"]:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            f.render("ÀÁÂàáâéèêíìîóòôúùư", True, (255, 255, 255))
            return f
        except Exception:
            continue
    return pygame.font.Font(None, size)


# ─── Particle system ────────────────────────────────────────────────────────

class Particle:
    """Hạt phát sáng bay lên cho màn chủ."""
    def __init__(self, sw: int, sh: int):
        self.reset(sw, sh)

    def reset(self, sw: int, sh: int):
        self.x = random.uniform(0, sw)
        self.y = float(sh + 10)
        self.vx = random.uniform(-0.6, 0.6)
        self.vy = random.uniform(-0.8, -2.2)
        self.r = random.uniform(1.5, 4.0)
        self.life = 1.0
        self.decay = random.uniform(0.003, 0.009)
        hues = [(255, 80, 80), (255, 160, 60), (180, 80, 255), (80, 180, 255), (255, 220, 60)]
        self.color = random.choice(hues)
        self.sw, self.sh = sw, sh

    def update(self, dt: float):
        self.x += self.vx
        self.y += self.vy
        self.life -= self.decay
        if self.life <= 0 or self.y < -10:
            self.reset(self.sw, self.sh)

    def draw(self, screen: pygame.Surface):
        a = max(0, min(255, int(self.life * 200)))
        col = (*self.color, a)
        surf = pygame.Surface((int(self.r * 2 + 1), int(self.r * 2 + 1)), pygame.SRCALPHA)
        pygame.draw.circle(surf, col, (int(self.r), int(self.r)), int(self.r))
        screen.blit(surf, (int(self.x - self.r), int(self.y - self.r)))


# ─── Nút bấm đẹp ────────────────────────────────────────────────────────────

class GlowButton:
    """Nút bấm có hiệu ứng glow khi hover."""

    def __init__(self, cx: int, cy: int, w: int, h: int, text: str,
                 accent=(100, 180, 255), font_size=32):
        self.rect = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
        self.text = text
        self.accent = accent
        self.font = _get_vn_font(font_size, bold=True)
        self.hovered = False
        self._anim = 0.0

    def update(self, mouse_pos: Tuple[int, int], dt: float):
        self.hovered = self.rect.collidepoint(mouse_pos)
        target = 1.0 if self.hovered else 0.0
        self._anim += (target - self._anim) * min(1.0, dt * 10)

    def is_clicked(self, mouse_pos: Tuple[int, int], clicked: bool) -> bool:
        return clicked and self.rect.collidepoint(mouse_pos)

    def draw(self, screen: pygame.Surface):
        a = self._anim
        # Glow nền khi hover
        if a > 0.01:
            glow_surf = pygame.Surface((self.rect.w + 40, self.rect.h + 40), pygame.SRCALPHA)
            gr, gg, gb = self.accent
            glow_surf.fill((gr, gg, gb, int(a * 55)))
            screen.blit(glow_surf, (self.rect.x - 20, self.rect.y - 20))

        # Nền nút
        base_alpha = 160 + int(a * 60)
        br = int(self.accent[0] * (0.15 + a * 0.2))
        bg = int(self.accent[1] * (0.15 + a * 0.2))
        bb = int(self.accent[2] * (0.15 + a * 0.2))
        btn_surf = pygame.Surface((self.rect.w, self.rect.h), pygame.SRCALPHA)
        btn_surf.fill((br, bg, bb, base_alpha))
        screen.blit(btn_surf, self.rect.topleft)

        # Viền
        border_col = tuple(min(255, int(c * (0.6 + a * 0.4))) for c in self.accent)
        pygame.draw.rect(screen, border_col, self.rect, width=2, border_radius=10)

        # Text
        txt_col = (255, 255, 255) if a > 0.5 else (210, 225, 255)
        txt = self.font.render(self.text, True, txt_col)
        screen.blit(txt, (self.rect.centerx - txt.get_width() // 2,
                          self.rect.centery - txt.get_height() // 2))


# ─── Màn cốt truyện ─────────────────────────────────────────────────────────

STORY_LINES = [
    ("Năm 2047 — Thành phố Z.", (255, 200, 80)),
    ("Một loại virus bí ẩn lan rộng khắp nơi,", (230, 230, 255)),
    ("biến con người thành những xác sống khát máu.", (230, 230, 255)),
    ("", (0, 0, 0)),
    ("Bạn là người sống sót duy nhất còn lại,", (180, 255, 180)),
    ("trang bị chỉ vội súng và đôi bàn tay trần.", (180, 255, 180)),
    ("", (0, 0, 0)),
    ("Hãy sử dụng cử chỉ tay để chiến đấu,", (180, 220, 255)),
    ("tiêu diệt zombie và tìm đường thoát khỏi địa ngục này.", (180, 220, 255)),
    ("", (0, 0, 0)),
    ("Chúc may mắn, người hùng cuối cùng.", (255, 160, 80)),
]

def show_story(screen: pygame.Surface) -> bool:
    """
    Hiện màn cốt truyện có hiệu ứng typewriter.
    Trả về True nếu tiếp tục, False nếu người dùng bỏ qua/thoát.
    """
    sw, sh = screen.get_size()
    font_title = _get_vn_font(44, bold=True)
    font_story = _get_vn_font(26)
    font_hint  = _get_vn_font(18)

    # Pre-render tất cả dòng
    rendered: List[Tuple[pygame.Surface, Tuple[int, int]]] = []
    total_h = 0
    for text, col in STORY_LINES:
        if text:
            surf = font_story.render(text, True, col)
        else:
            surf = pygame.Surface((1, 20), pygame.SRCALPHA)
        rendered.append((surf, col))
        total_h += surf.get_height() + 10

    clock = pygame.time.Clock()
    start = time.time()

    # Typewriter: ký tự xuất hiện dần theo từng dòng
    # chars_per_second phụ thuộc vào tổng ký tự và thời gian muốn hiện
    total_chars = sum(len(t) for t, _ in STORY_LINES)
    REVEAL_TIME = 5.0   # giây để hiện hết tất cả
    cps = max(30, total_chars / REVEAL_TIME)

    skip_revealed = False  # nhấn phím → hiện ngay hết

    while True:
        dt = clock.tick(60) / 1000.0
        elapsed = time.time() - start
        chars_shown = int(elapsed * cps) if not skip_revealed else 999999

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return False
                if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if not skip_revealed:
                        skip_revealed = True
                    else:
                        return True  # tiếp tục → chọn màn
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if not skip_revealed:
                    skip_revealed = True
                else:
                    return True

        # Vẽ nền tối
        screen.fill((8, 10, 18))
        # Lớp overlay mờ
        ov = pygame.Surface((sw, sh), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 80))
        screen.blit(ov, (0, 0))

        # Tiêu đề
        title_s = font_title.render("⚡ CỐT TRUYỆN ⚡", True, (255, 100, 80))
        screen.blit(title_s, (sw // 2 - title_s.get_width() // 2, 60))
        pygame.draw.line(screen, (255, 100, 80), (sw // 4, 115), (sw * 3 // 4, 115), 2)

        # Vẽ từng dòng với typewriter
        y0 = sh // 2 - total_h // 2
        chars_acc = 0
        for i, ((surf, col), (text, _)) in enumerate(zip(rendered, STORY_LINES)):
            if not text:
                y0 += 25
                continue
            chars_in_line = min(len(text), max(0, chars_shown - chars_acc))
            if chars_in_line > 0:
                partial = font_story.render(text[:chars_in_line], True, col)
                alpha_surf = pygame.Surface(partial.get_size(), pygame.SRCALPHA)
                alpha_surf.blit(partial, (0, 0))
                alpha_surf.set_alpha(220)
                screen.blit(alpha_surf, (sw // 2 - surf.get_width() // 2, y0))
            y0 += surf.get_height() + 10
            chars_acc += len(text)

        # Gợi ý phía dưới
        hint_alpha = int(abs(math.sin(elapsed * 2.5)) * 200 + 55)
        if skip_revealed:
            hint_txt = "Nhấn ENTER / Click để tiếp tục"
        else:
            hint_txt = "Nhấn SPACE / Click để xem ngay  |  ESC bỏ qua"
        hint_s = font_hint.render(hint_txt, True, (180, 200, 220))
        hint_s.set_alpha(hint_alpha)
        screen.blit(hint_s, (sw // 2 - hint_s.get_width() // 2, sh - 60))

        pygame.display.flip()


# ─── Màn Luật Chơi ───────────────────────────────────────────────

# Mỗi trang luật: (tiêu đề, [(icon, tiêu đề cụm, [dòng mô tả]), ...])
RULES_PAGES = [
    (
        "🤚  ĐIỀU KHIỂN TAY",
        [
            ("👉", "Bắn",
             ["Duỗi ngón TRỎ + GIỮA (hình chữ V)",
              "Ban: giu cu chi nay de ban lien tuc"]),
            ("👋", "Nạp đạn",
             ["Xòe toàn bộ bàn tay (OPEN PALM)",
              "Sung se nap day dan sau khi xoe tay"]),
            ("🤚", "Di chuyển",
             ["Di chuyển cổ tay trái / phải trước webcam",
              "Người bắn sẽ trượt theo vị trí cổ tay"]),
            ("🎯", "Ngắm",
             ["Vị trí đầu ngón trỏ = hướng ngắm trên màn hình",
              "Aim-assist tự hút nhẹ về đầu zombie gần nhất"]),
        ]
    ),
    (
        "🔫  VŨ KHÍ & MÀN CHƠI",
        [
            ("🐹", "Màn 1 — Rừng Xanh",
             ["Súng lục  •  30 viên / băng",
              "Zombie đơn lẻ  •  Boss HP: 100–150"]),
            ("👾", "Màn 2 — Đêm Tím",
             ["Súng tảng  •  25 viên •  3 đạn / phát (nhây ra 3 hướng)",
              "Zombie đông hơn  •  Boss HP: 200"]),
            ("🦠", "Màn 3 — Băng Giá",
             ["Liên thanh  •  150 viên •  Nhả cò nộ lực cao",
              "Zombie cuc nhanh  •  Boss HP: 300 (cuc manh nhat)"]),
            ("💰", "Vàng & Mở khóa",
             ["Giết zombie rơi vàng  •  Boss rơi nhiều vàng nhất",
              "Màn 2: 500 vàng  •  Màn 3: 2000 vàng  [M/N để mở]"]),
        ]
    ),
    (
        "💡  MẺ�O SINH TỒN",
        [
            ("⚠", "Headshot = 2x sát thương!",
             ["Nhắm vào đầu zombie để gây sát thương gấp đôi",
              "Aim-assist sẽ tự hỗ trợ khi gần zombie"]),
            (">> ", "Nap som - dung de het dan",
             ["Nạp ngay khi có thể  —  đừng chờ kiệt đạn giữa trận",
              "Phim R: nạp nhanh  |  Xòe tay: nạp bằng cử chỉ"]),
            ("🧟", "Boss xuất hiện ~ 30-105 giây",
             ["Zombie thường biến mất khi boss ra sân",
              "Tap trung ban boss - khong co thu gian!"]),
            ("🏆", "Chiến thắng",
             ["Hạ boss = thắng màn  •  Vàng tích lũy qua các màn",
              "Thoat ve trang chu - chon tiep man moi"]),
        ]
    ),
]


def show_rules(screen: pygame.Surface) -> bool:
    """
    Hiện 3 trang luật chơi có nút qua lại.
    Trả về True nếu tiếp tục chọn màn, False nếu thoát.
    """
    sw, sh = screen.get_size()
    font_title   = _get_vn_font(40, bold=True)
    font_sec     = _get_vn_font(22, bold=True)
    font_body    = _get_vn_font(18)
    font_icon    = _get_vn_font(32)
    font_hint    = _get_vn_font(17)
    font_page    = _get_vn_font(16)

    # Nếu font không hiển được emoji, fallback ký hiệu ASCII

    clock = pygame.time.Clock()
    page = 0          # trang hiện tại (0, 1, 2)
    n_pages = len(RULES_PAGES)
    # Anim slide
    slide_offset  = 0.0   # đơn vị: px, dương = slide ra phải
    slide_target  = 0.0
    SLIDE_SPD     = 18.0  # độ mượt

    # Nút trái/phải/tiếp tục
    btn_prev = GlowButton(sw // 2 - 260, sh - 60, 180, 46,
                          "← Trang trước", accent=(120, 130, 160), font_size=20)
    btn_next = GlowButton(sw // 2,        sh - 60, 180, 46,
                          "Trang sau →", accent=(120, 180, 255), font_size=20)
    btn_play = GlowButton(sw // 2 + 200,  sh - 60, 200, 46,
                          "▶  Chơi Người", accent=(255, 120, 60), font_size=20)

    start = time.time()

    while True:
        dt = clock.tick(60) / 1000.0
        elapsed = time.time() - start
        mouse_pos = pygame.mouse.get_pos()
        events = pygame.event.get()

        for ev in events:
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return False
                if ev.key in (pygame.K_RIGHT, pygame.K_d):
                    if page < n_pages - 1:
                        slide_offset = -sw * 0.3
                        page += 1
                if ev.key in (pygame.K_LEFT, pygame.K_a):
                    if page > 0:
                        slide_offset = sw * 0.3
                        page -= 1
                if ev.key == pygame.K_RETURN:
                    return True

        for btn in (btn_prev, btn_next, btn_play):
            btn.update(mouse_pos, dt)

        # Click nút
        clicked = any(ev.type == pygame.MOUSEBUTTONDOWN for ev in events)
        if btn_prev.is_clicked(mouse_pos, clicked) and page > 0:
            slide_offset = sw * 0.3
            page -= 1
        if btn_next.is_clicked(mouse_pos, clicked) and page < n_pages - 1:
            slide_offset = -sw * 0.3
            page += 1
        if btn_play.is_clicked(mouse_pos, clicked):
            return True

        # Slide animation
        slide_offset += (slide_target - slide_offset) * min(1.0, dt * SLIDE_SPD)
        ox = int(slide_offset)

        # ─── Vẽ nền ───
        screen.fill((8, 10, 18))
        for hy in range(sh):
            t2 = hy / max(1, sh - 1)
            pygame.draw.line(screen,
                             (int(8 + t2 * 5), int(10 + t2 * 8), int(18 + t2 * 18)),
                             (0, hy), (sw, hy))

        # ─── Tiêu đề trang luật ───
        page_title, page_sections = RULES_PAGES[page]
        ptitle_s = font_title.render(page_title, True, (220, 200, 255))
        screen.blit(ptitle_s, (sw // 2 - ptitle_s.get_width() // 2 + ox, 44))
        pygame.draw.line(screen, (160, 100, 255),
                         (sw // 5 + ox, 100), (sw * 4 // 5 + ox, 100), 2)

        # ─── Nội dung từng section ───
        n_sec = len(page_sections)
        col_w = (sw - 80) // max(1, n_sec)
        content_y = 118
        max_body_h = sh - content_y - 100

        for si, (icon, sec_title, lines) in enumerate(page_sections):
            # Vị trí cột
            cx0 = 40 + si * col_w + ox
            # Card nền
            card_surf = pygame.Surface((col_w - 16, max_body_h), pygame.SRCALPHA)
            card_surf.fill((20, 22, 38, 180))
            screen.blit(card_surf, (cx0, content_y))
            pygame.draw.rect(screen, (80, 60, 140),
                             (cx0, content_y, col_w - 16, max_body_h),
                             width=1, border_radius=10)

            # Icon + tiêu đề section
            icon_s = font_icon.render(icon, True, (200, 170, 255))
            screen.blit(icon_s, (cx0 + 12, content_y + 12))
            sec_s = font_sec.render(sec_title, True, (220, 210, 255))
            screen.blit(sec_s, (cx0 + 12 + icon_s.get_width() + 8, content_y + 18))

            # Gạch kẻ
            pygame.draw.line(screen, (80, 60, 120),
                             (cx0 + 12, content_y + 55),
                             (cx0 + col_w - 28, content_y + 55), 1)

            # Nội dung dòng
            ly = content_y + 66
            for ln in lines:
                # Dấu chấm đầu dòng
                bullet_s = font_body.render("‣ " + ln, True, (190, 210, 200))
                # Wrap dòng dài
                max_w = col_w - 32
                if bullet_s.get_width() <= max_w:
                    screen.blit(bullet_s, (cx0 + 12, ly))
                    ly += bullet_s.get_height() + 4
                else:
                    # Cắt dòng thủ công (naive wrap)
                    words = ("‣ " + ln).split(" ")
                    cur, row = "", ""
                    for w in words:
                        test = (cur + " " + w).strip()
                        ts = font_body.render(test, True, (190, 210, 200))
                        if ts.get_width() > max_w and cur:
                            rs = font_body.render(cur, True, (190, 210, 200))
                            screen.blit(rs, (cx0 + 12, ly))
                            ly += rs.get_height() + 2
                            cur = w
                        else:
                            cur = test
                    if cur:
                        rs = font_body.render(cur, True, (190, 210, 200))
                        screen.blit(rs, (cx0 + 12, ly))
                        ly += rs.get_height() + 4
                ly += 6  # khoảng cách giữa mục

        # ─── Thanh trang (dấu chấm) ───
        for pi in range(n_pages):
            dot_col = (200, 180, 255) if pi == page else (60, 55, 80)
            dot_r = 6 if pi == page else 4
            pygame.draw.circle(screen, dot_col,
                               (sw // 2 - (n_pages - 1) * 16 + pi * 32, sh - 95), dot_r)

        # ─── Nút điều hướng ───
        if page > 0:
            btn_prev.draw(screen)
        if page < n_pages - 1:
            btn_next.draw(screen)
        btn_play.draw(screen)

        # ─── Gợi ý phím ───
        hint_a = int(abs(math.sin(elapsed * 2)) * 160 + 95)
        pg_s = font_page.render(
            f"Trang {page + 1}/{n_pages}  │  ← → qua trang  │  ENTER chọn màn  │  ESC thoát",
            True, (120, 130, 150))
        pg_s.set_alpha(hint_a)
        screen.blit(pg_s, (sw // 2 - pg_s.get_width() // 2, sh - 24))

        pygame.display.flip()

# ──────────

class TitleScreen:
    """Màn hình trang chủ với particles, glow title, animated buttons."""

    def __init__(self, sw: int, sh: int, current_gold: int,
                 map2_unlocked: bool, map3_unlocked: bool):
        self.sw, self.sh = sw, sh
        self.current_gold = current_gold
        self.map2_unlocked = map2_unlocked
        self.map3_unlocked = map3_unlocked

        self.font_title  = _get_vn_font(86, bold=True)
        self.font_sub    = _get_vn_font(28)
        self.font_medium = _get_vn_font(22)
        self.font_small  = _get_vn_font(17)

        # Particles
        self.particles = [Particle(sw, sh) for _ in range(80)]
        self.pulse = 0.0

        # Buttons
        cx = sw // 2
        self.btn_story = GlowButton(cx, sh // 2 - 20, 340, 60,
                                    "▶  BẮT ĐẦU HÀNH TRÌNH", accent=(255, 100, 80), font_size=28)
        self.btn_start = GlowButton(cx, sh // 2 + 50, 340, 55,
                                    "⚡  VÀO CHƠI NGAY", accent=(80, 180, 255), font_size=26)
        self.btn_shop  = GlowButton(cx, sh // 2 + 115, 340, 50,
                                    "🛒  CỬA HÀNG", accent=(240, 180, 80), font_size=24)
        self.btn_exit  = GlowButton(cx, sh // 2 + 175, 340, 50,
                                    "✕  THOÁT", accent=(140, 140, 160), font_size=24)

        # Gradient nền (cache)
        self._bg = self._make_bg(sw, sh)

    @staticmethod
    def _make_bg(sw: int, sh: int) -> pygame.Surface:
        import os
        try:
            path = os.path.join("assets", "hinhnengiaodien.png")
            if os.path.exists(path):
                img = pygame.image.load(path).convert()
                return pygame.transform.smoothscale(img, (sw, sh))
        except Exception:
            pass
            
        surf = pygame.Surface((sw, sh))
        top = (8, 10, 22)
        mid = (16, 8, 32)
        bot = (6, 10, 18)
        for y in range(sh):
            t = y / max(1, sh - 1)
            if t < 0.5:
                u = t * 2
                r = int(top[0] * (1 - u) + mid[0] * u)
                g = int(top[1] * (1 - u) + mid[1] * u)
                b = int(top[2] * (1 - u) + mid[2] * u)
            else:
                u = (t - 0.5) * 2
                r = int(mid[0] * (1 - u) + bot[0] * u)
                g = int(mid[1] * (1 - u) + bot[1] * u)
                b = int(mid[2] * (1 - u) + bot[2] * u)
            pygame.draw.line(surf, (r, g, b), (0, y), (sw, y))
        return surf

    def update(self, mouse_pos, events, dt) -> Optional[str]:
        """Trả về: 'story' | 'play' | 'exit' | None."""
        self.pulse = (self.pulse + dt) % (math.pi * 2)
        for p in self.particles:
            p.update(dt)

        clicked = False
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN:
                clicked = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return "exit"
                if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return "story"

        for btn in (self.btn_story, self.btn_start, self.btn_shop, self.btn_exit):
            btn.update(mouse_pos, dt)

        if self.btn_story.is_clicked(mouse_pos, clicked):
            return "story"
        if self.btn_start.is_clicked(mouse_pos, clicked):
            return "play"
        if self.btn_shop.is_clicked(mouse_pos, clicked):
            return "shop"
        if self.btn_exit.is_clicked(mouse_pos, clicked):
            return "exit"
        return None

    def draw(self, screen: pygame.Surface):
        screen.blit(self._bg, (0, 0))

        # Particles
        for p in self.particles:
            p.draw(screen)

        # Vignette viền
        vig = pygame.Surface((self.sw, self.sh), pygame.SRCALPHA)
        pygame.draw.rect(vig, (255, 80, 60, 60), (0, 0, self.sw, self.sh), width=8)
        screen.blit(vig, (0, 0))

        # ── Tiêu đề ──
        pulse_scale = 1.0 + 0.025 * math.sin(self.pulse * 1.6)
        title_size = int(86 * pulse_scale)
        font_t = _get_vn_font(title_size, bold=True)

        # Shadow
        shadow = font_t.render("Z-HAND SURVIVAL", True, (80, 20, 20))
        screen.blit(shadow, (self.sw // 2 - shadow.get_width() // 2 + 3,
                              self.sh // 5 - 45 + 4))
        # Glow overlay
        glow_col = (
            int(255 * (0.8 + 0.2 * math.sin(self.pulse * 2))),
            int(80 + 40 * math.sin(self.pulse)),
            int(60 + 30 * math.cos(self.pulse)),
        )
        title_s = font_t.render("Z-HAND SURVIVAL", True, glow_col)
        screen.blit(title_s, (self.sw // 2 - title_s.get_width() // 2,
                               self.sh // 5 - 45))

        # ── Phụ đề ──
        sub = self.font_sub.render("Sinh Tồn Bằng Cử Chỉ Tay • Diệt Zombie • Trở Thành Huyền Thoại",
                                   True, (180, 200, 240))
        screen.blit(sub, (self.sw // 2 - sub.get_width() // 2, self.sh // 5 + 52))

        # Gạch trang trí
        bar_y = self.sh // 5 + 96
        bar_w = min(700, self.sw - 80)
        cx = self.sw // 2
        pygame.draw.line(screen, (255, 80, 60), (cx - bar_w // 2, bar_y),
                         (cx + bar_w // 2, bar_y), 2)

        # ── Thông tin vàng ──
        gold_txt = self.font_medium.render(
            f"💰 Vàng tích lũy: {self.current_gold}", True, (255, 215, 80))
        screen.blit(gold_txt, (self.sw // 2 - gold_txt.get_width() // 2, bar_y + 18))

        # ── Buttons ──
        self.btn_story.draw(screen)
        self.btn_start.draw(screen)
        self.btn_shop.draw(screen)
        self.btn_exit.draw(screen)

        # ── Version footer ──
        ver = self.font_small.render("v1.0  •  Z-Hand Survival  •  Điều khiển tay MediaPipe",
                                     True, (90, 100, 120))
        screen.blit(ver, (self.sw // 2 - ver.get_width() // 2, self.sh - 30))


# ─── Chọn màn chơi ──────────────────────────────────────────────────────────

STAGE_INFO = {
    1: {
        "name": "Rừng Xanh",
        "desc": "Màn khởi động — Súng lục 30 viên",
        "detail": "Zombie rải rác • Boss đơn giản • Thích hợp cho người mới",
        "color": (60, 180, 100),
        "accent": (120, 240, 140),
        "icon": "🌿",
    },
    2: {
        "name": "Đêm Tím",
        "desc": "Màn trung cấp — Súng tảng 25 viên",
        "detail": "Zombie đông hơn • Boss nguy hiểm • Cần chiến thuật",
        "color": (140, 60, 200),
        "accent": (200, 120, 255),
        "icon": "🌙",
    },
    3: {
        "name": "Băng Giá",
        "desc": "Màn khó — Liên thanh 150 viên",
        "detail": "Zombie cực nhanh • Boss siêu mạnh • Chỉ cho cao thủ",
        "color": (60, 160, 220),
        "accent": (140, 220, 255),
        "icon": "❄",
    },
}


class StageSelectScreen:
    """Màn chọn màn chơi với card đẹp."""

    def __init__(self, sw: int, sh: int, current_gold: int,
                 map2_unlocked: bool, map3_unlocked: bool):
        self.sw, self.sh = sw, sh
        self.current_gold = current_gold
        self.map2_unlocked = map2_unlocked
        self.map3_unlocked = map3_unlocked
        self.pulse = 0.0

        self.font_title  = _get_vn_font(52, bold=True)
        self.font_stage  = _get_vn_font(32, bold=True)
        self.font_desc   = _get_vn_font(20)
        self.font_detail = _get_vn_font(17)
        self.font_lock   = _get_vn_font(18)
        self.font_small  = _get_vn_font(16)

        self.unlocked = {1: True, 2: map2_unlocked, 3: map3_unlocked}
        self.hovered_card: Optional[int] = None
        self._card_anim = {1: 0.0, 2: 0.0, 3: 0.0}

        self.btn_back = GlowButton(sw // 2, sh - 55, 280, 48,
                                   "← Quay lại", accent=(120, 130, 160), font_size=22)

        self._bg = TitleScreen._make_bg(sw, sh)

    def _card_rect(self, stage: int) -> pygame.Rect:
        """Vị trí thẻ màn chơi."""
        n = 3
        card_w = min(300, (self.sw - 120) // n)
        card_h = min(340, self.sh - 220)
        gap = (self.sw - n * card_w) // (n + 1)
        x = gap + (stage - 1) * (card_w + gap)
        y = self.sh // 2 - card_h // 2 + 20
        return pygame.Rect(x, y, card_w, card_h)

    def update(self, mouse_pos, events, dt) -> Optional[int]:
        """Trả về stage_id được chọn, -1 để thoát, None chờ."""
        self.pulse = (self.pulse + dt) % (math.pi * 2)

        clicked = False
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN:
                clicked = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return -2  # về title

        # Cập nhật hover/anim
        self.hovered_card = None
        for s in (1, 2, 3):
            r = self._card_rect(s)
            hov = r.collidepoint(mouse_pos)
            if hov:
                self.hovered_card = s
            target = 1.0 if hov else 0.0
            self._card_anim[s] += (target - self._card_anim[s]) * min(1, dt * 8)
            if clicked and hov:
                if self.unlocked[s]:
                    return s
                else:
                    cost = 1200 if s == 2 else 3000
                    if self.current_gold >= cost:
                        self.current_gold -= cost
                        self.unlocked[s] = True
                        try:
                            from game_receiver_pygame import load_progress, save_progress
                            prog = load_progress()
                            prog["gold"] = self.current_gold
                            if s == 2: prog["map2_unlocked"] = True
                            if s == 3: prog["map3_unlocked"] = True
                            save_progress(prog)
                        except Exception:
                            pass

        self.btn_back.update(mouse_pos, dt)
        if self.btn_back.is_clicked(mouse_pos, clicked):
            return -2  # về title
        return None

    def draw(self, screen: pygame.Surface):
        screen.blit(self._bg, (0, 0))

        # Tiêu đề
        title = self.font_title.render("CHỌN MÀN CHƠI", True, (220, 200, 255))
        screen.blit(title, (self.sw // 2 - title.get_width() // 2, 36))
        gold_s = self.font_desc.render(f"💰 Vàng: {self.current_gold}", True, (255, 215, 80))
        screen.blit(gold_s, (self.sw // 2 - gold_s.get_width() // 2, 100))

        # Cards
        for stage in (1, 2, 3):
            info = STAGE_INFO[stage]
            rect = self._card_rect(stage)
            unlocked = self.unlocked[stage]
            anim = self._card_anim[stage]

            # Nổi lên khi hover
            lift = int(anim * 12)
            r = rect.move(0, -lift)

            # Nền thẻ
            col = info["color"]
            alpha = 140 + int(anim * 80)
            card_surf = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
            card_surf.fill((*col, alpha) if unlocked else (30, 30, 40, 160))
            screen.blit(card_surf, r.topleft)

            # Viền
            border_col = info["accent"] if unlocked else (60, 60, 70)
            border_w = 2 + int(anim * 2)
            pygame.draw.rect(screen, border_col, r, width=border_w, border_radius=14)

            # Icon + tên màn
            icon_s = self.font_title.render(info["icon"], True, (255, 255, 255))
            screen.blit(icon_s, (r.centerx - icon_s.get_width() // 2, r.y + 18))

            name_col = info["accent"] if unlocked else (80, 80, 90)
            name_s = self.font_stage.render(info["name"], True, name_col)
            screen.blit(name_s, (r.centerx - name_s.get_width() // 2, r.y + 92))

            order_s = self.font_desc.render(f"Màn {stage}", True, (200, 200, 220))
            screen.blit(order_s, (r.centerx - order_s.get_width() // 2, r.y + 132))

            # Mô tả
            desc_col = (220, 230, 240) if unlocked else (80, 80, 95)
            desc_s = self.font_desc.render(info["desc"], True, desc_col)
            screen.blit(desc_s, (r.centerx - desc_s.get_width() // 2, r.y + 170))

            # Chi tiết (nhỏ hơn)
            lines = info["detail"].split(" • ")
            for i, l in enumerate(lines):
                ls = self.font_detail.render(l, True,
                                             (180, 200, 180) if unlocked else (60, 60, 70))
                screen.blit(ls, (r.centerx - ls.get_width() // 2, r.y + 210 + i * 22))

            # Khóa
            if not unlocked:
                lock_col_map = {2: 500, 3: 2000}
                cost = lock_col_map.get(stage, 0)
                lock_s = self.font_lock.render(
                    f"🔒 Cần {cost} vàng", True, (255, 160, 60))
                screen.blit(lock_s, (r.centerx - lock_s.get_width() // 2, r.y + r.h - 40))
            else:
                ready_s = self.font_lock.render("✓ Sẵn sàng — Click để chơi",
                                                True, info["accent"])
                screen.blit(ready_s, (r.centerx - ready_s.get_width() // 2, r.y + r.h - 40))

        # Hướng dẫn
        instr = self.font_small.render("Click vào thẻ để chọn màn  |  ESC quay lại",
                                       True, (130, 140, 160))
        screen.blit(instr, (self.sw // 2 - instr.get_width() // 2, self.sh - 90))
        self.btn_back.draw(screen)


class ShopScreen:
    def __init__(self, sw: int, sh: int):
        self.sw, self.sh = sw, sh
        self.font_title = _get_vn_font(42, bold=True)
        self.font_medium = _get_vn_font(24)
        self.font_small = _get_vn_font(18)
        self.btn_back = GlowButton(sw // 2, sh - 40, 200, 40, "Trở Lại", accent=(160, 160, 180), font_size=20)
        self.scroll_y = 0
        self._bg = TitleScreen._make_bg(self.sw, self.sh)
        
        # Load progress
        try:
            from game_receiver_pygame import load_progress
            self.progress = load_progress()
        except Exception:
            self.progress = {"gold": 0, "shop": {"unlocked_colors": ["default"], "eq_color": "default", "unlocked_types": ["default"], "eq_type": "default", "unlocked_barrels": ["default"], "eq_barrel": "default"}}
            
        self.shop_data = self.progress.get("shop", {})
        
        # Define items
        self.tabs = ["MÀU ĐẠN", "LOẠI ĐẠN", "NÒNG SÚNG"]
        self.current_tab = 0
        self.btn_tabs = [
            GlowButton(sw // 2 - 180, 110, 150, 40, "Màu Đạn", accent=(255, 200, 100), font_size=18),
            GlowButton(sw // 2, 110, 150, 40, "Loại Đạn", accent=(100, 255, 200), font_size=18),
            GlowButton(sw // 2 + 180, 110, 150, 40, "Nòng Súng", accent=(200, 100, 255), font_size=18)
        ]
        
        self.items = {
            0: [
                {"id": "default", "name": "Vàng Chanh (Mặc định)", "price": 0, "desc": "Màu đạn cơ bản của súng."},
                {"id": "blue", "name": "Xanh Laze", "price": 1500, "desc": "Đạn năng lượng màu xanh dương."},
                {"id": "red", "name": "Đỏ Plasma", "price": 2500, "desc": "Sức nóng từ plasma đỏ rực."},
                {"id": "purple", "name": "Tím Huỷ Diệt", "price": 4000, "desc": "Đạn mang năng lượng hắc ám cực mạnh."},
                {"id": "green", "name": "Lục Độc Tôn", "price": 6000, "desc": "Tia sáng lục bám rễ vào tâm trí zombie."},
                {"id": "white", "name": "Trắng Tinh Khiết", "price": 8000, "desc": "Chói loá, tinh khiết, thanh tẩy bọn xác sống."}
            ],
            1: [
                {"id": "default", "name": "Đạn Thường", "price": 0, "desc": "Kích cỡ đạn chuẩn cơ bản."},
                {"id": "large", "name": "Đạn Lớn", "price": 2000, "desc": "Tăng đáng kể kích cỡ hạt đạn."},
                {"id": "glow", "name": "Đạn Rực Rỡ", "price": 4500, "desc": "Bao phủ đạn bằng vầng hào quang rực sáng."},
                {"id": "pierce", "name": "Xuyên Thấu", "price": 8000, "desc": "Tăng cường năng lượng, dường như có thể xuyên thủng mây."},
                {"id": "giant", "name": "Kẻ Khổng Lồ", "price": 12000, "desc": "Biến hạt đạn thành quả bóng khổng lồ tàn phá."}
            ],
            2: [
                {"id": "default", "name": "Lõi Cơ Bản", "price": 0, "desc": "Thông số nguyên bản của mọi loại súng."},
                {"id": "bar1", "name": "Lục Chiến Thuật (Map 1)", "price": 2500, "desc": "Gắn phụ kiện: +5 Sát thương cho súng lục."},
                {"id": "bar1_pro", "name": "Lục Hủy Diệt (Map 1)", "price": 6000, "desc": "Nòng giảm thanh cao cấp: +12 Sát thương."},
                {"id": "bar2", "name": "Tảng Bạo Chúa (Map 2)", "price": 4000, "desc": "Tăng thêm 1 tia đạn mỗi lần xả súng Shotgun."},
                {"id": "bar2_pro", "name": "Huyết Nguyệt Tảng (Map 2)", "price": 7500, "desc": "Tăng thêm tận 2 tia đạn cho phát bắn Shotgun."},
                {"id": "bar3", "name": "Liên Thanh Vàng (Map 3)", "price": 5000, "desc": "Băng đạn từ vàng khối: Giảm 40% thời gian thay đạn."},
                {"id": "bar3_pro", "name": "Liên Thanh Bạc (Map 3)", "price": 10000, "desc": "Hệ thống thay đạn tự động cực nhanh tối đa!"}
            ]
        }
        self.btn_buy = []
        self._refresh_buy_buttons()

    def _refresh_buy_buttons(self):
        self.btn_buy = []
        self.scroll_y = 0
        cx = self.sw // 2
        sy = 190
        for i, item in enumerate(self.items[self.current_tab]):
            # create them with a dummy y, we will update y dynamically
            y = sy + i * 85
            self.btn_buy.append(GlowButton(cx + 250, y, 120, 36, "Mua", accent=(100, 255, 100), font_size=18))
            
    def _save(self):
        self.progress["shop"] = self.shop_data
        try:
            from game_receiver_pygame import save_progress
            save_progress(self.progress)
        except Exception:
            pass

    def update(self, mouse_pos, events, dt) -> Optional[str]:
        clicked = False
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 1:
                    clicked = True
                elif ev.button == 4: # Mouse wheel UP
                    self.scroll_y += 40
                elif ev.button == 5: # Mouse wheel DOWN
                    self.scroll_y -= 40
            elif ev.type == pygame.MOUSEWHEEL:
                self.scroll_y += ev.y * 40
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return "back"

        # Clamp scroll
        max_scroll = max(0, len(self.items[self.current_tab]) * 85 - (self.sh - 260))
        self.scroll_y = max(-max_scroll, min(0, self.scroll_y))

        self.btn_back.update(mouse_pos, dt)
        if self.btn_back.is_clicked(mouse_pos, clicked):
            return "back"
            
        for i, b in enumerate(self.btn_tabs):
            b.update(mouse_pos, dt)
            if b.is_clicked(mouse_pos, clicked):
                self.current_tab = i
                self._refresh_buy_buttons()

        keys = ["colors", "types", "barrels"]
        cat = keys[self.current_tab]
        
        # update button rect locations
        sy = 190 + self.scroll_y
        for i, b in enumerate(self.btn_buy):
            # Cập nhật toạ độ Y của nút bấm theo thanh cuộn
            b.rect.centery = sy + i * 85  # Tạm chỉnh lại toạ độ rect
            b.update(mouse_pos, dt)
            if b.is_clicked(mouse_pos, clicked):
                item = self.items[self.current_tab][i]
                item_id = item["id"]
                unlocked_list = self.shop_data.get(f"unlocked_{cat}", ["default"])
                
                if item_id in unlocked_list:
                    # Trang bị
                    self.shop_data[f"eq_{cat[:-1]}"] = item_id
                    self._save()
                else:
                    # Mua
                    if self.progress["gold"] >= item["price"]:
                        self.progress["gold"] -= item["price"]
                        unlocked_list.append(item_id)
                        self.shop_data[f"unlocked_{cat}"] = unlocked_list
                        self.shop_data[f"eq_{cat[:-1]}"] = item_id
                        self._save()

        return None

    def draw(self, screen: pygame.Surface):
        screen.blit(self._bg, (0, 0))
        # Draw background
        vig = pygame.Surface((self.sw, self.sh), pygame.SRCALPHA)
        pygame.draw.rect(vig, (255, 80, 60, 40), (0, 0, self.sw, self.sh), width=8)
        screen.blit(vig, (0, 0))
        
        tt = self.font_title.render("🛒 CỬA HÀNG VẬT PHẨM TỐI THƯỢNG", True, (240, 180, 80))
        screen.blit(tt, (self.sw // 2 - tt.get_width() // 2, 20))
        
        gold_t = self.font_medium.render(f"💰 Vàng: {self.progress['gold']}", True, (255, 215, 80))
        screen.blit(gold_t, (20, 20))
        
        for i, b in enumerate(self.btn_tabs):
            if i == self.current_tab:
                b.accent = (255, 255, 255)
            else:
                b.accent = (150, 150, 150)
            b.draw(screen)

        # Set clip for scrolling items
        clip_rect = pygame.Rect(0, 150, self.sw, self.sh - 220)
        old_clip = screen.get_clip()
        screen.set_clip(clip_rect)

        keys = ["colors", "types", "barrels"]
        cat = keys[self.current_tab]
        unlocked = self.shop_data.get(f"unlocked_{cat}", ["default"])
        equipped = self.shop_data.get(f"eq_{cat[:-1]}", "default")

        cx = self.sw // 2
        sy = 190 + self.scroll_y
        for i, item in enumerate(self.items[self.current_tab]):
            y = sy + i * 85
            if y < 100 or y > self.sh - 80:
                continue # Skip drawing fully offscreen items
            
            box_r = pygame.Rect(cx - 360, y - 35, 720, 70)
            pygame.draw.rect(screen, (30, 25, 35), box_r, border_radius=8)
            pygame.draw.rect(screen, (80, 60, 90), box_r, width=2, border_radius=8)
            
            n_img = self.font_medium.render(item["name"], True, (255, 255, 255))
            d_img = self.font_small.render(item["desc"], True, (180, 180, 180))
            
            screen.blit(n_img, (cx - 340, y - 28))
            screen.blit(d_img, (cx - 340, y + 8))
            
            p_img = self.font_medium.render(f"Giá: {item['price']}", True, (255, 200, 80))
            screen.blit(p_img, (cx + 50, y - 12))
            
            if item["id"] == equipped:
                self.btn_buy[i].text = "Đang Dùng"
                self.btn_buy[i].accent = (100, 200, 255)
            elif item["id"] in unlocked:
                self.btn_buy[i].text = "Trang Bị"
                self.btn_buy[i].accent = (200, 200, 200)
            else:
                self.btn_buy[i].text = "Mua"
                if self.progress["gold"] >= item["price"]:
                    self.btn_buy[i].accent = (100, 255, 100)
                else:
                    self.btn_buy[i].accent = (255, 100, 100)
            
            self.btn_buy[i].draw(screen)

        screen.set_clip(old_clip)

        # Draw border shadow for scroll area
        pygame.draw.line(screen, (80, 60, 90), (0, 150), (self.sw, 150), 2)
        pygame.draw.line(screen, (80, 60, 90), (0, self.sh - 70), (self.sw, self.sh - 70), 2)

        self.btn_back.draw(screen)



# ─── Hàm chính được gọi từ game ─────────────────────────────────────────────

_has_shown_story = False

def show_menu(screen: pygame.Surface, current_gold: int = 0,
              map2_unlocked: bool = False, map3_unlocked: bool = False) -> Optional[int]:
    """
    Hiện menu đầy đủ: Trang chủ → Cốt truyện → Chọn màn.
    Trả về: stage_id (1-3) hoặc -1 để thoát.
    """
    global _has_shown_story
    sw, sh = screen.get_size()
    clock = pygame.time.Clock()

    title_screen = TitleScreen(sw, sh, current_gold, map2_unlocked, map3_unlocked)
    stage_screen = StageSelectScreen(sw, sh, current_gold, map2_unlocked, map3_unlocked)
    shop_screen = None

    if not _has_shown_story:
        _has_shown_story = True
        if not show_story(screen):
            return -1
        if not show_rules(screen):
            return -1
            
    state = "title"   # "title" | "stage_select" | "shop"

    while True:
        dt = clock.tick(60) / 1000.0
        mouse_pos = pygame.mouse.get_pos()
        events = pygame.event.get()

        for ev in events:
            if ev.type == pygame.QUIT:
                return -1

        if state == "title":
            result = title_screen.update(mouse_pos, events, dt)
            title_screen.draw(screen)
            if result == "story":
                # Cốt truyện → Luật chơi → Chọn màn
                ok = show_story(screen)
                if not ok:
                    return -1
                ok2 = show_rules(screen)
                if not ok2:
                    return -1
                state = "stage_select"
            elif result == "play":
                # Bỏ qua cốt truyện, vào thẳng chọn màn
                state = "stage_select"
            elif result == "shop":
                shop_screen = ShopScreen(sw, sh)
                state = "shop"
            elif result == "exit":
                return -1

        elif state == "shop":
            result = shop_screen.update(mouse_pos, events, dt)
            shop_screen.draw(screen)
            if result == "back":
                # Cập nhật lại số vàng trên title_screen
                title_screen.current_gold = shop_screen.progress["gold"]
                state = "title"

        elif state == "stage_select":
            result = stage_screen.update(mouse_pos, events, dt)
            stage_screen.draw(screen)
            if result == -2:
                state = "title"
            elif result == -1:
                return -1
            elif isinstance(result, int) and result >= 1:
                return result

        pygame.display.flip()

import pygame
import sys
import random
import json
import os
import time

# ==========================================
# 平台适配（手机 / 电脑）
# ==========================================
IS_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(name):
    """读取随 APK 打包的只读资源（图片、字体）。"""
    return os.path.join(APP_DIR, name)


def user_data_path(name):
    """可写路径：安卓写应用私有目录，电脑写脚本所在目录。"""
    if IS_ANDROID:
        # ANDROID_PRIVATE 由 python-for-android 提供
        base = os.environ.get("ANDROID_PRIVATE", os.path.dirname(APP_DIR))
    else:
        base = APP_DIR
    return os.path.join(base, name)


SAVE_FILE = user_data_path("savegame.json")

# 初始化
pygame.init()
# 告诉 Windows 按真实像素处理，避免系统缩放把窗口撑到超出屏幕
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

# 内部分辨率保持 4:3（所有界面坐标都基于这个尺寸）
SCREEN_W, SCREEN_H = 640, 480
pygame.display.init()

# 手机：全屏；电脑：按窗口缩放
if IS_ANDROID:
    try:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    except Exception:
        screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    SCALE = 1.0
    win_w, win_h = screen.get_size()
else:
    try:
        _info = pygame.display.Info()
        avail_w = max(320, _info.current_w - 60)
        avail_h = max(240, _info.current_h - 140)
        SCALE = min(avail_w / SCREEN_W, avail_h / SCREEN_H)
        SCALE = max(0.5, int(SCALE * 2) / 2)          # 向下取到 0.5 的整数倍
    except Exception:
        SCALE = 2.0
    win_w, win_h = int(SCREEN_W * SCALE), int(SCREEN_H * SCALE)
    screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
pygame.display.set_caption("贝利亚大战奶龙")
canvas = pygame.Surface((SCREEN_W, SCREEN_H))
clock = pygame.time.Clock()

# 字体：优先用随包携带的 simhei.ttf，失败再退回系统字体
_FONT_PATH = resource_path("simhei.ttf")
if not os.path.exists(_FONT_PATH):
    _FONT_PATH = None


def _load_font(size):
    if _FONT_PATH:
        try:
            return pygame.font.Font(_FONT_PATH, size)
        except Exception:
            pass
    for name in ("simhei", "microsoftyahei", "notosanscjk", "droidsansfallback"):
        try:
            return pygame.font.SysFont(name, size)
        except Exception:
            continue
    return pygame.font.Font(None, size)


font = _load_font(16)
font_big = _load_font(24)
font_title = _load_font(40)


# ==========================================
# 手机触摸控制层
# 把屏幕按钮的点击/按住转换成键盘事件，原有游戏逻辑完全不用改
# ==========================================
# 画布坐标(640x480)下的按钮布局
DPAD_SIZE = 44          # 方向键尺寸
DPAD_GAP = 2
DPAD_LEFT = 18          # 方向键区左下角起点
DPAD_BOTTOM = 18
ACTION_R = 26           # 动作按钮半径
ACTION_MARGIN = 34

# 每个按钮：(中心x, 中心y, 半径/半宽, 对应按键)
_touch_buttons = []


def _build_touch_layout():
    """计算虚拟按键在画布坐标系中的位置。"""
    global _touch_buttons
    _touch_buttons = []
    # 左下：十字方向键（3x3 网格的十字部分）
    cx = DPAD_LEFT + DPAD_SIZE + DPAD_GAP     # 十字中心 x
    cy = SCREEN_H - DPAD_BOTTOM - DPAD_SIZE - DPAD_GAP
    step = DPAD_SIZE + DPAD_GAP
    _touch_buttons.append(("up",    cx, cy - step, DPAD_SIZE // 2, pygame.K_w))
    _touch_buttons.append(("down",  cx, cy + step, DPAD_SIZE // 2, pygame.K_s))
    _touch_buttons.append(("left",  cx - step, cy, DPAD_SIZE // 2, pygame.K_a))
    _touch_buttons.append(("right", cx + step, cy, DPAD_SIZE // 2, pygame.K_d))
    # 右下：动作按钮（两个圆）
    ax = SCREEN_W - ACTION_MARGIN - ACTION_R
    ay = SCREEN_H - ACTION_MARGIN - ACTION_R
    _touch_buttons.append(("act", ax, ay, ACTION_R, pygame.K_j))
    _touch_buttons.append(("menu", ax - ACTION_R * 2 - 14, ay, ACTION_R - 6, pygame.K_b))


def canvas_to_screen(cx, cy):
    """把画布坐标换算成屏幕像素坐标（考虑缩放与黑边偏移）。"""
    ww, wh = screen.get_size()
    ratio = min(ww / SCREEN_W, wh / SCREEN_H)
    dw = max(1, int(SCREEN_W * ratio))
    dh = max(1, int(SCREEN_H * ratio))
    ox = (ww - dw) // 2
    oy = (wh - dh) // 2
    return (ox + cx * ratio, oy + cy * ratio, ratio)


def screen_to_canvas(px, py):
    """把屏幕触摸坐标换算回画布坐标。"""
    ww, wh = screen.get_size()
    ratio = min(ww / SCREEN_W, wh / SCREEN_H)
    dw = max(1, int(SCREEN_W * ratio))
    dh = max(1, int(SCREEN_H * ratio))
    ox = (ww - dw) // 2
    oy = (wh - dh) // 2
    if ratio <= 0:
        return None
    return ((px - ox) / ratio, (py - oy) / ratio)


def touch_hit(px, py):
    """返回触摸点命中的按钮键值，没命中返回 None。"""
    c = screen_to_canvas(px, py)
    if c is None:
        return None
    cx, cy = c
    for name, bx, by, r, key in _touch_buttons:
        if name in ("up", "down", "left", "right"):
            # 方向键用矩形判定，手感更好
            half = r
            if abs(cx - bx) <= half and abs(cy - by) <= half:
                return key
        else:
            if (cx - bx) ** 2 + (cy - by) ** 2 <= r * r:
                return key
    return None


def draw_touch_controls(surf):
    """把虚拟按键画到画布上（半透明）。"""
    if not IS_ANDROID:
        return
    ov = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
    for name, bx, by, r, key in _touch_buttons:
        if name in ("up", "down", "left", "right"):
            rect = pygame.Rect(bx - r, by - r, r * 2, r * 2)
            pygame.draw.rect(ov, (255, 255, 255, 46), rect, border_radius=8)
            pygame.draw.rect(ov, (255, 255, 255, 110), rect, 2, border_radius=8)
        else:
            pygame.draw.circle(ov, (255, 255, 255, 46), (int(bx), int(by)), int(r))
            pygame.draw.circle(ov, (255, 255, 255, 110), (int(bx), int(by)), int(r), 2)
    surf.blit(ov, (0, 0))


def blit_scaled(dest_surf, src_surf, x, y, scale):
    """整数倍放大后贴图，保持像素锐利。"""
    if scale == 1:
        dest_surf.blit(src_surf, (x, y))
    else:
        dest_surf.blit(pygame.transform.scale(src_surf, (src_surf.get_width() * scale,
                                                        src_surf.get_height() * scale)), (x, y))


# ==========================================
# 像素图：程序生成的素材图集（全部按 32x32 网格绘制）
# ==========================================
def finish(small, scale):
    """把 32x32 的逻辑图放大 scale 倍，保持像素锐利。"""
    return pygame.transform.scale(small, (small.get_width() * scale, small.get_height() * scale))


def draw_house(small, wall, wall_dark, roof, roof_dark, roof_light, door=(96, 60, 32),
               sign=None, sign_color=(255, 220, 110)):
    """32x32 的小房子：屋顶 + 墙体 + 门 + 窗（sign 只画屋顶下的木牌）。"""
    # 地基 / 阴影
    pygame.draw.rect(small, (32, 26, 22), (3, 29, 26, 3))
    pygame.draw.rect(small, (48, 40, 32), (4, 28, 24, 2))

    # 墙体
    pygame.draw.rect(small, wall, (5, 13, 22, 16))
    pygame.draw.rect(small, wall_dark, (5, 13, 1, 16))   # 左侧阴影
    pygame.draw.rect(small, wall_dark, (26, 13, 1, 16))  # 右侧阴影
    pygame.draw.rect(small, (0, 0, 0), (5, 12, 22, 1))   # 墙体轮廓
    pygame.draw.rect(small, (0, 0, 0), (4, 13, 1, 16))
    pygame.draw.rect(small, (0, 0, 0), (27, 13, 1, 16))

    # 屋顶（梯形）
    pygame.draw.polygon(small, roof, [(1, 13), (16, 2), (31, 13)])
    pygame.draw.polygon(small, roof_light, [(16, 2), (31, 13), (28, 13), (16, 5)])
    pygame.draw.polygon(small, roof_dark, [(1, 13), (16, 2), (5, 13)])
    # 屋顶瓦片纹
    for y in range(6, 13, 3):
        pygame.draw.line(small, roof_dark, (16 - (y - 2), y), (16 + (y - 2), y))
    pygame.draw.line(small, (0, 0, 0), (1, 13), (31, 13))
    pygame.draw.line(small, (0, 0, 0), (16, 2), (1, 13))
    pygame.draw.line(small, (0, 0, 0), (16, 2), (31, 13))
    # 屋脊装饰
    pygame.draw.rect(small, roof, (15, 0, 2, 2))
    pygame.draw.rect(small, (255, 215, 80), (15, 0, 2, 1))

    # 门
    pygame.draw.rect(small, (40, 24, 12), (13, 20, 7, 8))
    pygame.draw.rect(small, door, (14, 21, 5, 7))
    pygame.draw.rect(small, (255, 220, 120), (17, 24, 1, 1))  # 门把手
    pygame.draw.rect(small, (0, 0, 0), (13, 20, 7, 8), 1)

    # 窗（暖光）
    pygame.draw.rect(small, (0, 0, 0), (7, 21, 4, 4))
    pygame.draw.rect(small, (255, 226, 140), (8, 22, 3, 3))
    pygame.draw.rect(small, (0, 0, 0), (22, 21, 4, 4))
    pygame.draw.rect(small, (255, 226, 140), (23, 22, 3, 3))

    # 挂在屋顶下沿的木牌
    if sign is not None:
        pygame.draw.rect(small, (60, 40, 20), (10, 14, 12, 5))
        pygame.draw.rect(small, sign_color, (11, 15, 10, 3))
        pygame.draw.rect(small, (30, 20, 10), (10, 14, 12, 5), 1)


def make_shop_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.rect(s, (32, 26, 22), (4, 29, 24, 3))
    # 后墙
    pygame.draw.rect(s, (206, 178, 126), (5, 8, 22, 21))
    pygame.draw.rect(s, (168, 140, 96), (5, 8, 22, 21), 1)
    # 地摊木台
    pygame.draw.rect(s, (120, 78, 42), (6, 21, 20, 7))
    pygame.draw.rect(s, (150, 100, 56), (6, 21, 20, 1))
    pygame.draw.rect(s, (86, 54, 28), (6, 27, 20, 1))
    for x in range(8, 26, 4):
        pygame.draw.line(s, (86, 54, 28), (x, 22), (x, 27))
    # 台面商品：药瓶、卷轴、金币
    pygame.draw.rect(s, (220, 60, 60), (9, 17, 3, 4))
    pygame.draw.rect(s, (200, 200, 210), (9, 16, 3, 1))
    pygame.draw.rect(s, (90, 120, 220), (14, 17, 3, 4))
    pygame.draw.rect(s, (200, 200, 210), (14, 16, 3, 1))
    pygame.draw.rect(s, (240, 206, 90), (19, 18, 4, 3))
    pygame.draw.rect(s, (255, 240, 150), (20, 19, 2, 1))
    pygame.draw.rect(s, (150, 140, 190), (23, 17, 3, 4))
    # 遮阳篷：红白条纹
    pygame.draw.polygon(s, (214, 64, 64), [(3, 11), (29, 11), (27, 16), (5, 16)])
    for i, x in enumerate(range(5, 28, 6)):
        pygame.draw.polygon(s, (240, 240, 236), [(x, 11), (x + 3, 11), (x + 2, 16), (x - 1, 16)])
    pygame.draw.polygon(s, (0, 0, 0), [(3, 11), (29, 11), (27, 16), (5, 16)], 1)
    pygame.draw.rect(s, (120, 80, 44), (2, 9, 28, 3))
    pygame.draw.rect(s, (0, 0, 0), (2, 9, 28, 3), 1)
    # 招牌
    pygame.draw.rect(s, (60, 40, 20), (10, 2, 12, 6))
    pygame.draw.rect(s, (255, 220, 110), (11, 3, 10, 4))
    pygame.draw.rect(s, (30, 20, 10), (10, 2, 12, 6), 1)
    # 支撑柱
    pygame.draw.rect(s, (90, 60, 34), (5, 16, 1, 12))
    pygame.draw.rect(s, (90, 60, 34), (26, 16, 1, 12))
    return finish(s, 1)


def make_quest_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.rect(s, (32, 26, 22), (4, 29, 24, 3))
    # 公告栏两根柱子
    pygame.draw.rect(s, (96, 62, 34), (8, 8, 2, 22))
    pygame.draw.rect(s, (96, 62, 34), (22, 8, 2, 22))
    # 木板
    pygame.draw.rect(s, (150, 104, 60), (4, 5, 24, 19))
    for y in range(8, 24, 4):
        pygame.draw.line(s, (112, 74, 40), (4, y), (28, y))
    pygame.draw.rect(s, (70, 46, 24), (4, 5, 24, 19), 1)
    # 顶部小屋顶
    pygame.draw.polygon(s, (170, 64, 54), [(2, 5), (16, 0), (30, 5)])
    pygame.draw.polygon(s, (0, 0, 0), [(2, 5), (16, 0), (30, 5)], 1)
    # 悬赏单
    pygame.draw.rect(s, (246, 238, 210), (8, 8, 7, 9))
    pygame.draw.rect(s, (40, 40, 40), (9, 10, 5, 1))
    pygame.draw.rect(s, (40, 40, 40), (9, 12, 4, 1))
    pygame.draw.rect(s, (180, 40, 40), (9, 14, 5, 1))
    pygame.draw.rect(s, (246, 238, 210), (17, 8, 8, 11))
    pygame.draw.rect(s, (40, 40, 40), (18, 10, 6, 1))
    pygame.draw.rect(s, (40, 40, 40), (18, 12, 5, 1))
    pygame.draw.rect(s, (40, 40, 40), (18, 14, 6, 1))
    pygame.draw.rect(s, (180, 40, 40), (18, 16, 4, 1))
    # 图钉
    pygame.draw.rect(s, (230, 200, 70), (11, 7, 1, 1))
    pygame.draw.rect(s, (230, 200, 70), (20, 7, 1, 1))
    return finish(s, 1)


def make_house_img():
    """商店房子：先用逻辑像素画 32x32 的房子，再放大 2 倍填满建筑占地。"""
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    draw_house(s, wall=(222, 196, 146), wall_dark=(178, 150, 104),
               roof=(182, 72, 56), roof_dark=(134, 46, 38), roof_light=(224, 116, 92),
               door=(120, 74, 38), sign="商", sign_color=(255, 214, 96))
    return finish(s, 2)


house_img = make_house_img()


def make_tree_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (14, 26, 14), (5, 24, 22, 7))
    pygame.draw.rect(s, (78, 50, 28), (14, 20, 4, 9))
    pygame.draw.rect(s, (52, 32, 18), (17, 20, 1, 9))
    pygame.draw.circle(s, (34, 92, 40), (16, 14), 11)
    pygame.draw.circle(s, (52, 126, 54), (13, 12), 8)
    pygame.draw.circle(s, (74, 158, 70), (12, 10), 5)
    pygame.draw.circle(s, (34, 92, 40), (23, 16), 6)
    pygame.draw.circle(s, (28, 74, 34), (16, 14), 11, 1)
    return finish(s, 1)


def make_rock_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (14, 26, 14), (5, 26, 22, 5))
    pygame.draw.ellipse(s, (108, 108, 116), (6, 14, 20, 14))
    pygame.draw.ellipse(s, (150, 150, 160), (8, 13, 12, 8))
    pygame.draw.ellipse(s, (128, 128, 138), (16, 18, 9, 8))
    pygame.draw.ellipse(s, (86, 86, 96), (6, 14, 20, 14), 1)
    return finish(s, 1)


def make_water_img():
    """水的 4 帧动画（32x32 图块）。"""
    frames = []
    for f in range(4):
        s = pygame.Surface((GRID_SIZE, GRID_SIZE), pygame.SRCALPHA)
        s.fill((26, 62, 104))
        for y in range(4, GRID_SIZE, 8):
            pygame.draw.rect(s, (34, 78, 126), (0, y, GRID_SIZE, 2))
        for i in range(4):
            x = (i * 11 + f * 3) % 32
            y = (i * 9 + 6) % 32
            pygame.draw.rect(s, (120, 186, 232), (x, y, 5, 1))
            pygame.draw.rect(s, (72, 140, 196), (x + 6, y + 1, 3, 1))
        for i in range(3):
            x = (i * 13 + 7 - f * 2) % 32
            y = (i * 7 + 20) % 32
            pygame.draw.rect(s, (150, 206, 240), (x, y, 3, 1))
        frames.append(s)
    return frames


def make_bush_img(fruit=False):
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (14, 26, 14), (4, 25, 24, 6))
    pygame.draw.ellipse(s, (44, 104, 48), (4, 16, 24, 13))
    pygame.draw.ellipse(s, (62, 130, 62), (8, 14, 15, 10))
    pygame.draw.ellipse(s, (80, 152, 74), (10, 15, 8, 5))
    if fruit:
        for x, y in ((9, 21), (15, 19), (21, 22)):
            pygame.draw.rect(s, (230, 70, 70), (x, y, 2, 2))
    return finish(s, 1)


def make_flower_img(color):
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.rect(s, (50, 120, 46), (15, 22, 1, 6))
    pygame.draw.rect(s, (50, 120, 46), (16, 25, 2, 1))
    pygame.draw.rect(s, (50, 120, 46), (13, 24, 2, 1))
    pygame.draw.rect(s, (50, 120, 46), (13, 18, 6, 1))   # 花瓣外圈
    pygame.draw.rect(s, (50, 120, 46), (13, 21, 6, 1))
    pygame.draw.rect(s, color, (14, 17, 4, 1))
    pygame.draw.rect(s, color, (13, 18, 1, 4))
    pygame.draw.rect(s, color, (18, 18, 1, 4))
    pygame.draw.rect(s, color, (14, 22, 4, 1))
    pygame.draw.rect(s, color, (15, 19, 2, 1))
    pygame.draw.rect(s, color, (15, 21, 2, 1))
    pygame.draw.rect(s, (255, 244, 150), (15, 19, 2, 2))
    return finish(s, 1)


def make_sprite(filename, fallback_color=(60, 60, 72), bg_level=185):
    """自动从图片抠图：去掉白底、右下角水印，并裁掉多余留白。

    只把“与画布边缘连通”的白色当作背景，
    这样被角色包住的白色（比如奶龙的肚皮、绵糯的白裙子）会保留下来。
    bg_level 越低，判定为背景的阈值越宽松（适合背景带渐变的图）。
    """
    try:
        img = pygame.image.load(resource_path(filename)).convert_alpha()
        w, h = img.get_size()

        def is_bg(px):
            r, g, b, a = px
            return a < 12 or (r > bg_level and g > bg_level and b > bg_level)

        # 从四周边缘开始泛洪，标记背景
        seen = [[False] * w for _ in range(h)]
        stack = []
        for x in range(w):
            stack.append((x, 0))
            stack.append((x, h - 1))
        for y in range(h):
            stack.append((0, y))
            stack.append((w - 1, y))
        while stack:
            x, y = stack.pop()
            if x < 0 or y < 0 or x >= w or y >= h or seen[y][x]:
                continue
            if not is_bg(img.get_at((x, y))):
                continue
            seen[y][x] = True
            img.set_at((x, y), (0, 0, 0, 0))
            stack.append((x + 1, y))
            stack.append((x - 1, y))
            stack.append((x, y + 1))
            stack.append((x, y - 1))

        # 右下角水印（"豆包AI生成"）单独清掉。
        # 水印是灰白色半透明文字，判定为"亮度高 + 不是纯黑主体"才清，
        # 避免误删角色脚部（比如鞋子的深色部分）。
        wm_x = int(w * 0.60)
        wm_y = int(h * 0.84)
        for x in range(wm_x, w):
            for y in range(wm_y, h):
                r, g_, b, a = img.get_at((x, y))
                if a < 240:
                    # 半透明 -> 水印
                    img.set_at((x, y), (0, 0, 0, 0))
                elif r > 150 and g_ > 150 and b > 150 and abs(r - b) < 30:
                    # 不透明但发灰白 -> 水印笔画
                    img.set_at((x, y), (0, 0, 0, 0))

        bbox = img.get_bounding_rect(min_alpha=40)
        if bbox.width > 8 and bbox.height > 8:
            img = img.subsurface(bbox).copy()
        return img
    except Exception:
        surf = pygame.Surface((32, 32), pygame.SRCALPHA)
        surf.fill(fallback_color)
        pygame.draw.rect(surf, (220, 70, 40), (8, 8, 16, 16))
        return surf


def make_hero_img():
    return make_sprite("hero.png", (60, 60, 72))


def fit_image(img, max_side):
    """等比缩放到不超过 max_side，且保持像素风锐利。"""
    w, h = img.get_size()
    k = max_side / max(w, h)
    return pygame.transform.smoothscale(img, (max(1, int(w * k)), max(1, int(h * k))))


def make_outline(img, color=(14, 8, 6), width=2):
    """沿精灵轮廓向外扩散 width 像素，得到一圈柔和的亮色描边。"""
    w, h = img.get_size()
    mask = pygame.mask.from_surface(img, 60)
    layer = pygame.Surface((w + width * 2, h + width * 2), pygame.SRCALPHA)
    body = mask.to_surface(setcolor=color + (255,), unsetcolor=(0, 0, 0, 0))
    for dy in range(width * 2 + 1):
        for dx in range(width * 2 + 1):
            layer.blit(body, (dx, dy))
    layer.blit(img, (width, width))
    return layer


GRID_SIZE = 32
MAP_GRID_W = 20
MAP_GRID_H = 15
WORLD_SCALE = 1.25      # 地图世界渲染倍率（越大越近、视野越小）

# ==========================================
# 草药 & 药水合成
# ==========================================
# 草药：地图上采集
HERBS = {
    "苜蓿草": {"desc": "常见的草原草药", "color": (140, 220, 120)},
    "月光花": {"desc": "夜里泛着微光的稀罕花", "color": (190, 200, 255)},
    "仙人掌果": {"desc": "荒漠里多汁的果实", "color": (120, 210, 110)},
    "炎心花": {"desc": "生于沙丘的炽热花朵", "color": (255, 140, 70)},
}

# 药水：用草药合成，提供战斗中的临时增益
POTIONS = {
    "力量药水": {
        "recipe": {"苜蓿草": 2}, "desc": "战斗中攻击力 +50%，持续 5 回合",
        "buff": {"atk_mult": 1.5, "turns": 5}, "color": (255, 120, 90),
    },
    "守护药水": {
        "recipe": {"月光花": 1, "苜蓿草": 1}, "desc": "战斗中防御力 +100%，持续 5 回合",
        "buff": {"def_mult": 2.0, "turns": 5}, "color": (120, 170, 255),
    },
    "疾风药水": {
        "recipe": {"仙人掌果": 2}, "desc": "本场战斗每回合回复 5% 最大 HP", "buff": {"regen_hp": 0.05, "turns": 8},
        "color": (120, 255, 200),
    },
    "烈焰药水": {
        "recipe": {"炎心花": 1, "仙人掌果": 1}, "desc": "战斗中攻击额外附带 20% 固定伤害",
        "buff": {"burn": 0.2, "turns": 5}, "color": (255, 170, 60),
    },
}

# 战斗中生效的 buff：{"atk_mult","def_mult","regen_hp","burn","turns"}
active_buff = {"turns": 0}

# --- 素材 ---
# 地图上的角色约 1.5 格高（48px 左右），否则 32px 的地图里几乎看不见
MAP_CHAR_H = 48


def _trim_transparent(img):
    """裁掉四周完全透明的多余边，让角色主体占满画布。"""
    try:
        rect = img.get_bounding_rect(min_alpha=12)
        if rect.width > 4 and rect.height > 4:
            return img.subsurface(rect).copy()
    except Exception:
        pass
    return img


def build_hero_sprites(src):
    """把一张主角图做成地图小图 + 战斗立绘。

    关键：先把透明边裁掉，保证不同服装的角色主体一样大，
    否则换皮肤后看起来会"挤"或者比例不一致。
    """
    clean = _trim_transparent(src)
    return (make_outline(fit_image(clean, MAP_CHAR_H), (20, 12, 16), 1),
            fit_image(clean, 150))


# 服装：默认贝利亚 + 商店售卖的绵糯
COSTUME_DEFAULT = "贝利亚"
COSTUME_MIANNUO = "绵糯"
COSTUME_IMAGES = {
    COSTUME_DEFAULT: make_hero_img(),
    COSTUME_MIANNUO: make_sprite("绵糯.png", (240, 200, 60), bg_level=235),
}
COSTUME_PRICE = {COSTUME_DEFAULT: 0, COSTUME_MIANNUO: 9999}
# 预生成两种服装的图（地图小图, 战斗立绘）
COSTUME_SPRITES = {k: build_hero_sprites(v) for k, v in COSTUME_IMAGES.items()}

current_costume = COSTUME_DEFAULT
owned_costumes = {COSTUME_DEFAULT}


def costume_sprites():
    """当前服装的 (地图小图, 战斗立绘)。"""
    return COSTUME_SPRITES.get(current_costume, COSTUME_SPRITES[COSTUME_DEFAULT])


hero_src = COSTUME_IMAGES[COSTUME_DEFAULT]
hero_img, hero_battle_img = costume_sprites()
thief_src = make_sprite("thief.png", (60, 180, 220))
thief_img = make_outline(fit_image(thief_src, MAP_CHAR_H), (16, 24, 36), 1)      # 山贼：深蓝描边
# 精英怪奶龙：体型比山贼更大，金色描边
boss_src = make_sprite("boss.png", (240, 200, 60))
boss_img = make_outline(fit_image(boss_src, MAP_CHAR_H + 10), (120, 70, 0), 1)
# 战斗立绘
thief_battle_img = fit_image(thief_src, 150)
boss_battle_img = fit_image(boss_src, 190)


def set_costume(name):
    """切换主角服装（会刷新所有用到立绘的地方）。"""
    global current_costume, hero_img, hero_battle_img, hero_src
    if name not in COSTUME_SPRITES:
        return False
    current_costume = name
    owned_costumes.add(name)
    hero_img, hero_battle_img = costume_sprites()
    hero_src = COSTUME_IMAGES[name]
    return True

shop_img = house_img
quest_img = make_quest_img()
tree_img = make_tree_img()
rock_img = make_rock_img()
bush_img = make_bush_img(False)
bush_fruit_img = make_bush_img(True)
water_frames = make_water_img()
flower_imgs = [make_flower_img(c) for c in ((240, 90, 140), (250, 220, 90), (170, 130, 255))]


def make_cactus_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (150, 120, 70), (7, 27, 18, 5))
    body = (74, 140, 84)
    light = (104, 176, 108)
    dark = (52, 104, 62)
    # 主干
    pygame.draw.rect(s, body, (14, 8, 6, 20))
    pygame.draw.rect(s, dark, (14, 8, 1, 20))
    pygame.draw.rect(s, light, (17, 8, 2, 20))
    # 左右枝
    pygame.draw.rect(s, body, (7, 14, 7, 4))
    pygame.draw.rect(s, body, (8, 8, 3, 8))
    pygame.draw.rect(s, body, (20, 17, 6, 4))
    pygame.draw.rect(s, body, (23, 11, 3, 8))
    # 刺
    for y in range(10, 27, 4):
        pygame.draw.rect(s, (230, 230, 190), (13, y, 1, 1))
        pygame.draw.rect(s, (230, 230, 190), (21, y + 2, 1, 1))
    # 顶花
    pygame.draw.rect(s, (250, 130, 160), (15, 6, 4, 3))
    return s


def make_deadwood_img():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (150, 120, 70), (6, 27, 20, 5))
    wood = (122, 96, 66)
    dark = (86, 66, 44)
    pygame.draw.rect(s, wood, (15, 12, 3, 18))
    pygame.draw.rect(s, dark, (15, 12, 1, 18))
    pygame.draw.polygon(s, wood, [(16, 16), (8, 10), (9, 8), (18, 14)])
    pygame.draw.polygon(s, wood, [(18, 20), (25, 13), (26, 15), (19, 22)])
    pygame.draw.rect(s, dark, (9, 8, 2, 1))
    return s


def make_herb_img(color, glow=False):
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    dk = tuple(max(0, c - 70) for c in color)
    pygame.draw.ellipse(s, (40, 40, 30, 90), (8, 26, 16, 4))
    # 三片叶子
    pygame.draw.polygon(s, dk, [(16, 26), (10, 16), (13, 14), (17, 24)])
    pygame.draw.polygon(s, color, [(16, 24), (20, 13), (23, 15), (18, 26)])
    pygame.draw.polygon(s, dk, [(15, 26), (8, 20), (10, 18), (17, 25)])
    # 花/果
    pygame.draw.circle(s, color, (21, 12), 3)
    pygame.draw.circle(s, (255, 255, 230), (21, 12), 1)
    if glow:
        g = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.circle(g, color + (70,), (21, 12), 7)
        s.blit(g, (0, 0))
    return pygame.transform.scale(s, (32, 32))


cactus_img = make_cactus_img()
deadwood_img = make_deadwood_img()
herb_imgs = {name: make_herb_img(HERBS[name]["color"], name in ("月光花", "炎心花"))
             for name in HERBS}


def make_portal_img(ticks):
    """传送阵：旋转的紫色法阵。"""
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    center = (32, 30)
    pygame.draw.ellipse(s, (150, 120, 70), (8, 46, 48, 12))
    for i, r in enumerate((26, 19, 12)):
        col = (120, 90, 210) if i % 2 == 0 else (170, 140, 255)
        pygame.draw.ellipse(s, col, (center[0] - r, center[1] - r // 2, r * 2, r), 2)
    # 旋转的符文点
    for i in range(6):
        ang = ticks * 0.06 + i * 60
        v = pygame.math.Vector2(1, 0).rotate(ang)
        px = int(center[0] + v.x * 23 - 2)
        py = int(center[1] + v.y * 11 - 2)
        pygame.draw.circle(s, (220, 200, 255), (px, py), 2)
    # 中心光柱
    glow = pygame.Surface((64, 64), pygame.SRCALPHA)
    pulse = 10 + int(3 * pygame.math.Vector2(1, 0).rotate(ticks * 0.1).y)
    pygame.draw.ellipse(glow, (180, 150, 255, 90), (32 - pulse, 30 - pulse // 2, pulse * 2, pulse))
    return s, glow


def draw_text(surf, text, x, y, color=(220, 220, 180)):
    img = font.render(text, False, color)
    surf.blit(img, (x, y))


def draw_bar(surf, x, y, w, h, value, max_value, color):
    pygame.draw.rect(surf, (60, 60, 60), (x, y, w, h))
    if max_value > 0:
        fill = int(w * value / max_value)
        if fill > 0:
            pygame.draw.rect(surf, color, (x, y, fill, h))
    pygame.draw.rect(surf, (200, 200, 200), (x, y, w, h), 1)


def draw_text_big(surf, text, x, y, color=(255, 240, 200), f=None):
    img = (f or font_big).render(text, False, color)
    surf.blit(img, (x, y))
    return img.get_width()


def draw_bar_fancy(surf, x, y, w, h, value, max_value, color, back=(40, 20, 24)):
    """带描边、内高光和渐变的血条，比纯色块好看。"""
    pygame.draw.rect(surf, (12, 12, 14), (x - 1, y - 1, w + 2, h + 2))
    pygame.draw.rect(surf, back, (x, y, w, h))
    if max_value > 0 and value > 0:
        fill = max(1, int(w * value / max_value))
        pygame.draw.rect(surf, color, (x, y, fill, h))
        light = tuple(min(255, c + 55) for c in color)
        pygame.draw.rect(surf, light, (x, y, fill, max(1, h // 3)))
    pygame.draw.rect(surf, (190, 190, 200), (x, y, w, h), 1)


def draw_panel(surf, rect, alpha=226, border=(214, 186, 120)):
    """通用的深色面板：底色 + 金色描边 + 顶部亮线。"""
    x, y, w, h = rect
    s = pygame.Surface((w, h))
    s.set_alpha(alpha)
    s.fill((14, 16, 22))
    surf.blit(s, (x, y))
    pygame.draw.rect(surf, border, rect, 1)
    pygame.draw.line(surf, tuple(min(255, c + 30) for c in border), (x + 1, y + 1), (x + w - 2, y + 1))


def draw_scene_bg(surf, theme, ticks):
    """战斗 / 商店共用的场景背景：渐变天空 + 远景剪影 + 地面。"""
    top, bottom = theme["sky_top"], theme["sky_bot"]
    for i in range(SCREEN_H):
        k = i / SCREEN_H
        col = (int(top[0] + (bottom[0] - top[0]) * k),
               int(top[1] + (bottom[1] - top[1]) * k),
               int(top[2] + (bottom[2] - top[2]) * k))
        pygame.draw.line(surf, col, (0, i), (SCREEN_W, i))

    horizon = theme["horizon"]
    # 远景山丘
    for off, col in ((0, theme["hill_far"]), (18, theme["hill_near"])):
        pts = [(0, horizon + off)]
        for i in range(0, SCREEN_W + 1, 20):
            h = int(14 * pygame.math.Vector2(1, 0).rotate(i * 0.9 + off * 3).y)
            pts.append((i, horizon + off - 12 + h))
        pts.append((SCREEN_W, horizon + off + 40))
        pts.append((0, horizon + off + 40))
        pygame.draw.polygon(surf, col, pts)

    # 地面
    pygame.draw.rect(surf, theme["floor"], (0, horizon, SCREEN_W, SCREEN_H - horizon))
    pygame.draw.rect(surf, theme["floor_edge"], (0, horizon, SCREEN_W, 3))
    for row in range(4):
        y = horizon + 14 + row * 26
        if y > SCREEN_H:
            break
        pygame.draw.line(surf, theme["floor_line"], (0, y), (SCREEN_W, y))

    # 飘动的粒子（尘埃 / 萤火）
    rng = random.Random(7)
    for i in range(26):
        px = (rng.randint(0, SCREEN_W) + ticks // (18 + i % 7)) % SCREEN_W
        py = horizon - 40 + (rng.randint(0, 140) + ticks // (30 + i % 5)) % 140
        a = 90 + int(60 * pygame.math.Vector2(1, 0).rotate(ticks * 0.3 + i * 40).y)
        dot = pygame.Surface((3, 3), pygame.SRCALPHA)
        pygame.draw.circle(dot, theme["particle"] + (max(30, a),), (1, 1), 1)
        surf.blit(dot, (px, py))


def draw_button(surf, rect, label, selected, base=(70, 54, 30), hi=(196, 138, 46)):
    x, y, w, h = rect
    pygame.draw.rect(surf, (10, 10, 12), (x - 1, y - 1, w + 2, h + 2))
    pygame.draw.rect(surf, hi if selected else base, rect)
    if selected:
        pygame.draw.rect(surf, (255, 226, 140), rect, 1)
        pygame.draw.rect(surf, (255, 246, 200), (x + 3, y + 2, w - 6, 1))
    else:
        pygame.draw.rect(surf, (130, 110, 76), rect, 1)
    tw = font.size(label)[0]
    draw_text(surf, label, x + (w - tw) // 2, y + (h - 13) // 2,
              (255, 248, 210) if selected else (196, 190, 170))


# ==========================================
# 游戏数据
# ==========================================
GAME_TITLE = "贝利亚大战奶龙"
game_state = "login"       # login 登录界面 / map / battle / shop
# 登录界面的子状态：home 主菜单 / load 读档列表
login_screen = "home"
login_index = 0
title_timer = 0            # 主菜单的装饰动画计时
camera_x = 0
camera_y = 0

hero_grid_x, hero_grid_y = 3, 6
quest_need = 3
quest_kills = 0          # 兼容旧存档字段（悬赏系统已重做，保留读取）
map_clear_count = 0      # 兼容旧存档字段（现改为每区域独立统计 region_clears）

# ==========================================
# 装备体系：白 → 绿 → 紫 → 橙 → 红
#   每个系列都有 武器 / 防具 / 戒指 三件，集齐三件触发套装加成
#   红色 = 无双系列，带特殊效果：10% 概率额外造成 30% 固定伤害
# ==========================================
RARITY = {
    "white": {"label": "白", "color": (235, 235, 235), "name": "粗铁"},
    "green": {"label": "绿", "color": (110, 230, 110), "name": "翠影"},
    "purple": {"label": "紫", "color": (190, 130, 255), "name": "幽紫"},
    "orange": {"label": "橙", "color": (255, 165, 50), "name": "炽橙"},
    "red": {"label": "红", "color": (255, 80, 80), "name": "无双"},
}
RARITY_ORDER = ["white", "green", "purple", "orange", "red"]

# 各品质的基础倍率（价格 / 属性都按它放大）
RARITY_POWER = {"white": 1, "green": 2.2, "purple": 4, "orange": 8, "red": 16}

# 红色无双套装效果：攻击时 10% 概率额外造成 30% 固定伤害
FEIWU_CHANCE = 0.10
FEIWU_EXTRA = 0.30

# 三件套类型
EQUIP_SLOTS = {"weapon": "武器", "armor": "防具", "ring": "戒指"}

# 每个系列的三件装备（按品质生成数值）
def _build_equipment():
    """生成五档装备，返回 {名称: 装备数据}。

    价格随品质呈指数级拉开，红色武器远超一次清图的收益，
    必须长期刷钱/刷荒漠才买得起。
    """
    base = {
        "weapon": {"suffix": "之刃", "atk": 6, "price": 90},
        "armor": {"suffix": "战甲", "defense": 4, "price": 76},
        "ring": {"suffix": "指环", "mp_regen": 1, "price": 110},
    }
    # 价格单独用更陡的倍率，早期装备便宜好上手，顶级装备很贵
    PRICE_POWER = {"white": 1, "green": 2.6, "purple": 6.5, "orange": 17, "red": 46}
    table = {}
    for rk in RARITY_ORDER:
        power = RARITY_POWER[rk]
        prefix = RARITY[rk]["name"]
        for slot, cfg in base.items():
            name = prefix + cfg["suffix"]
            data = {
                "name": name, "slot": slot, "rarity": rk,
                "price": int(cfg["price"] * PRICE_POWER[rk]),
                "atk": 0, "defense": 0, "mp_regen": 0,
            }
            if slot == "weapon":
                data["atk"] = round(cfg["atk"] * power)
            elif slot == "armor":
                data["defense"] = round(cfg["defense"] * power)
            else:
                data["mp_regen"] = max(1, round(cfg["mp_regen"] * power))
            table[name] = data
    return table


EQUIPMENT = _build_equipment()

# 兼容旧版本装备名：映射到新装备
LEGACY_EQUIP_MAP = {
    "铁剑": "粗铁之刃", "精钢长剑": "翠影之刃", "暗影之刃": "幽紫之刃",
    "布甲": "粗铁战甲", "锁子甲": "翠影战甲", "玄铁重甲": "幽紫战甲",
    "蓝晶戒指": "粗铁指环",
}

# 套装加成（集齐同一系列三件）
SET_BONUS = {
    "white": {"atk": 6, "defense": 4, "desc": "攻击+6 防御+4"},
    "green": {"atk": 14, "defense": 9, "desc": "攻击+14 防御+9"},
    "purple": {"atk": 26, "defense": 17, "desc": "攻击+26 防御+17"},
    "orange": {"atk": 52, "defense": 34, "desc": "攻击+52 防御+34"},
    "red": {"atk": 100, "defense": 65, "desc": "攻击+100 防御+65 · 无双一击"},
}

# 派生的查询表（保持旧代码结构可用）
WEAPON_ATK = {n: d["atk"] for n, d in EQUIPMENT.items() if d["slot"] == "weapon"}
ARMOR_DEF = {n: d["defense"] for n, d in EQUIPMENT.items() if d["slot"] == "armor"}
RING_MP_REGEN = {n: d["mp_regen"] for n, d in EQUIPMENT.items() if d["slot"] == "ring"}


def equip_info(name):
    """取装备数据；支持旧名字映射。"""
    if name in EQUIPMENT:
        return EQUIPMENT[name]
    old = LEGACY_EQUIP_MAP.get(name)
    if old:
        return EQUIPMENT[old]
    return None


def equip_rarity(name):
    d = equip_info(name)
    return d["rarity"] if d else None


def equipment_sets():
    """返回当前已激活的套装列表 [(rarity, bonus), ...]。"""
    equipped = [player_data.get("weapon"), player_data.get("armor"), player_data.get("ring")]
    counts = {}
    for n in equipped:
        rk = equip_rarity(n)
        if rk:
            counts[rk] = counts.get(rk, 0) + 1
    return [(rk, SET_BONUS[rk]) for rk in RARITY_ORDER if counts.get(rk, 0) >= 3]

default_player = {
    "name": "贝利亚",
    "level": 1, "exp": 0, "max_exp": 50,
    "gold": 50,
    "inventory": {"金疮药": 2},
    "base_atk": 10, "base_defense": 3,
    "weapon": None, "armor": None, "ring": None,
    "max_hp": 50, "max_mp": 20,
    "hp": 50, "mp": 20
}
player_data = default_player.copy()
player_data["inventory"] = default_player["inventory"].copy()

default_enemies = [
    {"gx": 5, "gy": 3},
    {"gx": 12, "gy": 5},
    {"gx": 8, "gy": 8},
    {"gx": 15, "gy": 10},
    {"gx": 3, "gy": 12},
    {"gx": 17, "gy": 7}
]
map_enemies = [e.copy() for e in default_enemies]
region_herbs = []          # 当前地图上的草药 [{"gx","gy","herb"}]

# ==========================================
# 敌人种类
#   hp/atk/defense 属性、gold/exp 奖励区间、drops 掉落概率
#   quest_weight  : 击杀时算几次悬赏进度
#   spawn 数量     : 地图上同时存在的数量
# ==========================================
ENEMY_KINDS = {
    "thief": {
        "name": "水灵山贼",
        "hp": 45, "atk": 9, "defense": 4,
        "gold": (4, 9), "exp": (15, 25),
        "drops": [("金疮药", 0.35), ("圣水", 0.20)],
        "quest_weight": 1,
        "spawn": (4, 6),
    },
    "boss": {
        "name": "奶龙",
        "title": "精英",
        "hp": 140, "atk": 18, "defense": 10,
        "gold": (22, 38), "exp": (60, 90),
        "drops": [("金疮药", 0.80), ("圣水", 0.60), ("苜蓿草", 0.50)],
        "quest_weight": 3,
        "spawn": (1, 1),
    },
}

# 兼容旧存档：敌人只存了坐标，这里统一变成 {"gx","gy","kind"}
for _e in map_enemies:
    _e.setdefault("kind", "thief")

def make_shop_items():
    """商店货架：消耗品 + 五档装备（价格跨度大，红色为顶级）。"""
    items = [
        {"name": "金疮药", "price": 10, "desc": "恢复20HP", "type": "consumable"},
        {"name": "圣水", "price": 12, "desc": "恢复15MP", "type": "consumable"},
    ]
    for rk in RARITY_ORDER:
        for name, d in EQUIPMENT.items():
            if d["rarity"] != rk:
                continue
            if d["slot"] == "weapon":
                desc = f"攻击力+{d['atk']}"
            elif d["slot"] == "armor":
                desc = f"防御力+{d['defense']}"
            else:
                desc = f"每回合回{d['mp_regen']}MP"
            items.append({"name": name, "price": d["price"], "desc": desc,
                          "type": d["slot"], "rarity": rk})
    # 服装：购买后替换主角外观（最高档商品）
    # 贝利亚是默认皮肤，价格 0，已拥有，随时可以免费换回
    items.append({"name": COSTUME_DEFAULT, "price": 0,
                  "desc": "初始外观，随时可免费换回", "type": "costume"})
    items.append({"name": COSTUME_MIANNUO, "price": COSTUME_PRICE[COSTUME_MIANNUO],
                  "desc": "购买后替换主角外观", "type": "costume"})
    return items


shop_items = make_shop_items()


# ==========================================
# 悬赏任务（悬赏栏可选）
# ==========================================
QUEST_DEFS = [
    {"id": "q_kill", "name": "清剿山贼", "target": 3,
     "desc": "击败 3 只敌人", "gold": 60, "exp": 40, "item": ("金疮药", 2)},
    {"id": "q_boss", "name": "讨伐奶龙", "target": 1,
     "desc": "击败 1 只精英奶龙", "gold": 160, "exp": 110, "item": ("圣水", 2)},
    {"id": "q_herb", "name": "采集草药", "target": 4,
     "desc": "采集 4 份草药", "gold": 90, "exp": 55, "item": ("苜蓿草", 2)},
    {"id": "q_clear", "name": "清空地图", "target": 1,
     "desc": "清空当前区域所有敌人", "gold": 220, "exp": 140, "item": ("炎心花", 1)},
]
quest_active = None        # 当前接取的任务 id
quest_progress = 0
quest_done = set()         # 已完成的任务 id（可重复接）
quest_index = 0            # 悬赏栏光标
craft_index = 0            # 合成界面光标
portal_index = 0           # 传送阵光标

player, enemy, log_lines, turn = None, None, [], "player"
anim_state = "idle"
anim_timer = 0
dmg_popup = None
feiwu_fx = {"timer": 0}    # 无双一击特效计时
loot_text = ""
bag_open = False
bag_index = 0
shop_index = 0
equip_open = False
equip_index = 0
big_map_open = False

pre_battle_hp = 0
pre_battle_mp = 0
battle_enemy_pos = None
battle_kind = "thief"      # 当前战斗的敌人类型

toast_msg = ""
toast_timer = 0

# ==========================================
# 地图地形生成
# ==========================================
# 图块类型: 0草地 1草丛 2花 3树 4岩石 5灌木 6水 7土路
#           8沙地 9沙丘 10仙人掌 11枯木 12绿洲
T_GRASS, T_TALL, T_FLOWER, T_TREE, T_ROCK, T_BUSH, T_WATER, T_PATH = range(8)
T_SAND, T_DUNE, T_CACTUS, T_DEADWOOD, T_OASIS = range(8, 13)
BLOCKING = {T_TREE, T_ROCK, T_WATER, T_CACTUS, T_DEADWOOD, T_OASIS}

# ==========================================
# 区域（地图）定义
#   unlock_clear : 需要在上一区域清图多少次才能解锁
#   enemy_power  : 敌人强度倍率
#   reward       : 金币/经验倍率
# ==========================================
REGIONS = {
    "grass": {
        "name": "翠绿草原", "short": "草原", "order": 0, "unlock_clear": 0,
        "enemy_power": 1.0, "reward": 1.0,
        "herbs": [("苜蓿草", 0.55), ("月光花", 0.3)],
        "theme": "grass",
        "desc": "山贼出没的青草平原，草药丰富。",
    },
    "desert": {
        "name": "灼热荒漠", "short": "荒漠", "order": 1, "unlock_clear": 1,
        "enemy_power": 1.6, "reward": 1.8,
        "herbs": [("仙人掌果", 0.5), ("炎心花", 0.35)],
        "theme": "desert",
        "desc": "烈日下的沙海，敌手更强，奖励也更丰厚。",
    },
}
REGION_ORDER = sorted(REGIONS, key=lambda k: REGIONS[k]["order"])
current_region = "grass"
region_clears = {k: 0 for k in REGIONS}     # 每个区域各自已清图次数
region_visited = {"grass": True}            # 已到访过的区域

# 建筑坐标由区域决定（每张图布局一致）
shop_gx, shop_gy = 2, 3
quest_gx, quest_gy = 18, 3
portal_gx, portal_gy = 10, 12        # 传送阵
alchemy_gx, alchemy_gy = 13, 8       # 合成台（地图中部空地）
hero_start = (3, 6)

# 建筑物占地（网格），值用于在图上绘制完整房子
building_tiles = {}  # (gx, gy) -> "shop" / "quest" / "portal" / "alchemy"
shop_tiles = {}
quest_tiles = {}
portal_tiles = set()
alchemy_tiles = set()


def add_building(kind, gx, gy):
    tiles = {(gx, gy), (gx + 1, gy), (gx, gy + 1), (gx + 1, gy + 1)}
    for t in tiles:
        building_tiles[t] = kind
    return tiles


shop_tiles = add_building("shop", shop_gx, shop_gy)
quest_tiles = add_building("quest", quest_gx, quest_gy)
portal_tiles = add_building("portal", portal_gx, portal_gy)
alchemy_tiles = add_building("alchemy", alchemy_gx, alchemy_gy)

# 角色、敌人、建筑必须可达的格子
occupied_spots = {hero_start, (shop_gx, shop_gy), (quest_gx, quest_gy),
                  (portal_gx, portal_gy), (alchemy_gx, alchemy_gy)}


def is_reserved(gx, gy):
    """建筑占格及紧邻格附近不放障碍，免得挡住门口。"""
    for t in building_tiles:
        if abs(gx - t[0]) <= 1 and abs(gy - t[1]) <= 1:
            return True
    return False


def gen_terrain(region="grass"):
    tiles = {}
    rng = random.Random(20260204 if region == "grass" else 77001)
    desert = region == "desert"

    if desert:
        # 荒漠的绿洲
        oasis = [(15, 10), (16, 10), (15, 11), (16, 11)]
        for x, y in oasis:
            tiles[(x, y)] = T_OASIS
    else:
        # 小池塘（左下）
        pond = [(0, 12), (1, 11), (2, 11), (1, 12), (2, 12), (3, 12), (1, 13), (2, 13)]
        for x, y in pond:
            tiles[(x, y)] = T_WATER

    # 土路：出生点向上到商店，再向右到悬赏栏，向下到传送阵
    for y in range(shop_gy + 2, hero_start[1] + 1):
        tiles[(hero_start[0], y)] = T_PATH
    for x in range(hero_start[0], quest_gx + 1):
        tiles[(x, shop_gy + 2)] = T_PATH
    for y in range(shop_gy + 2, quest_gy + 2):
        tiles[(quest_gx, y)] = T_PATH
    for y in range(shop_gy + 2, portal_gy + 2):
        tiles[(portal_gx, y)] = T_PATH
    for x in range(portal_gx, hero_start[0] - 1, -1):
        tiles[(x, portal_gy + 2)] = T_PATH

    for gx in range(MAP_GRID_W):
        for gy in range(MAP_GRID_H):
            if (gx, gy) in tiles:
                continue
            if (gx, gy) in building_tiles or is_reserved(gx, gy):
                tiles[(gx, gy)] = T_SAND if desert else T_GRASS
                continue
            if (gx, gy) in occupied_spots:
                tiles[(gx, gy)] = T_SAND if desert else T_GRASS
                continue
            edge = gx == 0 or gy == 0 or gx == MAP_GRID_W - 1 or gy == MAP_GRID_H - 1
            r = rng.random()
            if desert:
                # 荒漠：大片沙地 + 沙丘 + 仙人掌 + 枯木 + 岩石
                if edge and r < 0.35:
                    tiles[(gx, gy)] = T_ROCK
                elif r < 0.16:
                    tiles[(gx, gy)] = T_DUNE
                elif r < 0.26:
                    tiles[(gx, gy)] = T_CACTUS
                elif r < 0.32:
                    tiles[(gx, gy)] = T_DEADWOOD
                elif r < 0.40:
                    tiles[(gx, gy)] = T_ROCK
                elif r < 0.52:
                    tiles[(gx, gy)] = T_DUNE
                else:
                    tiles[(gx, gy)] = T_SAND
            else:
                # 草原边缘多种树
                if edge and r < 0.55:
                    tiles[(gx, gy)] = T_TREE
                elif r < 0.12:
                    tiles[(gx, gy)] = T_TREE
                elif r < 0.17:
                    tiles[(gx, gy)] = T_ROCK
                elif r < 0.30:
                    tiles[(gx, gy)] = T_BUSH
                elif r < 0.45:
                    tiles[(gx, gy)] = T_TALL
                elif r < 0.52:
                    tiles[(gx, gy)] = T_FLOWER
                else:
                    tiles[(gx, gy)] = T_GRASS
    return tiles


terrain = None


def is_walkable(gx, gy):
    if gx < 0 or gy < 0 or gx >= MAP_GRID_W or gy >= MAP_GRID_H:
        return False
    if terrain.get((gx, gy), T_GRASS) in BLOCKING:
        return False
    if (gx, gy) in building_tiles:
        return False
    return True


def reachable_from(start):
    seen = {start}
    stack = [start]
    while stack:
        cx, cy = stack.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (cx + dx, cy + dy)
            if n not in seen and is_walkable(*n):
                seen.add(n)
                stack.append(n)
    return seen


BUILDING_ORIGIN = {
    "shop": lambda: (shop_gx, shop_gy),
    "quest": lambda: (quest_gx, quest_gy),
    "portal": lambda: (portal_gx, portal_gy),
    "alchemy": lambda: (alchemy_gx, alchemy_gy),
}
BUILDING_TILESET = {
    "shop": lambda: shop_tiles,
    "quest": lambda: quest_tiles,
    "portal": lambda: portal_tiles,
    "alchemy": lambda: alchemy_tiles,
}


def building_origin(kind):
    return BUILDING_ORIGIN[kind]()


def door_tiles(kind, tileset=None):
    """建筑门口：占地正下方两格 + 正上方两格，取可通行的那些。"""
    gx, gy = building_origin(kind)
    cand = [(gx, gy + 2), (gx + 1, gy + 2), (gx, gy - 1), (gx + 1, gy - 1)]
    return [c for c in cand if is_walkable(*c)]


def near_building(kind):
    """玩家能否和建筑交互：站在占地格上（理论上到不了）或者站在它门口。"""
    tiles = BUILDING_TILESET[kind]()
    if (hero_grid_x, hero_grid_y) in tiles:
        return True
    return (hero_grid_x, hero_grid_y) in door_tiles(kind)


def init_map(region=None):
    """生成地形并确保各建筑都走得到；敌人和草药在可达格子上摆放。"""
    global terrain, map_enemies, region_herbs
    if region is None:
        region = current_region
    start = hero_start
    for _ in range(80):
        terrain = gen_terrain(region)
        if not is_walkable(*start):
            continue
        area = reachable_from(start)
        doors_ok = all(any(d in area for d in door_tiles(k))
                       for k in ("shop", "quest", "portal", "alchemy"))
        if doors_ok and len(area) > 100:
            break
    area = sorted(reachable_from(start))
    random.shuffle(area)
    spots = []
    taken = set()
    for p in area:
        if abs(p[0] - start[0]) + abs(p[1] - start[1]) < 3:
            continue
        if any(abs(p[0] - s[0]) + abs(p[1] - s[1]) < 2 for s in spots):
            continue
        spots.append(p)
        taken.add(p)
    map_enemies = build_enemy_roster(spots, start)
    region_herbs = spawn_herbs(region, area, taken)


def spawn_herbs(region, area, occupied):
    """在可走格子上随机布置草药。"""
    herbs = []
    cfg = REGIONS[region]["herbs"]
    count = random.randint(3, 5)
    for p in area:
        if len(herbs) >= count:
            break
        if p in occupied:
            continue
        if abs(p[0] - hero_start[0]) + abs(p[1] - hero_start[1]) < 2:
            continue
        if any(abs(p[0] - h["gx"]) + abs(p[1] - h["gy"]) < 2 for h in herbs):
            continue
        # 按权重挑一种草药
        total = sum(w for _, w in cfg)
        r = random.random() * total
        acc = 0
        for name, w in cfg:
            acc += w
            if r <= acc:
                herbs.append({"gx": p[0], "gy": p[1], "herb": name})
                break
    return herbs


def build_enemy_roster(positions, start=None):
    """按刷新计划把类型分配到可走格子上。
    精英怪（boss）优先放到离出生点最远的格子，其余位置随机分给普通怪。"""
    if start is None:
        start = (hero_grid_x, hero_grid_y)
    if not positions:
        return []
    pos = list(positions)
    kinds = []
    for key, cfg in ENEMY_KINDS.items():
        kinds.extend([key] * random.randint(*cfg["spawn"]))

    roster = []
    if "boss" in kinds:
        kinds.remove("boss")
        pos.sort(key=lambda p: -(abs(p[0] - start[0]) + abs(p[1] - start[1])))
        gx, gy = pos.pop(0)
        roster.append({"gx": gx, "gy": gy, "kind": "boss"})

    random.shuffle(pos)
    for kind in kinds:
        if not pos:
            break
        gx, gy = pos.pop(0)
        roster.append({"gx": gx, "gy": gy, "kind": kind})
    return roster


def show_toast(msg):
    global toast_msg, toast_timer
    toast_msg = msg
    toast_timer = 90


def get_set_bonus_atk():
    return sum(b["atk"] for _, b in equipment_sets())


def get_set_bonus_def():
    return sum(b["defense"] for _, b in equipment_sets())


def has_feiwu_set():
    """是否集齐红色无双三件套（触发 10% 概率 30% 固定伤害）。"""
    return any(rk == "red" for rk, _ in equipment_sets())


def get_total_atk():
    atk = player_data["base_atk"]
    d = equip_info(player_data["weapon"])
    if d:
        atk += d["atk"]
    atk += get_set_bonus_atk()
    return atk


def get_total_def():
    dfs = player_data["base_defense"]
    d = equip_info(player_data["armor"])
    if d:
        dfs += d["defense"]
    dfs += get_set_bonus_def()
    return dfs


def get_mp_regen():
    d = equip_info(player_data["ring"])
    return d["mp_regen"] if d else 0


def get_equip_list():
    """背包里可以装备的东西。"""
    return [name for name in player_data["inventory"] if equip_info(name)]


def equip_item(item_name):
    """装备物品（自动识别部位）；返回实际装备的条目数据。"""
    d = equip_info(item_name)
    if not d:
        return None
    # 旧名字进背包时，正规化成新名字
    real_name = d["name"]
    if item_name != real_name:
        cnt = player_data["inventory"].pop(item_name, 0)
        player_data["inventory"][real_name] = player_data["inventory"].get(real_name, 0) + cnt
    player_data[d["slot"]] = real_name
    return d


def use_item_on_map(item_name):
    """地图界面使用 / 装备物品。返回 (提示文字, 颜色)，失败时返回 None。"""
    inv = player_data["inventory"]
    d = equip_info(item_name)
    if d:
        equip_item(item_name)
        show_toast(f"装备 {d['name']}")
        return ("装备  " + d["name"], RARITY[d["rarity"]]["color"])
    if item_name == "金疮药":
        if inv.get("金疮药", 0) <= 0 or player_data["hp"] >= player_data["max_hp"]:
            show_toast("HP已满，无需使用")
            return None
        heal = min(20, player_data["max_hp"] - player_data["hp"])
        player_data["hp"] += heal
        inv["金疮药"] -= 1
        show_toast(f"回复 {heal} HP")
        return (f"金疮药  回复 {heal} HP", (150, 255, 150))
    if item_name == "圣水":
        if inv.get("圣水", 0) <= 0 or player_data["mp"] >= player_data["max_mp"]:
            show_toast("MP已满，无需使用")
            return None
        regen = min(15, player_data["max_mp"] - player_data["mp"])
        player_data["mp"] += regen
        inv["圣水"] -= 1
        show_toast(f"回复 {regen} MP")
        return (f"圣水  回复 {regen} MP", (150, 200, 255))
    if item_name in POTIONS:
        if apply_potion_buff(item_name):
            return (f"喝下 {item_name}", POTIONS[item_name]["color"])
        return None
    if item_name in HERBS:
        show_toast(f"{item_name} 是合成材料，需在悬赏栏附近合成")
        return None
    return None


def resolve_inventory_keys(event):
    """背包打开时的按键处理。返回 "close" 表示要关背包，None 表示已处理，False 表示交给全局处理。"""
    global bag_index
    if event.key in (pygame.K_b, pygame.K_ESCAPE):
        return "close"
    items_list = list(player_data["inventory"].keys())
    if items_list:
        if event.key in (pygame.K_w, pygame.K_UP):
            bag_index = (bag_index - 1) % len(items_list)
            return None
        if event.key in (pygame.K_s, pygame.K_DOWN):
            bag_index = (bag_index + 1) % len(items_list)
            return None
        if event.key in (pygame.K_j, pygame.K_RETURN):
            item_name = items_list[bag_index]
            if game_state == "map":
                use_item_on_map(item_name)
            else:
                use_item_in_battle(item_name)
            return None
    if event.key in (pygame.K_a, pygame.K_d, pygame.K_LEFT, pygame.K_RIGHT):
        return None          # 背包打开时不移动角色
    return False             # 其它键（M/C/F5/F9…）交给全局逻辑


def use_item_in_battle(item_name):
    """战斗中消耗一次行动使用物品 / 换装备。"""
    d = equip_info(item_name)
    if d:
        equip_item(item_name)
        # 装备变化会影响攻击/防御/回蓝，立刻刷新到战斗中的角色副本
        player["atk"] = get_total_atk()
        player["defense"] = get_total_def()
        player["mp_regen"] = get_mp_regen()
        log_lines.append(f"装备了 {d['name']}")
        _spend_battle_item_turn()
    elif item_name == "金疮药":
        if player_data["inventory"]["金疮药"] > 0:
            if player["hp"] < player["max_hp"]:
                player["hp"] = min(player["max_hp"], player["hp"] + 20)
                player_data["inventory"]["金疮药"] -= 1
                log_lines.append("使用金疮药，回复 20 HP")
                _spend_battle_item_turn()
            else:
                log_lines.append("HP已满，无需使用")
    elif item_name == "圣水":
        if player_data["inventory"].get("圣水", 0) > 0:
            if player["mp"] < player["max_mp"]:
                player["mp"] = min(player["max_mp"], player["mp"] + 15)
                player_data["inventory"]["圣水"] -= 1
                log_lines.append("使用圣水，回复 15 MP")
                _spend_battle_item_turn()
            else:
                log_lines.append("MP已满，无需使用")
    elif item_name in POTIONS:
        if apply_potion_buff(item_name):
            log_lines.append(f"喝下 {item_name}：{POTIONS[item_name]['desc']}")
            _spend_battle_item_turn()
    elif item_name in HERBS:
        log_lines.append(f"{item_name} 是合成材料，不能直接使用")


def _spend_battle_item_turn():
    global bag_open, turn
    bag_open = False
    turn = "enemy"


def update_camera():
    global camera_x, camera_y
    # 可视世界像素尺寸：屏幕尺寸 / 世界渲染倍率
    view_w = int(SCREEN_W / WORLD_SCALE)
    view_h = int(SCREEN_H / WORLD_SCALE)
    player_px = hero_grid_x * GRID_SIZE
    player_py = hero_grid_y * GRID_SIZE
    camera_x = player_px - view_w // 2 + GRID_SIZE // 2
    camera_y = player_py - view_h // 2 + GRID_SIZE // 2
    max_x = max(0, MAP_GRID_W * GRID_SIZE - view_w)
    max_y = max(0, MAP_GRID_H * GRID_SIZE - view_h)
    camera_x = max(0, min(max_x, camera_x))
    camera_y = max(0, min(max_y, camera_y))


def respawn_enemies():
    """按当前区域重新铺满敌人和草药。"""
    global map_enemies, region_herbs
    total = sum(random.randint(*cfg["spawn"]) for cfg in ENEMY_KINDS.values())
    area = sorted(reachable_from(hero_start))
    random.shuffle(area)
    positions = []
    for gx, gy in area:
        if abs(gx - hero_grid_x) + abs(gy - hero_grid_y) < 3:
            continue
        if any(abs(gx - p[0]) + abs(gy - p[1]) < 2 for p in positions):
            continue
        positions.append((gx, gy))
        if len(positions) >= total:
            break
    map_enemies = build_enemy_roster(positions)
    taken = set(positions)
    region_herbs = spawn_herbs(current_region, area, taken)


def enemy_scale():
    """当前区域的敌人数值倍率（清图不再加强怪物，改由区域决定强度）。"""
    rcfg = REGIONS[current_region]
    power = rcfg["enemy_power"]
    return power, power, power, rcfg["reward"]


def scaled_enemy_stats(kind):
    """按当前区域算出某种敌人的实际属性与奖励。"""
    cfg = ENEMY_KINDS[kind]
    hp_mult, atk_mult, def_mult, reward_mult = enemy_scale()
    return {
        "hp": max(1, int(cfg["hp"] * hp_mult)),
        "atk": max(1, int(cfg["atk"] * atk_mult)),
        "defense": max(0, int(cfg["defense"] * def_mult)),
        "gold": (max(1, int(cfg["gold"][0] * reward_mult)),
                 max(1, int(cfg["gold"][1] * reward_mult))),
        "exp": (max(1, int(cfg["exp"][0] * reward_mult)),
                max(1, int(cfg["exp"][1] * reward_mult))),
    }


def region_unlocked(key):
    """区域是否已解锁：上一区域清图次数达标。"""
    rcfg = REGIONS[key]
    if rcfg["order"] == 0:
        return True
    prev = REGION_ORDER[rcfg["order"] - 1]
    return region_clears[prev] >= rcfg["unlock_clear"]


def switch_region(key, announce=True):
    """传送到另一个区域：重新生成地图和敌人，玩家回到该区域出生点。"""
    global current_region, hero_grid_x, hero_grid_y, map_enemies, region_herbs
    if key not in REGIONS:
        return False
    if not region_unlocked(key):
        prev = REGION_ORDER[REGIONS[key]["order"] - 1]
        need = REGIONS[key]["unlock_clear"]
        show_toast(f"未解锁：需先清空{REGIONS[prev]['short']} {need} 次")
        return False
    current_region = key
    region_visited[key] = True
    init_map(key)
    hero_grid_x, hero_grid_y = hero_start
    update_camera()
    if announce:
        show_toast(f"已传送至 {REGIONS[key]['name']}")
    return True


def save_game():
    save_data = {
        "player": player_data,
        "enemies": map_enemies,
        "herbs": region_herbs,
        "pos": [hero_grid_x, hero_grid_y],
        "region": current_region,
        "region_clears": region_clears,
        "region_visited": region_visited,
        "costume": current_costume,
        "costumes_owned": sorted(owned_costumes),
        "quests": {"active": quest_active, "progress": quest_progress, "done": sorted(quest_done)},
        "save_time": time.strftime("%Y-%m-%d %H:%M")
    }
    with open(SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(save_data, f, ensure_ascii=False, indent=4)
    show_toast("存档成功！")


def save_exists():
    return os.path.exists(SAVE_FILE)


def load_save_data():
    """只读取存档内容用于预览，不改变游戏状态。读不到返回 None。"""
    if not save_exists():
        return None
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_game(quiet=False):
    global player_data, map_enemies, hero_grid_x, hero_grid_y
    global current_region, region_clears, region_visited, region_herbs
    global quest_active, quest_progress, quest_done
    global owned_costumes
    save_data = load_save_data()
    if save_data is None:
        if not quiet:
            show_toast("未找到存档！")
        return False
    player_data = save_data["player"]

    # 服装
    owned_costumes = {COSTUME_DEFAULT}
    for c in save_data.get("costumes_owned", []):
        if c in COSTUME_SPRITES:
            owned_costumes.add(c)
    set_costume(save_data.get("costume", COSTUME_DEFAULT))

    # 区域
    current_region = save_data.get("region", "grass")
    if current_region not in REGIONS:
        current_region = "grass"
    saved_clears = save_data.get("region_clears", {})
    region_clears = {k: int(saved_clears.get(k, 0)) for k in REGIONS}
    # 旧存档：用 map_clear_count 折算成草原的清图数
    if "region_clears" not in save_data:
        region_clears["grass"] = int(save_data.get("map_clear_count", 0))
    region_visited = {k: bool(save_data.get("region_visited", {}).get(k, False)) for k in REGIONS}
    region_visited[current_region] = True
    if REGIONS[current_region]["order"] == 0:
        region_visited["grass"] = True

    # 任务
    qd = save_data.get("quests", {})
    qa = qd.get("active")
    quest_active = qa if any(q["id"] == qa for q in QUEST_DEFS) else None
    quest_progress = int(qd.get("progress", 0))
    quest_done = set(qd.get("done", []))

    # 旧存档的敌人没有 kind 字段，一律按山贼处理
    map_enemies = []
    for e in save_data["enemies"]:
        kind = e.get("kind", "thief")
        if kind not in ENEMY_KINDS:
            kind = "thief"
        map_enemies.append({"gx": e["gx"], "gy": e["gy"], "kind": kind})
    hero_grid_x, hero_grid_y = save_data["pos"]

    # 草药（旧存档没有就重新铺）
    region_herbs = []
    for h in save_data.get("herbs", []):
        if h.get("herb") in HERBS:
            region_herbs.append(h)
    if not region_herbs:
        area = sorted(reachable_from(hero_start))
        region_herbs = spawn_herbs(current_region, area, {(e["gx"], e["gy"]) for e in map_enemies})

    # 旧存档里的旧装备名统一换成新装备
    inv = player_data.get("inventory", {})
    for old_name in list(inv.keys()):
        if old_name in LEGACY_EQUIP_MAP:
            new_name = LEGACY_EQUIP_MAP[old_name]
            inv[new_name] = inv.get(new_name, 0) + inv.pop(old_name)
    for slot in ("weapon", "armor", "ring"):
        old = player_data.get(slot)
        if old in LEGACY_EQUIP_MAP:
            player_data[slot] = LEGACY_EQUIP_MAP[old]
    if "hp" not in player_data:
        player_data["hp"] = player_data["max_hp"]
    if "mp" not in player_data:
        player_data["mp"] = player_data["max_mp"]
    if "ring" not in player_data:
        player_data["ring"] = None
    update_camera()
    if not quiet:
        show_toast("读档成功！")
    return True


def start_battle(enemy_pos=None, kind="thief"):
    global player, enemy, log_lines, turn, game_state, anim_state, loot_text
    global bag_open, equip_open, pre_battle_hp, pre_battle_mp, battle_enemy_pos, battle_kind
    pre_battle_hp = player_data["hp"]
    pre_battle_mp = player_data["mp"]
    battle_enemy_pos = enemy_pos
    battle_kind = kind if kind in ENEMY_KINDS else "thief"
    cfg = ENEMY_KINDS[battle_kind]

    player = {
        "name": player_data["name"],
        "hp": player_data["hp"],
        "max_hp": player_data["max_hp"],
        "mp": player_data["mp"],
        "max_mp": player_data["max_mp"],
        "atk": get_total_atk(),
        "defense": get_total_def(),
        "mp_regen": get_mp_regen(),
        "flash": 0, "shake": 0
    }
    # 药水增益保留进战斗（在地图上预先喝下的会在这里生效）
    stats = scaled_enemy_stats(battle_kind)
    enemy = {"name": cfg["name"], "title": cfg.get("title", ""),
             "kind": battle_kind,
             "hp": stats["hp"], "max_hp": stats["hp"],
             "atk": stats["atk"], "defense": stats["defense"],
             "flash": 0, "shake": 0}
    if battle_kind == "boss":
        log_lines = [f"精英怪「{cfg['name']}」出现了！", "它看起来很强……"]
    else:
        log_lines = [f"遭遇了{cfg['name']}！"]
    if current_region != "grass":
        log_lines.append(f"[{REGIONS[current_region]['name']}] 敌人强度 x{REGIONS[current_region]['enemy_power']:.1f}")
    turn = "player"
    anim_state = "idle"
    loot_text = ""
    bag_open = False
    equip_open = False
    game_state = "battle"

    if player["mp_regen"] > 0:
        regen = min(player["mp_regen"], player["max_mp"] - player["mp"])
        if regen > 0:
            player["mp"] += regen
            log_lines.append(f"戒指回蓝：回复 {regen} MP")


def buff_atk_mult():
    return 1.0


# ==========================================
# 采集 / 合成 / 药水
# ==========================================
def herb_at(gx, gy):
    for h in region_herbs:
        if h["gx"] == gx and h["gy"] == gy:
            return h
    return None


def harvest_herb(h):
    """采集一株草药。"""
    global region_herbs
    name = h["herb"]
    player_data["inventory"][name] = player_data["inventory"].get(name, 0) + 1
    region_herbs = [x for x in region_herbs if x is not h]
    show_toast(f"采集到 {name} x1")
    quest_progress_event("herb")
    return name


def can_craft(potion_name):
    if potion_name not in POTIONS:
        return False
    for herb, need in POTIONS[potion_name]["recipe"].items():
        if player_data["inventory"].get(herb, 0) < need:
            return False
    return True


def craft_potion(potion_name):
    """按配方合成药水；材料不足返回 False。"""
    if not can_craft(potion_name):
        return False
    for herb, need in POTIONS[potion_name]["recipe"].items():
        player_data["inventory"][herb] -= need
        if player_data["inventory"][herb] <= 0:
            player_data["inventory"].pop(herb, None)
    # 草药类消耗品也按名字进背包
    player_data["inventory"][potion_name] = player_data["inventory"].get(potion_name, 0) + 1
    show_toast(f"合成了 {potion_name}")
    return True


def recipe_text(potion_name):
    parts = []
    for herb, need in POTIONS[potion_name]["recipe"].items():
        have = player_data["inventory"].get(herb, 0)
        parts.append(f"{herb}x{need}({have})")
    return " + ".join(parts)


def apply_potion_buff(potion_name):
    """喝下药水，让增益在接下来的战斗中生效。"""
    p = POTIONS.get(potion_name)
    if not p:
        return False
    if player_data["inventory"].get(potion_name, 0) <= 0:
        return False
    player_data["inventory"][potion_name] -= 1
    if player_data["inventory"][potion_name] <= 0:
        player_data["inventory"].pop(potion_name, None)
    active_buff.clear()
    active_buff.update(p["buff"])
    active_buff["name"] = potion_name
    active_buff["turns"] = p["buff"]["turns"]
    show_toast(f"喝下 {potion_name}：{p['desc']}")
    return True


def tick_buffs_after_player_turn():
    """玩家行动一次后扣减 buff 回合数。"""
    if active_buff["turns"] > 0:
        active_buff["turns"] -= 1
        if active_buff["turns"] == 0 and "name" in active_buff:
            log_lines.append(f"{active_buff['name']} 效果消失了")


def buff_regen_tick():
    """疾风药水：每回合回复一定比例的 HP。"""
    if active_buff["turns"] > 0 and active_buff.get("regen_hp"):
        heal = max(1, int(player["max_hp"] * active_buff["regen_hp"]))
        if player["hp"] < player["max_hp"]:
            player["hp"] = min(player["max_hp"], player["hp"] + heal)
            log_lines.append(f"疾风药水：回复 {heal} HP")


# ==========================================
# 悬赏任务
# ==========================================
def quest_progress_event(kind):
    """记录任务进度事件：kill / boss / herb / clear。"""
    global quest_progress
    if quest_active is None:
        return
    need = None
    for q in QUEST_DEFS:
        if q["id"] == quest_active:
            need = q
            break
    if not need:
        return
    if quest_active == "q_kill" and kind == "kill":
        quest_progress += 1
    elif quest_active == "q_boss" and kind == "boss":
        quest_progress += 1
    elif quest_active == "q_herb" and kind == "herb":
        quest_progress += 1
    elif quest_active == "q_clear" and kind == "clear":
        quest_progress += 1
    if quest_progress >= need["target"]:
        show_toast(f"悬赏可交付：{need['name']}")


def active_quest_def():
    for q in QUEST_DEFS:
        if q["id"] == quest_active:
            return q
    return None


def accept_quest(qid):
    global quest_active, quest_progress
    quest_active = qid
    quest_progress = 0
    q = active_quest_def()
    show_toast(f"接取悬赏：{q['name']}" if q else "接取失败")


def turn_in_quest():
    """在悬赏栏交付：完成给奖励并清空。"""
    global quest_active, quest_progress
    q = active_quest_def()
    if not q:
        return "noquest"
    if quest_progress < q["target"]:
        return "notyet"
    player_data["gold"] += q["gold"]
    player_data["exp"] += q["exp"]
    item_name, cnt = q["item"]
    player_data["inventory"][item_name] = player_data["inventory"].get(item_name, 0) + cnt
    quest_done.add(q["id"])
    quest_active = None
    quest_progress = 0
    # 经验可能触发升级
    level_up_check()
    return "done"


def level_up_check():
    global player
    if player_data["exp"] >= player_data["max_exp"]:
        player_data["level"] += 1
        player_data["exp"] -= player_data["max_exp"]
        player_data["max_exp"] = int(player_data["max_exp"] * 1.5)
        player_data["base_atk"] += 2
        player_data["base_defense"] += 1
        player_data["max_hp"] += 10
        player_data["max_mp"] += 5
        if player is not None:
            player["max_hp"] = player_data["max_hp"]
            player["max_mp"] = player_data["max_mp"]
        return True
    return False


def effective_atk(attacker):
    """计算攻击力（含力量药水等增益）。"""
    atk = attacker["atk"]
    if attacker == player and active_buff["turns"] > 0:
        atk = atk * active_buff.get("atk_mult", 1.0)
    return atk


def effective_def(defender):
    dfs = defender["defense"]
    if defender == player and active_buff["turns"] > 0:
        dfs = dfs * active_buff.get("def_mult", 1.0)
    return dfs


def apply_damage(attacker, defender, is_skill=False):
    global dmg_popup
    mult = 2 if is_skill else 1
    atk = effective_atk(attacker)
    dfs = effective_def(defender)
    dmg = max(1, atk * mult - dfs + random.randint(-2, 2))
    defender["hp"] = max(0, defender["hp"] - dmg)
    defender["flash"] = 15
    defender["shake"] = 10

    extra_dmg = 0

    # 烈焰药水：攻击附带 20% 攻击力固定伤害
    if attacker == player and active_buff["turns"] > 0 and active_buff.get("burn"):
        extra_dmg += max(1, int(atk * active_buff["burn"] * mult))

    # 无双套装：攻击时 10% 概率额外造成 30% 固定伤害
    if attacker == player and has_feiwu_set():
        if random.random() < FEIWU_CHANCE:
            base = max(1, atk * mult)
            extra_dmg += max(1, int(base * FEIWU_EXTRA))
            defender["flash"] = 20
            defender["shake"] = 14
            # 只标记特效，不能改 anim_state，否则主循环的伤害结算会错乱
            feiwu_fx["timer"] = 18
            log_lines.append(f"无双一击！")

    if extra_dmg:
        defender["hp"] = max(0, defender["hp"] - extra_dmg)
        log_lines.append(f"额外造成 {extra_dmg} 点固定伤害")

    popup_x = 178 if defender == enemy else 52
    text = f"-{dmg}"
    color = (255, 50, 50) if not is_skill else (255, 150, 0)
    if extra_dmg:
        text = f"-{dmg} +{extra_dmg}"
        color = (255, 60, 60)
    dmg_popup = {"text": text, "x": popup_x, "y": 112, "life": 30, "color": color}


def player_attack():
    global anim_state, anim_timer, turn
    anim_state = "player_attack"
    anim_timer = 15
    turn = "animating"


def player_skill():
    global anim_state, anim_timer, turn
    if player["mp"] >= 5:
        player["mp"] -= 5
        anim_state = "player_skill"
        anim_timer = 20
        turn = "animating"
    else:
        log_lines.append("MP不足")


def enemy_attack():
    global anim_state, anim_timer, turn
    anim_state = "enemy_attack"
    anim_timer = 15
    turn = "animating"


def check_victory():
    global turn, loot_text
    if enemy["hp"] <= 0:
        turn = "victory"
        cfg = ENEMY_KINDS.get(enemy.get("kind", "thief"), ENEMY_KINDS["thief"])
        stats = scaled_enemy_stats(enemy.get("kind", "thief"))
        gold_gain = random.randint(*stats["gold"])
        exp_gain = random.randint(*stats["exp"])
        player_data["gold"] += gold_gain
        player_data["exp"] += exp_gain
        # 悬赏进度：精英怪同时算 boss 与普通击杀
        if enemy.get("kind") == "boss":
            quest_progress_event("boss")
            quest_progress_event("kill")
        else:
            quest_progress_event("kill")

        drops = []
        for item_name, chance in cfg.get("drops", []):
            if random.random() < chance:
                player_data["inventory"][item_name] = player_data["inventory"].get(item_name, 0) + 1
                drops.append(f"{item_name}x1")
        drop_text = "，掉落 " + "、".join(drops) if drops else ""

        prefix = "【精英】" if enemy.get("kind") == "boss" else ""
        loot_text = f"{prefix}获得 {gold_gain} 金币，{exp_gain} 经验{drop_text}"

        if level_up_check():
            loot_text += "\n[升级！] 上限提升"


# ---------- 地图绘制 ----------
# 每个区域一套地面配色
GRASS_COLORS = {
    T_GRASS: (58, 112, 56), T_TALL: (52, 104, 50), T_FLOWER: (60, 114, 58),
    T_TREE: (58, 112, 56), T_ROCK: (58, 112, 56), T_BUSH: (58, 112, 56),
    T_WATER: (30, 70, 112), T_PATH: (168, 138, 94),
}
DESERT_COLORS = {
    T_SAND: (204, 172, 110), T_DUNE: (190, 156, 96), T_CACTUS: (204, 172, 110),
    T_DEADWOOD: (204, 172, 110), T_ROCK: (200, 168, 106), T_OASIS: (40, 120, 140),
    T_PATH: (166, 132, 82),
}
GROUND_COLORS = dict(GRASS_COLORS)


def region_ground_colors():
    if current_region == "desert":
        return DESERT_COLORS
    return GRASS_COLORS


def draw_tile_detail(surf, gx, gy, sx, sy, tile, ticks):
    """绘制单个图块的地面细节与装饰。"""
    colors = region_ground_colors()
    pygame.draw.rect(surf, colors.get(tile, colors.get(T_GRASS, (58, 112, 56))),
                     (sx, sy, GRID_SIZE, GRID_SIZE))

    # 稳定的伪随机（同一格永远一样）
    h = (gx * 928371 + gy * 2777) & 0xFFFF
    if tile == T_PATH:
        pygame.draw.rect(surf, (148, 120, 80), (sx, sy, GRID_SIZE, 2))
        pygame.draw.rect(surf, (148, 120, 80), (sx, sy, 2, GRID_SIZE))
        for i in range(4):
            px = sx + 4 + ((h >> (i * 2)) % 22)
            py = sy + 5 + ((h >> (i * 3 + 1)) % 22)
            pygame.draw.rect(surf, (140, 112, 74), (px, py, 2, 1))
    elif tile in (T_WATER, T_OASIS):
        frame = water_frames[(ticks // 12 + gx + gy) % 4]
        surf.blit(frame, (sx, sy))
        # 岸边的浅水过渡
        for dx_, dy_ in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (gx + dx_, gy + dy_)
            if terrain.get(n) not in (T_WATER, T_OASIS):
                if dx_ == 1:
                    pygame.draw.rect(surf, (86, 140, 170), (sx + 28, sy, 4, GRID_SIZE))
                elif dx_ == -1:
                    pygame.draw.rect(surf, (86, 140, 170), (sx, sy, 4, GRID_SIZE))
                elif dy_ == 1:
                    pygame.draw.rect(surf, (86, 140, 170), (sx, sy + 28, GRID_SIZE, 4))
                else:
                    pygame.draw.rect(surf, (86, 140, 170), (sx, sy, GRID_SIZE, 4))
    elif tile == T_GRASS and h % 5 == 0:
        px = sx + 6 + h % 18
        py = sy + 10 + (h >> 3) % 16
        pygame.draw.rect(surf, (78, 136, 72), (px, py, 1, 3))
        pygame.draw.rect(surf, (78, 136, 72), (px + 2, py + 1, 1, 2))
    elif tile == T_TALL and h % 3 == 0:
        px = sx + 5 + h % 20
        py = sy + 12 + (h >> 4) % 14
        pygame.draw.rect(surf, (64, 124, 56), (px, py, 1, 4))
        pygame.draw.rect(surf, (64, 124, 56), (px + 2, py + 1, 1, 3))
        pygame.draw.rect(surf, (84, 150, 70), (px + 4, py, 1, 4))
    elif tile == T_SAND:
        # 沙地的细碎颗粒
        for i in range(3):
            px = sx + 3 + ((h >> (i * 3)) % 26)
            py = sy + 3 + ((h >> (i * 4 + 2)) % 26)
            pygame.draw.rect(surf, (218, 188, 128), (px, py, 2, 1))
    elif tile == T_DUNE:
        # 弧形沙丘纹
        for i in range(2):
            oy = sy + 8 + i * 12 + (h >> (i * 2)) % 4
            pygame.draw.arc(surf, (212, 180, 116), (sx - 4, oy, GRID_SIZE + 8, 14), 3.4, 6.0, 2)

    if tile == T_TREE:
        surf.blit(tree_img, (sx + 1, sy - 2))
    elif tile == T_ROCK:
        surf.blit(rock_img, (sx, sy + 2))
    elif tile == T_BUSH:
        img = bush_fruit_img if h % 2 == 0 else bush_img
        surf.blit(img, (sx, sy + 2))
    elif tile == T_FLOWER:
        surf.blit(flower_imgs[h % 3], (sx + 4 + h % 12, sy + 6 + (h >> 5) % 10))
    elif tile == T_CACTUS:
        surf.blit(cactus_img, (sx, sy + 1))
    elif tile == T_DEADWOOD:
        surf.blit(deadwood_img, (sx, sy + 2))


def draw_building(surf, kind, gx, gy, ticks=0):
    sx = gx * GRID_SIZE - camera_x
    sy = gy * GRID_SIZE - camera_y

    if kind == "portal":
        # 传送阵：脚下石板 + 旋转法阵
        pygame.draw.rect(surf, (92, 84, 108), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2))
        for k in range(4):
            pygame.draw.line(surf, (74, 66, 90), (sx, sy + k * 16), (sx + 64, sy + k * 16))
        pygame.draw.rect(surf, (60, 52, 76), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2), 1)
        portal_img, glow = make_portal_img(ticks)
        surf.blit(glow, (sx, sy - 2))
        surf.blit(portal_img, (sx, sy - 2))
        label, color = "传送阵", (200, 170, 255)
        lx = sx + 32 - font.size(label)[0] // 2
        pygame.draw.rect(surf, (10, 10, 10), (lx - 4, sy - 18, font.size(label)[0] + 8, 14))
        pygame.draw.rect(surf, color, (lx - 4, sy - 18, font.size(label)[0] + 8, 14), 1)
        draw_text(surf, label, lx, sy - 17, color)
        return

    if kind == "alchemy":
        # 合成台：石板地 + 炼金工作台 + 药锅
        pygame.draw.rect(surf, (120, 118, 106), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2))
        for k in range(4):
            pygame.draw.line(surf, (100, 98, 88), (sx, sy + k * 16), (sx + 64, sy + k * 16))
        for k in range(4):
            off = 0 if k % 2 == 0 else 16
            for c in range(3):
                pygame.draw.line(surf, (100, 98, 88), (sx + off + c * 32, sy + k * 16),
                                 (sx + off + c * 32, sy + k * 16 + 16))
        pygame.draw.rect(surf, (76, 74, 66), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2), 1)

        # 桌面
        top_y = sy + 26
        pygame.draw.rect(surf, (54, 40, 30), (sx + 4, top_y, 56, 8))
        pygame.draw.rect(surf, (120, 86, 56), (sx + 4, top_y, 56, 5))
        # 桌腿
        pygame.draw.rect(surf, (86, 62, 40), (sx + 8, top_y + 8, 7, 26))
        pygame.draw.rect(surf, (86, 62, 40), (sx + 49, top_y + 8, 7, 26))
        # 药锅
        pygame.draw.ellipse(surf, (48, 48, 56), (sx + 20, top_y - 16, 24, 20))
        pygame.draw.ellipse(surf, (70, 70, 82), (sx + 22, top_y - 14, 20, 7))
        # 药液
        liquid = (110, 230, 150) if (ticks // 20) % 2 == 0 else (150, 250, 190)
        pygame.draw.ellipse(surf, liquid, (sx + 24, top_y - 12, 16, 5))
        # 冒泡
        for i in range(3):
            ph = (ticks // 4 + i * 7) % 14
            bx_ = sx + 26 + i * 5 + int(2 * pygame.math.Vector2(1, 0).rotate(ticks * 0.2 + i * 90).y)
            by_ = top_y - 16 - ph
            if ph < 12:
                pygame.draw.circle(surf, (200, 255, 220), (bx_, by_), 1 + (i % 2))
        # 两侧药瓶
        pygame.draw.rect(surf, (60, 40, 24), (sx + 8, top_y - 8, 8, 8))
        pygame.draw.rect(surf, (230, 120, 120), (sx + 10, top_y - 6, 4, 5))
        pygame.draw.rect(surf, (60, 40, 24), (sx + 48, top_y - 8, 8, 8))
        pygame.draw.rect(surf, (130, 170, 240), (sx + 50, top_y - 6, 4, 5))

        label, color = "合成台", (150, 255, 180)
        lx = sx + 32 - font.size(label)[0] // 2
        lx = max(2, min(SCREEN_W - font.size(label)[0] - 10, lx))
        pygame.draw.rect(surf, (10, 10, 10), (lx - 4, sy + 2, font.size(label)[0] + 8, 14))
        pygame.draw.rect(surf, color, (lx - 4, sy + 2, font.size(label)[0] + 8, 14), 1)
        draw_text(surf, label, lx, sy + 3, color)
        return

    # 门前石板地
    pygame.draw.rect(surf, (150, 142, 128), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2))
    for k in range(1, 4):
        pygame.draw.line(surf, (128, 120, 108), (sx, sy + k * 16), (sx + 64, sy + k * 16))
    for k in range(4):
        off = 0 if k % 2 == 0 else 16
        for c in range(0, 3):
            pygame.draw.line(surf, (128, 120, 108),
                             (sx + off + c * 32, sy + k * 16),
                             (sx + off + c * 32, sy + k * 16 + 16))
    pygame.draw.rect(surf, (110, 104, 94), (sx, sy, GRID_SIZE * 2, GRID_SIZE * 2), 1)

    if kind == "shop":
        surf.blit(house_img, (sx, sy))
        # 门前台阶
        pygame.draw.rect(surf, (196, 186, 168), (sx + 20, sy + 62, 24, 2))
        pygame.draw.rect(surf, (160, 150, 136), (sx + 22, sy + 63, 20, 2))
        label, color = "商店", (255, 230, 120)
        sx_sign, sy_sign = sx + 4, sy + 14
    else:
        board = pygame.transform.scale(quest_img, (56, 56))
        surf.blit(board, (sx + 4, sy + 4))
        label, color = "悬赏栏", (150, 220, 255)
        sx_sign, sy_sign = sx, sy - 10

        # 悬赏栏：可接任务时高亮闪烁，已接任务显示“进行中”
        pulse = 1 + int(1.5 + 1.5 * pygame.math.Vector2(1, 0).rotate(ticks * 0.1).y)
        if quest_active and quest_progress >= (active_quest_def() or {}).get("target", 999):
            pygame.draw.rect(surf, (255, 210, 80), (sx + 2, sy + 2, 60, 60), pulse)
        elif quest_active:
            pygame.draw.rect(surf, (120, 190, 255), (sx + 2, sy + 2, 60, 60), 1)

    # 名称标签
    tw = font.size(label)[0]
    lx = sx_sign + 28 - tw // 2
    lx = max(2, min(SCREEN_W - tw - 10, lx))
    pygame.draw.rect(surf, (10, 10, 10), (lx - 4, sy_sign, tw + 8, 14))
    pygame.draw.rect(surf, color, (lx - 4, sy_sign, tw + 8, 14), 1)
    draw_text(surf, label, lx, sy_sign + 1, color)

    # 营业小光点（缓慢呼吸）
    glow = 2 + int(1.5 + 1.5 * pygame.math.Vector2(1, 0).rotate(ticks * 0.12).y)
    pygame.draw.rect(surf, (255, 236, 160), (sx + 30, sy + 36, glow, 2))


def viewport_grids():
    """当前屏幕能看到的世界格子宽高。"""
    return SCREEN_W / WORLD_SCALE / GRID_SIZE, SCREEN_H / WORLD_SCALE / GRID_SIZE


def draw_minimap(surf, mx, my, cell=3):
    w = MAP_GRID_W * cell
    h = MAP_GRID_H * cell
    panel = pygame.Surface((w + 4, h + 4))
    panel.set_alpha(210)
    panel.fill((8, 12, 8))
    surf.blit(panel, (mx - 2, my - 2))
    pygame.draw.rect(surf, (110, 140, 110), (mx - 2, my - 2, w + 4, h + 4), 1)

    for gx in range(MAP_GRID_W + 1):
        pygame.draw.line(surf, (28, 45, 28), (mx + gx * cell, my), (mx + gx * cell, my + h))
    for gy in range(MAP_GRID_H + 1):
        pygame.draw.line(surf, (28, 45, 28), (mx, my + gy * cell), (mx + w, my + gy * cell))

    pygame.draw.rect(surf, (230, 200, 60), (mx + shop_gx * cell, my + shop_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (90, 220, 255), (mx + quest_gx * cell, my + quest_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (180, 150, 255), (mx + portal_gx * cell, my + portal_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (110, 230, 150), (mx + alchemy_gx * cell, my + alchemy_gy * cell, cell * 2, cell * 2))
    for hb in region_herbs:
        pygame.draw.rect(surf, (140, 230, 120), (mx + hb["gx"] * cell, my + hb["gy"] * cell, 2, 2))
    for e in map_enemies:
        pygame.draw.rect(surf, (230, 80, 80), (mx + e["gx"] * cell, my + e["gy"] * cell, cell, cell))

    vx = mx + int(camera_x / GRID_SIZE * cell)
    vy = my + int(camera_y / GRID_SIZE * cell)
    grids_w, grids_h = viewport_grids()
    vw = max(2, int(grids_w * cell))
    vh = max(2, int(grids_h * cell))
    pygame.draw.rect(surf, (170, 170, 170), (vx, vy, vw, vh), 1)
    pygame.draw.rect(surf, (120, 255, 120),
                     (mx + hero_grid_x * cell - 1, my + hero_grid_y * cell - 1, cell + 1, cell + 1))


def draw_big_map(surf):
    ov = pygame.Surface((SCREEN_W, SCREEN_H))
    ov.set_alpha(232)
    ov.fill((5, 8, 5))
    surf.blit(ov, (0, 0))

    draw_text_big(surf, "世界地图", SCREEN_W // 2 - font_big.size("世界地图")[0] // 2, 14,
                  (255, 240, 180), font_big)

    # 地图网格居中，右侧放图例和信息
    cell = 20
    w = MAP_GRID_W * cell
    h = MAP_GRID_H * cell
    mx = (SCREEN_W - w) // 2 - 70
    my = 56
    pygame.draw.rect(surf, (22, 38, 22), (mx, my, w, h))
    for gx in range(MAP_GRID_W + 1):
        pygame.draw.line(surf, (40, 62, 40), (mx + gx * cell, my), (mx + gx * cell, my + h))
    for gy in range(MAP_GRID_H + 1):
        pygame.draw.line(surf, (40, 62, 40), (mx, my + gy * cell), (mx + w, my + gy * cell))
    pygame.draw.rect(surf, (120, 140, 110), (mx, my, w, h), 1)

    pygame.draw.rect(surf, (230, 200, 60), (mx + shop_gx * cell, my + shop_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (90, 220, 255), (mx + quest_gx * cell, my + quest_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (180, 150, 255), (mx + portal_gx * cell, my + portal_gy * cell, cell * 2, cell * 2))
    pygame.draw.rect(surf, (110, 230, 150), (mx + alchemy_gx * cell, my + alchemy_gy * cell, cell * 2, cell * 2))
    for hb in region_herbs:
        pygame.draw.rect(surf, (140, 230, 120), (mx + hb["gx"] * cell, my + hb["gy"] * cell, max(2, cell - 1), max(2, cell - 1)))
    for e in map_enemies:
        col = (255, 200, 70) if e.get("kind") == "boss" else (230, 80, 80)
        r = cell * 2 if e.get("kind") == "boss" else cell
        pygame.draw.rect(surf, col, (mx + e["gx"] * cell, my + e["gy"] * cell, r, r))

    vx = mx + int(camera_x / GRID_SIZE * cell)
    vy = my + int(camera_y / GRID_SIZE * cell)
    grids_w, grids_h = viewport_grids()
    vw = max(2, int(grids_w * cell))
    vh = max(2, int(grids_h * cell))
    pygame.draw.rect(surf, (240, 240, 240), (vx, vy, vw, vh), 2)
    pygame.draw.rect(surf, (120, 255, 120),
                     (mx + hero_grid_x * cell - 2, my + hero_grid_y * cell - 2, cell + 4, cell + 4), 2)

    # 右侧信息
    boss_count = sum(1 for e in map_enemies if e.get("kind") == "boss")
    thief_count = len(map_enemies) - boss_count
    lx = mx + w + 20
    ly = my + 8
    rcfg = REGIONS[current_region]
    draw_text_big(surf, rcfg["name"], lx, ly - 2, (255, 210, 130) if current_region == "desert"
                  else (170, 230, 170), font_big)
    ly += 30
    items = [("玩家", (120, 255, 120)), ("商店", (230, 200, 60)), ("悬赏栏", (90, 220, 255)),
             ("传送阵", (180, 150, 255)), ("合成台", (110, 230, 150)),
             (f"草药 x{len(region_herbs)}", (140, 230, 120)),
             (f"山贼 x{thief_count}", (230, 80, 80)),
             (f"奶龙 x{boss_count}", (255, 200, 70))]
    for label, col in items:
        pygame.draw.rect(surf, col, (lx, ly, 10, 10))
        draw_text(surf, label, lx + 16, ly - 3, (210, 210, 210))
        ly += 22
    draw_text(surf, f"坐标 ({hero_grid_x},{hero_grid_y})", lx, ly + 8, (180, 220, 180))
    q = active_quest_def()
    draw_text(surf, f"悬赏：{q['name']} {min(quest_progress, q['target'])}/{q['target']}" if q
              else "悬赏：未接取", lx, ly + 26, (150, 220, 255))
    draw_text(surf, "白框 = 当前视野", lx, ly + 46, (160, 160, 160))

    hint = "按 M / B / Esc 关闭地图"
    draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, SCREEN_H - 26, (200, 200, 200))


def draw_map(surf, ticks):
    # 世界按固定倍率渲染：1.25 倍时一屏能看到约 16x12 格，视野大、角色也够大
    world_scale = WORLD_SCALE
    world = pygame.Surface((int(SCREEN_W / world_scale) + 2, int(SCREEN_H / world_scale) + 2))
    vw, vh = world.get_width(), world.get_height()

    start_gx = max(0, camera_x // GRID_SIZE)
    start_gy = max(0, camera_y // GRID_SIZE)
    end_gx = min(MAP_GRID_W, (camera_x + vw) // GRID_SIZE + 2)
    end_gy = min(MAP_GRID_H, (camera_y + vh) // GRID_SIZE + 2)

    for i in range(start_gx, end_gx):
        for j in range(start_gy, end_gy):
            sx = i * GRID_SIZE - camera_x
            sy = j * GRID_SIZE - camera_y
            if (i, j) in building_tiles:
                base = T_SAND if current_region == "desert" else T_GRASS
                pygame.draw.rect(world, region_ground_colors().get(base, (58, 112, 56)),
                                 (sx, sy, GRID_SIZE, GRID_SIZE))
                continue
            tile = terrain.get((i, j), T_GRASS)
            draw_tile_detail(world, i, j, sx, sy, tile, ticks)

    # 建筑（整栋画，覆盖 2x2 格）
    draw_building(world, "shop", shop_gx, shop_gy, ticks)
    draw_building(world, "quest", quest_gx, quest_gy, ticks)
    draw_building(world, "portal", portal_gx, portal_gy, ticks)
    draw_building(world, "alchemy", alchemy_gx, alchemy_gy, ticks)

    # 草药：轻微漂浮 + 名称
    for hb in region_herbs:
        hx = hb["gx"] * GRID_SIZE - camera_x
        hy = hb["gy"] * GRID_SIZE - camera_y
        if -GRID_SIZE * 2 < hx < vw and -GRID_SIZE * 2 < hy < vh:
            float_y = int(1.5 * pygame.math.Vector2(1, 0).rotate(ticks * 0.07 + hb["gx"] * 40).y)
            img = herb_imgs.get(hb["herb"])
            if img:
                world.blit(img, (hx, hy + 2 + float_y))
                # 靠近时有闪光
                if abs(hb["gx"] - hero_grid_x) + abs(hb["gy"] - hero_grid_y) <= 1:
                    pygame.draw.rect(world, (255, 255, 200), (hx + 14, hy + 2, 2, 2))

    # 敌人：轻微上下浮动 + 影子（精英怪带金色光环和标记）
    for e in map_enemies:
        ex = e["gx"] * GRID_SIZE - camera_x
        ey = e["gy"] * GRID_SIZE - camera_y
        if -GRID_SIZE * 3 < ex < vw and -GRID_SIZE * 3 < ey < vh:
            kind = e.get("kind", "thief")
            cfg = ENEMY_KINDS.get(kind, ENEMY_KINDS["thief"])
            img = boss_img if kind == "boss" else thief_img
            bob = int(1.5 + 1.5 * pygame.math.Vector2(1, 0).rotate(ticks * 0.09 + e["gx"]).y)
            foot_y = ey + GRID_SIZE - 2 + bob
            if kind == "boss":
                # 精英光环
                pulse = 1 + int(2 * pygame.math.Vector2(1, 0).rotate(ticks * 0.1).y)
                pygame.draw.ellipse(world, (255, 210, 80),
                                    (ex + 16 - 22 - pulse, foot_y - 5 - pulse,
                                     44 + pulse * 2, 12 + pulse * 2), 2)
            pygame.draw.ellipse(world, (26, 50, 26), (ex + 16 - 11, foot_y - 3, 22, 5))
            world.blit(img, (ex + 16 - img.get_width() // 2, foot_y - img.get_height()))
            if kind == "boss":
                label = "精英"
                tw_ = font.size(label)[0]
                lx = ex + 16 - tw_ // 2
                lyb = foot_y - img.get_height() - 18
                pygame.draw.rect(world, (40, 24, 6), (lx - 4, lyb, tw_ + 8, 15))
                pygame.draw.rect(world, (255, 210, 80), (lx - 4, lyb, tw_ + 8, 15), 1)
                draw_text(world, label, lx, lyb + 1, (255, 230, 140))

    # 玩家
    hero_sx = hero_grid_x * GRID_SIZE - camera_x
    hero_sy = hero_grid_y * GRID_SIZE - camera_y
    hero_foot = hero_sy + GRID_SIZE - 1
    pygame.draw.ellipse(world, (26, 50, 26), (hero_sx + 16 - 11, hero_foot - 3, 22, 5))
    world.blit(hero_img, (hero_sx + 16 - hero_img.get_width() // 2,
                          hero_foot - hero_img.get_height()))

    # 贴到画布上（其余部分按世界坐标裁剪）
    surf.blit(pygame.transform.scale(world, (int(vw * world_scale), int(vh * world_scale))), (0, 0))

    # 交互提示气泡（在角色头顶）
    hint = None
    herb_here = herb_at(hero_grid_x, hero_grid_y)
    reachable_herb = None
    if herb_here is None:
        for dx_, dy_ in ((0, 1), (1, 0), (-1, 0), (0, -1)):
            if herb_at(hero_grid_x + dx_, hero_grid_y + dy_):
                reachable_herb = (hero_grid_x + dx_, hero_grid_y + dy_)
                break
    if near_building("portal"):
        hint = ("[J] 传送阵", (200, 170, 255))
    elif near_building("alchemy"):
        hint = ("[J] 合成台", (150, 255, 180))
    elif herb_here:
        hint = (f"[J] 采集{herb_here['herb']}", (150, 255, 150))
    elif reachable_herb:
        hint = "草药：靠近按 J 采集", (140, 220, 140)
    elif near_building("shop"):
        hint = ("[J] 商店", (255, 240, 140))
    elif near_building("quest"):
        hint = ("[J] 悬赏栏", (180, 230, 255))
    if hint:
        if isinstance(hint, tuple):
            txt, col = hint
        else:
            txt, col = hint, (140, 220, 140)
        tw = font.size(txt)[0]
        hx = int((hero_sx + 16) * world_scale)
        htop = int((hero_foot - hero_img.get_height()) * world_scale)
        bx = min(max(4, hx - tw // 2 - 6), SCREEN_W - tw - 16)
        by = max(4, htop - 20)
        pygame.draw.rect(surf, (12, 16, 12), (bx, by, tw + 12, 19))
        pygame.draw.rect(surf, col, (bx, by, tw + 12, 19), 1)
        draw_text(surf, txt, bx + 6, by + 3, col)
        tip = (bx + tw // 2 + 9, min(SCREEN_H - 4, by + 25))
        pygame.draw.polygon(surf, (12, 16, 12),
                            [(bx + tw // 2 + 5, by + 19), (bx + tw // 2 + 13, by + 19), tip])
        pygame.draw.lines(surf, col, False,
                          [(bx + tw // 2 + 5, by + 19), tip, (bx + tw // 2 + 13, by + 19)])

    draw_hud(surf)

    # 地图上的背包（画在 HUD 之上，遮住整块 HUD）
    if bag_open:
        draw_bag_panel(surf, on_map=True)


def draw_hud(surf):
    """HUD：左上角色状态卡 + 右上小地图 + 底部快捷键栏，其余区域全部留给地图。"""
    # ---- 左上：角色状态卡 ----
    cx, cy, cw, ch = 10, 10, 262, 136
    draw_hud_card(surf, (cx, cy, cw, ch))

    draw_text(surf, player_data["name"], cx + 12, cy + 8, (255, 236, 180))
    draw_text(surf, f"Lv.{player_data['level']}", cx + 108, cy + 8, (190, 240, 190))
    draw_text(surf, f"金币 {player_data['gold']}", cx + 160, cy + 8, (255, 216, 90))

    bar_x, bar_w = cx + 70, 118
    draw_text(surf, "HP", cx + 12, cy + 33, (200, 255, 200))
    draw_bar_fancy(surf, bar_x, cy + 34, bar_w, 11, player_data["hp"], player_data["max_hp"],
                   (90, 200, 90))
    draw_text(surf, f"{player_data['hp']}/{player_data['max_hp']}", bar_x + bar_w + 6, cy + 32,
              (200, 255, 200))

    draw_text(surf, "MP", cx + 12, cy + 57, (200, 200, 255))
    draw_bar_fancy(surf, bar_x, cy + 58, bar_w, 11, player_data["mp"], player_data["max_mp"],
                   (96, 136, 236))
    draw_text(surf, f"{player_data['mp']}/{player_data['max_mp']}", bar_x + bar_w + 6, cy + 56,
              (200, 200, 255))

    draw_text(surf, "EXP", cx + 12, cy + 81, (240, 220, 130))
    draw_bar_fancy(surf, bar_x, cy + 82, bar_w, 9, player_data["exp"], player_data["max_exp"],
                   (230, 190, 50), back=(46, 40, 20))
    draw_text(surf, f"{player_data['exp']}/{player_data['max_exp']}", bar_x + bar_w + 6, cy + 79,
              (240, 220, 130))

    # 装备分两行，避免小字挤成一团
    w_name = player_data["weapon"] if player_data["weapon"] else "无"
    a_name = player_data["armor"] if player_data["armor"] else "无"
    r_name = player_data["ring"] if player_data["ring"] else "无"
    draw_text(surf, f"武器 {w_name}", cx + 12, cy + 99, item_rarity_color(w_name, (255, 180, 130)))
    draw_text(surf, f"防具 {a_name}", cx + 12, cy + 117, item_rarity_color(a_name, (150, 200, 255)))
    draw_text(surf, f"戒指 {r_name}", cx + 134, cy + 117, item_rarity_color(r_name, (200, 160, 255)))
    if has_feiwu_set():
        draw_text(surf, "无双", cx + 222, cy + 99, (255, 90, 90))

    # ---- 右上：小地图 ----
    mm_cell = 4
    draw_minimap(surf, SCREEN_W - (MAP_GRID_W * mm_cell) - 12, 10, mm_cell)

    # ---- 底部：区域 / 悬赏 / 增益 / 快捷键 ----
    bar_h = 44
    bottom = pygame.Surface((SCREEN_W, bar_h))
    bottom.set_alpha(200)
    bottom.fill((8, 12, 10))
    surf.blit(bottom, (0, SCREEN_H - bar_h))
    pygame.draw.line(surf, (120, 150, 110), (0, SCREEN_H - bar_h), (SCREEN_W, SCREEN_H - bar_h))

    region_col = (255, 200, 120) if current_region == "desert" else (170, 230, 170)
    draw_text(surf, f"◈ {REGIONS[current_region]['name']}", 10, SCREEN_H - bar_h + 4, region_col)
    draw_text(surf, f"清图 {region_clears[current_region]}", 150, SCREEN_H - bar_h + 4,
              (180, 200, 200))
    if quest_active:
        q = active_quest_def()
        if q:
            done = quest_progress >= q["target"]
            draw_text(surf, f"悬赏 {q['name']} {min(quest_progress, q['target'])}/{q['target']}",
                      236, SCREEN_H - bar_h + 4,
                      (255, 220, 110) if done else (150, 200, 230))
    else:
        draw_text(surf, "暂无悬赏", 236, SCREEN_H - bar_h + 4, (140, 150, 160))
    if active_buff["turns"] > 0 and "name" in active_buff:
        draw_text(surf, f"增益 {active_buff['name']} ({active_buff['turns']})",
                  430, SCREEN_H - bar_h + 4, POTIONS.get(active_buff["name"], {}).get("color", (200, 255, 200)))
    keys = "WASD移动 M地图 B背包 C装备 F5存档 F9读档 Esc登录"
    kw = font.size(keys)[0]
    draw_text(surf, keys, max(12, SCREEN_W - kw - 12), SCREEN_H - bar_h + 24, (200, 205, 220))


def draw_hud_card(surf, rect):
    """HUD 卡片：半透明深色 + 细金边。"""
    x, y, w, h = rect
    s = pygame.Surface((w, h))
    s.set_alpha(196)
    s.fill((10, 14, 12))
    surf.blit(s, (x, y))
    pygame.draw.rect(surf, (128, 150, 110), rect, 1)


def item_desc(name):
    d = equip_info(name)
    if d:
        parts = []
        if d["atk"]:
            parts.append(f"攻击 +{d['atk']}")
        if d["defense"]:
            parts.append(f"防御 +{d['defense']}")
        if d["mp_regen"]:
            parts.append(f"回蓝 +{d['mp_regen']}")
        return "  ".join(parts)
    if name == "金疮药":
        return "恢复 20 HP"
    if name == "圣水":
        return "恢复 15 MP"
    return ""


def item_kind(name):
    if name in COSTUME_PRICE:
        return "服装", (255, 150, 210)
    d = equip_info(name)
    if d:
        return EQUIP_SLOTS[d["slot"]], RARITY[d["rarity"]]["color"]
    return "消耗", (150, 255, 170)


def item_rarity_color(name, default=(215, 215, 215)):
    """装备按品质着色，普通物品用默认颜色。"""
    rk = equip_rarity(name)
    return RARITY[rk]["color"] if rk else default


def draw_bag_panel(surf, on_map=False):
    """背包面板：地图与战斗共用。"""
    w, h = 320, 330
    x, y = (SCREEN_W - w) // 2, (SCREEN_H - h) // 2
    # 面板后面压一层整屏暗色，突出背包
    back = pygame.Surface((SCREEN_W, SCREEN_H))
    back.set_alpha(120)
    back.fill((0, 0, 0))
    surf.blit(back, (0, 0))
    draw_panel(surf, (x, y, w, h), alpha=244)
    title = "背 包"
    draw_text_big(surf, title, x + (w - font_big.size(title)[0]) // 2, y + 12, (255, 236, 180), font_big)

    items_list = list(player_data["inventory"].keys())
    visible = 7
    if not items_list:
        draw_text(surf, "（空空如也）", x + w // 2 - 40, y + 90, (150, 150, 150))
    # 光标跟随滚动，超过 7 项时显示靠光标附近的条目
    start = 0
    if bag_index >= visible:
        start = bag_index - visible + 1
    for row, i in enumerate(range(start, min(len(items_list), start + visible))):
        item_name = items_list[i]
        count = player_data["inventory"][item_name]
        selected = (i == bag_index)
        ry = y + 56 + row * 28
        if selected:
            pygame.draw.rect(surf, (70, 56, 30), (x + 14, ry - 4, w - 28, 26))
            pygame.draw.rect(surf, (230, 190, 100), (x + 14, ry - 4, 3, 26))
            ax = x + 20
            pygame.draw.polygon(surf, (255, 226, 140), [(ax, ry + 2), (ax, ry + 12), (ax + 8, ry + 7)])
        kind, kind_col = item_kind(item_name)
        # 装备名按品质着色，一眼看出白/绿/紫/橙/红
        rc = equip_rarity(item_name)
        name_col = RARITY[rc]["color"] if rc else ((255, 255, 200) if selected else (215, 215, 215))
        draw_text(surf, item_name, x + 38, ry, name_col)
        if rc:
            # 品质小方块
            pygame.draw.rect(surf, RARITY[rc]["color"], (x + 34 - 10, ry + 2, 6, 12))
        draw_text(surf, f"x{count}", x + 206, ry, (200, 200, 200))
        draw_text(surf, kind, x + 250, ry, kind_col)

    pygame.draw.line(surf, (110, 100, 70), (x + 14, y + h - 84), (x + w - 14, y + h - 84))
    if items_list:
        idx = min(bag_index, len(items_list) - 1)
        draw_text(surf, item_desc(items_list[idx]), x + 20, y + h - 76, (170, 220, 170))

    # 套装状态
    sets = equipment_sets()
    if sets:
        rk, b = sets[0]
        draw_text(surf, f"套装生效：{RARITY[rk]['name']} {b['desc']}", x + 20, y + h - 58,
                  RARITY[rk]["color"])

    if on_map:
        draw_text(surf, "[J] 使用/装备     [B] 关闭", x + 20, y + h - 34, (150, 150, 150))
    else:
        draw_text(surf, "[J] 使用/装备(消耗回合)", x + 20, y + h - 50, (150, 150, 150))
        draw_text(surf, "[B] 返回", x + 20, y + h - 34, (150, 150, 150))


# ==========================================
# 登录界面 & 读档界面
# ==========================================
LOGIN_OPTIONS = ["开始新游戏", "读取存档", "退出游戏"]


def login_menu_rects():
    """主菜单三个按钮的位置（640x480 布局，居中偏下）。"""
    rects = []
    for i in range(len(LOGIN_OPTIONS)):
        rects.append(((SCREEN_W - 200) // 2, 300 + i * 44, 200, 38))
    return rects


def enter_game_from_login(use_save):
    """从登录界面进入游戏：读档或开新档。"""
    global game_state, login_screen, login_index, big_map_open, bag_open, equip_open
    global map_enemies, player_data, hero_grid_x, hero_grid_y
    global current_region, region_clears, region_visited
    global quest_active, quest_progress, quest_done, owned_costumes
    bag_open = False
    equip_open = False
    big_map_open = False
    if use_save:
        if not load_game(quiet=True):
            show_toast("存档损坏或不存在，已开始新游戏")
            use_save = False
    if not use_save:
        # 新游戏：回到默认初始状态并重新生成地图
        player_data = json.loads(json.dumps(default_player))
        current_region = "grass"
        region_clears = {k: 0 for k in REGIONS}
        region_visited = {k: (k == "grass") for k in REGIONS}
        quest_active = None
        quest_progress = 0
        quest_done = set()
        owned_costumes = {COSTUME_DEFAULT}
        set_costume(COSTUME_DEFAULT)
        init_map()
        hero_grid_x, hero_grid_y = hero_start
    update_camera()
    login_screen = "home"
    game_state = "map"
    if not use_save:
        show_toast("欢迎来到这个世界！")


def draw_login(surf, ticks):
    """登录界面：标题、角色立绘、主菜单或读档列表。"""
    draw_scene_bg(surf, LOGIN_THEME, ticks)

    # 标题
    title = GAME_TITLE
    tw = font_title.size(title)[0]
    tx = SCREEN_W // 2 - tw // 2
    draw_text_big(surf, title, tx + 3, 36, (40, 24, 12), font_title)
    draw_text_big(surf, title, tx, 32, (255, 226, 140), font_title)
    sub = "贝利亚 · 装备冒险"
    draw_text(surf, sub, SCREEN_W // 2 - font.size(sub)[0] // 2, 96, (230, 220, 180))

    # 大立绘（左右浮动）
    sway = int(8 * pygame.math.Vector2(1, 0).rotate(ticks * 0.06).y)
    big = fit_image(hero_src, 130)
    surf.blit(big, (SCREEN_W // 2 - big.get_width() // 2 + sway, 128))

    if login_screen == "home":
        for i, label in enumerate(LOGIN_OPTIONS):
            draw_button(surf, login_menu_rects()[i], label, i == login_index)
        hint = "W/S 选择   J/Enter 确认   F11 全屏"
        draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, SCREEN_H - 34, (200, 200, 200))
    else:
        draw_load_screen(surf)


LOGIN_THEME = {
    "sky_top": (16, 18, 40), "sky_bot": (58, 40, 70), "horizon": 360,
    "hill_far": (34, 30, 56), "hill_near": (26, 24, 44),
    "floor": (30, 36, 28), "floor_edge": (58, 74, 50), "floor_line": (38, 46, 34),
    "particle": (255, 220, 140),
}


def draw_load_screen(surf):
    """登录界面内的读档界面：显示存档摘要，可读取或删除。"""
    data = load_save_data()
    w, h = 480, 260
    x, y = (SCREEN_W - w) // 2, 150
    draw_panel(surf, (x, y, w, h), alpha=238, border=(220, 200, 140))
    draw_text_big(surf, "读取存档", x + 18, y + 12, (255, 236, 180), font_big)

    if data is None:
        msg = "还没有任何存档"
        draw_text(surf, msg, x + w // 2 - font.size(msg)[0] // 2, y + 100, (210, 170, 170))
        msg2 = "进入游戏后按 F5 存档，F9 快速读档"
        draw_text(surf, msg2, x + w // 2 - font.size(msg2)[0] // 2, y + 132, (150, 150, 150))
    else:
        p = data.get("player", {})
        slot_rect = (x + 16, y + 48, w - 32, 140)
        draw_button(surf, slot_rect, "", login_index == 0, base=(40, 48, 38), hi=(64, 92, 60))
        draw_text(surf, f"存档 1 · {p.get('name', '贝利亚')}", slot_rect[0] + 16, slot_rect[1] + 12,
                  (255, 240, 200))
        if "save_time" in data:
            draw_text(surf, data["save_time"], slot_rect[0] + slot_rect[2] - 140, slot_rect[1] + 12,
                      (160, 160, 185))
        line1 = f"Lv.{p.get('level', 1)}    金币 {p.get('gold', 0)}    悬赏 {data.get('quest_kills', 0)}/3"
        draw_text(surf, line1, slot_rect[0] + 16, slot_rect[1] + 44, (210, 220, 200))
        w_name = p.get("weapon") or "无"
        a_name = p.get("armor") or "无"
        line2 = f"武器 {w_name}    防具 {a_name}"
        draw_text(surf, line2, slot_rect[0] + 16, slot_rect[1] + 70, (150, 200, 255))
        line3 = f"HP {p.get('hp', 0)}/{p.get('max_hp', 0)}    MP {p.get('mp', 0)}/{p.get('max_mp', 0)}"
        draw_text(surf, line3, slot_rect[0] + 16, slot_rect[1] + 96, (200, 255, 200))
        pos = data.get("pos", [0, 0])
        enemies = data.get("enemies", [])
        n_boss = sum(1 for e in enemies if e.get("kind") == "boss")
        draw_text(surf, f"位置 ({pos[0]},{pos[1]})    怪 x{len(enemies) - n_boss} + 奶龙 x{n_boss}",
                  slot_rect[0] + 16, slot_rect[1] + 118, (180, 180, 180))

        draw_button(surf, (x + 16, y + h - 42, 150, 30), "读取存档", login_index == 0,
                    base=(44, 72, 44), hi=(86, 150, 76))
        draw_button(surf, (x + 178, y + h - 42, 150, 30), "删除存档", login_index == 1,
                    base=(74, 36, 36), hi=(160, 60, 56))

    hint = "W/S 选择   J 确认   B/Esc 返回"
    draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, y + h + 18, (200, 200, 200))


def handle_login_key(key):
    """登录界面按键。返回 True 表示退出游戏。"""
    global login_screen, login_index, game_state
    if login_screen == "home":
        if key in (pygame.K_w, pygame.K_UP):
            login_index = (login_index - 1) % len(LOGIN_OPTIONS)
        elif key in (pygame.K_s, pygame.K_DOWN):
            login_index = (login_index + 1) % len(LOGIN_OPTIONS)
        elif key in (pygame.K_j, pygame.K_RETURN):
            choice = LOGIN_OPTIONS[login_index]
            if choice == "开始新游戏":
                enter_game_from_login(use_save=False)
            elif choice == "读取存档":
                login_screen = "load"
                login_index = 0
            else:
                return True
        return False

    # 读档界面
    has_save = load_save_data() is not None
    if has_save and key in (pygame.K_w, pygame.K_UP, pygame.K_s, pygame.K_DOWN):
        login_index = 1 - login_index
    elif key in (pygame.K_j, pygame.K_RETURN):
        if has_save:
            if login_index == 0:
                enter_game_from_login(use_save=True)
            else:
                remove_save()
                login_index = 0
    elif key in (pygame.K_b, pygame.K_ESCAPE):
        login_screen = "home"
        login_index = 1
    return False


def remove_save():
    try:
        if os.path.exists(SAVE_FILE):
            os.remove(SAVE_FILE)
    except Exception:
        show_toast("删除失败")


# ==========================================
# 商店界面
# ==========================================
SHOP_THEME = {
    "sky_top": (52, 30, 20), "sky_bot": (120, 78, 42), "horizon": 268,
    "hill_far": (66, 44, 30), "hill_near": (48, 32, 24),
    "floor": (86, 60, 38), "floor_edge": (150, 110, 62), "floor_line": (68, 46, 30),
    "particle": (255, 210, 130),
}


def draw_shop(surf, ticks):
    draw_scene_bg(surf, SHOP_THEME, ticks)

    # 顶栏：招牌
    pygame.draw.rect(surf, (40, 26, 16), (0, 0, SCREEN_W, 40))
    title = "商 店"
    draw_text_big(surf, title, SCREEN_W // 2 - font_big.size(title)[0] // 2, 6, (255, 226, 140), font_big)
    pygame.draw.line(surf, (210, 160, 76), (0, 39), (SCREEN_W, 39))
    draw_text(surf, f"金币 {player_data['gold']}", 16, 52, (255, 220, 90))

    # ---- 左半：店铺场景（挂灯 + 老板 + 柜台） ----
    lamp = 6 + int(3 * pygame.math.Vector2(1, 0).rotate(ticks * 0.08).y)
    for gy_ in range(52, 86, 3):
        pygame.draw.line(surf, (60, 40, 24), (150, gy_), (150, gy_ + 2))
    pygame.draw.circle(surf, (255, 214, 120), (150, 96 + lamp), 8)
    pygame.draw.circle(surf, (255, 240, 180), (150, 96 + lamp), 4)

    bx = 76
    # 斗笠
    pygame.draw.polygon(surf, (160, 118, 64), [(bx - 24, 150), (bx + 96, 150), (bx + 74, 122), (bx, 122)])
    # 头
    pygame.draw.rect(surf, (196, 156, 108), (bx + 14, 156, 46, 46))
    pygame.draw.rect(surf, (60, 40, 26), (bx + 24, 174, 8, 5))
    pygame.draw.rect(surf, (60, 40, 26), (bx + 44, 174, 8, 5))
    pygame.draw.rect(surf, (150, 96, 72), (bx + 30, 190, 14, 3))
    # 围巾 + 身体
    pygame.draw.rect(surf, (140, 60, 46), (bx + 8, 202, 58, 12))
    pygame.draw.polygon(surf, (104, 68, 42), [(bx - 6, 320), (bx + 86, 320), (bx + 66, 214), (bx + 14, 214)])

    # 柜台
    counter_y = 320
    pygame.draw.rect(surf, (128, 86, 48), (20, counter_y, 280, SCREEN_H - counter_y - 60))
    pygame.draw.rect(surf, (176, 124, 68), (20, counter_y, 280, 8))
    pygame.draw.rect(surf, (96, 62, 34), (20, counter_y + 8, 280, 2))
    for i in range(2):
        pygame.draw.line(surf, (104, 70, 38), (20, counter_y + 46 + i * 40), (300, counter_y + 46 + i * 40))
    # 柜台上的药瓶
    for px_, col in ((46, (220, 70, 70)), (78, (90, 130, 230)), (110, (240, 206, 90))):
        pygame.draw.rect(surf, (60, 40, 24), (px_, counter_y - 18, 20, 18))
        pygame.draw.rect(surf, col, (px_ + 3, counter_y - 15, 14, 13))

    # 老板招呼语
    draw_panel(surf, (30, 344, 260, 30), alpha=228, border=(240, 200, 120))
    draw_text(surf, "老板：需要点什么？", 42, 350, (255, 226, 170))

    # ---- 右半：货架列表 ----
    px, py, pw, ph = 316, 70, 250, 330
    draw_panel(surf, (px, py, pw, ph), alpha=244)
    hd = "货  架"
    draw_text_big(surf, hd, px + pw // 2 - font_big.size(hd)[0] // 2, py + 8, (255, 236, 180), font_big)
    pygame.draw.line(surf, (120, 100, 64), (px + 10, py + 38), (px + pw - 10, py + 38))
    visible = 8
    start = 0
    if shop_index >= visible:
        start = shop_index - visible + 1
    for row, i in enumerate(range(start, min(len(shop_items), start + visible))):
        item = shop_items[i]
        selected = (i == shop_index)
        ry = py + 44 + row * 32
        if selected:
            pygame.draw.rect(surf, (82, 64, 32), (px + 8, ry - 3, pw - 16, 28))
            pygame.draw.rect(surf, (230, 186, 90), (px + 8, ry - 3, 3, 28))
            ax = px + 16
            pygame.draw.polygon(surf, (255, 226, 140), [(ax, ry + 2), (ax, ry + 12), (ax + 7, ry + 7)])
        affordable = player_data["gold"] >= item["price"]
        rk = item.get("rarity")
        is_costume = item.get("type") == "costume"
        wearing = is_costume and current_costume == item["name"]
        if is_costume:
            owned = item["name"] in owned_costumes
            if wearing:
                name_col = (150, 255, 170)          # 正在穿的：绿色
            elif owned:
                name_col = (255, 170, 220)          # 已拥有未穿：粉色
            else:
                name_col = (190, 170, 190)
        else:
            name_col = RARITY[rk]["color"] if rk else (222, 222, 222)
        draw_text(surf, item["name"], px + 34, ry + 1, name_col)
        if is_costume:
            if wearing:
                tag = "穿着中"
            elif item["name"] in owned_costumes:
                tag = "可切换"
            else:
                tag = "可购买"
            draw_text(surf, tag, px + 120, ry + 1,
                      (150, 255, 170) if wearing else (255, 150, 210))
        else:
            if rk:
                # 品质标签
                draw_text(surf, RARITY[rk]["label"], px + 120, ry + 1, RARITY[rk]["color"])
            kind, kind_col = item_kind(item["name"])
            draw_text(surf, kind, px + 140, ry + 1, kind_col)
        if is_costume and item["price"] <= 0:
            price_txt = "免费"
            price_col = (150, 230, 150)
        else:
            price_txt = f"{item['price']}G"
            price_col = (255, 216, 90) if affordable else (210, 110, 110)
        draw_text(surf, price_txt, px + pw - 12 - font.size(price_txt)[0], ry + 1, price_col)

    # 滚动提示
    if len(shop_items) > visible:
        more = f"{shop_index + 1}/{len(shop_items)}  W/S 翻看"
        draw_text(surf, more, px + pw - 14 - font.size(more)[0], py + ph - 18, (140, 130, 110))

    # ---- 底部：选中商品详情 ----
    dy = 408
    draw_panel(surf, (316, dy, 250, 50), alpha=244, border=(190, 170, 110))
    if 0 <= shop_index < len(shop_items):
        item = shop_items[shop_index]
        kind, kind_col = item_kind(item["name"])
        own = player_data["inventory"].get(item["name"], 0)
        price = item["price"]
        rk = item.get("rarity")
        is_costume = item.get("type") == "costume"
        title_col = (255, 170, 220) if is_costume else (RARITY[rk]["color"] if rk else (255, 250, 210))
        draw_text(surf, f"{item['name']} · {kind}", 326, dy + 5, title_col)
        draw_text(surf, item["desc"], 326, dy + 24, (170, 230, 170))
        if is_costume:
            if current_costume == item["name"]:
                state, state_col = "穿着中", (150, 230, 150)
            elif item["name"] in owned_costumes:
                state, state_col = "可切换", (255, 180, 220)
            elif player_data["gold"] >= price:
                state, state_col = "买得起", (150, 230, 150)
            else:
                state, state_col = f"差 {price - player_data['gold']}G", (230, 130, 130)
            draw_text(surf, state, 470 - (len(state) - 2) * 0, dy + 5, state_col)
        else:
            draw_text(surf, f"拥有 {own}", 470, dy + 5, (180, 180, 180))
            if player_data["gold"] >= price:
                draw_text(surf, "买得起", 470, dy + 24, (150, 230, 150))
            else:
                draw_text(surf, f"差 {price - player_data['gold']}G", 466, dy + 24, (230, 130, 130))

    hint = "W/S 选择   J 购买/换装   B/Esc 离开"
    draw_text(surf, hint, 316 + 125 - font.size(hint)[0] // 2, SCREEN_H - 18, (235, 220, 190))


def wrap_text(text, per_line):
    return [text[i:i + per_line] for i in range(0, len(text), per_line)] or [""]


def wrap_pixels(text, max_w, f=None):
    """按像素宽度折行（中英文混排都准），返回行列表。"""
    f = f or font
    if f.size(text)[0] <= max_w:
        return [text]
    lines = []
    cur = ""
    for ch in text:
        if f.size(cur + ch)[0] <= max_w:
            cur += ch
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines or [""]


def do_shop_buy():
    global shop_index
    item = shop_items[shop_index]

    # 服装：买下即换装，不能重复购买
    if item.get("type") == "costume":
        name = item["name"]
        if name in owned_costumes:
            if current_costume == name:
                show_toast("已经穿着这套服装了")
            else:
                set_costume(name)
                show_toast(f"换上了 {name}")
            return
        if player_data["gold"] < item["price"]:
            show_toast("金币不足！")
            return
        player_data["gold"] -= item["price"]
        set_costume(name)
        show_toast(f"购买了服装 {name}，已替换角色！")
        return

    if player_data["gold"] >= item["price"]:
        player_data["gold"] -= item["price"]
        player_data["inventory"][item["name"]] = player_data["inventory"].get(item["name"], 0) + 1
        show_toast(f"购买了 {item['name']}")
    else:
        show_toast("金币不足！")


# ==========================================
# 战斗界面
# ==========================================
BATTLE_THEME = {
    "sky_top": (12, 16, 34), "sky_bot": (74, 46, 56), "horizon": 318,
    "hill_far": (30, 30, 50), "hill_near": (24, 24, 40),
    "floor": (44, 54, 38), "floor_edge": (96, 124, 74), "floor_line": (36, 46, 32),
    "particle": (255, 230, 160),
}

# 精英战：暗红天色 + 焦土，气氛更紧张
BATTLE_THEME_BOSS = {
    "sky_top": (30, 8, 14), "sky_bot": (110, 40, 30), "horizon": 318,
    "hill_far": (58, 20, 22), "hill_near": (40, 14, 16),
    "floor": (62, 40, 30), "floor_edge": (170, 96, 56), "floor_line": (50, 32, 24),
    "particle": (255, 160, 80),
}

BATTLE_ACTIONS = [("攻击", "J"), ("技能", "K"), ("背包", "B"), ("装备", "C"), ("逃跑", "Esc")]


def draw_battle(surf, ticks):
    is_boss = enemy.get("kind") == "boss"
    theme = BATTLE_THEME_BOSS if is_boss else BATTLE_THEME
    draw_scene_bg(surf, theme, ticks)

    e_img = boss_battle_img if is_boss else thief_battle_img

    # 立绘脚底落在地面线上，两人分站左右
    floor_y = 318
    float_y = int(2 * pygame.math.Vector2(1, 0).rotate(ticks * 0.1).y)
    hero_x = 130 + (random.randint(-2, 2) if player["shake"] > 0 else 0)
    enemy_x = SCREEN_W - 130 - e_img.get_width() + \
        (random.randint(-2, 2) if enemy["flash"] > 0 else 0)
    hero_y = floor_y - hero_battle_img.get_height() + float_y
    enemy_y = floor_y - e_img.get_height() + float_y

    # 精英怪脚下金色法阵
    if is_boss:
        pulse = (ticks // 6) % 6
        for i in range(3):
            r = 40 + i * 18 + pulse
            pygame.draw.ellipse(surf, (255, 200, 70),
                                (enemy_x + e_img.get_width() // 2 - r, floor_y - r // 5,
                                 r * 2, r // 2), 1)

    pygame.draw.ellipse(surf, (22, 28, 20),
                        (hero_x + hero_battle_img.get_width() // 2 - 40, floor_y - 6, 80, 14))
    pygame.draw.ellipse(surf, (22, 28, 20),
                        (enemy_x + e_img.get_width() // 2 - 40, floor_y - 6, 80, 14))

    if anim_state == "player_attack": hero_x += 40
    elif anim_state == "player_skill": hero_x += 60
    elif anim_state == "enemy_attack": enemy_x -= 40

    if player["hp"] > 0 or player["flash"] > 0:
        if player["flash"] > 0:
            f_img = hero_battle_img.copy()
            f_img.fill((255, 100, 100, 0), special_flags=pygame.BLEND_RGBA_ADD)
            surf.blit(f_img, (hero_x, hero_y))
            player["flash"] -= 1
        else:
            surf.blit(hero_battle_img, (hero_x, hero_y))

    if enemy["hp"] > 0 or enemy["flash"] > 0:
        if enemy["flash"] > 0:
            f_img = e_img.copy()
            f_img.fill((255, 100, 100, 0), special_flags=pygame.BLEND_RGBA_ADD)
            surf.blit(f_img, (enemy_x, enemy_y))
            enemy["flash"] -= 1
        else:
            surf.blit(e_img, (enemy_x, enemy_y))

    if player["shake"] > 0: player["shake"] -= 1
    if enemy["shake"] > 0: enemy["shake"] -= 1

    # 技能特效
    if anim_state == "player_skill":
        cx = enemy_x + e_img.get_width() // 2
        for i in range(3):
            r = 14 + i * 12 + (ticks // 3) % 8
            pygame.draw.circle(surf, (255, 170 + i * 25, 60), (cx, enemy_y + 60), r, 2)

    # 无双一击特效：红色冲击波 + 十字斩光
    if feiwu_fx["timer"] > 0:
        feiwu_fx["timer"] -= 1
        t = feiwu_fx["timer"]
        cx = enemy_x + e_img.get_width() // 2
        cy = enemy_y + e_img.get_height() // 2
        prog = 1 - t / 18.0
        for i in range(3):
            r = int(20 + prog * 90 + i * 14)
            col = (255, int(90 - i * 20 * prog), 60)
            pygame.draw.circle(surf, col, (cx, cy), r, max(1, 4 - i))
        # 斜向斩击
        diag = int(40 + prog * 70)
        pygame.draw.line(surf, (255, 230, 180), (cx - diag, cy - diag), (cx + diag, cy + diag), 4)
        pygame.draw.line(surf, (255, 120, 60), (cx - diag, cy + diag), (cx + diag, cy - diag), 3)
        draw_text_big(surf, "无双一击！", cx - font_big.size("无双一击！")[0] // 2, cy - 110,
                      (255, 210, 90), font_big)

    if dmg_popup and dmg_popup["life"] > 0:
        dmg_popup["y"] -= 1
        dmg_popup["life"] -= 1
        draw_text_big(surf, dmg_popup["text"], dmg_popup["x"], dmg_popup["y"], dmg_popup["color"])

    # ---- 左上：玩家状态卡 ----
    px, py, pw, ph = 14, 14, 236, 116
    draw_panel(surf, (px, py, pw, ph), alpha=230)
    draw_text(surf, f"{player['name']}", px + 12, py + 8, (255, 236, 180))
    draw_text(surf, f"Lv.{player_data['level']}", px + 120, py + 8, (190, 240, 190))
    draw_text(surf, "HP", px + 12, py + 32, (200, 255, 200))
    draw_text(surf, f"{player['hp']}/{player['max_hp']}", px + 150, py + 31, (200, 255, 200))
    draw_bar_fancy(surf, px + 14, py + 50, pw - 28, 11, player["hp"], player["max_hp"], (90, 200, 90))
    draw_text(surf, "MP", px + 12, py + 66, (200, 200, 255))
    draw_text(surf, f"{player['mp']}/{player['max_mp']}", px + 150, py + 65, (200, 200, 255))
    draw_bar_fancy(surf, px + 14, py + 84, pw - 28, 11, player["mp"], player["max_mp"], (96, 136, 236))
    draw_text(surf, f"EXP {player_data['exp']}/{player_data['max_exp']}", px + 12, py + 98, (240, 210, 110))

    # ---- 右上：敌人状态卡（精英怪金框 + “精英”标签） ----
    ex, ey, ew, eh = SCREEN_W - 250, 14, 236, 88
    border = (240, 200, 90) if is_boss else (200, 90, 90)
    draw_panel(surf, (ex, ey, ew, eh), alpha=230, border=border)
    name_col = (255, 230, 140) if is_boss else (255, 200, 200)
    label = ("精英 · " + enemy["name"]) if is_boss else enemy["name"]
    draw_text(surf, label, ex + 12, ey + 8, name_col)
    attr = f"攻 {enemy['atk']}  防 {enemy['defense']}"
    draw_text(surf, attr, ex + ew - 12 - font.size(attr)[0], ey + 8, (200, 170, 170))
    draw_text(surf, f"HP {enemy['hp']}/{enemy['max_hp']}", ex + 12, ey + 32, (255, 220, 220))
    bar_col = (235, 170, 40) if is_boss else (210, 70, 70)
    bar_back = (60, 42, 12) if is_boss else (50, 18, 24)
    draw_bar_fancy(surf, ex + 12, ey + 52, ew - 24, 12, enemy["hp"], enemy["max_hp"], bar_col,
                   back=bar_back)

    # ---- 中间：战斗日志 ----
    log_rect = (14, 334, 384, 134)
    draw_panel(surf, log_rect, alpha=236)
    for i, line in enumerate(log_lines[-4:]):
        draw_text(surf, line, 26, 342 + i * 22, (230, 226, 200))

    # ---- 右侧：操作按钮（竖排，带快捷键） ----
    if turn == "player" and not bag_open and not equip_open:
        for i, (label, key) in enumerate(BATTLE_ACTIONS):
            bx = SCREEN_W - 226
            by = 334 + i * 27
            draw_button(surf, (bx, by, 212, 23), f"{label}", False,
                        base=(48, 44, 60), hi=(120, 100, 160))
            draw_text(surf, key, bx + 188, by + 4, (200, 190, 230))
    elif not bag_open and not equip_open:
        draw_text(surf, "……", SCREEN_W - 130, 400, (200, 200, 200))

    if bag_open:
        draw_bag_panel(surf)

    # ---- 结算层 ----
    if not bag_open and not equip_open and turn in ("victory", "defeat", "escaped"):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H))
        overlay.set_alpha(175)
        overlay.fill((6, 6, 10))
        surf.blit(overlay, (0, 0))
        w, h = 440, 250
        box = ((SCREEN_W - w) // 2, (SCREEN_H - h) // 2 - 10, w, h)
        draw_panel(surf, box, alpha=242, border=(240, 210, 130))
        bx, by = box[0], box[1]
        inner_w = w - 48

        def center(text, ty, color, f=None):
            draw_text_big(surf, text, bx + (w - (f or font).size(text)[0]) // 2, ty, color, f)

        if turn == "victory":
            center("战 斗 胜 利", by + 20, (255, 240, 140), font_big)
            # 掉落信息可能很长，按框宽自动折行后居中
            lines = []
            for para in loot_text.split("\n"):
                if para:
                    lines.extend(wrap_pixels(para, inner_w))
            y = by + 78
            for line in lines:
                color = (150, 255, 150) if "升级" in line else (255, 245, 210)
                draw_text(surf, line, bx + (w - font.size(line)[0]) // 2, y, color)
                y += 24
            bottom = max(y + 8, by + 170)
            center(f"剩余 HP {player['hp']}/{player['max_hp']}", bottom, (200, 255, 200))
            center("按 R 返回地图", bottom + 34, (200, 200, 200))
        elif turn == "defeat":
            center("败 北 …", by + 26, (255, 130, 130), font_big)
            center("状态将回滚到战斗前", by + 104, (255, 200, 200))
            center("按 R 逃回地图", by + 158, (200, 200, 200))
        else:
            center("逃 跑 成 功", by + 26, (220, 220, 150), font_big)
            center("状态将回滚到战斗前", by + 104, (200, 200, 200))
            center("按 R 返回地图", by + 158, (200, 200, 200))


# ==========================================
# 装备界面
# ==========================================
# ==========================================
# 悬赏栏 / 传送阵 / 合成 界面
# ==========================================
def draw_quest_board(surf, ticks):
    """悬赏栏：左侧任务列表，右侧进度与交付。"""
    draw_scene_bg(surf, BATTLE_THEME, ticks)
    overlay = pygame.Surface((SCREEN_W, SCREEN_H))
    overlay.set_alpha(150)
    overlay.fill((6, 6, 12))
    surf.blit(overlay, (0, 0))

    title = "悬  赏  栏"
    draw_text_big(surf, title, SCREEN_W // 2 - font_big.size(title)[0] // 2, 14,
                  (180, 230, 255), font_big)

    # 任务列表
    px, py, pw = 24, 56, 300
    draw_panel(surf, (px, py, pw, 330), alpha=242, border=(120, 180, 230))
    for i, q in enumerate(QUEST_DEFS):
        selected = (i == quest_index)
        ry = py + 14 + i * 76
        if selected:
            pygame.draw.rect(surf, (34, 52, 78), (px + 8, ry - 4, pw - 16, 70))
            pygame.draw.rect(surf, (120, 190, 255), (px + 8, ry - 4, 3, 70))
            ax = px + 18
            pygame.draw.polygon(surf, (180, 230, 255), [(ax, ry + 8), (ax, ry + 22), (ax + 9, ry + 15)])
        active = (q["id"] == quest_active)
        name_col = (255, 230, 140) if active else (235, 235, 235)
        draw_text(surf, q["name"], px + 38, ry, name_col)
        if active:
            draw_text(surf, "进行中", px + 200, ry, (255, 210, 90))
        draw_text(surf, q["desc"], px + 38, ry + 22, (190, 200, 210))
        draw_text(surf, f"奖励 {q['gold']}G  {q['exp']}经验  {q['item'][0]}x{q['item'][1]}",
                  px + 38, ry + 44, (170, 220, 170))

    # 右侧：当前任务与进度
    rx, ry2, rw = 340, 56, 276
    draw_panel(surf, (rx, ry2, rw, 250), alpha=242, border=(230, 200, 130))
    draw_text(surf, "当前悬赏", rx + 14, ry2 + 10, (255, 236, 180))
    q = active_quest_def()
    if q:
        draw_text(surf, q["name"], rx + 14, ry2 + 38, (255, 240, 200))
        draw_text(surf, q["desc"], rx + 14, ry2 + 62, (200, 210, 220))
        # 进度条
        draw_text(surf, f"进度 {min(quest_progress, q['target'])}/{q['target']}",
                  rx + 14, ry2 + 92, (190, 230, 255))
        draw_bar_fancy(surf, rx + 14, ry2 + 116, rw - 28, 14, quest_progress, q["target"],
                       (110, 190, 255), back=(24, 34, 52))
        if quest_progress >= q["target"]:
            draw_text(surf, "已可交付！按 J 交付", rx + 14, ry2 + 146, (255, 220, 110))
        else:
            draw_text(surf, "完成目标后回来交付", rx + 14, ry2 + 146, (160, 160, 160))
        draw_text(surf, f"奖励：{q['gold']}金币 / {q['exp']}经验 / {q['item'][0]}x{q['item'][1]}",
                  rx + 14, ry2 + 176, (170, 220, 170))
    else:
        draw_text(surf, "未接取任务", rx + 14, ry2 + 40, (150, 150, 150))
        draw_text(surf, "在左侧选择并按 J 接取", rx + 14, ry2 + 64, (150, 150, 150))

    # 背包里的材料一览
    draw_panel(surf, (rx, 318, rw, 68), alpha=238, border=(150, 200, 150))
    draw_text(surf, "材料", rx + 14, 324, (170, 230, 170))
    herbs_have = [(n, player_data["inventory"].get(n, 0)) for n in HERBS
                  if player_data["inventory"].get(n, 0) > 0]
    if herbs_have:
        txt = "  ".join(f"{n}x{c}" for n, c in herbs_have)
        for i, line in enumerate(wrap_pixels(txt, rw - 28)):
            draw_text(surf, line, rx + 14, 346 + i * 18, (200, 200, 200))
    else:
        draw_text(surf, "暂无草药，去地图上采集", rx + 14, 346, (140, 140, 140))

    hint = "W/S 选择任务   J 接取/交付   Esc 关闭"
    draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, SCREEN_H - 24,
              (210, 215, 220))


def draw_alchemy(surf, ticks):
    """药水合成（独立界面，地图上按 X 打开）。"""
    draw_scene_bg(surf, BATTLE_THEME, ticks)
    overlay = pygame.Surface((SCREEN_W, SCREEN_H))
    overlay.set_alpha(150)
    overlay.fill((6, 6, 12))
    surf.blit(overlay, (0, 0))

    title = "药  水  合  成"
    draw_text_big(surf, title, SCREEN_W // 2 - font_big.size(title)[0] // 2, 10,
                  (200, 255, 200), font_big)
    sub = "用采到的草药调配战斗增益"
    draw_text(surf, sub, SCREEN_W // 2 - font.size(sub)[0] // 2, 42, (160, 180, 160))

    # ---- 左：配方列表 ----
    px, py, pw, ph = 20, 64, 344, 352
    draw_panel(surf, (px, py, pw, ph), alpha=242, border=(150, 210, 150))
    names = list(POTIONS.keys())
    for i, name in enumerate(names):
        p = POTIONS[name]
        selected = (i == craft_index)
        ry = py + 10 + i * 84
        if selected:
            pygame.draw.rect(surf, (34, 60, 40), (px + 8, ry - 4, pw - 16, 78))
            pygame.draw.rect(surf, p["color"], (px + 8, ry - 4, 3, 78))
            ax = px + 18
            pygame.draw.polygon(surf, p["color"], [(ax, ry + 8), (ax, ry + 22), (ax + 9, ry + 15)])
        draw_text(surf, name, px + 36, ry, p["color"])
        own = player_data["inventory"].get(name, 0)
        ok = can_craft(name)
        # 状态放名称行右侧，材料行保持干净
        state = "可合成" if ok else "材料不足"
        draw_text(surf, state, px + pw - 16 - font.size(state)[0], ry,
                  (150, 235, 150) if ok else (200, 140, 140))
        draw_text(surf, f"持有 {own}", px + 150, ry, (200, 200, 200))
        draw_text(surf, p["desc"], px + 36, ry + 22, (198, 208, 198))
        draw_text(surf, "材料：" + recipe_text(name), px + 36, ry + 46,
                  (150, 235, 150) if ok else (200, 150, 150))

    # ---- 右：草药库存 + 已合成药水 ----
    rx, rw = 376, 244
    draw_panel(surf, (rx, 64, rw, 190), alpha=242, border=(150, 210, 150))
    draw_text(surf, "草药库存", rx + 14, 74, (170, 230, 170))
    yy = 102
    for hname, cfg in HERBS.items():
        cnt = player_data["inventory"].get(hname, 0)
        pygame.draw.rect(surf, cfg["color"], (rx + 14, yy + 2, 8, 8))
        draw_text(surf, hname, rx + 30, yy, (215, 215, 215) if cnt else (115, 115, 115))
        draw_text(surf, f"x{cnt}", rx + rw - 50, yy, (200, 200, 200) if cnt else (105, 105, 105))
        yy += 24
    draw_text(surf, "草药在地图采集，靠近按 J", rx + 14, 226, (135, 155, 135))

    draw_panel(surf, (rx, 262, rw, 154), alpha=242, border=(200, 170, 230))
    draw_text(surf, "已合成药水", rx + 14, 272, (210, 180, 240))
    yy = 300
    made = [(n, player_data["inventory"].get(n, 0)) for n in POTIONS
            if player_data["inventory"].get(n, 0) > 0]
    if made:
        for n, c in made:
            pygame.draw.rect(surf, POTIONS[n]["color"], (rx + 14, yy + 2, 8, 8))
            draw_text(surf, n, rx + 30, yy, POTIONS[n]["color"])
            draw_text(surf, f"x{c}", rx + rw - 50, yy, (210, 210, 210))
            yy += 22
    else:
        draw_text(surf, "还没有合成任何药水", rx + 14, yy, (135, 135, 135))

    hint = "W/S 选择配方   J 合成   Esc 退出"
    draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, SCREEN_H - 26,
              (210, 215, 220))


def draw_portal(surf, ticks):
    """传送阵：选择要前往的区域。"""
    draw_scene_bg(surf, {**BATTLE_THEME, "sky_top": (20, 12, 36), "sky_bot": (56, 34, 90),
                         "particle": (200, 170, 255)}, ticks)
    overlay = pygame.Surface((SCREEN_W, SCREEN_H))
    overlay.set_alpha(140)
    overlay.fill((6, 4, 14))
    surf.blit(overlay, (0, 0))

    title = "传  送  阵"
    draw_text_big(surf, title, SCREEN_W // 2 - font_big.size(title)[0] // 2, 12,
                  (210, 180, 255), font_big)
    draw_text(surf, "选择目的地", SCREEN_W // 2 - font.size("选择目的地")[0] // 2, 52, (180, 170, 210))

    w = 400
    x = (SCREEN_W - w) // 2
    for i, key in enumerate(REGION_ORDER):
        rcfg = REGIONS[key]
        y = 84 + i * 108
        unlocked = region_unlocked(key)
        selected = (i == portal_index)
        here = (key == current_region)
        base_col = (44, 36, 70) if unlocked else (36, 32, 40)
        hi_col = (110, 84, 190) if unlocked else (60, 54, 70)
        draw_button(surf, (x, y, w, 88), "", selected and unlocked, base=base_col, hi=hi_col)
        if not unlocked:
            # 未解锁：压暗
            dark = pygame.Surface((w, 88))
            dark.set_alpha(150)
            dark.fill((0, 0, 0))
            surf.blit(dark, (x, y))
        name_col = (220, 200, 255) if unlocked else (110, 105, 120)
        draw_text_big(surf, rcfg["name"], x + 20, y + 8, name_col, font_big)
        if here:
            draw_text(surf, "当前所在", x + w - 96, y + 14, (150, 255, 170))
        elif unlocked:
            draw_text(surf, "可传送", x + w - 84, y + 14, (170, 210, 255))
        draw_text(surf, rcfg["desc"], x + 20, y + 44, (180, 178, 196) if unlocked else (100, 96, 110))
        info = f"敌人强度 x{rcfg['enemy_power']:.1f}   奖励 x{rcfg['reward']:.1f}"
        if unlocked and not here:
            info += f"   已清图 {region_clears[key]} 次"
        if not unlocked:
            prev = REGION_ORDER[rcfg["order"] - 1]
            need = rcfg["unlock_clear"]
            cur = min(region_clears[prev], need)
            info = f"敌人强度 x{rcfg['enemy_power']:.1f}   解锁条件：清空{REGIONS[prev]['short']} {cur}/{need} 次"
        draw_text(surf, info, x + 20, y + 64,
                  (230, 160, 160) if not unlocked else (170, 170, 190))

    hint = "W/S 选择   J 传送   Esc 关闭"
    draw_text(surf, hint, SCREEN_W // 2 - font.size(hint)[0] // 2, SCREEN_H - 22,
              (210, 215, 220))


def draw_equip_panel(surf):
    w, h = 320, 300
    x, y = (SCREEN_W - w) // 2, 92
    draw_panel(surf, (x, y, w, h), alpha=242)
    draw_text_big(surf, "装 备", x + w // 2 - font_big.size("装 备")[0] // 2, y + 10,
                  (255, 236, 180), font_big)

    w_name = player_data["weapon"] or "无"
    a_name = player_data["armor"] or "无"
    r_name = player_data["ring"] or "无"
    for row, (slot_label, name) in enumerate((("武器", w_name), ("防具", a_name), ("戒指", r_name))):
        ry = y + 48 + row * 20
        draw_text(surf, f"{slot_label}", x + 18, ry, (170, 170, 170))
        draw_text(surf, name, x + 64, ry, item_rarity_color(name, (200, 200, 200)))
    draw_text(surf, f"攻击 {get_total_atk()}   防御 {get_total_def()}   回蓝 {get_mp_regen()}",
              x + 18, y + 112, (255, 226, 160))

    # 套装状态
    sets = equipment_sets()
    if sets:
        rk, b = sets[0]
        draw_text(surf, f"套装：{RARITY[rk]['name']} {b['desc']}", x + 18, y + 132,
                  RARITY[rk]["color"])
    else:
        draw_text(surf, "集齐同一系列三件可激活套装", x + 18, y + 132, (140, 140, 140))
    if has_feiwu_set():
        draw_text(surf, "无双一击：10% 概率追加 30% 固定伤害", x + 18, y + 150, (255, 120, 120))

    pygame.draw.line(surf, (110, 100, 70), (x + 14, y + 172), (x + w - 14, y + 172))
    draw_text(surf, "背包装备", x + 18, y + 180, (255, 236, 180))
    equip_list = get_equip_list()
    if not equip_list:
        draw_text(surf, "（暂无装备）", x + 110, y + 206, (150, 150, 150))
    for i, name in enumerate(equip_list[:4]):
        selected = (i == equip_index)
        ry = y + 202 + i * 20
        if selected:
            pygame.draw.rect(surf, (70, 56, 30), (x + 14, ry - 3, w - 28, 19))
            ax = x + 18
            pygame.draw.polygon(surf, (255, 226, 140), [(ax, ry + 1), (ax, ry + 11), (ax + 8, ry + 6)])
        d = equip_info(name)
        tip = item_desc(name)
        draw_text(surf, name, x + 34, ry, item_rarity_color(name, (220, 220, 220)))
        draw_text(surf, tip, x + 196, ry, (180, 210, 180))
    draw_text(surf, "[J] 装备   [B/C] 关闭", x + 20, y + h - 26, (150, 150, 150))


# ==========================================
# 主循环
# ==========================================
def toggle_fullscreen():
    global screen, fullscreen
    fullscreen = not fullscreen
    try:
        if fullscreen:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            screen = pygame.display.set_mode((SCREEN_W * SCALE, SCREEN_H * SCALE), pygame.RESIZABLE)
    except Exception:
        fullscreen = not fullscreen


running = True
fullscreen = False
init_map()          # 先生成一张地图（新游戏时会重新生成）
update_camera()
_build_touch_layout()   # 初始化手机虚拟按键布局

while running:
    dt = clock.tick(30)
    ticks = pygame.time.get_ticks()
    if toast_timer > 0:
        toast_timer -= 1

    if game_state == "battle" and anim_timer > 0:
        anim_timer -= 1
        if anim_timer == 0:
            if anim_state == "player_attack":
                apply_damage(player, enemy, False)
                turn = "enemy"
                check_victory()
                tick_buffs_after_player_turn()
            elif anim_state == "player_skill":
                apply_damage(player, enemy, True)
                turn = "enemy"
                check_victory()
                tick_buffs_after_player_turn()
            elif anim_state == "enemy_attack":
                apply_damage(enemy, player, False)
                turn = "player"
                if player["hp"] > 0 and player["mp_regen"] > 0:
                    regen = min(player["mp_regen"], player["max_mp"] - player["mp"])
                    if regen > 0:
                        player["mp"] += regen
                        log_lines.append(f"戒指回蓝：回复 {regen} MP")
                if player["hp"] > 0:
                    buff_regen_tick()
                if player["hp"] <= 0:
                    turn = "defeat"
            anim_state = "idle"

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
            pygame.quit()
            sys.exit()

        # --- 手机触摸：把点击转换成键盘事件，再走原有逻辑 ---
        if IS_ANDROID and event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
            if event.type == pygame.FINGERDOWN:
                _px = event.x * screen.get_width()
                _py = event.y * screen.get_height()
            else:
                _px, _py = event.pos
            _k = touch_hit(_px, _py)
            if _k is not None:
                event = pygame.event.Event(pygame.KEYDOWN, {"key": _k, "mod": 0, "unicode": ""})
            else:
                continue

        if event.type == pygame.VIDEORESIZE:
            # 允许拖拽改变窗口大小
            try:
                screen = pygame.display.set_mode((max(SCREEN_W, event.w), max(SCREEN_H, event.h)),
                                                 pygame.RESIZABLE)
            except Exception:
                pass
            continue

        if event.type == pygame.KEYDOWN:
            # 登录界面独占按键
            if game_state == "login":
                if event.key == pygame.K_F11:
                    toggle_fullscreen()
                if handle_login_key(event.key):
                    running = False
                    pygame.quit()
                    sys.exit()
                continue

            if event.key == pygame.K_F11:
                toggle_fullscreen()

            # 地图界面按 Esc 返回登录
            if (event.key == pygame.K_ESCAPE and game_state == "map"
                    and not bag_open and not big_map_open and not equip_open):
                game_state = "login"
                login_screen = "home"
                login_index = 0
                continue

            if big_map_open:
                if event.key in (pygame.K_m, pygame.K_b, pygame.K_ESCAPE):
                    big_map_open = False
                continue

            if equip_open:
                equip_list = get_equip_list()
                if len(equip_list) > 0:
                    if event.key in (pygame.K_w, pygame.K_UP):
                        equip_index = (equip_index - 1) % len(equip_list)
                    elif event.key in (pygame.K_s, pygame.K_DOWN):
                        equip_index = (equip_index + 1) % len(equip_list)
                    elif event.key in (pygame.K_j, pygame.K_RETURN):
                        item_name = equip_list[equip_index]
                        d = equip_item(item_name)
                        if d:
                            if game_state == "battle" and player is not None:
                                player["atk"] = get_total_atk()
                                player["defense"] = get_total_def()
                                player["mp_regen"] = get_mp_regen()
                            show_toast(f"装备 {d['name']}")
                if event.key in (pygame.K_b, pygame.K_ESCAPE, pygame.K_c):
                    equip_open = False

            elif game_state == "map":
                if bag_open:
                    # 背包优先处理自己的按键，处理完就不再做移动/交互判定
                    r = resolve_inventory_keys(event)
                    if r == "close":
                        bag_open = False
                        continue
                    if r is None:
                        continue
                    # r is False：继续往下走全局按键（M / C / F5 / F9…）

                if event.key == pygame.K_F5:
                    save_game()
                elif event.key == pygame.K_F9:
                    load_game()
                elif event.key == pygame.K_c:
                    equip_open = True
                    equip_index = 0
                elif event.key == pygame.K_m:
                    big_map_open = True
                elif event.key == pygame.K_b:
                    bag_open = True
                    bag_index = 0

                dx, dy = 0, 0
                if event.key in (pygame.K_UP, pygame.K_w): dy = -1
                elif event.key in (pygame.K_DOWN, pygame.K_s): dy = 1
                elif event.key in (pygame.K_LEFT, pygame.K_a): dx = -1
                elif event.key in (pygame.K_RIGHT, pygame.K_d): dx = 1

                if dx != 0 or dy != 0:
                    nx = max(0, min(MAP_GRID_W - 1, hero_grid_x + dx))
                    ny = max(0, min(MAP_GRID_H - 1, hero_grid_y + dy))

                    if not is_walkable(nx, ny):
                        pass  # 树、岩石、水、建筑都直接挡住，不出提示
                    else:
                        hit_enemy = None
                        for e in map_enemies[:]:
                            if e["gx"] == nx and e["gy"] == ny:
                                hit_enemy = e
                                break

                        if hit_enemy:
                            pos = (hit_enemy["gx"], hit_enemy["gy"])
                            kind = hit_enemy.get("kind", "thief")
                            map_enemies.remove(hit_enemy)
                            start_battle(pos, kind)
                        else:
                            hero_grid_x, hero_grid_y = nx, ny
                            update_camera()

                # ---- 地图交互（移动之后）：建筑优先，其次采集草药 ----
                if event.key == pygame.K_j:
                    if near_building("shop"):
                        game_state = "shop"
                        shop_index = 0
                        continue
                    if near_building("quest"):
                        game_state = "quest"
                        quest_index = 0
                        continue
                    if near_building("portal"):
                        game_state = "portal"
                        portal_index = max(0, REGION_ORDER.index(current_region))
                        continue
                    if near_building("alchemy"):
                        game_state = "alchemy"
                        craft_index = 0
                        continue
                    herb_hit = herb_at(hero_grid_x, hero_grid_y)
                    if herb_hit is None:
                        # 站在草药旁也能采
                        for ox, oy in ((0, 1), (1, 0), (-1, 0), (0, -1)):
                            hb = herb_at(hero_grid_x + ox, hero_grid_y + oy)
                            if hb:
                                herb_hit = hb
                                break
                    if herb_hit:
                        harvest_herb(herb_hit)

            elif game_state == "shop":
                if event.key in (pygame.K_w, pygame.K_UP):
                    shop_index = (shop_index - 1) % len(shop_items)
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    shop_index = (shop_index + 1) % len(shop_items)
                elif event.key in (pygame.K_j, pygame.K_RETURN):
                    do_shop_buy()
                elif event.key in (pygame.K_b, pygame.K_ESCAPE):
                    game_state = "map"

            elif game_state == "quest":
                if event.key in (pygame.K_w, pygame.K_UP):
                    quest_index = (quest_index - 1) % len(QUEST_DEFS)
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    quest_index = (quest_index + 1) % len(QUEST_DEFS)
                elif event.key in (pygame.K_j, pygame.K_RETURN):
                    q = QUEST_DEFS[quest_index]
                    if q["id"] == quest_active:
                        # 再次确认同一任务＝交付
                        result = turn_in_quest()
                        if result == "done":
                            show_toast(f"悬赏完成！+{q['gold']}G +{q['exp']}经验")
                        elif result == "notyet":
                            show_toast(f"尚未完成：{quest_progress}/{q['target']}")
                    else:
                        accept_quest(q["id"])
                elif event.key in (pygame.K_b, pygame.K_ESCAPE):
                    game_state = "map"

            elif game_state == "portal":
                if event.key in (pygame.K_w, pygame.K_UP):
                    portal_index = (portal_index - 1) % len(REGION_ORDER)
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    portal_index = (portal_index + 1) % len(REGION_ORDER)
                elif event.key in (pygame.K_j, pygame.K_RETURN):
                    key = REGION_ORDER[portal_index]
                    if key == current_region:
                        show_toast("已经在这个区域了")
                    elif switch_region(key):
                        game_state = "map"
                elif event.key in (pygame.K_b, pygame.K_ESCAPE):
                    game_state = "map"

            elif game_state == "alchemy":
                names = list(POTIONS.keys())
                if event.key in (pygame.K_w, pygame.K_UP):
                    craft_index = (craft_index - 1) % len(names)
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    craft_index = (craft_index + 1) % len(names)
                elif event.key in (pygame.K_j, pygame.K_RETURN):
                    name = names[craft_index]
                    if not craft_potion(name):
                        show_toast(f"材料不足：{recipe_text(name)}")
                elif event.key in (pygame.K_b, pygame.K_ESCAPE):
                    game_state = "map"

            elif game_state == "battle":
                if bag_open:
                    # 背包打开时独占按键，避免 B 关闭后又被下面的 [B]背包 再次打开
                    if resolve_inventory_keys(event) == "close":
                        bag_open = False
                elif event.key == pygame.K_c:
                    equip_open = True
                    equip_index = 0
                elif turn == "player":
                    if event.key == pygame.K_j:
                        player_attack()
                    elif event.key == pygame.K_k:
                        player_skill()
                    elif event.key == pygame.K_b:
                        bag_open = True
                        bag_index = 0
                    elif event.key == pygame.K_ESCAPE:
                        if random.random() < 0.5:
                            log_lines.append("逃跑成功！")
                            turn = "escaped"
                        else:
                            log_lines.append("逃跑失败！")
                            turn = "enemy"

                if event.key == pygame.K_r and turn in ["victory", "defeat", "escaped"]:
                    if turn == "victory":
                        player_data["hp"] = player["hp"]
                        player_data["mp"] = player["mp"]
                    else:
                        player_data["hp"] = pre_battle_hp
                        player_data["mp"] = pre_battle_mp
                        if battle_enemy_pos is not None:
                            map_enemies.append({"gx": battle_enemy_pos[0], "gy": battle_enemy_pos[1],
                                                "kind": battle_kind})
                    battle_enemy_pos = None
                    game_state = "map"
                    log_lines.clear()
                    update_camera()
                    if not map_enemies:
                        # 清图：解锁/刷新。敌人数值不随次数提升，改为解锁新区域
                        region_clears[current_region] += 1
                        quest_progress_event("clear")
                        newly = [k for k in REGION_ORDER if region_unlocked(k)
                                 and not region_visited.get(k)]
                        if newly:
                            for k in newly:
                                region_visited[k] = True
                            show_toast(f"清空了{REGIONS[current_region]['short']}！"
                                       f"解锁新地图：{REGIONS[newly[0]]['name']}（去传送阵）")
                        else:
                            show_toast(f"清空了{REGIONS[current_region]['short']}（第{region_clears[current_region]}次）")
                        respawn_enemies()

    if game_state == "battle" and turn == "enemy" and enemy["hp"] > 0 and player["hp"] > 0:
        pygame.time.delay(300)
        enemy_attack()

    # --- 画面绘制 ---
    canvas.fill((20, 30, 20))

    if game_state == "login":
        draw_login(canvas, ticks)

    elif game_state == "map":
        draw_map(canvas, ticks)

        if big_map_open:
            draw_big_map(canvas)

    elif game_state == "shop":
        draw_shop(canvas, ticks)

    elif game_state == "quest":
        draw_quest_board(canvas, ticks)

    elif game_state == "portal":
        draw_portal(canvas, ticks)

    elif game_state == "alchemy":
        draw_alchemy(canvas, ticks)

    elif game_state == "battle":
        draw_battle(canvas, ticks)

    # 装备界面（最上层）
    if equip_open and game_state in ("map", "battle"):
        draw_equip_panel(canvas)

    # 全局 Toast（放在画面下方日志框上方，避免遮住按钮/面板内容）
    if toast_timer > 0:
        tw = font.size(toast_msg)[0]
        tx = SCREEN_W // 2 - tw // 2
        ty = SCREEN_H - 136
        pygame.draw.rect(canvas, (16, 14, 10), (tx - 10, ty, tw + 20, 22))
        pygame.draw.rect(canvas, (230, 200, 110), (tx - 10, ty, tw + 20, 22), 1)
        draw_text(canvas, toast_msg, tx, ty + 4, (255, 240, 140))

    # 手机虚拟按键
    draw_touch_controls(canvas)

    # 画面按窗口大小等比缩放显示（保持比例，居中，四周留黑边）
    win_w, win_h = screen.get_size()
    ratio = min(win_w / SCREEN_W, win_h / SCREEN_H)
    draw_w, draw_h = max(1, int(SCREEN_W * ratio)), max(1, int(SCREEN_H * ratio))
    scaled_canvas = pygame.transform.scale(canvas, (draw_w, draw_h))
    screen.fill((0, 0, 0))
    offset_x = (win_w - draw_w) // 2
    offset_y = (win_h - draw_h) // 2
    screen.blit(scaled_canvas, (offset_x, offset_y))
    pygame.display.flip()

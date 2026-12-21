"""画面を「本当の細かさ」で描くための道具。
配置（ボタンの位置など）は 1280×720 の数字のまま書き、描くときにだけ画面の倍率 k をかけます。
こうすると、細かい画面（ノートPCの 2880×1620 など）でも、文字や線がギザギザになりません。

  Canvas … 描く先の画面。blit・fill などは 1280×720 の位置で指定する
  rect / circle / polygon / line / ellipse / arc … pygame.draw と同じ使い方（位置は 1280×720 の数字）
  LFont … 文字。size() は 1280×720 の大きさで返し、render() は本当の細かさで描く"""
import math
import pygame


class Canvas:
    def __init__(self, surf, k):
        self.surf, self.k = surf, k

    def fill(self, color):
        self.surf.fill(color)

    def blit(self, img, pos):
        """img は本当の細かさの絵。pos は 1280×720 の位置（左上）"""
        self.surf.blit(img, (round(pos[0] * self.k), round(pos[1] * self.k)))

    def blit_center(self, img, center):
        self.surf.blit(img, img.get_rect(center=(round(center[0] * self.k), round(center[1] * self.k))))


class LFont:
    def __init__(self, path, size, k):
        self.f, self.k = pygame.font.Font(path, max(1, round(size * k))), k

    def size(self, text):
        w, h = self.f.size(text)
        return w / self.k, h / self.k

    def render(self, *args):
        return self.f.render(*args)


def _ks(s):
    return (s.k, s.surf) if isinstance(s, Canvas) else (1, s)


def _r(r, k):
    x, y, w, h = r[0], r[1], r[2], r[3]
    x0, y0, x1, y1 = round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)
    return pygame.Rect(x0, y0, max(1, x1 - x0), max(1, y1 - y0))


def _pt(p, k):
    return (p[0] * k, p[1] * k)


# ---- ふちを なめらかにする下うけ（本当の画面の点で計算する） ----
_HAS_AA = hasattr(pygame.draw, "aacircle")


def _fill_poly(surf, color, pts):
    """ぬりつぶした多角形。ふちに なめらかな線を重ねて、ギザギザを消す"""
    if len(pts) < 3:
        return
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.aalines(surf, color, True, pts)


def _disc(surf, color, c, r, width=0):
    if r <= 0:
        return
    if _HAS_AA:
        pygame.draw.aacircle(surf, color, c, r, width)
    else:
        pygame.draw.circle(surf, color, c, r, width)


def _thick(surf, color, a, b, w):
    """太さ w の線（はしは丸い）"""
    if w <= 1.5:
        pygame.draw.aaline(surf, color, a, b); return
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 0.01:
        _disc(surf, color, a, w / 2); return
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    _fill_poly(surf, color, [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
    _disc(surf, color, a, w / 2); _disc(surf, color, b, w / 2)


def _polyline(surf, color, pts, w, closed):
    n = len(pts)
    for i in range(n if closed else n - 1):
        _thick(surf, color, pts[i], pts[(i + 1) % n], w)


def _ellipse_pts(R, a0=0.0, a1=math.tau, n=72):
    cx, cy, rx, ry = R.x + R.w / 2, R.y + R.h / 2, R.w / 2, R.h / 2
    m = max(8, int(n * (a1 - a0) / math.tau))
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / m), cy - ry * math.sin(a0 + (a1 - a0) * i / m)) for i in range(m + 1)]


# ---- pygame.draw と同じ使い方（位置は 1280×720 の数字） ----
def rect(s, color, r, width=0, border_radius=0):
    k, surf = _ks(s)
    R = _r(r, k)
    rad = min(round(border_radius * k), R.w // 2, R.h // 2) if border_radius else 0
    if width or rad < 2 or not _HAS_AA:
        pygame.draw.rect(surf, color, R, max(1, round(width * k)) if width else 0, border_radius=rad)
        return
    pygame.draw.rect(surf, color, (R.x + rad, R.y, R.w - 2 * rad, R.h))           # 角を丸くした四角を、なめらかに
    pygame.draw.rect(surf, color, (R.x, R.y + rad, R.w, R.h - 2 * rad))
    for cx, cy, kw in [(R.x + rad, R.y + rad, "draw_top_left"), (R.right - rad - 1, R.y + rad, "draw_top_right"),
                       (R.x + rad, R.bottom - rad - 1, "draw_bottom_left"), (R.right - rad - 1, R.bottom - rad - 1, "draw_bottom_right")]:
        pygame.draw.aacircle(surf, color, (cx, cy), rad, **{kw: True})


def circle(s, color, center, radius, width=0):
    k, surf = _ks(s)
    _disc(surf, color, _pt(center, k), max(1, radius * k), max(1, round(width * k)) if width else 0)


def polygon(s, color, points, width=0):
    k, surf = _ks(s)
    pts = [_pt(p, k) for p in points]
    if width:
        _polyline(surf, color, pts, max(1, width * k), True)
    else:
        _fill_poly(surf, color, pts)


def line(s, color, a, b, width=1):
    k, surf = _ks(s)
    _thick(surf, color, _pt(a, k), _pt(b, k), max(1, width * k))


def ellipse(s, color, r, width=0):
    k, surf = _ks(s)
    pts = _ellipse_pts(_r(r, k))[:-1]
    if width:
        _polyline(surf, color, pts, max(1, width * k), True)
    else:
        _fill_poly(surf, color, pts)


def arc(s, color, r, start, stop, width=1):
    k, surf = _ks(s)
    _polyline(surf, color, _ellipse_pts(_r(r, k), start, stop, 96), max(1, width * k), False)


def heart_points(cx, cy, size, n=90):
    """ちゃんとしたハートの形（cx, cy が まんなか、size が はば）"""
    pts = []
    for i in range(n):
        t = i / n * math.tau
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * size / 34, cy - y * size / 34 - size * 0.04))
    return pts


def set_dpi_aware():
    """Windows の「拡大/縮小（125%・150%など）」で、ぼやけて引きのばされないようにする。pygame.init() の前に呼ぶ"""
    import os, sys
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    if sys.platform.startswith("win"):
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

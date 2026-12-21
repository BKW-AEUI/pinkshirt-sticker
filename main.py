"""ピンクシャツデー版 ステッカー工場（ローカル完結・ネット不使用）
起動:  python main.py            （ウィンドウ）
       python main.py --fullscreen（本番用）
流れ:  はじめる → なんがつ → なんにち → つくっている → できたよ → いんさつ中（クイズ） → うけとってね
クイズの問題は quiz.csv（エクセルで開ける）。管理者モードの「クイズ」タブから開けます
スタッフ操作: Ctrl+Q で終了 / F10 で管理者モード / ESCでは終了しません"""
import sys, os, math, time, random
import subprocess
import pygame
from PIL import Image, ImageFilter, ImageOps
import kyuta as K
import pinkshirt as PS
import quiz as Q
import gfx
import sound as SND
import stopwatch as SW
from PIL import ImageSequence

W, H = 1280, 720
BG = (255, 236, 244)                 # うすいピンク（背景）
PINK = (232, 70, 140)                # こいピンク（ボタン）
PINK2 = (246, 120, 172)              # ボタンの2色目
PALE = (252, 200, 222)               # まだ動いていない機械
TEXT = (110, 45, 80)                 # 文字の色
WHITE = (255, 255, 255)
ORANGE, BROWN, CREAM = PINK, TEXT, BG   # 管理者モードで使っている名前（色はピンクに合わせる）

MAKING_SEC = 2.6                     # 「つくっている」の長さ（秒）
CURSOR_SIZE = 65                     # カーソルの高さ（1280×720 の画面でのピクセル）。assets/cursor.png があるときだけ使う
PRINT_STAGES = ["いろを ぬっているよ", "メッセージを いれているよ", "ピカピカに しあげているよ", "もうすぐ でてくるよ！"]
STATION_LABEL = ["いろ", "メッセージ", "ピカピカ", "でぐち"]
DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


class App:
    def __init__(self, fullscreen=False):
        gfx.set_dpi_aware()                          # Windows の拡大でぼやけないように（pygame.init より前）
        pygame.init()
        pygame.display.set_caption("ステッカー工場（ピンクシャツデー）")
        self.font_path = K.find_font()
        self.clock = pygame.time.Clock()
        self.buttons = []
        self.message = None
        self.qs = []
        K.SETTINGS["sticker_mm"], K.SETTINGS["dpi"] = 50, 313     # VC-500W の50mmロールに決めうち（前の設定が残っていても直す）
        K.apply_settings()
        self._setup_display(fullscreen)
        SND._init()                                  # 音の準備（音が出ないPCでは何もしない）
        self.reset()

    def _setup_display(self, fullscreen):
        """画面を「本当の細かさ」で作る。配置は 1280×720 のまま、描くときに倍率 k をかける。
        画面の縦横の比が 16:9 でないときは、上下か左右に余白をつけて、まんなかに出す。"""
        dw, dh = pygame.display.get_desktop_sizes()[0]
        force = os.environ.get("PINKSHIRT_SCALE")         # テスト用：倍率を決めうちにする
        if fullscreen:
            self.real = pygame.display.set_mode((dw, dh), pygame.FULLSCREEN)
            rw, rh = self.real.get_size()
            k = min(rw / W, rh / H)
        else:
            k = float(force) if force else max(0.5, min(dw * 0.9 / W, (dh - 80) * 0.9 / H))
            self.real = pygame.display.set_mode((round(W * k), round(H * k)))
            rw, rh = self.real.get_size()
        self.fullscreen, self.k = bool(fullscreen), k
        cw, ch = min(rw, round(W * k)), min(rh, round(H * k))
        self.ox, self.oy = (rw - cw) // 2, (rh - ch) // 2
        self.screen = gfx.Canvas(self.real.subsurface((self.ox, self.oy, cw, ch)), k)
        self._fac = gfx.Canvas(pygame.Surface((cw, ch)), k)     # 小さい工場を描くための下書き
        self._fonts = {}
        self.title_anim = self._load_title_gif()
        self.title_bg = None if self.title_anim else self._load_title_bg()
        self.sample = None if (self.title_bg is not None or self.title_anim) else self._title_sample()
        self._setup_cursor()
        if getattr(self, "sticker", None) is not None:           # 作りかけのシールも、新しい細かさで作りなおす
            self.sticker_big = self._surf(self.sticker, 420)
            self.sticker_small = self._surf(self.sticker, 130)

    def _setup_cursor(self):
        """assets/cursor.png があれば、それをカーソルにする（大きさは CURSOR_SIZE）。無ければ、ふつうの矢印。
        クリックされる点（先っぽ）は、絵のいちばん上の点。"""
        self.cursor_soft = None
        p = K.BASE / "assets" / "cursor.png"
        if not p.exists():
            return
        try:
            im = Image.open(p).convert("RGBA")
            im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
            h = max(16, round(CURSOR_SIZE * self.k))
            im = im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
            a = im.getchannel("A")
            hot = (0, 0)
            for y in range(im.height):                                     # いちばん上の点をさがす
                xs = [x for x in range(im.width) if a.getpixel((x, y)) > 128]
                if xs: hot = (xs[0], y); break
            surf = pygame.image.frombytes(im.tobytes(), im.size, "RGBA").convert_alpha()
            try:
                pygame.mouse.set_cursor(pygame.cursors.Cursor(hot, surf))   # Windows のカーソルとして出す（なめらか）
                pygame.mouse.set_visible(True)
            except Exception:
                self.cursor_soft = (surf, hot)                             # だめなときは、自分で描く
                pygame.mouse.set_visible(False)
        except Exception:
            self.cursor_soft = None

    def _to_layout(self, pos):
        """マウスの位置（本当の画面）→ 1280×720 の位置"""
        return ((pos[0] - self.ox) / self.k, (pos[1] - self.oy) / self.k)

    def _load_title_bg(self):
        """トップ画面の絵（assets/title_bg.jpg か .png）。高さいっぱいに出し、左右は同じ絵をぼかして埋める。無ければ None。"""
        for ext in ("jpg", "jpeg", "png"):
            p = K.BASE / "assets" / f"title_bg.{ext}"
            if p.exists():
                im = Image.open(p).convert("RGB")
                RW, RH = self.screen.surf.get_size()                 # 本当の細かさで作る
                bg = ImageOps.fit(im, (RW, RH), centering=(0.5, 0.5)).filter(ImageFilter.GaussianBlur(28 * self.k))
                bg = Image.blend(bg, Image.new("RGB", (RW, RH), BG), 0.25)
                w = round(im.width * RH / im.height)
                bg.paste(im.resize((w, RH), Image.LANCZOS), ((RW - w) // 2, 0))
                return pygame.image.frombytes(bg.tobytes(), bg.size, "RGB").convert()
        return None

    def _load_title_gif(self):
        """動く表紙（assets/title_bg.gif）。あれば、静止画の表紙のかわりに使う。無い・読めないときは None。
        GIF は画面の高さいっぱいに出し、左右のあいたところは、最初のコマをぼかして埋める。"""
        p = K.BASE / "assets" / "title_bg.gif"
        if not p.exists():
            return None
        try:
            src = Image.open(p)
            RW, RH = self.screen.surf.get_size()
            sc = min(RW / src.width, RH / src.height)                 # 画面に入るいちばん大きい大きさ
            n = getattr(src, "n_frames", 1)
            budget = 600 * 1024 * 1024                                # メモリを使いすぎないように（全コマで約600MBまで）
            store = min(1.0, (budget / max(1, n * src.width * src.height * 4 * sc * sc)) ** 0.5)
            fw, fh = max(1, round(src.width * sc * store)), max(1, round(src.height * sc * store))
            frames, durs, first = [], [], None
            for fr in ImageSequence.Iterator(src):
                im = fr.convert("RGBA")
                first = first or im.copy()
                im = im.resize((fw, fh), Image.LANCZOS)
                frames.append(pygame.image.frombytes(im.tobytes(), im.size, "RGBA").convert_alpha())
                durs.append(max(20, int(fr.info.get("duration", 100) or 100)))
            bg = ImageOps.fit(first.convert("RGB"), (RW, RH)).filter(ImageFilter.GaussianBlur(28 * self.k))
            bg = Image.blend(bg, Image.new("RGB", (RW, RH), BG), 0.25)
            tw, th = round(src.width * sc), round(src.height * sc)
            return {"bg": pygame.image.frombytes(bg.tobytes(), bg.size, "RGB").convert(), "frames": frames,
                    "durs": durs, "total": sum(durs), "size": (tw, th), "pos": ((RW - tw) // 2, (RH - th) // 2)}
        except Exception:
            return None

    def _title_sample(self):
        """トップ画像が無いときだけ使う、見本のキャラ"""
        try:
            return self._surf(PS.compose(2, 25)[0], 380)
        except Exception:
            return None

    # ---------- 状態 ----------
    def _set_fullscreen(self, on):
        """フルスクリーンの入り切り（F11 / ESC）。画面の中身や進行はそのまま。"""
        if bool(on) == self.fullscreen:
            return
        try:
            self._setup_display(on)
        except Exception:
            pass

    def reset(self, reason="放置"):
        if SW.current is not None:                             # 1人分の時間を記録しておわる（画面には出ない）
            SW.finish(reason, getattr(self, "state", None))
        self.admin_tab, self.pin_buf, self.pin_msg, self.msg, self.confirm = "quiz", "", "", "", None
        self.month = self.day = None
        self.go("title")

    def go(self, state):
        self.state, self.t = state, 0.0
        self.last_input = time.time()

    # ---------- 描画ヘルパー ----------
    def font(self, size):
        if size not in self._fonts: self._fonts[size] = gfx.LFont(self.font_path, size, self.k)
        return self._fonts[size]

    def text(self, s, size, color=TEXT, center=None, topleft=None, alpha=255, max_w=None):
        if max_w:                                                      # 入りきらないときは、文字を小さくする
            while size > 18 and self.font(size).size(s)[0] > max_w: size -= 2
        surf = self.font(size).render(s, True, color)
        if alpha < 255: surf.set_alpha(alpha)
        k = self.screen.k
        r = surf.get_rect()
        if center: r.center = (round(center[0] * k), round(center[1] * k))
        if topleft: r.topleft = (round(topleft[0] * k), round(topleft[1] * k))
        self.screen.surf.blit(surf, r)
        return pygame.Rect(r.x / k, r.y / k, r.w / k, r.h / k)

    def button(self, rect, label, fill=PINK, size=40, enabled=True, bid=None, fg=WHITE, lift=0):
        rect = pygame.Rect(rect).move(0, -lift); bid = bid if bid is not None else label
        hover = enabled and rect.collidepoint(self._to_layout(pygame.mouse.get_pos()))
        col = (190, 175, 182) if not enabled else tuple(min(255, c + 25) for c in fill) if hover else fill
        gfx.rect(self.screen, tuple(max(0, c - 70) for c in col), rect.move(0, 6), border_radius=18)
        gfx.rect(self.screen, col, rect, border_radius=18)
        self.text(label, size, fg, center=rect.center, max_w=rect.width - 16)
        self.buttons.append((rect, bid, enabled))

    def _surf(self, pil, size):
        px = max(1, round(size * self.k))                    # 本当の細かさで作る
        pil = pil.convert("RGBA").resize((px, px), Image.LANCZOS)
        return pygame.image.frombytes(pil.tobytes(), pil.size, "RGBA").convert_alpha()

    def title_bar(self, s):
        self.text(s, 64, TEXT, center=(W // 2, 70), max_w=W - 360)

    def back(self, to):
        self.button((20, 20, 150, 56), "もどる", (170, 140, 155), 28, bid=("back", to))

    def card(self, x, y, surf, pad=20):
        """白いカードの上に、シールをのせる"""
        w, h = surf.get_width() / self.k + pad * 2, surf.get_height() / self.k + pad * 2
        gfx.rect(self.screen, (240, 190, 212), (x, y + 8, w, h), border_radius=26)
        gfx.rect(self.screen, WHITE, (x, y, w, h), border_radius=26)
        self.screen.blit(surf, (x + pad, y + pad))

    def gear(self, cx, cy, r, ang, col):
        """くるくる回る歯車"""
        n = 32
        pts = [(cx + (r if j % 4 in (1, 2) else r * 0.76) * math.cos(ang + j * math.tau / n),
                cy + (r if j % 4 in (1, 2) else r * 0.76) * math.sin(ang + j * math.tau / n)) for j in range(n)]
        gfx.polygon(self.screen, col, pts)
        gfx.circle(self.screen, WHITE, (cx, cy), r * 0.3)

    def sparkle(self, cx, cy, s, col=(255, 230, 120)):
        gfx.polygon(self.screen, col, [(cx, cy - s), (cx + s * 0.3, cy), (cx, cy + s), (cx - s * 0.3, cy)])
        gfx.polygon(self.screen, col, [(cx - s, cy), (cx, cy - s * 0.3), (cx + s, cy), (cx, cy + s * 0.3)])

    # ---------- フレーム ----------
    def step(self, dt):
        self.t += dt
        self.real.fill(BG)
        self.buttons = []
        getattr(self, "draw_" + self.state)()
        if self.cursor_soft and pygame.mouse.get_focused():
            surf, hot = self.cursor_soft
            mx, my = pygame.mouse.get_pos()
            self.real.blit(surf, (mx - hot[0], my - hot[1]))
        pygame.display.flip()
        if (self.state not in ("title", "making", "printing") and not self.state.startswith("admin")
                and time.time() - self.last_input > K.SETTINGS.get("idle_sec", 60)):
            self.reset("放置")   # 「おわり」を押し忘れても、しばらくしたら自動ではじめに戻る

    def click(self, bid):   # クリック処理（テストからも使う）
        for rect, b, en in self.buttons:
            if b == bid and en: self.on_click(b); return True
        return False

    def on_click(self, b):
        self.last_input = time.time()
        if isinstance(b, tuple) and b[0] == "back":
            SW.back()
            if b[1] == "title": SW.finish("もどる", self.state)
            self.go(b[1]); return
        getattr(self, "click_" + self.state)(b)

    def handle(self, ev):
        if ev.type == pygame.QUIT: return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_q and ev.mod & pygame.KMOD_CTRL: return False
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_F11:                                   # F11 ＝ フルスクリーンの入り切り
                self._set_fullscreen(not self.fullscreen); return True
            if ev.key == pygame.K_ESCAPE:                                # ESC ＝ フルスクリーンを解除（アプリは終了しない）
                self._set_fullscreen(False); return True
            if ev.key == pygame.K_F10 and not self.state.startswith("admin"):
                self.pin_buf, self.pin_msg = "", ""                      # F10 ＝ 管理者モード（いつでも入れる）
                self._paused = (self.state, self.t, time.time())          # 子どものとちゅうなら、戻ったときに続きから
                self.go("admin_pin")
            elif self.state == "admin_pin":
                if ev.unicode.isdigit() and len(self.pin_buf) < 8: self.pin_buf += ev.unicode; self.pin_msg = ""
                elif ev.key == pygame.K_BACKSPACE: self.pin_buf = self.pin_buf[:-1]
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER): self._check_pin()
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.last_input = time.time()
            for rect, b, en in self.buttons:
                if en and rect.collidepoint(self._to_layout(ev.pos)): self.on_click(b); break
        return True

    # ---------- 1. はじめる ----------
    def draw_title(self):
        lift = abs(math.sin(self.t * 2.5)) * 6
        a = self.title_anim
        if a:                                                             # 動く表紙（GIF）
            self.screen.surf.blit(a["bg"], (0, 0))
            ms, i = (self.t * 1000) % a["total"], 0
            while i < len(a["durs"]) - 1 and ms >= a["durs"][i]:
                ms -= a["durs"][i]; i += 1
            fr = a["frames"][i]
            if fr.get_size() != a["size"]:
                fr = pygame.transform.smoothscale(fr, a["size"])
            self.screen.surf.blit(fr, a["pos"])
            self.button((W // 2 - 170, 608, 340, 84), "はじめる！", PINK, 52, bid="start", lift=lift)
            return
        if self.title_bg is not None:
            self.screen.blit(self.title_bg, (0, 0))
            self.button((W // 2 - 170, 608, 340, 84), "はじめる！", PINK, 52, bid="start", lift=lift)
            return
        if self.sample is not None:
            self.screen.blit(self.sample, (W // 2 - 190, 140 - abs(math.sin(self.t * 3)) * 24))
        self.text("ステッカー こうじょう", 84, PINK, center=(W // 2, 80))
        self.text(f"きみの たんじょうびで {PS.CHAR_NAME}シールを つくろう！", 34, TEXT, center=(W // 2, 560))
        self.button((W // 2 - 180, 600, 360, 90), "はじめる！", PINK, 52, bid="start", lift=lift)

    def click_title(self, b): SW.start(); self.go("month")

    # ---------- 2. なんがつ ----------
    def draw_month(self):
        self.back("title"); self.title_bar("なんがつ うまれ？")
        for i in range(12):
            x, y = 100 + (i % 6) * 190, 220 + (i // 6) * 190
            self.button((x, y, 170, 150), f"{i + 1}がつ", PINK2 if i % 2 else PINK, 48, bid=i + 1)

    def click_month(self, b): self.month = b; SW.mark("month"); self.go("day")

    # ---------- 3. なんにち（カレンダーのように7列） ----------
    def draw_day(self):
        self.back("month"); self.title_bar(f"{self.month}がつ なんにち？")
        bw, bh, gap = 140, 96, 16
        x0 = (W - (7 * bw + 6 * gap)) // 2
        for i in range(DAYS[self.month - 1]):
            x, y = x0 + (i % 7) * (bw + gap), 150 + (i // 7) * (bh + 14)
            self.button((x, y, bw, bh), f"{i + 1}", PINK2 if (i // 7) % 2 else PINK, 46, bid=i + 1)

    def click_day(self, b):
        self.day = b
        try:
            self.art, self.info = PS.compose(self.month, self.day)
            self.message = PS.pick_message(self.message, self.info.get("pose"))
            SW.mark("day")
            SW.note(pose=self.info.get("pose"), heart=self.info.get("heart"), mode=self.info.get("mode"), message=self.message)
            self.sticker = PS.make_sticker(self.art, self.message)
            self.sticker_big = self._surf(self.sticker, 420)
            self.sticker_small = self._surf(self.sticker, 130)
            self.go("making")
        except Exception as e:
            self.error_text = f"{type(e).__name__}: {e}"
            self.go("error")

    # ---------- 4. つくっている ----------
    def draw_making(self):
        cx, cy = W // 2, 400
        gfx.rect(self.screen, (200, 80, 130), (cx - 260, cy - 140 + 8, 520, 300), border_radius=36)
        gfx.rect(self.screen, PINK2, (cx - 260, cy - 140, 520, 300), border_radius=36)
        self.gear(cx - 170, cy - 150, 62, self.t * 3, PINK)
        self.gear(cx + 170, cy - 150, 62, -self.t * 3, PINK)
        for i in range(3):                                         # けむり
            ph = (self.t * 0.9 + i / 3) % 1
            gfx.circle(self.screen, WHITE, (cx + 10 * math.sin(ph * 6), cy - 200 - ph * 110), 16 + ph * 22)
        gfx.rect(self.screen, WHITE, (cx - 150, cy - 80, 300, 180), border_radius=24)
        shake = math.sin(self.t * 30) * 6
        self.text("？", 130, PINK, center=(cx + shake, cy + 10))
        for i in range(4):                                         # ランプ
            on = int(self.t * 6 + i) % 4 == 0
            gfx.circle(self.screen, (255, 230, 90) if on else WHITE, (cx - 120 + i * 80, cy + 130), 14)
        self.text(f"{PS.CHAR_NAME}を つくっているよ" + "." * (int(self.t * 3) % 4), 56, TEXT, center=(W // 2, 90))
        if self.t > MAKING_SEC:
            SND.play()                                     # 「できたよ！」の画面に変わる瞬間に、1回だけ鳴らす
            SW.mark("result")
            self.go("result")

    # ---------- 5. できたよ ----------
    def draw_result(self):
        self.back("day")
        head = (f"{self.month}がつ{self.day}にち うまれの きみは この{PS.CHAR_NAME}！" if self.info.get("mode") != "random"
                else f"きみの {PS.CHAR_NAME}が できたよ！")
        self.text(head, 50, TEXT,
                  center=(W // 2 + 60, 70), max_w=W - 260)
        pop = min(1, self.t / 0.4); size = int(420 * (0.7 + 0.3 * pop))
        s = self.sticker_big if size == 420 else pygame.transform.smoothscale(self.sticker_big, (round(size * self.k),) * 2)
        self.card(70 + (420 - size) // 2, 140 + (420 - size) // 2, s)
        x = 600
        if self.t > 0.5:
            self.text("きみへの メッセージ", 30, (170, 110, 140), topleft=(x + 20, 190))
            gfx.rect(self.screen, WHITE, (x, 235, 620, 150), border_radius=30)
            self.text(self.message, 64, PINK, center=(x + 310, 310), max_w=580)
        if self.t > 1.0:
            lift = abs(math.sin(self.t * 3)) * 8
            self.button((x, 450, 620, 130), "いんさつ する！", PINK, 64, bid="print", lift=lift)

    def click_result(self, b):
        if b != "print": return
        try:
            SW.mark("print")
            self.number, path = PS.save_sticker(self.sticker)
            SW.note(number=self.number)
            PS.send_to_printer(path)
            K.log_sticker(self.number, 0, self.info.get("pose", ""), self.info.get("acc"), "pinkshirt")   # 誕生日は記録しない
        except Exception:
            pass
        self.qs = []
        if K.SETTINGS.get("quiz_on", True):
            try:                                                        # quiz.csv はその都度読む（エクセルで直したら、次の子から反映）
                self.qs = Q.pick(Q.load(), int(K.SETTINGS.get("quiz_a", 2)), int(K.SETTINGS.get("quiz_b", 1)))
            except Exception:
                self.qs = []
        self.qi, self.q_choice, self.q_t, self.q_word = 0, None, 0.0, ""
        self.go("printing")

    # ---------- 6. いんさつ中（工場アニメ） ----------
    def draw_printing(self):
        total = float(K.SETTINGS.get("print_sec", 90))
        if not self.qs:                                                   # クイズなし：工場を大きく
            self._factory(total)
        else:                                                             # クイズあり：工場は左上に小さく
            real, self.screen = self.screen, self._fac
            self._fac.fill(BG)
            self._factory(total)
            self.screen = real
            mw, mh = 400, 225
            gfx.rect(self.screen, (240, 190, 212), (16, 22, mw + 16, mh + 16), border_radius=20)
            gfx.rect(self.screen, WHITE, (16, 16, mw + 16, mh + 16), border_radius=20)
            self.screen.blit(pygame.transform.smoothscale(self._fac.surf, (round(mw * self.k), round(mh * self.k))), (24, 24))
            self._quiz()
        quiz_done = not self.qs or self.qi >= len(self.qs)
        if self.t >= total and (quiz_done or time.time() - self.last_input > 20):
            SW.mark("printdone")
            self.go("done")                                               # クイズのとちゅうなら、答えおわるまで待つ（20秒さわらなければ進む）

    def _factory(self, total):
        per = total / len(PRINT_STAGES)
        p = min(self.t / total, 0.9999)
        stage = int(p * len(PRINT_STAGES))
        frac = (self.t - stage * per) / per

        self.text(PRINT_STAGES[stage] + ("." * (int(self.t * 2) % 4) if stage < 3 else ""), 52, TEXT, center=(W // 2, 80))

        xs = [230, 500, 770, 1040]
        belt_y = 500
        gfx.rect(self.screen, (150, 110, 130), (110, belt_y, 1060, 36), border_radius=18)   # ベルトコンベア
        off = (self.t * 60) % 40
        for i in range(28):
            x = 120 + i * 40 + off
            if 120 < x < 1150: gfx.line(self.screen, (190, 150, 170), (x, belt_y + 6), (x + 14, belt_y + 30), 4)
        for i, cx in enumerate(xs):                                       # 4つの機械
            now = i == stage
            col = PINK if now else (PINK2 if i < stage else PALE)
            bounce = abs(math.sin(self.t * 6)) * 6 if now else 0
            gfx.rect(self.screen, col, (cx - 110, 180 - bounce, 220, 150), border_radius=24)
            gfx.rect(self.screen, col, (cx - 30, 330 - bounce, 60, 18))               # ノズル
            self.gear(cx + 80, 180 - bounce, 30, self.t * 4 if now else 0, WHITE if now else col)
            self.text(STATION_LABEL[i], 34, WHITE if i <= stage else (210, 150, 175), center=(cx, 245 - bounce), max_w=190)
            if i < stage: self.text("できた", 24, WHITE, center=(cx, 295))

        if stage < 3 and frac > 0.85:                                     # つぎの機械へ移動
            m = (frac - 0.85) / 0.15; m = m * m * (3 - 2 * m)
            sx = xs[stage] + (xs[stage + 1] - xs[stage]) * m
        else:
            sx = xs[stage]
        sy = belt_y - 135 + math.sin(self.t * 4) * 3
        self.screen.blit(self.sticker_small, (sx - 65, sy))
        if stage == 0:                                                    # いろのしずく
            for i in range(5):
                ph = (self.t * 1.5 + i / 5) % 1
                gfx.circle(self.screen, [PINK, (255, 200, 80), (120, 190, 255), (140, 210, 140), PINK2][i],
                                   (sx - 30 + i * 15, 352 + ph * 16), 6)
        elif stage == 1:                                                  # ハート
            for i in range(3):
                ph = (self.t * 0.8 + i / 3) % 1
                self.text("♥", 30, PINK, center=(sx - 50 + i * 50, sy - ph * 60), alpha=int(255 * (1 - ph)))
        elif stage == 2:                                                  # キラキラ
            for i in range(6):
                a = self.t * 2 + i * math.tau / 6
                self.sparkle(sx + 90 * math.cos(a), sy + 65 + 80 * math.sin(a), 8 + 6 * abs(math.sin(self.t * 4 + i)))
        else:                                                             # でぐち：やじるし
            if int(self.t * 3) % 2 == 0:
                self.text("▼", 40, PINK, center=(sx, 565))

        bx, by, bw, bh = 140, 600, 1000, 40                               # 進み具合のバー
        gfx.rect(self.screen, WHITE, (bx, by, bw, bh), border_radius=22)
        gfx.rect(self.screen, PINK, (bx, by, max(bh, int(bw * p)), bh), border_radius=22)
        self.sparkle(bx + max(bh, int(bw * p)) - 22, by + bh // 2, 16 + 4 * math.sin(self.t * 8), WHITE)
        self.text("プリンターから シールが でてくるのを みててね！", 30, TEXT, center=(W // 2, 672))
        if self.t >= total:
            gfx.rect(self.screen, PINK, (W // 2 - 330, 230, 660, 200), border_radius=40)
            self.text("できたよ！", 110, WHITE, center=(W // 2, 330))

    # ---------- クイズ（いんさつ中） ----------
    def _wrapped(self, text, size, color, x, y, max_w, max_lines=3, line_gap=1.25, center_x=None):
        while True:
            lines = Q.wrap(self.font(size), text, max_w)
            if len(lines) <= max_lines or size <= 22: break
            size -= 4
        for i, ln in enumerate(lines):
            if center_x is not None:
                self.text(ln, size, color, center=(center_x, y + i * size * line_gap + size // 2))
            else:
                self.text(ln, size, color, topleft=(x, y + i * size * line_gap))
        return len(lines) * size * line_gap

    def _quiz(self):
        x0 = 456
        if self.qi >= len(self.qs):                                       # ぜんぶ答えた
            self.text("ぜんぶ こたえたね！", 60, PINK, center=(x0 + 400, 100))
            self.text("ありがとう！", 44, TEXT, center=(x0 + 400, 175))
            gfx.rect(self.screen, WHITE, (60, 300, 1160, 300), border_radius=36)
            for i in range(6):
                a = self.t * 1.5 + i * math.tau / 6
                self.sparkle(640 + 470 * math.cos(a), 450 + 110 * math.sin(a), 12 + 6 * abs(math.sin(self.t * 3 + i)))
            self.text("シールが できるまで、", 50, TEXT, center=(640, 410))
            self.text("ひだりうえの こうじょうを みててね", 50, TEXT, center=(640, 490))
            return
        q = self.qs[self.qi]
        tag = "まめちしき" if q["b"] else "こんなとき どうする？"
        self.text(f"もんだい {self.qi + 1} / {len(self.qs)}　{tag}", 28, (190, 110, 150), topleft=(x0, 30))
        self._wrapped(q["q"], 50, TEXT, x0, 80, W - x0 - 30, max_lines=3)
        cols = [PINK, (100, 145, 215)]
        if self.q_choice is None:                                         # こたえを えらぶ
            for k, (label, mark) in enumerate(q["choices"]):
                r = pygame.Rect(40 + k * 610, 290, 590, 380)
                lift = 0                                         # クイズのボタンはゆらさない
                self.button(r, "", cols[k], 40, bid=("ans", k), lift=lift)
                r = r.move(0, -lift)
                has = bool(mark.strip())
                if has:
                    gfx.rect(self.screen, WHITE, (r.centerx - 95, r.y + 24, 190, 190), border_radius=30)
                    Q.draw_mark(self.screen, mark, (r.centerx - 80, r.y + 39, 160, 160), self.font)
                self._wrapped(label, 46 if has else 60, WHITE, 0, r.y + (236 if has else 120), r.width - 40,
                              max_lines=2 if has else 3, center_x=r.centerx)
            return
        k = self.q_choice                                                 # こたえた あと
        label, mark = q["choices"][k]
        gfx.rect(self.screen, WHITE, (40, 290, 1200, 380), border_radius=36)
        if mark.strip():
            Q.draw_mark(self.screen, mark, (90, 360, 220, 220), self.font)
        self.text(self.q_word, 80, PINK, topleft=(360, 320))
        y = 430
        if q["b"]:
            y += self._wrapped(f"こたえは「{q['choices'][q['ans']][0]}」", 44, TEXT, 360, y, 840, max_lines=1)
        else:
            y += self._wrapped(f"「{label}」", 44, TEXT, 360, y, 840, max_lines=1)
        if q["note"]:
            self._wrapped(q["note"], 34, (150, 90, 120), 360, y + 10, 840, max_lines=3)
        wait = 8.0 if (q["b"] or q["note"]) else 3.5
        if self.t - self.q_t > 1.2:
            self.button((1000, 590, 220, 66), "つぎへ ▶", PINK, 34, bid="next")
        if self.t - self.q_t > wait:
            self._next_q()

    def _next_q(self):
        self.qi += 1
        self.q_choice = None
        if self.qs and self.qi >= len(self.qs):
            SW.mark("quizdone")

    def click_printing(self, b):
        if not self.qs or self.qi >= len(self.qs): return
        q = self.qs[self.qi]
        if isinstance(b, tuple) and b[0] == "ans" and self.q_choice is None:
            self.q_choice, self.q_t = b[1], self.t
            if q["b"]:
                self.q_word = "せいかい！" if b[1] == q["ans"] else "おしい！"
                SW.quiz(f"まめちしき：{q['choices'][b[1]][0]}（{'○' if b[1] == q['ans'] else '×'}）")
            else:
                self.q_word = random.choice(Q.A_WORDS)
                SW.quiz(f"どうする：{q['choices'][b[1]][0]}")
        elif b == "next":
            self._next_q()

    # ---------- 7. うけとってね ----------
    def draw_done(self):
        for i in range(40):                                               # かみふぶき
            ph = (self.t * (0.25 + (i % 5) * 0.04) + i * 0.137) % 1
            x = (i * 97) % W + 20 * math.sin(self.t * 2 + i)
            col = [PINK, PINK2, (255, 220, 90), (130, 200, 255), WHITE][i % 5]
            gfx.rect(self.screen, col, (x, ph * H - 20, 12, 18), border_radius=3)
        self.text("できた！ うけとってね！", 76, PINK, center=(W // 2, 80))
        self.card(90, 150, self.sticker_big)
        self.text("プリンターから", 40, TEXT, center=(900, 240))
        self.text("シールを とってね", 40, TEXT, center=(900, 295))
        self.text("きてくれて ありがとう！", 36, (170, 110, 140), center=(900, 390))
        self.button((700, 480, 400, 110), "おわり", PINK, 56, bid="end")

    def click_done(self, b): self.reset("おわり")

    # ---------- うまくいかなかったとき ----------
    def draw_error(self):
        self.text("ごめんね、うまく いかなかったよ", 52, TEXT, center=(W // 2, 260))
        self.text("スタッフさんを よんでね", 44, PINK, center=(W // 2, 340))
        self.text(getattr(self, "error_text", ""), 20, (160, 130, 140), center=(W // 2, 420), max_w=W - 80)
        self.button((W // 2 - 170, 520, 340, 90), "はじめに もどる", PINK, 40, bid="end")

    def click_error(self, b): self.reset("エラー")

    # ---------- かんりしゃモード（F10 → あんしょうばんごう → せってい） ----------
    ADMIN_TABS = [("クイズ", "quiz"), ("ビーバー", "acc"), ("シール・その他", "sticker"), ("集計・出力", "tools")]
    GRAY, GREEN, RED, BLUE = (170, 150, 160), (90, 170, 110), (200, 110, 110), (110, 150, 200)

    def _save(self):
        K.apply_settings()
        if not K.save_settings():
            self.msg = "保存できませんでした（フォルダに書き込めません）"

    def _check_pin(self):
        if self.pin_buf == str(K.SETTINGS.get("pin", "1234")):
            self.admin_tab, self.msg, self.confirm = "quiz", "", None
            Q.load()
            self.go("admin")
        else:
            self.pin_msg, self.pin_buf = "番号が違います", ""

    def _leave_admin(self):
        """管理者モードを出る。子どものとちゅうだったら、その画面の続きにもどる（印刷中・つくっている中は、時間も進めておく）"""
        state, t, t0 = getattr(self, "_paused", None) or ("title", 0.0, time.time())
        self._paused = None
        if state == "title" or state.startswith("admin"):
            self.reset(); return
        self.state = state
        self.t = t + (time.time() - t0 if state in ("making", "printing") else 0)
        self.last_input = time.time()

    def draw_admin_pin(self):
        self.button((20, 20, 150, 56), "もどる", (170, 140, 155), 28, bid="pin_back")
        self.text("管理者モード", 64, BROWN, center=(W // 2, 90))
        self.text("暗証番号を入力してください", 34, BROWN, center=(W // 2, 165))
        self.text("●" * len(self.pin_buf) if self.pin_buf else "　", 60, ORANGE, center=(W // 2, 245))
        if self.pin_msg: self.text(self.pin_msg, 30, (200, 60, 60), center=(W // 2, 305))
        keys = [(d, ("pin", d)) for d in "123456789"] + [("消す", "pin_del"), ("0", ("pin", "0")), ("OK", "pin_ok")]
        for i, (lab, bid) in enumerate(keys):
            self.button((W // 2 - 235 + (i % 3) * 160, 340 + (i // 3) * 84, 150, 74), lab,
                        PINK if bid == "pin_ok" else (130, 160, 200), 38, bid=bid)

    def click_admin_pin(self, b):
        if isinstance(b, tuple) and len(self.pin_buf) < 8: self.pin_buf += b[1]; self.pin_msg = ""
        elif b == "pin_del": self.pin_buf = self.pin_buf[:-1]
        elif b == "pin_ok": self._check_pin()
        elif b == "pin_back": self._leave_admin()

    def draw_admin(self):
        self.text("管理者モード", 40, BROWN, topleft=(30, 14))
        self.button((W - 250, 12, 220, 52), "戻る", (150, 130, 140), 30, bid="admin_exit")
        for i, (lab, key) in enumerate(self.ADMIN_TABS):
            self.button((30 + i * 205, 76, 198, 56), lab, ORANGE if self.admin_tab == key else self.GRAY, 26, bid=("tab", key))
        getattr(self, "admin_" + self.admin_tab)()
        if self.msg: self.text(self.msg, 26, (50, 120, 50), topleft=(40, 680))

    def _stepper(self, y, label, value, key, deltas, color=BROWN):
        self.text(label, 34, color, topleft=(50, y + 8))
        self.text(value, 34, ORANGE, topleft=(360, y + 8))
        for i, d in enumerate(deltas):
            self.button((690 + i * 128, y, 118, 54), f"+{d}" if d > 0 else str(d), self.BLUE if d > 0 else self.RED, 28, bid=("adj", key, d))

    def _choice(self, x, y, w, label, on, bid, size=28):
        self.button((x, y, w, 64), label, ORANGE if on else self.GRAY, size, bid=bid)

    def admin_quiz(self):
        S, info = K.SETTINGS, Q.LOAD_INFO
        self.text(f"問題（quiz.csv）：どうする {info['a']}問 ／ まめちしき {info['b']}問", 30, PINK, topleft=(50, 150))
        for i, e in enumerate(info["errors"][:3]):
            self.text("⚠ " + e, 22, (200, 60, 60), topleft=(50, 192 + i * 28))
        on = bool(S.get("quiz_on", True))
        self.text("印刷中にクイズを出す", 28, BROWN, topleft=(50, 285))
        self._choice(400, 272, 170, "出す", on, ("quizon", True))
        self._choice(580, 272, 170, "出さない", not on, ("quizon", False))
        self._stepper(355, "どうする の数", f"{int(S.get('quiz_a', 2))} 問", ("qa",), (-1, 1))
        self._stepper(425, "まめちしき の数", f"{int(S.get('quiz_b', 1))} 問", ("qb",), (-1, 1))
        self.button((50, 505, 360, 64), "エクセルで開く", self.BLUE, 28, bid="q_open")
        self.button((430, 505, 300, 64), "読みなおす", self.BLUE, 28, bid="q_reload")
        lab = "もう一度押すと戻します" if self.confirm == "q_reset" else "最初の30問に戻す"
        self.button((750, 505, 380, 64), lab, self.RED if self.confirm == "q_reset" else self.GRAY, 26, bid="q_reset")
        self.text("エクセルで直したら、上書き保存するだけでOK（次の子から反映されます）", 22, BROWN, topleft=(50, 590))
        self.text("「つかう」の列を × にすると、その問題は出なくなります", 22, BROWN, topleft=(50, 622))

    def admin_acc(self):
        S = K.SETTINGS
        self.text(f"ポーズ {len(PS.all_poses())}こ（assets\\beaver）× ハート {len(PS.HEARTS)}種類 ＝ {PS.count_patterns()}通り", 30, PINK, topleft=(50, 150))
        self.text("ビーバーの決め方", 28, BROWN, topleft=(50, 205))
        mode = S.get("pick_mode", "birthday")
        self._choice(40, 245, 600, "誕生日で決める（同じ誕生日なら同じ）", mode == "birthday", ("pickmode", "birthday"), 26)
        self._choice(660, 245, 580, "毎回ランダム", mode == "random", ("pickmode", "random"), 26)
        self.text("毎回ランダムのときも、誕生日の画面は出ます（できたよ画面の文が「きみの ビーバーが できたよ！」になります）", 21, BROWN, topleft=(50, 325))
        self._stepper(390, "印刷の待ち時間", f"{int(S.get('print_sec', 90))} 秒", ("psec",), (-10, -5, 5, 10))
        self._stepper(460, "放置で戻る時間", f"{S['idle_sec']} 秒", ("idle",), (-30, -10, 10, 30))
        on = bool(S.get("sound_on", True))
        self.text("できたよの音", 34, BROWN, topleft=(50, 543))
        self._choice(360, 530, 150, "鳴らす", on, ("sndon", True))
        self._choice(520, 530, 150, "鳴らさない", not on, ("sndon", False), 24)
        self.button((690, 530, 246, 64), "ためしに鳴らす", self.BLUE, 26, bid="snd_test")
        self._stepper(605, "音の大きさ", f"{int(S.get('sound_vol', 50))}", ("svol",), (-10, 10))

    def admin_sticker(self):
        S = K.SETTINGS
        self.text("※ シールのデザイン（ハートの背景・文字の色）は pinkshirt.py で決まります", 24, (200, 60, 60), topleft=(50, 150))
        self._stepper(195, "安全余白", f"{S['safe_mm']:.1f} mm", ("safe",), (-1, -0.5, 0.5, 1))
        self.text("安全余白：ビーバーと文字を、シールの端からこの距離より内側に置きます（印刷で端が欠けても消えないように）", 21, BROWN, topleft=(50, 262))
        self.text(f"シール：{K.STICKER_MM}mm角・{K.DPI}dpi（{K.PX}×{K.PX} ピクセル）。VC-500W の50mmロールに合わせて決めてあります", 21, BROWN, topleft=(50, 294))
        self.button((50, 335, 480, 56), "印刷テスト画像を作る（3枚）", self.BLUE, 26, bid="ptest")
        self.text("output\\print_test に保存", 21, BROWN, topleft=(550, 351))
        self.text("その他", 28, BROWN, topleft=(50, 425))
        self.text("暗証番号は settings.json の pin を書き換えて変更できます（初期値 1234 のままなら変更してください）", 21, BROWN, topleft=(50, 465))
        self.text(f"設定ファイル：{K.SETTINGS_FILE}", 20, BROWN, topleft=(50, 495))
        lab = "もう一度押すと初期化します" if self.confirm == "reset_all" else "設定をすべて初期化"
        self.button((50, 530, 460, 56), lab, self.RED if self.confirm == "reset_all" else self.GRAY, 26, bid="reset_all")
        self.text("キー操作：F11 フルスクリーンの入り切り ／ ESC フルスクリーン解除（終了はしません）", 20, BROWN, topleft=(50, 605))
        self.text("　　　　　F10 管理者モード（いつでも。戻ると続きから） ／ Ctrl＋Q 終了", 20, BROWN, topleft=(50, 633))

    def admin_tools(self):
        st = K.stats()
        self.text(f"作成したシール：{st['total']} 枚", 36, BROWN, topleft=(50, 150))
        sm = getattr(self, "_sw_summary", None) or SW.summary()
        f = lambda v: "—" if v is None else f"{v} 秒"
        self.text(f"時間の記録：{sm['total']}人（最後までいった {sm['done']}人／とちゅうでやめた {sm['quit']}人）", 26, BROWN, topleft=(50, 205))
        self.text(f"平均　できたよまで {f(sm['avg_select'])}　いんさつを押すまで {f(sm['avg_print'])}　いんさつ終わりまで {f(sm['avg_total'])}",
                  24, PINK, topleft=(50, 242))
        if SW.pending_count():
            self.text(f"⚠ timing.csv をエクセルで開いていると書きこめません（{SW.pending_count()}人分 待っています）。閉じてください",
                      22, (200, 60, 60), topleft=(50, 276))
        self.button((50, 310, 330, 64), "出力フォルダを開く", self.BLUE, 26, bid="open")
        self.button((395, 310, 330, 64), "時間の記録を開く", self.BLUE, 26, bid="sw_open")
        lab = "もう一度押すとリセット" if self.confirm == "reset_nums" else "番号を1番にリセット"
        self.button((740, 310, 330, 64), lab, self.RED if self.confirm == "reset_nums" else self.GRAY, 26, bid="reset_nums")
        for i, t in enumerate(["シールの画像は output フォルダに、番号つきで保存されます",
                               "時間の記録（timing.csv）：1人1行。はじめるを押してからの秒数。エクセル・スプレッドシートで開けます",
                               "　※ イベント中は timing.csv をエクセルで開きっぱなしにしないでください（終わってから開く）",
                               "リセット：現在のシールと記録を output\\backup_日時 へ移し、番号を1番に戻します",
                               "記録（log.csv・timing.csv）には 誕生日・名前は入りません。"]):
            self.text(t, 21, BROWN, topleft=(50, 400 + i * 36))

    def click_admin(self, b):
        S = K.SETTINGS
        if b not in ("reset_all", "reset_nums", "q_reset"): self.confirm = None
        if b == "admin_exit": self._leave_admin(); return
        if isinstance(b, tuple):
            k = b[0]
            if k == "tab":
                self.admin_tab, self.msg = b[1], ""
                if b[1] == "quiz": Q.load()
                if b[1] == "tools": SW.flush(); self._sw_summary = SW.summary()
                return
            if k == "adj":
                key, d = b[1], b[2]
                if key[0] == "idle": S["idle_sec"] = max(10, min(600, int(S["idle_sec"]) + d))
                elif key[0] == "qa": S["quiz_a"] = max(0, min(5, int(S.get("quiz_a", 2)) + d))
                elif key[0] == "qb": S["quiz_b"] = max(0, min(3, int(S.get("quiz_b", 1)) + d))
                elif key[0] == "svol": S["sound_vol"] = max(0, min(100, int(S.get("sound_vol", 50)) + d))
                elif key[0] == "psec": S["print_sec"] = max(10, min(300, int(S.get("print_sec", 90)) + d))
                elif key[0] == "safe": S["safe_mm"] = round(max(0.0, min(8.0, float(S["safe_mm"]) + d)), 1)
            elif k == "quizon": S["quiz_on"] = b[1]
            elif k == "pickmode": S["pick_mode"] = b[1]
            elif k == "sndon": S["sound_on"] = b[1]
            self.msg = ""; self._save(); return
        if b == "open": self._open_folder()
        elif b == "snd_test":
            on = K.SETTINGS.get("sound_on", True); K.SETTINGS["sound_on"] = True
            SND.play(); K.SETTINGS["sound_on"] = on
        elif b == "q_open": self._open_folder(Q.QUIZ_FILE)
        elif b == "sw_open":
            SW.flush()
            if SW.FILE.exists(): self._open_folder(SW.FILE)
            else: self.msg = "まだ記録がありません"
        elif b == "q_reload":
            Q.load(); self.msg = "読みなおしました"
        elif b == "q_reset":
            if self.confirm != "q_reset": self.confirm = "q_reset"; return
            self.confirm = None
            try:
                if Q.QUIZ_FILE.exists():
                    bak = Q.QUIZ_FILE.with_name(f"quiz_backup_{time.strftime('%Y%m%d_%H%M%S')}.csv")
                    Q.QUIZ_FILE.replace(bak)
                    self.msg = f"最初の30問に戻しました（前のファイルは {bak.name}）"
                Q.write_default(); Q.load()
            except Exception as e:
                self.msg = f"戻せませんでした：{e}（エクセルで開いていたら閉じてください）"
        elif b == "ptest":
            try: self.msg = f"{len(K.make_print_tests())}枚作成しました（output\\print_test）"
            except Exception as e: self.msg = f"失敗：{e}"
        elif b == "reset_nums":
            if self.confirm != "reset_nums": self.confirm = "reset_nums"; return
            self.confirm = None; dest = K.reset_numbers()
            self.msg = f"リセットしました（{dest.name} へ移動）" if dest else "移動するシールがありませんでした"
        elif b == "reset_all":
            if self.confirm != "reset_all": self.confirm = "reset_all"; return
            self.confirm = None; K.SETTINGS.clear(); K.SETTINGS.update(K._merge(K.DEFAULT_SETTINGS, {}))
            self.msg = "初期化しました"; self._save()

    def _open_folder(self, target=None):
        try:
            if target is None:
                K.OUTPUT.mkdir(exist_ok=True); target = K.OUTPUT
            elif not target.exists():
                Q.write_default()
            if sys.platform.startswith("win"): os.startfile(str(target))
            elif sys.platform == "darwin": subprocess.Popen(["open", str(target)])
            else: subprocess.Popen(["xdg-open", str(target)])
            self.msg = "開きました"
        except Exception as e:
            self.msg = f"開けませんでした：{e}"

    def run(self):
        running = True
        while running:
            for ev in pygame.event.get():
                running = self.handle(ev) and running
            self.step(self.clock.tick(60) / 1000)
        pygame.quit()


if __name__ == "__main__":
    if "--selftest" in sys.argv:      # 画面なしの動作確認（素材・フォント）
        art, info = PS.compose(2, 25)
        st = PS.make_sticker(art, PS.pick_message())
        print("OK:", info, st.size, f"組み合わせ {PS.count_patterns()}通り"); sys.exit(0)
    try:
        App(fullscreen="--fullscreen" in sys.argv).run()
    except Exception:
        import traceback
        (K.APP_DIR / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise

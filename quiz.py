"""印刷を待っているあいだのクイズ。
問題は quiz.csv（main.py と同じフォルダ）に入っていて、エクセルで開いて直せます。
quiz.csv が無いときは、最初の30問を書いたファイルを自動で作ります。

quiz.csv の列:
  種類     … どうする（正解なし） / まめちしき（正解あり）
  問題     … 問題の文
  こたえ1, マーク1, こたえ2, マーク2 … ボタンの文字と絵（マークは下の一覧の名前。空なら文字だけ）
  せいかい … まめちしきだけ。1 か 2
  せつめい … 答えたあとに出す文（空でもOK）
  つかう   … × にすると、その問題は出ない
マークの名前: ハート ほし にこにこ ふきだし て め はな ばんそうこう ふたり おとな シャツ ちきゅう
  ・assets/quiz/名前.png があれば、その絵を使う（例: assets/quiz/ハート.png）
  ・どれにも当てはまらない短い文字（例: 2がつ、180）は、その文字を丸の中に出す"""
import csv, math, random
from pathlib import Path
import pygame
import kyuta as K
import gfx

QUIZ_FILE = K.APP_DIR / "quiz.csv"
IMG_DIR = K.BASE / "assets" / "quiz"
HEADER = ["種類", "問題", "こたえ1", "マーク1", "こたえ2", "マーク2", "せいかい", "せつめい", "つかう"]

DEFAULT = [
    # ---- どうする（正解なし・20問） ----
    ["どうする", "ともだちが ひとりで さみしそう。どうする？", "こえを かける", "ふきだし", "そっと そばに いる", "ふたり", "", "", "○"],
    ["どうする", "ともだちが ころんで ないちゃった。どうする？", "だいじょうぶ？と きく", "ハート", "おとなを よぶ", "おとな", "", "", "○"],
    ["どうする", "いやなことを いわれている子が いたら どうする？", "やめようと いう", "て", "おとなに つたえる", "おとな", "", "", "○"],
    ["どうする", "あたらしい子が クラスに きたよ。どうする？", "なまえを きく", "ふきだし", "あそぼうと さそう", "ふたり", "", "", "○"],
    ["どうする", "ともだちの えが じょうずだったら？", "すごいね！と いう", "ほし", "にこっと わらう", "にこにこ", "", "", "○"],
    ["どうする", "ともだちと けんかしちゃった。どうする？", "ごめんねと いう", "ハート", "おちついてから はなす", "にこにこ", "", "", "○"],
    ["どうする", "ともだちが わすれものを して こまっているよ", "かしてあげる", "て", "いっしょに さがす", "め", "", "", "○"],
    ["どうする", "あそびに はいれない子が いたら？", "いっしょに やろうと さそう", "ふたり", "ルールを おしえてあげる", "ふきだし", "", "", "○"],
    ["どうする", "じぶんが いやなことを されたら？", "いやだと いう", "て", "おとなに そうだんする", "おとな", "", "", "○"],
    ["どうする", "ともだちが げんきが ないみたい。どうする？", "どうしたの？と きく", "ふきだし", "となりに すわる", "ふたり", "", "", "○"],
    ["どうする", "ともだちが たすけてくれたら？", "ありがとうと いう", "ハート", "こんどは じぶんが たすける", "ほし", "", "", "○"],
    ["どうする", "みんなと ちがう いろの ふくの子が いたら？", "すてきだねと いう", "シャツ", "いっしょに あそぶ", "ふたり", "", "", "○"],
    ["どうする", "まちがえて わらわれている子が いたら？", "わらわないで おうえんする", "ほし", "だいじょうぶだよと いう", "ふきだし", "", "", "○"],
    ["どうする", "ひとりで ないている 小さい子を みつけたら？", "おとなを よぶ", "おとな", "どうしたの？と やさしく きく", "ハート", "", "", "○"],
    ["どうする", "ともだちが がんばっているよ", "がんばれ！と おうえんする", "ほし", "てつだえることを さがす", "て", "", "", "○"],
    ["どうする", "じゅんばんを まっている子が いたら？", "おさきに どうぞと ゆずる", "にこにこ", "いっしょに ならぶ", "ふたり", "", "", "○"],
    ["どうする", "おもちゃを つかいたい子が いたら？", "かしてあげる", "て", "いっしょに つかう", "ふたり", "", "", "○"],
    ["どうする", "ともだちが「いれて」と いってきたよ", "いいよ！と いう", "にこにこ", "なにして あそぶ？と きく", "ふきだし", "", "", "○"],
    ["どうする", "けがを している ともだちが いたら？", "ばんそうこうを もらいに いく", "ばんそうこう", "せんせいに しらせる", "おとな", "", "", "○"],
    ["どうする", "おうちの人に つたえたいことは？", "きょう あったことを はなす", "ふきだし", "ありがとうと いう", "ハート", "", "", "○"],
    # ---- まめちしき（正解あり・10問） ----
    ["まめちしき", "ピンクシャツデーが はじまった くには？", "カナダ", "ちきゅう", "にほん", "ちきゅう", "1",
     "カナダの がっこうで、ピンクの シャツを きた子が いじめられたのが きっかけだよ。", "○"],
    ["まめちしき", "ピンクシャツデーに みにつける ものの いろは？", "ピンク", "シャツ", "みどり", "はな", "1",
     "ピンクの ものを みにつけて「いじめ はんたい」の きもちを つたえるよ。", "○"],
    ["まめちしき", "ピンクシャツデーは なにに はんたいする日？", "いじめ", "ハート", "あめふり", "ふきだし", "1",
     "「いじめは ダメ！」の きもちを、みんなで いっしょに しめす日だよ。", "○"],
    ["まめちしき", "ピンクシャツデーは なんがつ？", "2がつ", "2がつ", "8がつ", "8がつ", "1",
     "2がつの さいごの すいようびだよ。カナダも みんなの まちも おなじ日だよ。", "○"],
    ["まめちしき", "はじめた おにいさん ふたりは、みんなに なにを くばった？", "ピンクの シャツ", "シャツ", "おかし", "ほし", "1",
     "いじめられた子の みかたに なろうと、ピンクの シャツを くばったんだ。", "○"],
    ["まめちしき", "シャツを くばった つぎの日、がっこうは どうなった？", "ピンクの ふくの 人で いっぱい", "ふたり", "だれも こなかった", "め", "1",
     "たくさんの 子が、じぶんで ピンクの ふくを きて きてくれたんだ。", "○"],
    ["まめちしき", "ピンクの シャツが ないときは どうする？", "ピンクの こものでも OK", "はな", "さんか できない", "て", "1",
     "リボンや リストバンドなど、ピンクの ものなら なんでも OK だよ。", "○"],
    ["まめちしき", "ピンクシャツうんどうは、いま いくつくらいの くにや ちいきに ひろがっている？", "やく 180", "180", "やく 3", "3", "1",
     "せかいじゅうに ひろがって、やく 180の くにや ちいきで おこなわれているよ。", "○"],
    ["まめちしき", "ピンクシャツデーが はじまったのは、いまから どれくらい まえ？", "やく 20ねん まえ", "20", "やく 100ねん まえ", "100", "1",
     "2007ねんに カナダで はじまったよ。", "○"],
    ["まめちしき", "みんなの まちで ピンクシャツうんどうを しているのは？", "こどもも おとなも みんな", "ふたり", "こどもだけ", "にこにこ", "1",
     "しやくしょの 人や がっこう、おみせも いっしょに とりくんで いるよ。", "○"],
]

A_WORDS = ["すてきだね！", "やさしいね！", "いいね！", "ありがとう！"]
NO_WORDS = {"×", "x", "X", "✕", "いいえ", "0", "no", "NO"}
LOAD_INFO = {"a": 0, "b": 0, "errors": [], "file": str(QUIZ_FILE)}


def write_default(path=QUIZ_FILE):
    """最初の30問を quiz.csv に書く（エクセルで文字化けしないよう、BOMつきのUTF-8）"""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(DEFAULT)


def _read_rows(path):
    for enc in ("utf-8-sig", "cp932"):          # エクセルで「CSV」保存すると Shift-JIS になるので、両方ためす
        try:
            with open(path, encoding=enc, newline="") as f:
                return list(csv.reader(f))
        except UnicodeDecodeError:
            continue
    raise ValueError("文字コードが読めません（UTF-8 か Shift-JIS で保存してください）")


def load():
    """quiz.csv を読んで、使える問題のリストを返す。おかしな行は飛ばして LOAD_INFO["errors"] に残す。"""
    errors, out = [], []
    try:
        if not QUIZ_FILE.exists():
            write_default()
        rows = _read_rows(QUIZ_FILE)
    except Exception as e:
        errors.append(f"quiz.csv を読めませんでした：{e}（最初の30問を使います）")
        rows = [HEADER] + DEFAULT
    for i, r in enumerate(rows[1:], start=2):
        r = [c.strip() for c in r] + [""] * (len(HEADER) - len(r))
        kind, q, a1, m1, a2, m2, ans, note, use = r[:9]
        if not any(r) or use in NO_WORDS:
            continue
        if not q or not a1 or not a2:
            errors.append(f"{i}行目：問題か こたえが 空です"); continue
        b = kind.startswith("まめ") or kind.upper() == "B"
        if b and ans not in ("1", "2"):
            errors.append(f"{i}行目：まめちしきの せいかいは 1 か 2 にしてください"); continue
        out.append({"b": b, "q": q, "choices": [(a1, m1), (a2, m2)], "ans": int(ans) - 1 if b else None, "note": note})
    LOAD_INFO.update(a=sum(not x["b"] for x in out), b=sum(x["b"] for x in out), errors=errors)
    return out


def pick(questions, n_a=2, n_b=1):
    """どうするを n_a 問、まめちしきを n_b 問えらぶ（まめちしきは まんなかに入れる）"""
    r = random.SystemRandom()
    a = [q for q in questions if not q["b"]]
    b = [q for q in questions if q["b"]]
    a = r.sample(a, min(n_a, len(a)))
    b = r.sample(b, min(n_b, len(b)))
    if not b:
        return a
    mid = len(a) // 2 + len(a) % 2
    return a[:mid] + b + a[mid:]


# ---------------- マーク（ボタンの絵） ----------------
PINK, PINK2, RED = (232, 70, 140), (246, 120, 172), (230, 70, 90)
INK, WHITE, SKIN, YELLOW = (110, 45, 80), (255, 255, 255), (255, 214, 180), (255, 214, 80)
_img_cache = {}


def _person(s, cx, cy, r, col):
    gfx.ellipse(s, col, (cx - r * 1.1, cy + r * 0.9, r * 2.2, r * 2.2))
    gfx.circle(s, SKIN, (cx, cy), r)
    gfx.circle(s, INK, (cx - r * 0.35, cy - r * 0.05), max(2, r * 0.1))
    gfx.circle(s, INK, (cx + r * 0.35, cy - r * 0.05), max(2, r * 0.1))
    gfx.arc(s, INK, (cx - r * 0.4, cy - r * 0.1, r * 0.8, r * 0.6), math.pi * 1.1, math.pi * 1.9, max(2, int(r * 0.1)))


def draw_mark(s, name, rect, font_func):
    """rect（正方形）の中に、名前のマークを描く。描けたら True。"""
    name = (name or "").strip()
    if not name:
        return False
    x, y, w, h = rect
    cx, cy, R = x + w / 2, y + h / 2, min(w, h) / 2
    p = IMG_DIR / f"{name}.png"
    if p.exists():                                                   # 絵のファイルがあれば、それを使う
        k = getattr(s, "k", 1)
        key = (name, int(R * k))
        if key not in _img_cache:                                    # 本当の細かさで用意する
            im = pygame.image.load(str(p)).convert_alpha()
            sc = min(w * k / im.get_width(), h * k / im.get_height())
            _img_cache[key] = pygame.transform.smoothscale(im, (int(im.get_width() * sc), int(im.get_height() * sc)))
        s.blit_center(_img_cache[key], (cx, cy))
        return True
    lw = max(3, int(R * 0.08))
    if name == "ハート":
        gfx.polygon(s, RED, gfx.heart_points(cx, cy, R * 1.85))
    elif name == "ほし":
        pts = [(cx + (R * 0.95 if i % 2 == 0 else R * 0.42) * math.cos(i * math.pi / 5 - math.pi / 2),
                cy + (R * 0.95 if i % 2 == 0 else R * 0.42) * math.sin(i * math.pi / 5 - math.pi / 2)) for i in range(10)]
        gfx.polygon(s, YELLOW, pts); gfx.polygon(s, (230, 160, 30), pts, lw)
    elif name == "にこにこ":
        gfx.circle(s, YELLOW, (cx, cy), R * 0.9); gfx.circle(s, (230, 160, 30), (cx, cy), R * 0.9, lw)
        for dx in (-1, 1):
            gfx.circle(s, INK, (cx + dx * R * 0.32, cy - R * 0.2), R * 0.1)
            gfx.circle(s, PINK2, (cx + dx * R * 0.55, cy + R * 0.15), R * 0.12)
        gfx.arc(s, INK, (cx - R * 0.45, cy - R * 0.25, R * 0.9, R * 0.75), math.pi * 1.1, math.pi * 1.9, lw)
    elif name == "ふきだし":
        gfx.polygon(s, PINK, [(cx - R * 0.5, cy + R * 0.3), (cx - R * 0.7, cy + R * 0.9), (cx - R * 0.1, cy + R * 0.35)])
        gfx.rect(s, PINK, (cx - R * 0.95, cy - R * 0.7, R * 1.9, R * 1.2), border_radius=int(R * 0.4))
        for i in (-1, 0, 1):
            gfx.circle(s, WHITE, (cx + i * R * 0.45, cy - R * 0.1), R * 0.13)
    elif name == "て":
        gfx.rect(s, SKIN, (cx - R * 0.45, cy - R * 0.1, R * 0.9, R * 0.95), border_radius=int(R * 0.3))
        for i in range(4):
            gfx.rect(s, SKIN, (cx - R * 0.45 + i * R * 0.235, cy - R * 0.85, R * 0.2, R * 0.9), border_radius=int(R * 0.1))
        gfx.polygon(s, SKIN, [(cx + R * 0.35, cy + R * 0.1), (cx + R * 0.9, cy - R * 0.35), (cx + R * 0.95, cy - R * 0.15), (cx + R * 0.45, cy + R * 0.45)])
    elif name == "め":
        gfx.ellipse(s, WHITE, (cx - R * 0.95, cy - R * 0.5, R * 1.9, R))
        gfx.ellipse(s, INK, (cx - R * 0.95, cy - R * 0.5, R * 1.9, R), lw)
        gfx.circle(s, (90, 150, 220), (cx, cy), R * 0.38); gfx.circle(s, INK, (cx, cy), R * 0.18)
        gfx.circle(s, WHITE, (cx + R * 0.1, cy - R * 0.12), R * 0.07)
    elif name == "はな":
        for i in range(5):
            a = i * math.tau / 5 - math.pi / 2
            gfx.circle(s, PINK2, (cx + R * 0.48 * math.cos(a), cy + R * 0.48 * math.sin(a)), R * 0.4)
        gfx.circle(s, YELLOW, (cx, cy), R * 0.3)
    elif name == "ばんそうこう":
        ang = math.radians(-35)                                       # ななめにした ばんそうこう（図形を回して描く）
        rot = lambda x, y: (cx + x * math.cos(ang) - y * math.sin(ang), cy + x * math.sin(ang) + y * math.cos(ang))
        hw, hh = R * 0.95, R * 0.33
        gfx.polygon(s, (240, 190, 140), [rot(-hw + hh, -hh), rot(hw - hh, -hh), rot(hw - hh, hh), rot(-hw + hh, hh)])
        gfx.circle(s, (240, 190, 140), rot(-hw + hh, 0), hh)
        gfx.circle(s, (240, 190, 140), rot(hw - hh, 0), hh)
        p2 = R * 0.33
        gfx.polygon(s, (250, 225, 200), [rot(-p2, -p2), rot(p2, -p2), rot(p2, p2), rot(-p2, p2)])
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                gfx.circle(s, (230, 180, 140), rot(i * R * 0.2, j * R * 0.2), max(2, R * 0.04))
    elif name == "ふたり":
        _person(s, cx - R * 0.42, cy - R * 0.3, R * 0.34, PINK)
        _person(s, cx + R * 0.42, cy - R * 0.3, R * 0.34, (120, 170, 230))
    elif name == "おとな":
        _person(s, cx, cy - R * 0.4, R * 0.42, (120, 170, 120))
    elif name == "シャツ":
        pts = [(-0.35, -0.75), (-0.95, -0.4), (-0.7, 0.0), (-0.5, -0.12), (-0.5, 0.85), (0.5, 0.85), (0.5, -0.12),
               (0.7, 0.0), (0.95, -0.4), (0.35, -0.75), (0.15, -0.55), (-0.15, -0.55)]
        pts = [(cx + px * R, cy + py * R) for px, py in pts]
        gfx.polygon(s, PINK2, pts); gfx.polygon(s, PINK, pts, lw)
    elif name == "ちきゅう":
        gfx.circle(s, (100, 170, 235), (cx, cy), R * 0.9)
        for dx, dy, rr in [(-0.35, -0.3, 0.3), (0.3, 0.2, 0.35), (-0.2, 0.45, 0.2), (0.45, -0.4, 0.18)]:
            gfx.circle(s, (120, 200, 120), (cx + dx * R, cy + dy * R), rr * R)
        gfx.circle(s, (70, 130, 200), (cx, cy), R * 0.9, lw)
    else:                                                            # 名前のない短い文字 → 丸の中に文字
        gfx.circle(s, WHITE, (cx, cy), R * 0.9)
        gfx.circle(s, PINK2, (cx, cy), R * 0.9, lw)
        size = int(R * 0.9)
        f = font_func(size)
        while size > 14 and f.size(name)[0] > R * 1.5:
            size -= 4; f = font_func(size)
        s.blit_center(f.render(name, True, PINK), (cx, cy))
    return True


def wrap(font, text, max_w):
    """文を max_w に入るように折り返す。なるべく空白のところで切る。"""
    lines, line = [], ""
    for tok in text.replace("　", " ").split(" "):
        cand = (line + " " + tok) if line else tok
        if font.size(cand)[0] <= max_w:
            line = cand; continue
        if line:
            lines.append(line); line = ""
        for ch in tok:                                               # 1つの語が長すぎるときは、文字で切る
            if font.size(line + ch)[0] > max_w and line:
                lines.append(line); line = ""
            line += ch
    if line:
        lines.append(line)
    return lines

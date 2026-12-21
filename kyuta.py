"""きゅー太しんだん：コアロジック（診断・キャラ合成・シール画像生成）
画面(main.py)から独立しているので、単体テストや素材チェックにも使えます。"""
import copy, csv, hashlib, json, math, random, shutil, sys, glob
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter, ImageOps

FROZEN = getattr(sys, "frozen", False)                         # exe化されているか
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))   # 素材（assets）の場所
APP_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).parent
PARTS = BASE / "assets" / "parts"
CHARS = BASE / "assets" / "chars"        # 完成した1枚絵のポーズ（r1〜r4：星の段階ごとのフォルダ）
OUTPUT = APP_DIR / "output"                                    # exeの隣に保存（一時フォルダに入れない）

SIZE = 1024                      # 全パーツ共通のキャンバスサイズ
DPI, STICKER_MM = 313, 50        # シールは50mm角 / 313dpi（VC-500Wの解像度）。管理者モードで変えられる
PX = round(STICKER_MM / 25.4 * DPI)
STICKER_LAYOUT = "full"          # "full"＝枠なし・名前だけ（端まで絵）／"classic"＝枠あり・診断名つき
SAFE_MM = 3.0                    # 名前・きゅー太・★を、端からこの距離より内側に置く（印刷の欠け対策）
STICKER_BG = "white"             # フルレイアウトの背景："white"＝白（きゅー太だけ）／"art"＝星の背景（レア度ごと）
FRAME_MM = 3.0                   # フルレイアウトの、レア度ごとの色の枠の太さ（0でなし）。端が欠けても残るよう太めにする
NAME_MAX = 6
# レア度（★の数）。しきい値は「乱数がこの値より小さければその段階」。
#   ★★★★ 1% / ★★★ 9% / ★★ 30% / ★ 60%
RARITY_STEPS = [(0.01, 4), (0.10, 3), (0.40, 2)]    # それ以外は★1
FORCE_RARITY = None     # 動作確認用：1〜4 を入れるとその段階に固定（確認後は必ず None に戻す）
RARITY_NOTE = {         # どの段階も「良さ」を伝える言葉にする（がっかり防止）
    1: "いちばん なかよしの きゅー太！",
    2: "ちょっと めずらしい きゅー太！",
    3: "キラキラの めずらしい きゅー太！",
    4: "スーパーレア！ すごい きゅー太！",
}
RARITY_COLOR = {0: (255, 125, 0), 1: (170, 170, 170), 2: (90, 170, 255), 3: (255, 190, 40), 4: (255, 130, 0)}   # 星・縁の色
RARITY_BORDER = {0: 14, 1: 3, 2: 10, 3: 16, 4: 22}                                                   # シールの縁の太さ

COLORS = {
    "あか": (255, 125, 125), "オレンジ": (255, 175, 95),
    "きいろ": (255, 228, 105), "みどり": (135, 215, 145),
    "みずいろ": (135, 225, 238), "あお": (125, 175, 255),
    "むらさき": (195, 155, 240), "ピンク": (255, 165, 208),
}

# ---- 診断テキスト（パーツ名 → 表示名。パーツを足したらここにも1行足す） ----
FACE_ADJ = {"face01": "げんきな", "face02": "ねぼすけな", "face03": "のんびりやの",
            "face04": "いたずらずきな", "face05": "はずかしがりやの"}
HAT_NAME = {"hat01": "パーティーぼうの", "hat02": "おでかけぼうの", "hat03": "おうかんの",
            "hat04": "コックさんの", "hat05": "リボンの", None: ""}
# ポーズごとの診断名・ラッキーアイテム（ポーズを足したらここに1行足す。無ければ自動で決まる）
POSE_ADJ = {"thumbsup": "げんきな", "coffee": "のんびりやの", "dango": "たべしんぼうの",
            "guitar": "おんがくずきの", "sleep": "ねぼすけな"}
# 頭につける小物の名前（診断名の頭につく）。自分で絵を足した小物は、ここに無ければ「おしゃれな」になる
ACC_NAME = {"headband": "カチューシャの", "ribbon": "リボンの", "catears": "ねこみみの",
            "star": "おほしさまの", "flower": "おはなの", "crown": "おうかんの"}
ACC_ALLOWED = ["flower", "ribbon", "catears", "star", "crown"]      # くじ引きに使える小物（カチューシャは廃止）
ACC_KINDS = ["flower", "ribbon", "catears", "star", "crown"]      # くじ引きに入れる小物（管理者モードで ON/OFF できる）
RESULT_MODE = "random"   # 結果の決め方："random"＝毎回ちがう / "fixed"＝同じ誕生日・色なら同じ（占い風） / "name"＝名前も混ぜる
ACC_NONE = {1: 0.40, 2: 0.25, 3: 0.10, 4: 0.0}      # 小物が「なし」になる確率（レアなほどおしゃれ）
POSE_ITEM = {"thumbsup": "サムズアップ", "coffee": "コーヒー", "dango": "おだんご",
             "guitar": "ギター", "sleep": "リュック"}
ITEM_NAME = {"item01": "ふうせん", "item02": "おほしさま", "item03": "おはな",
             "item04": "ハート", "item05": "アイス", None: "なし"}
MESSAGES = [
    "きょうは ともだちに こえを かけると いいことあるよ！",
    "ちょっと むずかしいことに チャレンジすると のびるよ！",
    "おうちの人に ありがとうを いうと ラッキー！",
    "あたらしい ことを ひとつ ためしてみよう！",
    "えがおで あいさつすると みんなが ハッピーになるよ！",
    "すきな ことを とことん たのしむと ひらめくよ！",
    "だれかに やさしくすると きみにも いいことが くるよ！",
    "きょうは ぐうぜん ステキな であいが あるかも！",
    "ゆっくり やすむと あしたは もっと げんきだよ！",
    "おもいきって やってみると うまくいくよ！",
    "ともだちと わけっこすると しあわせが ふえるよ！",
    "ふしぎだな？と おもったら しらべてみよう！",
]


def find_font():
    cands = sorted(glob.glob(str(BASE / "assets" / "fonts" / "*.[to]t[fc]")))
    cands += sorted(glob.glob(str(BASE / "*.[to]t[fc]")))   # 一番上の階層に置かれた場合も探す
    cands += [  # 同梱フォントが無い場合のシステムフォント
        "C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/msgothic.ttc",
        "/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
    ]
    for p in cands:
        if Path(p).exists():
            return p
    raise FileNotFoundError("日本語フォントが見つかりません。assets/fonts/ にTTF/OTFを入れてください")


def make_seed(month, day, color):
    # hash()は起動ごとに値が変わるのでhashlibを使う
    return int(hashlib.sha256(f"{month}-{day}-{color}".encode()).hexdigest(), 16)


def _pick(rng, category, none_chance=0.0):
    r = rng.random()                       # 乱数の消費数を一定に保つ
    files = sorted((PARTS / category).glob("*.png"))
    if not files or r < none_chance:
        return None
    return rng.choice(files)


def _gold_background(square=False):
    g = Image.radial_gradient("L").resize((SIZE, SIZE))
    g = ImageChops.invert(g)
    gold = Image.merge("RGB", [g.point(lambda v: 255), g.point(lambda v: 190 + v // 5),
                               g.point(lambda v: 40 + v // 2)])
    rays = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(rays)
    import math
    for i in range(16):
        a0, a1 = i * math.tau / 16, (i + 0.5) * math.tau / 16
        pts = [(SIZE / 2, SIZE / 2)] + [(SIZE / 2 + 700 * math.cos(a), SIZE / 2 + 700 * math.sin(a)) for a in (a0, a1)]
        d.polygon(pts, fill=(255, 255, 255, 90))
    if square:
        mask = Image.new("L", (SIZE, SIZE), 255)                      # 四角：端まで塗る
    else:
        mask = Image.new("L", (SIZE * 2, SIZE * 2), 0)
        ImageDraw.Draw(mask).ellipse((80, 80, SIZE * 2 - 80, SIZE * 2 - 80), fill=255)
        mask = mask.resize((SIZE, SIZE), Image.LANCZOS)
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    out.paste(Image.alpha_composite(gold.convert("RGBA"), rays), (0, 0), mask)
    return out


def _sparkles(seed, n):
    """4つ角のキラキラを、背景の上に散らす（位置は入力から決まるので毎回同じ）"""
    r = random.Random(seed ^ 0x5EED)
    layer = Image.new("RGBA", (SIZE * 2, SIZE * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        x, y = r.randint(200, SIZE - 200) * 2, r.randint(160, SIZE - 160) * 2
        a = r.randint(26, 58) * 2
        d.polygon([(x, y - a), (x + a * 0.28, y - a * 0.28), (x + a, y), (x + a * 0.28, y + a * 0.28),
                   (x, y + a), (x - a * 0.28, y + a * 0.28), (x - a, y), (x - a * 0.28, y - a * 0.28)],
                  fill=(255, 255, 255, 235))
    return layer.resize((SIZE, SIZE), Image.LANCZOS)


def _recolor_fur(body, fur_mask, rgb, vref=0.80):
    """体の絵のうち「毛」の部分（fur_mask）だけを、好きな色に差し替える。
    明るさは元の絵のまま使うので、濃い毛→濃い色、薄いおなか→薄い色になる。"""
    r, g, b, a = body.split()
    v = ImageChops.lighter(ImageChops.lighter(r, g), b)                       # 各ピクセルの明るさ
    new = Image.merge("RGB", [v.point(lambda x, c=c: min(255, int(c * min(x / (255 * vref), 1.12)))) for c in rgb])
    mixed = Image.composite(new, Image.merge("RGB", (r, g, b)), fur_mask)     # 毛の所だけ差し替え
    out = mixed.convert("RGBA"); out.putalpha(a)
    return out


def _heads():
    """ポーズごとの頭の位置 [中心x, 中心y, 横の半径, 縦の半径]（assets/chars/heads.json）"""
    p = CHARS / "heads.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _head_accessory(kind, head, rgb):
    """カチューシャなどをコードで描く（絵の素材は不要・色違いも自由）。頭の楕円に沿わせる。"""
    cx, cy, rx, ry = head
    S, k = 2, rx / 190                                  # 2倍で描いて縮小／頭の大きさに合わせて拡大縮小
    im = Image.new("RGBA", (SIZE * S, SIZE * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink, fill = (40, 40, 40, 255), tuple(rgb) + (255,)
    P = lambda a, g=1.0: (cx + rx * g * math.cos(math.radians(a)), cy + ry * g * math.sin(math.radians(a)))
    sc = lambda pts: [(x * S, y * S) for x, y in pts]
    w = lambda v: max(1, int(v * k * S))

    def band():
        box = [(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S]
        d.arc(box, 207, 333, fill=ink, width=w(34)); d.arc(box, 207, 333, fill=fill, width=w(22))

    def circle(x, y, r, f, o=ink, ow=5):
        d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=f, outline=o, width=w(ow))

    if kind in ("headband", "ribbon", "catears", "star"):
        band()
    if kind == "ribbon":
        x, y = P(300)
        for dx in (-1, 1):
            d.polygon(sc([(x, y), (x + dx * 58 * k, y - 34 * k), (x + dx * 58 * k, y + 34 * k)]), fill=fill, outline=ink, width=w(5))
        circle(x, y, 16 * k, fill)
    elif kind == "catears":
        for a in (238, 302):
            x, y = P(a)
            ox, oy = math.cos(math.radians(a)), math.sin(math.radians(a))
            tip = (x + ox * 80 * k, y + oy * 80 * k)
            base = [(x - 36 * k, y + 8 * k), (x + 36 * k, y + 8 * k)]
            d.polygon(sc([base[0], tip, base[1]]), fill=fill, outline=ink, width=w(6))
            tip2 = (x + ox * 56 * k, y + oy * 56 * k)
            d.polygon(sc([(x - 18 * k, y + 4 * k), tip2, (x + 18 * k, y + 4 * k)]), fill=(255, 205, 215, 255))
    elif kind == "star":
        x, y = cx, cy - ry - 6 * k
        pts = [(x + (46 if i % 2 == 0 else 20) * k * math.cos(i * math.pi / 5 - math.pi / 2),
                y + (46 if i % 2 == 0 else 20) * k * math.sin(i * math.pi / 5 - math.pi / 2)) for i in range(10)]
        d.polygon(sc(pts), fill=(255, 225, 60, 255), outline=ink, width=w(6))
    elif kind == "crown":
        gold, gold2 = (255, 210, 60, 255), (236, 168, 24, 255)
        cs = 1.45                                                         # 王冠の大きさ（頭のとげを隠せる大きさ）
        base = cy - ry + 34 * k                                           # 頭のてっぺんに、少しめり込ませて乗せる
        pts = [(cx + dx * k * cs, base + dy * k * cs) for dx, dy in [(-72, 0), (-72, -70), (-36, -36), (0, -94), (36, -36), (72, -70), (72, 0)]]
        d.polygon(sc(pts), fill=gold, outline=ink, width=w(6))
        d.rectangle([(cx - 72 * k * cs) * S, (base - 18 * k * cs) * S, (cx + 72 * k * cs) * S, base * S], fill=gold2, outline=ink, width=w(5))
        for dx, dy in [(-72, -70), (0, -94), (72, -70)]:                  # 先っぽの宝石（色はくじ引き）
            circle(cx + dx * k * cs, base + dy * k * cs, 10 * k * cs, fill, ow=4)
        circle(cx, base - 9 * k * cs, 7 * k * cs, (230, 60, 80, 255), ow=4)   # 真ん中の赤い宝石
    elif kind == "flower":
        x, y = P(302, 0.97)
        for i in range(5):
            a = i * 2 * math.pi / 5 - math.pi / 2
            circle(x + 30 * k * math.cos(a), y + 30 * k * math.sin(a), 24 * k, fill, ow=4)
        circle(x, y, 17 * k, (255, 225, 70, 255), ow=4)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _png_accessory(path, head):
    """自分で作った小物の絵（assets/accessories/head/*.png）を、頭の上に置く"""
    cx, cy, rx, ry = head
    a = Image.open(path).convert("RGBA")
    box = a.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    a = a.crop(box) if box else a
    sc = (rx * 2.1) / a.width
    a = a.resize((round(a.width * sc), round(a.height * sc)), Image.LANCZOS)
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    layer.paste(a, (round(cx - a.width / 2), round(cy - ry * 0.8 - a.height)), a)   # 下の端を頭のてっぺんに合わせる
    return layer


# ---- 星の背景（レア度ごとに変わる）。絵の素材は不要で、コードで描く ----
USE_STAR_BG = True      # False にすると、前の背景（assets/parts/background の絵）に戻る
STAR_BG = {             # レア度 → [(中心の色, ふちの色)] ※色はくじ引きで選ばれる
    1: [((255, 244, 190),) * 2, ((200, 230, 255),) * 2, ((255, 215, 230),) * 2, ((210, 240, 210),) * 2],
    2: [((255, 246, 205), (255, 214, 135)), ((222, 243, 255), (165, 208, 255)),
        ((255, 230, 243), (255, 180, 214)), ((226, 251, 230), (165, 228, 182))],
    3: [((170, 205, 255), (140, 125, 240)), ((255, 195, 232), (175, 135, 240)), ((150, 230, 238), (100, 150, 240))],
}
STAR_STYLE = {          # レア度 → (星の数, 星の大きさ(最小, 最大), 星の色, ふちの輪)
    1: (12, (28, 42), [(255, 255, 255)], None),
    2: (17, (24, 44), [(255, 255, 255), (255, 240, 150)], (255, 255, 255)),
    3: (24, (26, 54), [(255, 236, 120), (255, 255, 255)], (255, 220, 90)),
    4: (16, (34, 66), [(255, 255, 255), (255, 150, 20)], None),
}


# ---- 季節の特別版（レア度なし）。レア度 0 ＝ 季節版（★を出さず、縁だけオレンジ） ----
SEASON = "auto"          # 今日の日付で全員を特別版にするか： "auto"＝今日が特別な日なら全員 / "halloween"＝いつでも全員（確認用） / "none"＝しない
SEASON_BIRTHDAY = True   # 誕生日が特別な日の子だけ、いつでも特別版にする（True＝する / False＝しない）
SEASONS = {"halloween": {"from": (10, 31), "to": (10, 31),      # from〜to ＝ その日（今日の日付）は全員が特別版
                         "birthday": (10, 31)}}                 # birthday ＝ 誕生日がこの月日の子は特別版（月, 日）
SEASON_DIR = BASE / "assets" / "seasons"                         # ここに季節名のフォルダ（例: halloween）を作って絵を入れる
SEASON_TEXT = {
    "halloween": {
        "title": "ハロウィンのきゅー太",
        "note": "ハッピーハロウィン！",
        "lucky_item": "かぼちゃ",
        "birthday_messages": [                                  # 誕生日が10月31日の子だけに出るコメント
            "ハロウィンうまれの きみは とくべつ！ ハッピーバースデー！ ハッピーハロウィン！",
            "ハッピーバースデー！ ハロウィンの おばけも おいわいに きてくれたよ！",
        ],
        "messages": [
            "ハッピーハロウィン！ いたずらも おかしも ぜんぶ たのしんでね！",
            "トリック・オア・トリート！ きょうは たのしい いちにちに なるよ！",
            "ハッピーハロウィン！ おかしを たくさん もらえますように！",
            "きょうは ふしぎな ことが おこるかも！ ハッピーハロウィン！",
        ],
    },
}
STAR_BG[0] = [((140, 85, 205), (68, 32, 128))]                    # こい紫の夜空
STAR_STYLE[0] = (14, (26, 48), [(255, 168, 40), (255, 236, 120)], (255, 150, 30))   # オレンジと黄色の星


def active_season(today=None, birthday=None):
    """特別版にする季節名（例: "halloween"）。絵が入っていなければ None（ふだんの診断になる）。
    birthday=(月, 日) が特別な誕生日なら、今日が何日でも特別版にする。"""
    if birthday and SEASON_BIRTHDAY:
        b = next((k for k, v in SEASONS.items() if v.get("birthday") == tuple(birthday)), None)
        if b and _poses(SEASON_DIR / b):
            return b
    if SEASON == "none":
        return None
    name = SEASON
    if name == "auto":
        t = today or datetime.now(timezone(timedelta(hours=9))).date()
        name = next((k for k, v in SEASONS.items() if v["from"] <= (t.month, t.day) <= v["to"]), None)
    if name in SEASONS and _poses(SEASON_DIR / name):
        return name
    return None


def _star_poly(cx, cy, R, rot):
    return [(cx + (R if i % 2 == 0 else R * 0.46) * math.cos(rot + i * math.pi / 5 - math.pi / 2),
             cy + (R if i % 2 == 0 else R * 0.46) * math.sin(rot + i * math.pi / 5 - math.pi / 2)) for i in range(10)]


def _star_bg(rarity, seed32, square=False):
    """★の数ごとに違う、星の背景。square=True なら端まで塗った四角（50mmのフルレイアウト用）。
    丸と四角は、同じタネから作るので、色と星の並びが対応する。"""
    count, (smin, smax), star_cols, ring = STAR_STYLE[rarity]
    sub = random.Random(seed32)
    S = 2
    if square:
        mask = Image.new("L", (SIZE, SIZE), 255)
    else:
        mask = Image.new("L", (SIZE * S, SIZE * S), 0)
        ImageDraw.Draw(mask).ellipse((80, 80, SIZE * S - 80, SIZE * S - 80), fill=255)
        mask = mask.resize((SIZE, SIZE), Image.LANCZOS)
    if rarity == 4:
        base = _gold_background(square)
    else:
        c_in, c_out = sub.choice(STAR_BG[rarity])
        g = Image.radial_gradient("L").resize((SIZE, SIZE))     # 中心が0・ふちが255
        fill = Image.composite(Image.new("RGB", (SIZE, SIZE), c_out), Image.new("RGB", (SIZE, SIZE), c_in), g)
        base = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        base.paste(fill, (0, 0), mask)
    layer = Image.new("RGBA", (SIZE * S, SIZE * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    placed = []
    for _ in range(int(count * 1.5) if square else count):
        for _try in range(60):                             # 重ならない場所を探す（中央は避けて、まわりに散らす）
            if square:
                x, y, R = sub.uniform(40, SIZE - 40), sub.uniform(40, SIZE - 40), sub.uniform(smin, smax)
                if ((x - 512) / 340) ** 2 + ((y - 540) / 430) ** 2 < 1:       # きゅー太のいる中央は避ける
                    continue
            else:
                a, rad = sub.uniform(0, math.tau), sub.uniform(250, 440)
                x, y, R = 512 + rad * math.cos(a), 512 + rad * math.sin(a), sub.uniform(smin, smax)
            if all((x - px) ** 2 + (y - py) ** 2 > ((R + pr) * 1.15) ** 2 for px, py, pr in placed):
                placed.append((x, y, R)); break
        else:
            continue
        col = sub.choice(star_cols)
        d.polygon([(px * S, py * S) for px, py in _star_poly(x, y, R, sub.uniform(-0.4, 0.4))], fill=col + (255,))
    if ring and not square:
        d.ellipse((120 * S, 120 * S, (SIZE - 120) * S, (SIZE - 120) * S), outline=ring + (190,), width=10 * S)
    layer = layer.resize((SIZE, SIZE), Image.LANCZOS)
    out = Image.alpha_composite(base, layer)
    out.putalpha(ImageChops.darker(out.getchannel("A"), mask))
    return out


def _star_background(rarity, rng):
    return _star_bg(rarity, rng.getrandbits(32))


def _compose_season(month, day, color, rng, season):
    """季節の特別版：その季節の絵からくじ引き。レア度・キラキラ・小物は付けない。"""
    pose = rng.choice(_poses(SEASON_DIR / season))
    art = Image.open(pose).convert("RGBA")
    info = {"season": season, "pose": pose, "face": None, "outfit": None, "hat": None, "item": None,
            "birthday": SEASONS[season].get("birthday") == (month, day)}   # 誕生日が理由の特別版か
    if art.getchannel("A").getextrema()[0] == 255:        # 背景つきの完成した1枚絵：そのまま使う（角だけ丸くする）
        art = art.resize((SIZE, SIZE), Image.LANCZOS)
        m = Image.new("L", (SIZE * 2, SIZE * 2), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, SIZE * 2 - 1, SIZE * 2 - 1), radius=230, fill=255)
        out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        out.paste(art, (0, 0), m.resize((SIZE, SIZE), Image.LANCZOS))
        out.layers = {"bg": art, "art": None, "season": True}                 # フルレイアウトでは、絵を端まで使う（角は丸くしない）
        return out, info, rng, 0
    seed32 = rng.getrandbits(32)
    canvas = Image.alpha_composite(Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0)), _star_bg(0, seed32))
    mask = pose.with_name(pose.stem + "_mask.png")
    if mask.exists():                                     # リュックを好きな色に（マスクがある絵だけ）
        art = _recolor_fur(art, Image.open(mask).convert("L"), COLORS[color], vref=0.86)
    canvas = Image.alpha_composite(canvas, art)
    canvas.layers = {"bg": _star_bg(0, seed32, square=True), "art": art, "season": True}
    return canvas, info, rng, 0


def _poses(folder):
    return sorted(p for p in folder.glob("*.png") if not p.stem.endswith("_mask")) if folder.exists() else []


def _pose_pool(rarity):
    """その段階のポーズ。無ければ1つ下の段階から探す（★4の絵が未完成でも動く）"""
    for lv in range(rarity, 0, -1):
        files = _poses(CHARS / f"r{lv}")
        if files:
            return files
    return []


def _compose_pose(month, day, color, rng):
    """1枚絵モード：星の段階 → ポーズを選ぶ → リュックを好きな色に → 背景に重ねる"""
    r = rng.random()
    rarity = next((lv for th, lv in RARITY_STEPS if r < th), 1)
    if FORCE_RARITY in (1, 2, 3, 4):
        rarity = FORCE_RARITY
    pose = rng.choice(_pose_pool(rarity))
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    bg_sq = None
    if USE_STAR_BG:                                       # 星の背景（レア度ごとに変わる）
        bg = None
        seed32 = rng.getrandbits(32)
        canvas = Image.alpha_composite(canvas, _star_bg(rarity, seed32))
        bg_sq = _star_bg(rarity, seed32, square=True)       # フルレイアウト用（端まで塗る）
    else:                                                 # 前の背景（絵のファイル）
        bg = _pick(rng, "background")
        if rarity == 4:
            canvas = Image.alpha_composite(canvas, _gold_background())
        elif bg:
            canvas = Image.alpha_composite(canvas, Image.open(bg).convert("RGBA"))
    if rarity >= 3:
        sp = _sparkles(getattr(rng, "seed_value", 0), 10 if rarity == 3 else 18)
        canvas = Image.alpha_composite(canvas, sp)
        if bg_sq is not None:
            bg_sq = Image.alpha_composite(bg_sq, sp)

    head = _heads().get(pose.stem)                       # 頭につける小物（乱数の消費数は毎回同じ）
    roll, color_name = rng.random(), rng.choice(list(COLORS))
    png_files = sorted((BASE / "assets" / "accessories" / "head").glob("*.png"))
    cands = ACC_KINDS + png_files
    kind = rng.choice(cands) if cands else None            # 全部OFFなら、小物なし
    acc = None if (not head or kind is None or roll < ACC_NONE[rarity]) else kind

    art = Image.open(pose).convert("RGBA")
    mask = pose.with_name(pose.stem + "_mask.png")
    if mask.exists():                                    # リュックだけ好きな色に（体の色は変えない）
        art = _recolor_fur(art, Image.open(mask).convert("L"), COLORS[color], vref=0.86)
    canvas = Image.alpha_composite(canvas, art)
    art_only = art
    if acc is not None:
        layer = _png_accessory(acc, head) if isinstance(acc, Path) else _head_accessory(acc, head, COLORS[color_name])
        canvas = Image.alpha_composite(canvas, layer)
        art_only = Image.alpha_composite(art, layer)
    name = acc.stem if isinstance(acc, Path) else acc
    if bg_sq is not None:
        canvas.layers = {"bg": bg_sq, "art": art_only}      # フルレイアウトで使う（背景と、きゅー太を別々に）
    return canvas, {"background": bg, "pose": pose, "acc": name, "face": None, "outfit": None, "hat": None, "item": None}, rng, rarity


def compose_character(month, day, color, name=""):
    """入力 → (キャラ画像, 選ばれたパーツ, rng, レア度1〜4)。
    結果の決め方は RESULT_MODE：random＝毎回ちがう／fixed＝同じ誕生日・色なら同じ／name＝名前も混ぜる"""
    if RESULT_MODE == "random":
        seed = random.SystemRandom().getrandbits(64)
    elif RESULT_MODE == "name":
        seed = make_seed(month, day, f"{color}|{name}")
    else:
        seed = make_seed(month, day, color)
    rng = random.Random(seed)
    rng.seed_value = seed                                       # キラキラの位置など、あとで使う
    season = active_season(birthday=(month, day))
    if season:
        return _compose_season(month, day, color, rng, season)
    if any(_poses(CHARS / f"r{lv}") for lv in range(1, 5)):
        return _compose_pose(month, day, color, rng)
    ch = {"background": _pick(rng, "background"), "face": _pick(rng, "face"),
          "outfit": _pick(rng, "outfit", 0.15), "hat": _pick(rng, "hat", 0.3),
          "item": _pick(rng, "item", 0.3)}
    r = rng.random()                     # レア度を決める（乱数の消費数は今までと同じ）
    rarity = next((lv for th, lv in RARITY_STEPS if r < th), 1)
    if FORCE_RARITY in (1, 2, 3, 4):
        rarity = FORCE_RARITY

    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    if rarity == 4:
        canvas = Image.alpha_composite(canvas, _gold_background())      # ★4：金の背景
    elif ch["background"]:
        canvas = Image.alpha_composite(canvas, Image.open(ch["background"]).convert("RGBA"))
    if rarity >= 3:                                                      # ★3以上：キラキラを重ねる
        canvas = Image.alpha_composite(canvas, _sparkles(getattr(rng, "seed_value", 0), 10 if rarity == 3 else 18))

    body = Image.open(PARTS / "body" / "base.png").convert("RGBA")
    fur_path = PARTS / "body" / "fur.png"
    if fur_path.exists():          # 本物の絵：毛の部分だけ色を差し替える（赤いリュック等はそのまま）
        canvas = Image.alpha_composite(canvas, _recolor_fur(body, Image.open(fur_path).convert("L"), COLORS[color]))
    else:                          # 仮の絵：白い体に色を掛ける
        tint = Image.new("RGBA", body.size, COLORS[color] + (255,))
        canvas = Image.alpha_composite(canvas, ImageChops.multiply(body, tint))
    for cat in ("face", "outfit", "hat", "item"):
        if ch[cat]:
            canvas = Image.alpha_composite(canvas, Image.open(ch[cat]).convert("RGBA"))
    return canvas, ch, rng, rarity


def make_fortune(ch, rng, color, rarity):
    if ch.get("season"):                                   # 季節の特別版
        t = SEASON_TEXT[ch["season"]]
        msgs = t["birthday_messages"] if ch.get("birthday") and t.get("birthday_messages") else t["messages"]
        return {"title": t["title"], "message": rng.choice(msgs), "lucky_color": color,
                "lucky_item": t["lucky_item"], "rarity": 0, "rare": False, "rarity_note": t["note"]}
    stem = lambda k: ch[k].stem if ch[k] else None
    # 表情パーツが無い間は、診断名の形容詞を入力から決める
    pose = ch["pose"].stem if ch.get("pose") else None
    adj = FACE_ADJ.get(stem("face")) if ch["face"] else (POSE_ADJ.get(pose) or rng.choice(list(FACE_ADJ.values())))
    acc = ch.get("acc")
    acc_prefix = ACC_NAME.get(acc, "おしゃれな") if acc else ""
    title = f"{acc_prefix}{HAT_NAME.get(stem('hat'), '')}{adj or 'ふしぎな'}きゅー太"
    return {"title": title, "message": rng.choice(MESSAGES), "lucky_color": color,
            "lucky_item": POSE_ITEM.get(pose) or ITEM_NAME.get(stem("item"), "ひみつ"),
            "rarity": rarity, "rare": rarity >= 4, "rarity_note": RARITY_NOTE[rarity]}


def _fit_font(draw, text, font_path, max_px, max_w):
    size = max_px
    while size > 12:
        f = ImageFont.truetype(font_path, size)
        b = draw.textbbox((0, 0), text, font=f)
        if b[2] - b[0] <= max_w:
            return f, b
        size -= 4
    return f, b


def next_number():
    OUTPUT.mkdir(exist_ok=True)
    return len(list(OUTPUT.glob("*.png"))) + 1


# レア度のバッジ：角丸の四角に、星（★の数だけ）。レア度が高いほど、光沢・光・きらめきが増える。
RARITY_BADGE = {
    1: dict(base=(60, 52, 137), top=(74, 66, 160), border=(98, 90, 172), star=(175, 169, 236), glow=None, sparkle=0, scale=1.00),    # こい紫（基準）
    2: dict(base=(28, 96, 168), top=(64, 138, 214), border=(150, 196, 238), star=(206, 234, 255), glow=(150, 205, 255), sparkle=0, scale=1.05),    # 青＋光
    3: dict(base=(176, 112, 12), top=(240, 184, 52), border=(255, 228, 140), star=(255, 246, 190), glow=(255, 226, 120), sparkle=3, scale=1.10),   # 金＋光＋きらめき
    4: dict(base=(150, 22, 56), top=(232, 70, 110), border=(255, 216, 110), star=(255, 244, 214), glow=(255, 214, 120), sparkle=5, scale=1.16),    # 赤＋金のふち＋きらめき
}


def _sparkle_poly(x, y, a):
    return [(x, y - a), (x + 0.28 * a, y - 0.28 * a), (x + a, y), (x + 0.28 * a, y + 0.28 * a),
            (x, y + a), (x - 0.28 * a, y + 0.28 * a), (x - a, y), (x - 0.28 * a, y - 0.28 * a)]


def _rarity_badge(rarity, h):
    """高さ約 h ピクセルのレア度バッジ（透明背景のRGBA）。★が増えると横に伸び、レア度が上がると光る。
    きらめきが、はみ出す分の余白があるので、置くときは (x - badge.pad, y - badge.pad) に置く。"""
    c = RARITY_BADGE[rarity]
    k = 3                                                   # 3倍で描いて縮小（なめらかに）
    H = int(h * c["scale"]) * k
    R = 0.30 * H                                            # 星の大きさ
    step = 2.35 * R
    W = int(max(2.4 * H, 1.1 * H + (rarity - 1) * step + 2 * R))
    pad = int(0.36 * H) if c["sparkle"] else 0
    im = Image.new("RGBA", (W + 2 * pad, H + 2 * pad), (0, 0, 0, 0))
    rad = int(0.34 * H)
    # 本体：縦のグラデーション（上が明るい）
    fill = ImageOps.colorize(Image.linear_gradient("L").resize((W, H)), black=c["top"], white=c["base"])
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=rad, fill=255)
    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    body.paste(fill, (0, 0), mask)
    bw = max(2, int(0.05 * H))
    ImageDraw.Draw(body).rounded_rectangle((0, 0, W - 1, H - 1), radius=rad, outline=c["border"] + (255,), width=bw)
    gloss = Image.new("RGBA", (W, H), (0, 0, 0, 0))                      # 光沢：上半分に、うすい白
    ImageDraw.Draw(gloss).rounded_rectangle((bw + 3, bw + 3, W - bw - 4, int(H * 0.48)), radius=int(0.28 * H), fill=(255, 255, 255, 60))
    body = Image.alpha_composite(body, gloss)
    x0 = W / 2 - (rarity - 1) * step / 2
    cy = H / 2 + 0.09 * R
    if c["glow"]:                                                        # 星のまわりの光
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for i in range(rarity):
            gd.polygon(_star_poly(x0 + i * step, cy, R * 1.25, 0), fill=c["glow"] + (210,))
        body = Image.alpha_composite(body, glow.filter(ImageFilter.GaussianBlur(0.12 * H)))
    stars = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for i in range(rarity):
        sd.polygon(_star_poly(x0 + i * step, cy, R, 0), fill=c["star"] + (255,))
    body = Image.alpha_composite(body, stars)
    im.alpha_composite(body, (pad, pad))
    d = ImageDraw.Draw(im)                                               # きらめき（レア度が高いほど多い）
    for fx, fy, fa in [(0.00, -0.02, 0.30), (1.00, 0.06, 0.24), (0.30, 1.06, 0.20), (0.80, 1.04, 0.22), (0.62, -0.06, 0.18)][:c["sparkle"]]:
        d.polygon(_sparkle_poly(pad + fx * W, pad + fy * H, fa * H), fill=(255, 238, 150, 255),
                  outline=(226, 160, 30, 255), width=max(2, int(0.03 * H)))                   # 角の外側にはみ出す、金色のきらめき（白い背景の上でも見える）
    out = im.resize((im.width // k, im.height // k), Image.LANCZOS)
    out.pad = pad // k
    return out


def _rarity_frame(s2, rarity, t):
    """レア度ごとの色の枠（太い帯）。t＝帯の太さ(px)。★1こい紫／★2青／★3金／★4虹色。
    端が欠けても、帯が太いので残る。レア度が高いほど、内側の白い線やきらめきが付く。"""
    if t <= 0 or rarity <= 0:
        return None
    mask = Image.new("L", (s2, s2), 0)
    md = ImageDraw.Draw(mask)
    md.rectangle((0, 0, s2 - 1, s2 - 1), fill=255)
    md.rectangle((t, t, s2 - 1 - t, s2 - 1 - t), fill=0)
    gh = Image.linear_gradient("L").rotate(90).resize((s2, s2))
    gv = Image.linear_gradient("L").resize((s2, s2))
    diag = ImageChops.add(gh, gv, scale=2)                               # 斜めのグラデーション
    if rarity == 1:
        fill = Image.new("RGB", (s2, s2), (60, 52, 137))
    elif rarity == 2:
        fill = ImageOps.colorize(diag, black=(36, 104, 184), white=(128, 186, 236))
    elif rarity == 3:
        fill = ImageOps.colorize(diag, black=(176, 112, 12), white=(190, 128, 20), mid=(255, 232, 140))    # 金属のような金
    else:
        hue = diag.point(lambda v: int(v * 0.86))                         # 虹色
        fill = Image.merge("HSV", (hue, Image.new("L", (s2, s2), 190), Image.new("L", (s2, s2), 255))).convert("RGB")
    frame = Image.new("RGBA", (s2, s2), (0, 0, 0, 0))
    frame.paste(fill, (0, 0), mask)
    d = ImageDraw.Draw(frame)
    if rarity >= 2:
        d.rectangle((t, t, s2 - 1 - t, s2 - 1 - t), outline=(255, 255, 255, 235), width=max(2, int(t * 0.10)))   # 内側の細い白線
    if rarity >= 4:
        for cx, cy in [(t, t), (s2 - 1 - t, t), (t, s2 - 1 - t), (s2 - 1 - t, s2 - 1 - t)]:                     # 四隅のきらめき
            d.polygon(_sparkle_poly(cx, cy, int(t * 1.25)), fill=(255, 255, 255, 255))
    return frame


def _sticker_classic(char_img, name, title, rarity):
    """従来：白い台紙・枠線・左上の★・診断名つき"""
    fp = find_font()
    s = PX
    sticker = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    big = Image.new("L", (s * 2, s * 2), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, s * 2 - 1, s * 2 - 1), radius=150, fill=255)
    sticker.paste((255, 255, 255, 255), (0, 0), big.resize((s, s), Image.LANCZOS))

    d = ImageDraw.Draw(sticker)
    bw = RARITY_BORDER[rarity]                                    # レア度で縁が太く・色付きになる
    bcol = (225, 225, 225) if rarity == 1 else RARITY_COLOR[rarity]
    d.rounded_rectangle((2, 2, s - 3, s - 3), radius=75, outline=bcol + (255,), width=bw)
    if rarity > 0:                                                # 左上にレア度のバッジ
        bd = _rarity_badge(rarity, int(s * 0.085))
        sticker.alpha_composite(bd, (bw + 14 - bd.pad, bw + 10 - bd.pad))

    ill = char_img.copy()
    ill.thumbnail((int(s * 0.68), int(s * 0.68)), Image.LANCZOS)
    sticker.alpha_composite(ill, ((s - ill.width) // 2, int(s * 0.03)))

    f, b = _fit_font(d, name, fp, int(s * 0.16), int(s * 0.86))
    d.text(((s - (b[2] - b[0])) // 2 - b[0], int(s * 0.715)), name, font=f, fill=(70, 70, 70, 255))
    f2, b2 = _fit_font(d, title, fp, int(s * 0.065), int(s * 0.88))
    d.text(((s - (b2[2] - b2[0])) // 2 - b2[0], int(s * 0.90)), title, font=f2, fill=(130, 130, 130, 255))
    return sticker


def _sticker_full(layers, name, rarity):
    """フル：背景は端まで塗り、きゅー太を大きく、名前は太い文字で絵の中に。枠線・診断名・丸い角はなし。
    名前・きゅー太・★は、端から SAFE_MM より内側に置く（印刷で端が欠けても消えないように）。"""
    fp = find_font()
    k = 2                                                     # 2倍で描いて縮小（なめらかに）
    s2 = PX * k
    base = Image.new("RGBA", (s2, s2), (255, 255, 255, 255))
    if STICKER_BG == "art" or layers.get("season"):           # 白い背景が基本。季節の絵は、絵を端まで使う
        base = Image.alpha_composite(base, layers["bg"].convert("RGBA").resize((s2, s2), Image.LANCZOS))
    safe = round(SAFE_MM / 25.4 * DPI * k)
    frame_px = round(FRAME_MM / 25.4 * DPI * k) if rarity > 0 else 0                # レア度ごとの色の枠
    fr = _rarity_frame(s2, rarity, frame_px)
    if fr is not None:
        base = Image.alpha_composite(base, fr)
        safe = max(safe, frame_px + round(0.5 / 25.4 * DPI * k))                    # 中身は、枠の内側に
    name_h = int(0.17 * s2)                                   # 名前の文字の大きさ（シールの約17%）
    d = ImageDraw.Draw(base)
    art = layers.get("art")
    badge = _rarity_badge(rarity, int(0.10 * s2)) if rarity > 0 else None      # レア度のバッジ（左上の安全な内側）
    bpad = badge.pad if badge is not None else 0
    if art is not None:
        box = art.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
        a0 = art.crop(box) if box else art
        bw_, bh_ = s2 - 2 * safe, int(s2 - 2 * safe - name_h * 0.7)         # 名前に少しかぶせて、きゅー太を大きく
        sc = min(bw_ / a0.width, bh_ / a0.height)
        pad = int(0.012 * s2)
        brect = (safe - pad, safe - pad, safe + badge.width - 2 * bpad + pad, safe + badge.height - 2 * bpad + pad) if badge else None
        for _try in range(12):
            a = a0.resize((max(1, round(a0.width * sc)), max(1, round(a0.height * sc))), Image.LANCZOS)
            pos = ((s2 - a.width) // 2, safe + bh_ - a.height)
            if brect is None:
                break
            probe = Image.new("L", (s2, s2), 0)                              # バッジと重なるなら、少し小さくする
            probe.paste(a.getchannel("A").point(lambda v: 255 if v > 20 else 0), pos)
            if probe.crop(brect).getbbox() is None:
                break
            sc *= 0.95
        base.alpha_composite(a, pos)
    f, b = _fit_font(d, name, fp, name_h, s2 - 2 * safe)
    sw = max(2, int(f.size * 0.12))
    d.text(((s2 - (b[2] - b[0])) // 2 - b[0], s2 - safe - b[3]), name, font=f, fill=(60, 60, 60, 255),
           stroke_width=sw, stroke_fill=(255, 255, 255, 255))
    if badge is not None:
        base.alpha_composite(badge, (safe - bpad, safe - bpad))
    return base.resize((PX, PX), Image.LANCZOS)


def make_sticker(char_img, name, title, number, save=True, rarity=1):
    """印刷用のシール画像を作る（大きさ・解像度・レイアウトは管理者モードの設定）。"""
    layers = getattr(char_img, "layers", None)
    if STICKER_LAYOUT == "full" and layers is not None:
        sticker = _sticker_full(layers, name, rarity)
    else:
        sticker = _sticker_classic(char_img, name, title, rarity)
    path = None
    if save:
        OUTPUT.mkdir(exist_ok=True)
        path = OUTPUT / f"{number:03d}_{datetime.now():%H%M%S}.png"
        sticker.save(path, dpi=(DPI, DPI))
    return sticker, path


def make_print_tests(mm=None, folder=None):
    """印刷の実測テスト画像を3枚作る（端が何mm欠けるか／小さい文字・細い線の見え方／色の出方）。
    実際のプリンタで印刷して、欠け方を見て、SAFE_MM を決める。"""
    mm = mm or STICKER_MM
    out = Path(folder) if folder else OUTPUT / "print_test"
    out.mkdir(parents=True, exist_ok=True)
    k = 3
    m = DPI / 25.4 * k                                        # 1mmあたりのピクセル数
    s = round(mm * DPI / 25.4)
    s2 = s * k
    fp = find_font()
    paths = []

    def save(img, name):
        p = out / f"test{mm}mm_{name}.png"
        img.resize((s, s), Image.LANCZOS).convert("RGB").save(p, dpi=(DPI, DPI))
        paths.append(p)

    lw = max(2, round(0.22 * m))
    # A：端の見え方（外側から 赤0.5 橙1.0 黄1.5 緑2.0 青緑2.5 青3.0 紫4.0 mm）
    im = Image.new("RGB", (s2, s2), "white"); d = ImageDraw.Draw(im)
    for mmv, col in [(0.5, (230, 40, 40)), (1.0, (255, 140, 0)), (1.5, (210, 170, 0)), (2.0, (40, 170, 60)),
                     (2.5, (0, 160, 170)), (3.0, (40, 90, 230)), (4.0, (150, 50, 200))]:
        i = round(mmv * m)
        d.rectangle([i, i, s2 - 1 - i, s2 - 1 - i], outline=col, width=lw)
    cs = round(3 * m)
    for x, y in [(0, 0), (s2 - cs, 0), (0, s2 - cs), (s2 - cs, s2 - cs)]:       # 四隅の黒い四角（3mm）
        d.rectangle([x, y, x + cs - 1, y + cs - 1], fill=(0, 0, 0))
    c, dm = s2 / 2, mm * 0.6 * m
    d.ellipse([c - dm / 2, c - dm / 2, c + dm / 2, c + dm / 2], outline=(0, 0, 0), width=lw)    # 直径=テープ幅の60%の丸
    d.line([(c - dm / 2, c), (c + dm / 2, c)], fill=(0, 0, 0), width=lw)
    d.line([(c, c - dm / 2), (c, c + dm / 2)], fill=(0, 0, 0), width=lw)
    save(im, "A_edges")
    # B：文字の大きさ（1.5 / 2 / 2.5 / 3 / 4 mm）
    im = Image.new("RGB", (s2, s2), "white"); d = ImageDraw.Draw(im)
    y = round(3 * m)
    for h in (1.5, 2.0, 2.5, 3.0, 4.0):
        f = ImageFont.truetype(fp, round(h * m))
        d.text((round(3 * m), y), "きゅー太", font=f, fill=(0, 0, 0))
        y += round((h + 1.0) * m)
    save(im, "B_text")
    # C：線の太さ（0.15 / 0.25 / 0.4 / 0.6 / 1.0 mm）、色の見本、黒→白のグラデーション
    im = Image.new("RGB", (s2, s2), "white"); d = ImageDraw.Draw(im)
    x0, x1, y = round(3 * m), s2 - round(3 * m), round(3 * m)
    for w_mm in (0.15, 0.25, 0.4, 0.6, 1.0):
        d.rectangle([x0, y, x1, y + max(1, round(w_mm * m)) - 1], fill=(0, 0, 0))
        y += round((w_mm + 1.2) * m)
    pal = [(255, 244, 190), (200, 230, 255), (255, 215, 230), (210, 240, 210), (140, 85, 205), (255, 168, 40), (230, 40, 40), (60, 60, 60)]
    cw = (x1 - x0) // len(pal)
    for i, col in enumerate(pal):
        d.rectangle([x0 + i * cw, y, x0 + (i + 1) * cw - 1, y + round(3.5 * m)], fill=col)
    y += round(5 * m)
    for xx in range(x0, x1):
        v = round(255 * (xx - x0) / max(1, x1 - x0 - 1))
        d.line([(xx, y), (xx, y + round(3 * m))], fill=(v, v, v))
    save(im, "C_lines_colors")
    return paths



# =====================================================================
# 管理者モードの設定（main.py の管理者画面から変えられる。settings.json に保存される）
# =====================================================================
SETTINGS_FILE = APP_DIR / "settings.json"
LOG_FILE = OUTPUT / "log.csv"
DEFAULT_SETTINGS = {
    "rarity_weights": {"1": 60, "2": 30, "3": 9, "4": 1},        # ★ごとの出やすさ（全体に対する割合で計算される）
    "acc_none": {"1": 0.40, "2": 0.25, "3": 0.10, "4": 0.0},     # 小物が「なし」になる確率
    "acc_kinds": ["flower", "ribbon", "catears", "star", "crown"],      # 使う小物
    "season": "auto",                                             # "auto" / "none" / "halloween"
    "season_birthday": True,                                      # 誕生日が特別な日の子を特別版にする
    "result_mode": "random",                                      # 結果の決め方："random" / "fixed" / "name"
    "sticker_layout": "full",                                     # "full"＝フル（枠なし・名前だけ）／"classic"＝従来
    "sticker_mm": 50,                                             # シールの大きさ（mm角）
    "safe_mm": 3.0,                                               # 端から何mm内側に置くか
    "sticker_bg": "white",                                        # フルレイアウトの背景："white" / "art"
    "frame_mm": 3.0,                                              # 色の枠の太さ（mm。0でなし）
    "dpi": 313,                                                   # 印刷解像度（VC-500Wは313）
    "force_rarity": None,                                         # テスト用：1〜4で★を固定
    "idle_sec": 60,                                               # 放置でタイトルに戻る秒数
    "pin": "1234",                                                # 管理者画面の暗証番号（settings.json で変えられる）
}
SETTINGS = {}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def apply_settings(st=None):
    """設定を、くじ引きの仕組み（このファイルの変数）に反映する"""
    global RARITY_STEPS, ACC_NONE, ACC_KINDS, SEASON, SEASON_BIRTHDAY, FORCE_RARITY, RESULT_MODE
    global STICKER_LAYOUT, STICKER_MM, SAFE_MM, DPI, PX, STICKER_BG, FRAME_MM
    st = SETTINGS if st is None else st
    w = {k: max(0.0, float(st["rarity_weights"].get(str(k), 0))) for k in (1, 2, 3, 4)}
    tot = sum(w.values()) or 1.0
    p = {k: w[k] / tot for k in w}
    RARITY_STEPS = [(p[4], 4), (p[4] + p[3], 3), (p[4] + p[3] + p[2], 2)]       # それ以外は★1
    ACC_NONE = {k: min(1.0, max(0.0, float(st["acc_none"].get(str(k), 0)))) for k in (1, 2, 3, 4)}
    ACC_KINDS = [k for k in st["acc_kinds"] if k in ACC_ALLOWED]
    SEASON = st["season"] if st["season"] in ("auto", "none") or st["season"] in SEASONS else "auto"
    SEASON_BIRTHDAY = bool(st["season_birthday"])
    RESULT_MODE = st["result_mode"] if st["result_mode"] in ("random", "fixed", "name") else "random"
    STICKER_LAYOUT = st["sticker_layout"] if st["sticker_layout"] in ("full", "classic") else "full"
    STICKER_MM = max(15, min(100, int(st["sticker_mm"])))
    SAFE_MM = max(0.0, min(8.0, float(st["safe_mm"])))
    STICKER_BG = st["sticker_bg"] if st["sticker_bg"] in ("white", "art") else "white"
    FRAME_MM = max(0.0, min(6.0, float(st["frame_mm"])))
    DPI = int(st["dpi"]) if int(st["dpi"]) in (300, 313) else 313
    PX = round(STICKER_MM / 25.4 * DPI)
    FORCE_RARITY = st["force_rarity"] if st["force_rarity"] in (1, 2, 3, 4) else None


def load_settings():
    global SETTINGS
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.exists() else {}
    except Exception:
        data = {}
    kinds = data.get("acc_kinds")
    if isinstance(kinds, list) and "headband" in kinds:                 # カチューシャは廃止 → 王冠に置きかえ
        data["acc_kinds"] = list(dict.fromkeys("crown" if k == "headband" else k for k in kinds))
    SETTINGS = _merge(DEFAULT_SETTINGS, data)
    apply_settings(SETTINGS)
    return SETTINGS


def save_settings():
    try:
        SETTINGS_FILE.write_text(json.dumps(SETTINGS, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def log_sticker(number, rarity, pose="", acc="", season=""):
    """作ったシールを1行記録する（名前は記録しない）。Excelで開ける。"""
    OUTPUT.mkdir(exist_ok=True)
    new = not LOG_FILE.exists()
    with open(LOG_FILE, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["番号", "日時", "★", "ポーズ", "小物", "季節"])
        w.writerow([number, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), rarity, pose, acc or "なし", season or ""])


def stats():
    """記録から、シールの数と★ごとの数を数える（★0＝季節の特別版）"""
    out = {"total": 0, "by": {}}
    if LOG_FILE.exists():
        with open(LOG_FILE, encoding="utf-8-sig", newline="") as f:
            for row in list(csv.reader(f))[1:]:
                try:
                    out["total"] += 1
                    out["by"][int(row[2])] = out["by"].get(int(row[2]), 0) + 1
                except Exception:
                    pass
    return out


def reset_numbers():
    """番号を1番に戻す：今あるシール画像と記録を、output/backup_日時 に移す"""
    OUTPUT.mkdir(exist_ok=True)
    files = list(OUTPUT.glob("*.png")) + ([LOG_FILE] if LOG_FILE.exists() else [])
    if not files:
        return None
    dest = OUTPUT / f"backup_{datetime.now():%Y%m%d_%H%M%S}"
    dest.mkdir()
    for p in files:
        shutil.move(str(p), dest / p.name)
    return dest


def make_test_stickers():
    """印刷テスト用に、★1〜★4（と季節版）を1枚ずつ output/test に作る。番号は増えない。"""
    global FORCE_RARITY
    out = OUTPUT / "test"
    out.mkdir(parents=True, exist_ok=True)
    saved, paths = FORCE_RARITY, []
    try:
        for lv, (m, d) in zip((1, 2, 3, 4), ((1, 1), (2, 2), (3, 3), (4, 4))):
            FORCE_RARITY = lv
            img, ch, rng, rar = compose_character(m, d, "ピンク")
            f = make_fortune(ch, rng, "ピンク", rar)
            st, _ = make_sticker(img, "テスト", f["title"], 0, save=False, rarity=rar)
            p = out / f"test_star{lv}.png"
            st.save(p, dpi=(DPI, DPI))
            paths.append(p)
        for name, v in SEASONS.items():
            if _poses(SEASON_DIR / name):
                m, d = v.get("birthday", v["from"])
                img, ch, rng, rar = _compose_season(m, d, "ピンク", random.Random(1), name)
                f = make_fortune(ch, rng, "ピンク", rar)
                st, _ = make_sticker(img, "テスト", f["title"], 0, save=False, rarity=rar)
                p = out / f"test_{name}.png"
                st.save(p, dpi=(DPI, DPI))
                paths.append(p)
    finally:
        FORCE_RARITY = saved
    return paths


load_settings()

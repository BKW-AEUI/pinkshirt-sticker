"""ピンクシャツデー用：誕生日 → ビーバーを決める・メッセージを選ぶ・シールを作って保存する。
kyuta.py の部品を少し使うだけで、kyuta.py そのものは書きかえません。

シール（50mm角）: 白い背景 → 大きいハート（3種類）→ ビーバー → メッセージ（こいピンク＋白いふち）
誕生日で決まるもの: ポーズ と ハートの種類（同じ誕生日なら、いつでも同じ）
毎回ランダム: メッセージ"""
import math, random
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw
import kyuta as K

# ---- ここを変えると、見た目や文字が変わります ----
CHAR_NAME = "ビーバー"            # 画面に出るキャラの名前
SEED_TAG = "pinkshirt"           # この文字を変えると「誕生日とビーバーの組み合わせ」が全部入れかわる
POSE_DIR = K.BASE / "assets" / "beaver"   # ビーバーのポーズの絵（透過PNG）
MESSAGES = [                     # シールに入るメッセージ（毎回この中からランダム）
    "いじめゼロ！",
    "NO MORE いじめ",
    "いじめストップ！",
    "ひとりじゃないよ",
    "おもいやり",
    "ピンクシャツデー",
]
SKIP_MESSAGE = {"stop": ["いじめストップ！"]}   # このポーズのときは出さないメッセージ（絵と同じことを言うため）
POSE_SCALE = {}                  # ポーズごとの大きさの調整（例: {"sit": 0.95}）。ふつうは 1.0
TEXT_COLOR = (220, 50, 120)      # メッセージの文字の色
HEARTS = {                       # 後ろの大きいハート（名前: 色）
    "plain": (255, 205, 225),    # うすいピンク
    "deep": (255, 160, 200),     # こいめのピンク（ふちどりつき）
    "small": (255, 215, 230),    # うすいピンク＋まわりに小さいハート
}
HEART_LINE = (235, 90, 150)      # 「deep」のふちどりの色
SMALL_HEART = (255, 190, 215)    # 「small」の小さいハートの色


def all_poses():
    """ポーズの絵の一覧。assets/beaver が無いときは、前のきゅー太の絵を使う"""
    if POSE_DIR.exists():
        poses = sorted(p for p in POSE_DIR.glob("*.png"))
        if poses:
            return poses
    seen, out = set(), []
    for folder in [K.CHARS / f"r{lv}" for lv in range(1, 5)] + [K.CHARS]:
        for p in K._poses(folder):
            if p.stem not in seen:
                seen.add(p.stem); out.append(p)
    return sorted(out)


def acc_choices():
    """（きゅー太のときの小物。ビーバー版では使っていない。管理者モードの表示のために残している）"""
    return [None] + list(K.ACC_KINDS)


def count_patterns():
    """組み合わせが何通りあるか（ポーズ × ハートの種類）"""
    return len(all_poses()) * len(HEARTS)


def compose(month, day):
    """誕生日 → (ビーバーの絵, 情報)。「誕生日で決める」なら、同じ誕生日はいつでも同じポーズ・同じハート。
    「毎回ランダム」なら、誕生日に関係なく毎回くじ引き。"""
    mode = K.SETTINGS.get("pick_mode", "birthday")      # 管理者モードで切りかえ：birthday＝誕生日で決める／random＝毎回ランダム
    rng = random.Random() if mode == "random" else random.Random(K.make_seed(month, day, SEED_TAG))
    poses = all_poses()
    if not poses:
        raise FileNotFoundError("ポーズの絵がありません（assets/beaver に入れてください）")
    pose = rng.choice(poses)
    heart = rng.choice(list(HEARTS))
    art = Image.open(pose).convert("RGBA")
    box = art.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    art = art.crop(box) if box else art                    # まわりの透明な余白を切りとる
    art.layers = {"art": art, "heart": heart, "pose": pose.stem}
    return art, {"pose": pose.stem, "heart": heart, "acc": heart, "mode": mode}


def pick_message(before=None, pose=None):
    """メッセージを毎回ランダムに選ぶ（すぐ前の子と同じにしない／ポーズと同じことを言うものは出さない）"""
    skip = set(SKIP_MESSAGE.get(pose, []))
    cands = [m for m in MESSAGES if m not in skip and m != before] or [m for m in MESSAGES if m not in skip] or MESSAGES
    return random.SystemRandom().choice(cands)


# ---------------- シールを描く ----------------
def heart_pts(cx, cy, size, n=160):
    pts = []
    for i in range(n):
        t = i / n * math.tau
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * size / 32, cy - y * size / 32))
    return pts


def _background(kind, S):
    im = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    cx, cy, sz = S / 2, S * 0.47, S * 0.95
    if kind == "small":                                  # まわりに小さいハート（位置はいつも同じ）
        r = random.Random(3)
        for _ in range(14):
            x, y = r.uniform(S * 0.05, S * 0.95), r.uniform(S * 0.05, S * 0.62)
            d.polygon(heart_pts(x, y, r.uniform(S * 0.04, S * 0.075)), fill=SMALL_HEART)
    big = heart_pts(cx, cy, sz)
    d.polygon(big, fill=HEARTS.get(kind, HEARTS["plain"]))
    if kind == "deep":
        d.line(big + [big[0]], fill=HEART_LINE, width=max(2, round(S * 0.011)), joint="curve")
    return im


FUR = (193, 166, 147)            # ビーバーの毛の色（まんなかに置くときの目じるし）
_center_cache = {}


def body_center_x(a0, key=None):
    """ビーバーの体（茶色い毛のところ）の、横のまんなか（0〜1）。持ち物があっても体がまんなかに来るようにする"""
    if key in _center_cache:
        return _center_cache[key]
    small = a0.copy(); small.thumbnail((400, 400))
    w = small.width
    xs, n = 0, 0
    for i, (r, g, b, al) in enumerate(small.convert("RGBA").getdata()):     # 毛の色の点だけを数える
        if al > 200 and abs(r - FUR[0]) + abs(g - FUR[1]) + abs(b - FUR[2]) < 45:
            xs += i % w; n += 1
    c = (xs / n + 0.5) / w if n > 100 else 0.5
    if key is not None:
        _center_cache[key] = c
    return c


def _text_layer(message, size_px, max_w):
    """メッセージを、色がついているところだけの大きさで作る（「！」の右のすきまなどで、ずれないように）"""
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    f, _ = K._fit_font(probe, message, K.find_font(), size_px, max_w)
    sw = max(2, int(f.size * 0.14))
    b = probe.textbbox((0, 0), message, font=f, stroke_width=sw)
    im = Image.new("RGBA", (b[2] - b[0] + 4 * sw, b[3] - b[1] + 4 * sw), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2 * sw - b[0], 2 * sw - b[1]), message, font=f, fill=TEXT_COLOR + (255,),
                            stroke_width=sw, stroke_fill=(255, 255, 255, 255))
    box = im.getchannel("A").getbbox()
    return im.crop(box) if box else im


def make_sticker(art, message):
    """印刷用のシール画像（50mm角・313dpi。大きさは管理者モードの設定に合わせる）。保存はしない。"""
    layers = getattr(art, "layers", {})
    k = 2                                                # 2倍で描いて、なめらかに縮める
    S = K.PX * k
    base = _background(layers.get("heart", "plain"), S)
    a0 = layers.get("art", art)
    safe = round(K.SAFE_MM / 25.4 * K.DPI * k)          # 端から欠けないための余白
    text_h = int(0.15 * S)                               # メッセージの文字の高さ（シールの約15%）
    gap = int(0.01 * S)
    bw, bh = S - 2 * safe, S - 2 * safe - text_h - gap   # ビーバーを入れる枠（メッセージとは重ならない）
    sc = min(bw / a0.width, bh / a0.height) * POSE_SCALE.get(layers.get("pose"), 1.0)
    a = a0.resize((max(1, round(a0.width * sc)), max(1, round(a0.height * sc))), Image.LANCZOS)
    t = _text_layer(message, text_h, S - 2 * safe)
    # 上下：ビーバーと文字をひとかたまりにして、まんなかに
    total = a.height + gap + t.height
    top = max(safe, (S - total) // 2)
    # 左右：ビーバーは体（毛）のまんなかを、シールのまんなかに（はみ出しそうなら内側にもどす）
    cx = body_center_x(a0, layers.get("pose")) * a.width
    x = round(S / 2 - cx)
    x = min(max(x, safe), S - safe - a.width) if a.width <= S - 2 * safe else (S - a.width) // 2
    base.alpha_composite(a, (x, top))
    base.alpha_composite(t, ((S - t.width) // 2, top + a.height + gap))
    return base.resize((K.PX, K.PX), Image.LANCZOS)


def save_sticker(sticker):
    """シールを output に保存して、(番号, 保存した場所) を返す。誕生日は保存しない。"""
    number = K.next_number()
    K.OUTPUT.mkdir(exist_ok=True)
    path = K.OUTPUT / f"{number:03d}_{datetime.now():%H%M%S}.png"
    sticker.convert("RGB").save(path, dpi=(K.DPI, K.DPI))
    return number, path


def send_to_printer(path):
    """プリンターに送る。今はまだ何もしない（保存だけ）。
    印刷テストが終わったら、ここに VC-500W へ送る処理を入れる。"""
    return False

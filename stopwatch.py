"""裏でこっそり時間をはかって、1人1行で output/timing.csv に保存する（画面には出ない）。
エクセルでもGoogleスプレッドシートでも開けます。名前・誕生日は記録しません。

1人の流れ: はじめる → 月 → 日 → できたよ → いんさつ → いんさつ終わり → おわり
時間は「はじめる」を押してからの秒数（小数1けた）。とちゅうでやめた人は、そこまで。"""
import csv, time
from datetime import datetime
import kyuta as K

FILE = K.OUTPUT / "timing.csv"
STEPS = [("month", "月まで(秒)"), ("day", "日まで(秒)"), ("result", "できたよまで(秒)"),
         ("print", "いんさつを押すまで(秒)"), ("quizdone", "クイズを全部答えるまで(秒)"),
         ("printdone", "いんさつ終わりまで(秒)"), ("end", "おわりまで(秒)")]
HEADER = (["日付", "はじめた時刻"] + [lab for _, lab in STEPS] +
          ["終わり方", "とちゅうでやめた画面", "もどるの回数", "シールの番号", "ポーズ", "ハート", "決め方", "メッセージ",
           "クイズ1", "クイズ2", "クイズ3", "クイズ4", "クイズ5"])
STATE_NAME = {"title": "はじめる", "month": "なんがつ", "day": "なんにち", "making": "つくっている", "result": "できたよ",
              "printing": "いんさつ中", "done": "うけとってね", "error": "エラー"}

_pending = []        # エクセルで開いていて書けなかった行（次に書けるときに、まとめて書く）
current = None       # いまの人の記録


def start():
    """「はじめる」を押したときに呼ぶ"""
    global current
    current = {"t0": time.time(), "start": datetime.now(), "marks": {}, "back": 0, "info": {}, "quiz": [], "number": ""}


def mark(step):
    """区切りの時刻を記録する（同じ区切りは、さいごの時刻にする）"""
    if current is not None:
        current["marks"][step] = round(time.time() - current["t0"], 1)


def back():
    if current is not None:
        current["back"] += 1


def note(**kw):
    """ポーズ・メッセージ・シールの番号などを記録する"""
    if current is not None:
        for k, v in kw.items():
            if k == "number":
                current["number"] = v
            else:
                current["info"][k] = v


def quiz(text):
    if current is not None:
        current["quiz"].append(text)


def finish(reason, state=None):
    """1人分を CSV に1行書いて、記録をおわる。reason: おわり／放置／もどる／エラー など"""
    global current
    if current is None:
        return
    c, current = current, None
    c["marks"]["end"] = round(time.time() - c["t0"], 1)
    quit_at = "" if reason == "おわり" or state in (None, "done") else STATE_NAME.get(state, state or "")
    i = c["info"]
    row = ([c["start"].strftime("%Y-%m-%d"), c["start"].strftime("%H:%M:%S")] +
           [c["marks"].get(k, "") for k, _ in STEPS] +
           [reason, quit_at, c["back"], c["number"], i.get("pose", ""), i.get("heart", ""),
            {"random": "ランダム", "birthday": "誕生日"}.get(i.get("mode"), ""), i.get("message", "")] +
           (c["quiz"] + [""] * 5)[:5])
    _pending.append(row)
    flush()


def flush():
    """たまっている行を書く。エクセルで開いていて書けないときは、あとでもう一度ためす"""
    if not _pending:
        return True
    try:
        K.OUTPUT.mkdir(exist_ok=True)
        new = not FILE.exists()
        with open(FILE, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(HEADER)
            w.writerows(_pending)
        _pending.clear()
        return True
    except Exception:
        return False


def pending_count():
    return len(_pending)


def summary():
    """管理者モード用：人数・最後までいった人数・平均の時間"""
    out = {"total": 0, "done": 0, "quit": 0, "avg_total": None, "avg_print": None, "avg_select": None}
    if not FILE.exists():
        return out
    try:
        with open(FILE, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except Exception:
        return out
    num = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None
    done = [r for r in rows if r.get("終わり方") == "おわり" or num(r, "いんさつ終わりまで(秒)") is not None]
    out.update(total=len(rows), done=len(done), quit=len(rows) - len(done))
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    out["avg_total"] = avg([x for x in (num(r, "いんさつ終わりまで(秒)") for r in done) if x is not None])
    out["avg_select"] = avg([x for x in (num(r, "できたよまで(秒)") for r in rows) if x is not None])
    out["avg_print"] = avg([x for x in (num(r, "いんさつを押すまで(秒)") for r in rows) if x is not None])
    return out

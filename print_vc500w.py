"""VC-500W に Python から印刷するテスト（方法1：USB＋Windowsのドライバー）
最初に1回だけ:  pip install pywin32

使い方（pinkshirt フォルダで）:
  python print_vc500w.py --list          つながっているプリンターの名前を見る
  python print_vc500w.py --info          VC-500W の用紙の設定と、印刷できる範囲を見る（印刷はしない）
  python print_vc500w.py                 端の見え方テスト（A_edges）を1枚印刷する
  python print_vc500w.py 画像.png        好きな画像を1枚印刷する
  python print_vc500w.py --count 3       3枚つづけて印刷して、時間をはかる
結果は print_log.txt にも残ります。"""
import argparse, sys, time
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageWin

try:
    import win32print, win32ui
except ImportError:
    sys.exit("pywin32 が入っていません。  pip install pywin32  を実行してください")

# GetDeviceCaps で使う番号（Windowsで決まっている値）
HORZRES, VERTRES, LOGPIXELSX, LOGPIXELSY = 8, 10, 88, 90
PHYSICALWIDTH, PHYSICALHEIGHT, PHYSICALOFFSETX, PHYSICALOFFSETY = 110, 111, 112, 113
LOG = Path(__file__).parent / "print_log.txt"


def log(msg):
    print(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")


def printers():
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return [p[2] for p in win32print.EnumPrinters(flags)]


def find_printer(part="VC-500W"):
    for name in printers():
        if part.lower() in name.lower():
            return name
    sys.exit(f"「{part}」という名前のプリンターが見つかりません。--list で名前を確かめてください")


def info(name):
    """用紙の設定と、実際に印刷できる範囲（mm）を表示する"""
    h = win32print.OpenPrinter(name)
    try:
        dm = win32print.GetPrinter(h, 2)["pDevMode"]
        log(f"プリンター: {name}")
        log(f"  用紙の名前: {getattr(dm, 'FormName', '?')}  用紙番号: {dm.PaperSize}  "
            f"用紙の幅×長さ（設定）: {dm.PaperWidth / 10:.1f} × {dm.PaperLength / 10:.1f} mm  向き: {dm.Orientation}")
    finally:
        win32print.ClosePrinter(h)
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(name)
    try:
        dx, dy = dc.GetDeviceCaps(LOGPIXELSX), dc.GetDeviceCaps(LOGPIXELSY)
        mm = lambda px, d: px / d * 25.4
        pw, ph = dc.GetDeviceCaps(PHYSICALWIDTH), dc.GetDeviceCaps(PHYSICALHEIGHT)
        w, hh = dc.GetDeviceCaps(HORZRES), dc.GetDeviceCaps(VERTRES)
        ox, oy = dc.GetDeviceCaps(PHYSICALOFFSETX), dc.GetDeviceCaps(PHYSICALOFFSETY)
        log(f"  解像度: {dx} × {dy} dpi")
        log(f"  用紙ぜんぶ:     {mm(pw, dx):.1f} × {mm(ph, dy):.1f} mm（{pw} × {ph} px）")
        log(f"  印刷できる範囲: {mm(w, dx):.1f} × {mm(hh, dy):.1f} mm（{w} × {hh} px）")
        log(f"  左の余白 {mm(ox, dx):.1f} mm / 上の余白 {mm(oy, dy):.1f} mm"
            f" / 右の余白 {mm(pw - w - ox, dx):.1f} mm / 下の余白 {mm(ph - hh - oy, dy):.1f} mm")
        return w, hh
    finally:
        dc.DeleteDC()


def wait_job(name, timeout=300):
    """ドライバーの順番待ち（スプール）が空になるまで待つ。空になった＝データをプリンターに送りおわった"""
    h = win32print.OpenPrinter(name)
    t0 = time.time()
    try:
        while time.time() - t0 < timeout:
            if not win32print.EnumJobs(h, 0, 99, 1):
                return time.time() - t0
            time.sleep(0.5)
        return None
    finally:
        win32print.ClosePrinter(h)


def print_image(name, path):
    """画像を、印刷できる範囲のまんなかに、たて横の比をかえずにいっぱいまで大きくして印刷する"""
    img = Image.open(path).convert("RGB")
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(name)
    try:
        w, h = dc.GetDeviceCaps(HORZRES), dc.GetDeviceCaps(VERTRES)
        sc = min(w / img.width, h / img.height)
        tw, th = round(img.width * sc), round(img.height * sc)
        x, y = (w - tw) // 2, (h - th) // 2
        dc.StartDoc(f"pinkshirt {Path(path).name}")
        dc.StartPage()
        ImageWin.Dib(img).draw(dc.GetHandleOutput(), (x, y, x + tw, y + th))
        dc.EndPage()
        dc.EndDoc()
    finally:
        dc.DeleteDC()


def default_image():
    """宿題の「端の見え方テスト」画像（無ければ作る）"""
    try:
        import kyuta as K
        p = K.OUTPUT / "print_test" / f"test{K.STICKER_MM}mm_A_edges.png"
        if not p.exists():
            K.make_print_tests()
        return p
    except Exception as e:
        sys.exit(f"テスト画像を作れませんでした（{e}）。印刷したい画像のファイル名を指定してください")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", help="印刷する画像（省略すると端の見え方テスト）")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--printer", default="VC-500W", help="プリンター名の一部")
    a = ap.parse_args()

    if a.list:
        for n in printers(): print(" -", n)
        return
    name = find_printer(a.printer)
    info(name)
    if a.info:
        return
    path = Path(a.image) if a.image else default_image()
    log(f"印刷する画像: {path}")
    for i in range(a.count):
        t0 = time.time()
        print_image(name, path)
        log(f"  {i + 1}枚目：Windowsに送った（{time.time() - t0:.1f}秒）。プリンターに送りおわるのを待っています…")
        sent = wait_job(name)
        log(f"  {i + 1}枚目：プリンターに送りおわり＝{sent:.1f}秒" if sent is not None else f"  {i + 1}枚目：5分たっても送りおわりません（紙・電源を見てください）")
    log("※ シールが出てくるまでの時間は、ストップウォッチでもはかってください（送りおわり＝出てきた、ではありません）")


if __name__ == "__main__":
    main()

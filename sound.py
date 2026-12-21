"""「できたよ！」の画面で鳴らす、短いチャイム（キラキラ・ベルの音）。
音のファイルは使わず、プログラムで作ります（ライセンスの心配なし）。
assets/sounds/dekita.wav を置くと、そちらの音を使います（自分で用意した効果音にしたいとき）。
音が出ないPC（スピーカーなし など）でも、エラーにならずに、だまって何もしません。"""
import array, math
import pygame
import kyuta as K

RATE = 44100
NOTES = [(1567.98, 0.00), (2093.00, 0.09), (2637.02, 0.18)]   # ソ→ド→ミ（高い音を少しずつずらして重ねる）
LENGTH = 0.9                                                   # 音の長さ（秒）
CUSTOM = K.BASE / "assets" / "sounds" / "dekita.wav"

_sound = None
_ready = None


def _make_chime(rate=RATE, ch=2):
    """ベルのような音を作る（はじめにカンと鳴って、すっと消える）。音の形式は、PCの音の設定に合わせる"""
    n = int(rate * LENGTH)
    mono = [0.0] * n
    for freq, start in NOTES:
        s0 = int(start * rate)
        for i in range(s0, n):
            t = (i - s0) / rate
            env = math.exp(-t * 6.0) * min(1.0, t / 0.004)        # すぐ立ち上がって、だんだん小さく
            v = (math.sin(math.tau * freq * t) + 0.35 * math.sin(math.tau * freq * 2.76 * t) * math.exp(-t * 14)) * env
            mono[i] += v * 7000
    fade = int(rate * 0.05)                                     # 最後はなめらかに 0 に
    for i in range(n - fade, n):
        mono[i] *= (n - i) / fade
    buf = array.array("h", (max(-32767, min(32767, int(mono[i // ch]))) for i in range(n * ch)))
    return pygame.mixer.Sound(buffer=buf.tobytes())


def _init():
    global _sound, _ready
    if _ready is not None:
        return _ready
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=RATE, size=-16, channels=2)
        freq, size, ch = pygame.mixer.get_init()
        _sound = pygame.mixer.Sound(str(CUSTOM)) if CUSTOM.exists() else _make_chime(freq, ch)
        _ready = True
    except Exception:                                             # 音が出せないPCでは、何もしない
        _sound, _ready = None, False
    return _ready


def play():
    """設定が「鳴らす」なら、1回だけ鳴らす（音量は管理者モードの設定）"""
    S = K.SETTINGS
    if not S.get("sound_on", True) or not _init():
        return
    try:
        _sound.set_volume(max(0, min(100, int(S.get("sound_vol", 50)))) / 100)
        _sound.play()
    except Exception:
        pass

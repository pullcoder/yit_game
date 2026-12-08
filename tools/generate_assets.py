"""
게임에 필요한 효과용 텍스처와 효과음을 절차적으로 생성한다.
외부 파일 없이 직접 합성하므로 라이선스 걱정이 없다.

    python tools/generate_assets.py
"""
import math
import random
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = ROOT / 'assets' / 'textures'
SND_DIR = ROOT / 'assets' / 'sounds'
SR = 22050
rng = random.Random(7)


# ---------------------------------------------------------------- textures
def radial(size, inner, outer, power):
    img = Image.new('L', (size, size))
    px = img.load()
    c = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            t = min(max((d - inner) / (outer - inner), 0), 1)
            px[x, y] = int(255 * (1 - t) ** power)
    return img


def make_textures():
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    # 부드러운 빛 번짐 (횃불, 포션, 마법 구체)
    a = radial(128, 0.0, 1.0, 2.2)
    Image.merge('RGBA', (Image.new('L', a.size, 255),) * 3 + (a,)).save(TEX_DIR / 'glow.png')

    # 불꽃 (위로 길쭉한 형태)
    w, h = 64, 128
    flame = Image.new('L', (w, h))
    px = flame.load()
    for y in range(h):
        for x in range(w):
            ny = y / h                     # 0 = top, 1 = bottom
            width = 0.15 + 0.85 * math.sin(min(ny, 1) * math.pi * 0.62) ** 1.4
            dx = abs(x - w / 2) / (w / 2) / max(width, 0.01)
            v = max(0.0, 1 - dx) * min(1.0, (1 - ny) * 4) * min(1.0, ny * 1.6 + .1)
            px[x, y] = int(255 * min(1, v) ** 1.3)
    flame = flame.filter(ImageFilter.GaussianBlur(2))
    Image.merge('RGBA', (Image.new('L', flame.size, 255),) * 3 + (flame,)).save(TEX_DIR / 'flame.png')

    # 화면 비네트 (가장자리 어둡게)
    vw, vh = 512, 288
    vig = Image.new('L', (vw, vh))
    px = vig.load()
    for y in range(vh):
        for x in range(vw):
            dx = (x - vw / 2) / (vw / 2)
            dy = (y - vh / 2) / (vh / 2)
            d = math.sqrt(dx * dx * .8 + dy * dy)
            px[x, y] = int(255 * min(1, max(0, (d - .55) / .75)) ** 1.6)
    Image.merge('RGBA', (Image.new('L', vig.size, 255),) * 3 + (vig,)).save(TEX_DIR / 'vignette.png')

    # 바닥 충격파 링
    ring = Image.new('L', (256, 256))
    d = ImageDraw.Draw(ring)
    d.ellipse((14, 14, 242, 242), outline=255, width=14)
    ring = ring.filter(ImageFilter.GaussianBlur(5))
    Image.merge('RGBA', (Image.new('L', ring.size, 255),) * 3 + (ring,)).save(TEX_DIR / 'ring.png')

    # 원형 그림자 (발밑 블롭)
    blob = radial(64, 0.2, 1.0, 1.5)
    Image.merge('RGBA', (Image.new('L', blob.size, 0),) * 3 + (blob,)).save(TEX_DIR / 'blob.png')

    # UI 바 그라디언트
    bar = Image.new('L', (4, 64))
    for y in range(64):
        for x in range(4):
            bar.putpixel((x, y), int(255 * (1 - 0.45 * (y / 63) ** 1.2) if y > 6 else 255))
    Image.merge('RGBA', (bar, bar, bar, Image.new('L', bar.size, 255))).save(TEX_DIR / 'bar.png')
    print('textures ->', TEX_DIR)


# ---------------------------------------------------------------- audio helpers
def secs(t):
    return int(t * SR)


def noise(n):
    return [rng.uniform(-1, 1) for _ in range(n)]


def lowpass(sig, cutoff):
    """cutoff: 상수 또는 샘플 인덱스 -> Hz 함수"""
    out, y = [], 0.0
    for i, s in enumerate(sig):
        fc = cutoff(i) if callable(cutoff) else cutoff
        a = 1 - math.exp(-2 * math.pi * fc / SR)
        y += a * (s - y)
        out.append(y)
    return out


def highpass(sig, cutoff):
    lp = lowpass(sig, cutoff)
    return [s - l for s, l in zip(sig, lp)]


def env(n, attack, decay_power=2.0):
    a = max(1, secs(attack))
    return [min(1, i / a) * (1 - i / n) ** decay_power for i in range(n)]


def osc(n, freq, kind='sine', phase=0.0):
    out = []
    for i in range(n):
        f = freq(i) if callable(freq) else freq
        phase += f / SR
        p = phase % 1
        if kind == 'sine':
            out.append(math.sin(2 * math.pi * p))
        elif kind == 'saw':
            out.append(2 * p - 1)
        elif kind == 'square':
            out.append(1 if p < .5 else -1)
        elif kind == 'tri':
            out.append(4 * abs(p - .5) - 1)
    return out


def mul(a, b):
    return [x * y for x, y in zip(a, b)]


def mix(length, *parts):
    """parts: (signal, offset_seconds, gain)"""
    out = [0.0] * length
    for sig, off, gain in parts:
        o = secs(off)
        for i, s in enumerate(sig):
            if 0 <= o + i < length:
                out[o + i] += s * gain
    return out


def soft_clip(sig, drive=1.0):
    return [math.tanh(s * drive) for s in sig]


def save(name, sig, gain=0.9):
    peak = max(1e-6, max(abs(s) for s in sig))
    sig = [s / peak * gain for s in sig]
    # 짧은 페이드 인/아웃으로 클릭 방지
    f = min(64, len(sig) // 4)
    for i in range(f):
        sig[i] *= i / f
        sig[-1 - i] *= i / f
    with wave.open(str(SND_DIR / f'{name}.wav'), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, s)) * 32000)) for s in sig))


def click(dur=0.03, freq=2500):
    n = secs(dur)
    return mul(highpass(lowpass(noise(n), freq), 300), env(n, .001, 3))


# ---------------------------------------------------------------- sounds
def make_sounds():
    SND_DIR.mkdir(parents=True, exist_ok=True)

    for k, (lo, hi) in enumerate(((5000, 500), (6500, 700))):
        n = secs(.28)
        s = lowpass(noise(n), lambda i, n=n, lo=lo, hi=hi: hi + (lo - hi) * (1 - i / n))
        s = highpass(s, 400)
        e = [math.sin(math.pi * min(1, i / n)) ** 1.5 for i in range(n)]
        save(f'swing{k + 1}', mul(s, e), .7)

    # 타격음: 둔탁한 쿵 + 뼈 부딪힘
    n = secs(.35)
    thump = mul(osc(n, lambda i: 140 - 90 * i / n), env(n, .002, 4))
    crack = mul(highpass(lowpass(noise(secs(.06)), 4000), 600), env(secs(.06), .001, 2))
    ring = mul(osc(secs(.25), 1150), env(secs(.25), .001, 6))
    save('hit', mix(n, (thump, 0, 1.0), (crack, 0, .9), (ring, 0, .15)))

    # 플레이어 피격
    n = secs(.4)
    body = soft_clip(mul(osc(n, lambda i: 210 - 110 * i / n, 'saw'), env(n, .005, 2.5)), 2)
    save('hurt', mix(n, (lowpass(body, 900), 0, 1.0), (crack, 0, .5)), .8)

    # 해골 깨어남 (뼈 덜그럭)
    n = secs(1.0)
    parts = [(click(.03, rng.uniform(1800, 4200)), rng.uniform(0, .85), rng.uniform(.4, 1)) for _ in range(16)]
    save('awaken', mix(n, *parts), .7)

    # 해골 사망 (와르르 무너짐)
    n = secs(1.3)
    parts = [(click(.035, rng.uniform(1500, 3800)), (t / 30) ** 1.6 * 1.1, (1 - t / 30) * rng.uniform(.5, 1)) for t in range(30)]
    t2 = mul(osc(secs(.3), lambda i: 90 - 40 * i / secs(.3)), env(secs(.3), .002, 3))
    save('bones', mix(n, (t2, 0, .8), *parts), .8)

    # 포션
    n = secs(.9)
    parts = []
    for k in range(6):
        m = secs(.07)
        f0 = 380 + k * 90
        parts.append((mul(osc(m, lambda i, f0=f0: f0 + 500 * i / m), env(m, .005, 2)), k * .06, .5))
    for k, f in enumerate((1047, 1319, 1568)):
        m = secs(.6)
        parts.append((mul(osc(m, f), env(m, .005, 2.5)), .32 + k * .07, .35))
    save('potion', mix(n, *parts), .7)

    # 상자 열림 + 반짝임
    n = secs(1.6)
    m = secs(.45)
    creak = lowpass(mul(osc(m, lambda i: 85 + 25 * math.sin(i / SR * 40), 'saw'), env(m, .05, 1)), 700)
    parts = [(creak, 0, .6)]
    for k, f in enumerate((1047, 1319, 1568, 2093, 2637)):
        mm = secs(.7)
        parts.append((mul(osc(mm, f), env(mm, .003, 3)), .4 + k * .08, .35))
    save('chest', mix(n, *parts), .75)

    # 무기 강화
    n = secs(1.8)
    parts = []
    for k in range(10):
        mm = secs(1.0)
        f = 523 * 2 ** (k / 6)
        parts.append((mul(osc(mm, f, 'tri'), env(mm, .01, 2.5)), k * .07, .25))
    shimmer = mul(highpass(noise(n), 5000), env(n, .3, 2))
    save('upgrade', mix(n, *parts, (shimmer, 0, .15)), .75)

    # 석문 열림 (낮은 진동)
    n = secs(2.4)
    rumble = lowpass(noise(n), 80)
    e = [math.sin(math.pi * i / n) ** .6 for i in range(n)]
    chain = [(click(.025, 2500), .2 + k * .13, .25) for k in range(14)]
    save('gate', mix(n, (mul(rumble, e), 0, 3.0), *chain), .85)

    # 보스 포효
    n = secs(1.8)
    vib = lambda i: 68 + 10 * math.sin(i / SR * 2 * math.pi * 7) + 25 * math.sin(math.pi * i / n)
    roar = soft_clip(mix(n, (osc(n, vib, 'saw'), 0, .8), (osc(n, lambda i: vib(i) * 1.5, 'saw'), 0, .4), (noise(n), 0, .35)), 2.5)
    roar = lowpass(roar, lambda i: 300 + 1400 * math.sin(math.pi * i / n))
    save('roar', mul(roar, env(n, .15, .8)), .9)

    # 마법 시전
    n = secs(.6)
    whoosh = mul(highpass(lowpass(noise(n), lambda i: 600 + 3000 * i / n), 300), env(n, .25, 1))
    tone = mul(osc(n, lambda i: 300 + 700 * (i / n) ** 2, 'tri'), env(n, .1, 1.5))
    save('cast', mix(n, (whoosh, 0, 1), (tone, 0, .4)), .7)

    # 폭발
    n = secs(.8)
    boom = mul(lowpass(noise(n), lambda i: 2500 * (1 - i / n) + 100), env(n, .002, 2.5))
    low = mul(osc(n, lambda i: 80 - 40 * i / n), env(n, .002, 2))
    save('explode', mix(n, (boom, 0, 1), (low, 0, .9)), .85)

    # 회피
    n = secs(.22)
    save('dodge', mul(highpass(lowpass(noise(n), 3000), 500), [math.sin(math.pi * i / n) for i in range(n)]), .5)

    # 동전 획득
    n = secs(.3)
    c1 = mul(osc(secs(.08), 1568), env(secs(.08), .002, 2))
    c2 = mul(osc(secs(.25), 2093), env(secs(.25), .002, 3))
    save('coin', mix(n, (c1, 0, .6), (c2, .06, .7)), .6)

    # 상점 구매
    n = secs(.5)
    parts = [(mul(osc(secs(.3), f, 'tri'), env(secs(.3), .003, 2.5)), k * .05, .4)
             for k, f in enumerate((784, 988, 1175, 1568))]
    save('buy', mix(n, *parts), .65)

    # UI
    n = secs(.08)
    save('ui', mul(osc(n, 880, 'tri'), env(n, .002, 2)), .5)

    # 승리 팡파르
    n = secs(3.0)
    notes = [(523, 0), (659, .15), (784, .3), (1047, .45)]
    parts = []
    for f, t in notes:
        mm = secs(.5)
        parts.append((lowpass(mul(osc(mm, f, 'square'), env(mm, .01, 1.5)), 2500), t, .3))
    for f in (523, 659, 784, 1047):
        mm = secs(2.2)
        parts.append((lowpass(mul(osc(mm, f, 'saw'), env(mm, .02, 1.2)), 1800), .7, .22))
    save('victory', mix(n, *parts), .8)

    # 패배
    n = secs(2.6)
    parts = []
    for k, f in enumerate((392, 349, 311, 233)):
        mm = secs(1.0 if k < 3 else 1.8)
        parts.append((lowpass(mul(osc(mm, f, 'saw'), env(mm, .02, 1.5)), 900), k * .35, .4))
    save('defeat', mix(n, *parts), .8)

    # 던전 환경음 루프 (12초) : 낮은 울림 + 물방울
    n = secs(12)
    drone = mix(n, (osc(n, 55, 'saw'), 0, .5), (osc(n, 55.25, 'saw'), 0, .5), (osc(n, 82.5, 'tri'), 0, .3))
    drone = lowpass(drone, 160)
    wind = lowpass(noise(n), lambda i: 250 + 150 * math.sin(2 * math.pi * i / n))
    parts = [(drone, 0, .9), (wind, 0, .9)]
    for t in (1.3, 4.1, 6.0, 8.7, 10.4):
        mm = secs(.25)
        f0 = rng.uniform(900, 1500)
        parts.append((mul(osc(mm, lambda i, f0=f0: f0 * (1 - .5 * i / mm)), env(mm, .002, 4)), t, .25))
    save('ambient', mix(n, *parts), .55)

    # 보스전 루프 (8초, 120bpm 4/4 x 4마디)
    n = secs(8)
    parts = []
    beat = .5
    kick_n = secs(.35)
    kick = mul(osc(kick_n, lambda i: 120 * (1 - i / kick_n) ** 2 + 40), env(kick_n, .002, 3))
    for b in range(16):
        parts.append((kick, b * beat, 1.0 if b % 4 == 0 else .6))
        if b % 2 == 1:
            parts.append((mul(highpass(noise(secs(.12)), 3000), env(secs(.12), .001, 4)), b * beat, .18))
    bass_notes = [73.4, 73.4, 77.8, 69.3]  # D2 D2 D#2 C#2
    for bar, f in enumerate(bass_notes):
        mm = secs(2.0)
        parts.append((lowpass(mul(osc(mm, f, 'saw'), env(mm, .01, .6)), 400), bar * 2.0, .55))
    choir = lowpass(mix(n, (osc(n, 293.7, 'saw'), 0, .3), (osc(n, 349.2, 'saw'), 0, .25), (osc(n, 440, 'saw'), 0, .2)), 700)
    choir = mul(choir, [0.4 + 0.3 * math.sin(2 * math.pi * i / n * 2) for i in range(n)])
    parts.append((choir, 0, .35))
    save('boss_music', soft_clip(mix(n, *parts), 1.3), .7)
    print('sounds ->', SND_DIR)


if __name__ == '__main__':
    make_textures()
    make_sounds()

#!/usr/bin/env python3
"""المؤثرات الصوتية + موسيقى خلفية + التعليق → audio/final_mix.wav
المؤثرات مولّدة برمجياً (بدون ملفات خارجية) وتوقيتها من audio/sfx.json (يصدّره render.js من نفس مراسي الانميشن).
"""
import json, subprocess
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt

HERE = Path(__file__).parent
A = HERE / "audio"
SR = 48000
rng = np.random.default_rng(7)
TL = json.loads((HERE / "timeline.json").read_text(encoding="utf-8"))


def t_(d): return np.arange(int(SR * d)) / SR
def env(n, a, d):  # attack/decay exponential
    x = np.arange(n) / SR
    return np.minimum(1, x / max(a, 1e-4)) * np.exp(-x / d)
def bp(x, lo, hi, order=2): return sosfilt(butter(order, [lo, hi], 'band', fs=SR, output='sos'), x)
def hp(x, f): return sosfilt(butter(2, f, 'high', fs=SR, output='sos'), x)
def lp(x, f): return sosfilt(butter(2, f, 'low', fs=SR, output='sos'), x)
def sweep(f0, f1, d, curve='exp'):
    tt = t_(d)
    f = f0 * (f1 / f0) ** (tt / d) if curve == 'exp' else np.linspace(f0, f1, len(tt))
    return np.sin(2 * np.pi * np.cumsum(f) / SR)
def norm(x, peak=0.9): return x / (np.max(np.abs(x)) + 1e-9) * peak


def whoosh(d=0.5, soft=False):
    n = int(SR * d); x = rng.standard_normal(n)
    # فلتر متحرك: نقسم لمقاطع ونغير مركز الحزمة
    out = np.zeros(n); seg = 512
    for i in range(0, n, seg):
        p = i / n; fc = 500 + 3800 * np.sin(np.pi * p) ** 1.5
        out[i:i + seg] = bp(x[max(0, i - 2048):i + seg], fc * .55, min(fc * 1.6, 20000))[-len(x[i:i + seg]):]
    e = np.sin(np.pi * np.linspace(0, 1, n)) ** (2.2 if soft else 1.6)
    return norm(out * e, .7 if soft else .9)
def pop(big=False):
    d = .16 if big else .09
    s = sweep(620 if big else 950, 170 if big else 330, d) * env(int(SR * d), .002, .045 if big else .03)
    c = hp(rng.standard_normal(int(SR * .006)), 2000) * .3
    s[:len(c)] += c
    return norm(s, .9)
def blip(f=1500): return norm(np.sin(2 * np.pi * f * t_(.07)) * env(int(SR * .07), .001, .018) + .3 * np.sin(2 * np.pi * f * 2 * t_(.07)) * env(int(SR * .07), .001, .01), .6)
def click():
    n = int(SR * .03); x = np.zeros(n)
    for off, g in ((0, 1), (int(SR * .009), .55)):
        b = hp(rng.standard_normal(int(SR * .004)), 2500) * g; x[off:off + len(b)] += b
    x += np.sin(2 * np.pi * 180 * t_(.03)) * env(n, .001, .006) * .4
    return norm(x, .8)
def key(): return norm(hp(rng.standard_normal(int(SR * .02)), 1800) * env(int(SR * .02), .0005, .004) + np.sin(2 * np.pi * 140 * t_(.02)) * env(int(SR * .02), .001, .005) * .5, .6)
def ticks(n=9, d=.6, accel=False):
    out = np.zeros(int(SR * (d + .05)))
    for i in range(n):
        p = i / max(1, n - 1)
        tt = (1 - (1 - p) ** 2) * d if accel else p * d
        k = blip(2600) * .35
        s = int(tt * SR); out[s:s + len(k)] += k[:len(out) - s]
    return out
def swipe(): x = hp(rng.standard_normal(int(SR * .2)), 3000); return norm(x * np.sin(np.pi * np.linspace(0, 1, len(x))) ** 2, .5)
def scan():
    d = 1.0; s = sweep(300, 1300, d) * (0.6 + 0.4 * np.sin(2 * np.pi * 14 * t_(d)))
    return norm(lp(s, 3000) * np.sin(np.pi * np.linspace(0, 1, len(s))), .35)
def send(): return norm(sweep(600, 1500, .13) * env(int(SR * .13), .003, .06), .6)
def rise():
    d = .9; s = sweep(180, 820, d) + .3 * sweep(360, 1640, d)
    return norm(s * np.linspace(0, 1, len(s)) ** 1.5 * np.exp(-np.maximum(0, t_(d) - .75) * 20), .5)

BANK = {
    'whoosh': whoosh(.5), 'whoosh_soft': whoosh(.7, True), 'pop': pop(), 'pop_big': pop(True), 'blip': blip(1500), 'blip_hi': blip(2100),
    'click': click(), 'key': key(), 'ticks': ticks(9, .6), 'ticks_long': ticks(26, 1.6, True), 'swipe': swipe(), 'scan': scan(),
    'send': send(), 'rise': rise(),
}
LEVEL = {'whoosh': .30, 'whoosh_soft': .22, 'pop': .40, 'pop_big': .45, 'blip': .22, 'blip_hi': .2, 'click': .45, 'key': .35,
         'ticks': .25, 'ticks_long': .25, 'swipe': .2, 'scan': .2, 'send': .35, 'rise': .3}


def music(dur):
    """موسيقى خلفية هادئة (pad + arpeggio) — بديل مؤقت حتى تختار موسيقاك."""
    bpm = 100; beat = 60 / bpm; bar = beat * 4
    chords = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 64]]  # Am7 Fmaj7 Cmaj7 G6
    n = int(SR * dur); out = np.zeros(n)
    mt = lambda m: 440 * 2 ** ((m - 69) / 12)
    tt = np.arange(n) / SR
    for ci in range(int(dur / bar) + 1):
        ch = chords[ci % 4]; s0 = ci * bar
        a, b = int(s0 * SR), min(n, int((s0 + bar + .3) * SR))
        if a >= n: break
        x = tt[a:b] - s0
        e = np.minimum(1, x / .4) * np.minimum(1, np.maximum(0, (bar + .3 - x)) / .5)
        for m in ch:
            for det in (-.08, .08):
                out[a:b] += np.sin(2 * np.pi * mt(m - 12) * (1 + det / 100) * x) * e * .05
        # arpeggio 8ths
        for k in range(8):
            m = ch[(k * 3) % 4] + 12; st = s0 + k * beat / 2
            i0 = int(st * SR); ln = int(SR * .5)
            if i0 + ln > n: continue
            y = np.arange(ln) / SR
            out[i0:i0 + ln] += (np.sin(2 * np.pi * mt(m) * y) + .25 * np.sin(4 * np.pi * mt(m) * y)) * np.exp(-y / .18) * .045
        # soft kick + hat
        for k in range(4):
            i0 = int((s0 + k * beat) * SR); ln = int(SR * .18)
            if i0 + ln > n: continue
            y = np.arange(ln) / SR
            out[i0:i0 + ln] += np.sin(2 * np.pi * (50 + 60 * np.exp(-y / .03)) * y) * np.exp(-y / .07) * .16
            j0 = int((s0 + k * beat + beat / 2) * SR); hl = int(SR * .04)
            if j0 + hl < n: out[j0:j0 + hl] += hp(rng.standard_normal(hl), 7000) * np.exp(-np.arange(hl) / SR / .01) * .05
    out = lp(out, 5000)
    fade = np.minimum(1, tt / 1.0) * np.minimum(1, np.maximum(0, dur - tt) / 1.5)
    return out * fade


def main():
    dur = TL["duration"] + 0.6
    n = int(SR * dur)
    # التعليق مسرّع بنفس المعامل
    vo_path = A / "vo_fast.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(A / "vo_raw.mp3"), "-af", f"atempo={TL['tempo']}",
                    "-ar", str(SR), "-ac", "1", str(vo_path)], check=True)
    import wave
    w = wave.open(str(vo_path)); vo = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768
    voice = np.zeros(n); voice[:min(n, len(vo))] = vo[:n]
    fx = np.zeros(n)
    for c in json.loads((A / "sfx.json").read_text()):
        s = BANK[c['name']] * LEVEL[c['name']] * c['gain']
        i = int(max(0, c['t']) * SR)
        if i >= n: continue
        fx[i:i + len(s)] += s[:n - i]
    mus = music(dur)
    # ducking بسيط: الموسيقى تنخفض قليلاً أثناء الكلام
    envv = np.convolve(np.abs(voice), np.ones(int(SR * .15)) / int(SR * .15), mode='same')
    duck = 1 - 0.45 * np.clip(envv / (np.percentile(envv, 90) + 1e-9), 0, 1)
    mix = voice * 1.0 + fx * 0.55 + mus * 0.32 * duck
    stereo = np.stack([mix, mix], 1)
    pre = A / "mix_pre.wav"
    with wave.open(str(pre), 'wb') as o:
        o.setnchannels(2); o.setsampwidth(2); o.setframerate(SR)
        o.writeframes((np.clip(stereo, -1, 1) * 32767).astype(np.int16).tobytes())
    # تطبيع الصوت إلى -14 LUFS (نفس مستوى المرجع)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(pre), "-af", "loudnorm=I=-14:TP=-1.0:LRA=7", "-ar", str(SR),
                    str(A / "final_mix.wav")], check=True)
    # نسخ منفصلة للتعديل لاحقاً
    for name, arr in (("sfx_only.wav", fx * .55), ("music_only.wav", mus * .32)):
        with wave.open(str(A / name), 'wb') as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR)
            o.writeframes((np.clip(arr, -1, 1) * 32767).astype(np.int16).tobytes())
    print("ok", round(dur, 2), "s")


if __name__ == "__main__":
    main()

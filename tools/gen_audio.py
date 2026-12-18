"""Generates Metro Builder's own music, ambience loops and sound effects (all original, synthesized here) and packs them
into game/audiopack.js as Ogg Vorbis data URLs.  usage: python tools/gen_audio.py
Needs numpy, scipy and ffmpeg with libvorbis."""
import sys
import numpy as np, subprocess, base64, pathlib, tempfile, os
from scipy.signal import butter, sosfilt, fftconvolve

SR = 32000
root = pathlib.Path(__file__).resolve().parent.parent
rng = np.random.default_rng(7)

# ---------------------------------------------------------------- helpers
def t_(d): return np.arange(int(d * SR)) / SR
def lp(x, f, o=2): return sosfilt(butter(o, min(f, SR / 2 - 50) / (SR / 2), 'low', output='sos'), x)
def hp(x, f, o=2): return sosfilt(butter(o, f / (SR / 2), 'high', output='sos'), x)
def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo / (SR / 2), min(hi, SR / 2 - 50) / (SR / 2)], 'band', output='sos'), x)
def env(n, a, d, s=0., r=None, sus=None):
    """attack / decay-to-sustain / release envelope of n samples"""
    e = np.ones(n) * s
    A = max(1, int(a * SR)); D = max(1, int(d * SR))
    e[:A] = np.linspace(0, 1, A)[:n] if A <= n else np.linspace(0, 1, n)
    if A < n: e[A:A + D] = np.exp(-np.linspace(0, 5, min(D, n - A))) * (1 - s) + s
    if r:
        R = int(r * SR); e[-R:] *= np.linspace(1, 0, R)
    return e
def mtof(m): return 440 * 2 ** ((m - 69) / 12)
def noise(n): return rng.standard_normal(n)
def pink(n):
    w = np.fft.rfft(noise(n)); f = np.arange(len(w)); f[0] = 1
    return np.fft.irfft(w / np.sqrt(f), n) * 30
def brown(n):
    x = np.cumsum(noise(n)); x -= np.convolve(x, np.ones(4001) / 4001, 'same'); return x / (np.abs(x).max() + 1e-9)
def reverb(x, sec=2.2, mix=.25, damp=3000, st=True):
    n = int(sec * SR); ir = noise(n) * np.exp(-np.linspace(0, 7, n)); ir = lp(ir, damp)
    ir2 = noise(n) * np.exp(-np.linspace(0, 7, n)); ir2 = lp(ir2, damp)
    if x.ndim == 1: x = np.stack([x, x])
    wl = fftconvolve(x[0], ir)[:x.shape[1]]; wr = fftconvolve(x[1], ir2 if st else ir)[:x.shape[1]]
    w = np.stack([wl, wr]); w /= (np.abs(w).max() + 1e-9); w *= np.abs(x).max()
    return x * (1 - mix) + w * mix
def norm(x, peak=.89): return x / (np.abs(x).max() + 1e-9) * peak
def pan(x, p):  # p -1..1
    return np.stack([x * np.sqrt((1 - p) / 2), x * np.sqrt((1 + p) / 2)])
def put(buf, x, at):
    i = int(at * SR)
    if x.ndim == 1:
        j = min(buf.shape[-1], i + len(x)); buf[..., i:j] += x[:j - i]
    else:
        j = min(buf.shape[1], i + x.shape[1]); buf[:, i:j] += x[:, :j - i]

# ---------------------------------------------------------------- instruments
def piano(m, d=1.6, v=.6):
    f = mtof(m); t = t_(d); x = np.zeros_like(t)
    for k in range(1, 9):
        fk = f * k * np.sqrt(1 + .0004 * k * k)
        x += np.sin(2 * np.pi * fk * t) * (1 / k ** 1.3) * np.exp(-t * (1.2 + k * .9))
    x += lp(noise(len(t)), 2500) * np.exp(-t * 60) * .08
    return x * env(len(t), .004, d, 0, .05) * v
def epiano(m, d=1.8, v=.55):          # FM electric piano with a little tremolo
    f = mtof(m); t = t_(d); I = 2.2 * np.exp(-t * 3)
    x = np.sin(2 * np.pi * f * t + I * np.sin(2 * np.pi * f * t)) * np.exp(-t * 1.4)
    x += .25 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 4)
    return x * (1 + .12 * np.sin(2 * np.pi * 4.5 * t)) * env(len(t), .006, d, 0, .08) * v
def pad(ms, d, v=.18, bright=1500):
    t = t_(d); x = np.zeros_like(t)
    for m in ms:
        for det in (-.07, 0, .07):
            f = mtof(m) * 2 ** (det / 12); ph = rng.random()
            x += 2 * ((f * t + ph) % 1) - 1
    x = lp(x, bright, 2)
    return x * env(len(t), min(1.2, d * .3), d, .85, min(1.5, d * .3)) * v / len(ms)
def bass(m, d=.5, v=.5):
    f = mtof(m); t = t_(d)
    x = np.sin(2 * np.pi * f * t) + .3 * np.sin(2 * np.pi * 2 * f * t) + .15 * (2 * ((f * t) % 1) - 1)
    return lp(x, 900) * env(len(t), .006, d * .8, .5, .05) * v
def pluck(m, d=1., v=.4):            # Karplus-Strong
    f = mtof(m); N = int(SR / f); n = int(d * SR)
    buf = noise(N) * .5; out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % N]
        buf[i % N] = .497 * (buf[i % N] + buf[(i + 1) % N])
    return out * v * env(n, .002, d, 0, .05)
def marimba(m, d=.9, v=.5):
    f = mtof(m); t = t_(d)
    x = np.sin(2 * np.pi * f * t) * np.exp(-t * 4) + .35 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 14) + .1 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 30)
    return x * env(len(t), .002, d, 0, .03) * v
def kick(v=.9):
    t = t_(.35); f = 45 + 95 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * v
def snare(v=.5):
    t = t_(.22); return (bp(noise(len(t)), 1500, 7000) * .8 + np.sin(2 * np.pi * 190 * t) * .5) * np.exp(-t * 18) * v
def hat(v=.18, open_=False):
    t = t_(.25 if open_ else .06); return hp(noise(len(t)), 7000) * np.exp(-t * (12 if open_ else 70)) * v
def shaker(v=.1):
    t = t_(.09); return bp(noise(len(t)), 4000, 11000) * np.sin(np.pi * np.linspace(0, 1, len(t))) * v
def brush(v=.12):
    t = t_(.18); return bp(noise(len(t)), 2500, 8000) * np.exp(-t * 14) * v

# ---------------------------------------------------------------- music
def song(name, bpm, key, prog, bars, inst, drums, mel_inst, mel_oct, seed, swing=0., crackle=0., melp=.7, bright=1500):
    r = np.random.default_rng(seed); beat = 60 / bpm; bar = beat * 4; total = bars * bar + 3
    L = np.zeros((2, int(total * SR)))
    scale = [0, 2, 4, 5, 7, 9, 11] if 'maj' in key else [0, 2, 3, 5, 7, 8, 10]
    root = {'C': 60, 'D': 62, 'Eb': 63, 'E': 64, 'F': 65, 'G': 67, 'A': 57, 'Bb': 58}[key.split()[0]]
    # sections: intro (pad + keys), main (+ bass, drums, melody), break (no drums), main 2, outro
    sec = lambda b: 'intro' if b < 4 else 'out' if b >= bars - 2 else 'break' if bars // 2 <= b < bars // 2 + 4 else 'main'
    last = 2
    for b in range(bars):
        ch = prog[b % len(prog)]; base = root + ch[0]; s = sec(b); t0 = b * bar
        tones = [base + i for i in ch[1]]
        put(L, pan(pad([m - 12 for m in tones], bar + .5, .2 if s != 'main' else .14, bright), 0), t0)
        # keys: broken chord pattern
        for i in range(8):
            if s == 'out' and i > 3: break
            m = tones[[0, 1, 2, 1, 3 % len(tones), 2, 1, 2][i] % len(tones)]
            put(L, pan(inst(m, beat * 1.6, .32), -.25 + .5 * (i % 2)), t0 + i * beat / 2 + (swing * beat / 2 if i % 2 else 0))
        if s in ('main', 'break'):
            for i, q in enumerate([0, 1.5, 2, 3.5] if s == 'main' else [0, 2]):
                put(L, pan(bass(base - 24 + (7 if i == 2 and r.random() < .4 else 0), beat * .9, .55), 0), t0 + q * beat)
        if s == 'main' and drums:
            for q in range(4):
                if q in (0, 2) or (q == 3 and r.random() < .25): put(L, pan(kick(.8), 0), t0 + q * beat)
                if q in (1, 3): put(L, pan(snare(.35) if drums == 'pop' else brush(.2), .1), t0 + q * beat)
                for e in range(2):
                    put(L, pan(hat(.12) if drums == 'pop' else shaker(.08), .35), t0 + (q + e / 2) * beat + (swing * beat / 2 if e else 0))
        if s == 'main':   # melody: a gentle walk on the scale, landing on chord tones
            q = 0
            while q < 4:
                d = r.choice([.5, .5, 1, 1, 1.5, 2])
                if r.random() < melp:
                    last = int(np.clip(last + r.choice([-2, -1, -1, 1, 1, 2, 0]), 0, 9))
                    deg = scale[last % 7] + 12 * (last // 7)
                    m = root + mel_oct + deg
                    if q == 0: m = min(tones, key=lambda c: abs((c + 12) - m)) + 12
                    put(L, pan(mel_inst(m, beat * d + .4, .3), .15), t0 + q * beat)
                q += d
    L = reverb(L, 2.4, .28)
    if crackle:
        n = L.shape[1]; c = np.zeros(n); idx = rng.integers(0, n, int(n / SR * 30)); c[idx] = rng.standard_normal(len(idx)) * .3
        L += np.stack([lp(c, 4000), lp(c, 4000)]) * crackle + np.stack([pink(n), pink(n)]) * .002 * crackle
    fade = int(2.5 * SR); L[:, -fade:] *= np.linspace(1, 0, fade); L[:, :int(.05 * SR)] *= np.linspace(0, 1, int(.05 * SR))
    return norm(L, .68)

# ---------------------------------------------------------------- ambience loops (seamless)
def loopify(x, xf=2.):
    n = int(xf * SR); a = x[..., :n]; body = x[..., n:].copy()
    w = np.linspace(0, 1, n); body[..., -n:] = body[..., -n:] * (1 - w) + a * w; return body
def amb_traffic(d=30):
    n = int((d + 2) * SR); base = lp(brown(n), 380) * .5 + lp(pink(n), 900) * .05
    x = np.stack([base, np.roll(base, 3000)])
    for _ in range(int(d * .9)):   # cars passing: a swell of filtered noise with a falling pitch
        at = rng.random() * d; L = 2.5 + rng.random() * 2; t = t_(L); e = np.exp(-((t - L / 2) / (L / 5)) ** 2)
        f0 = 500 + rng.random() * 500; s = bp(noise(len(t)), f0 * .5, f0 * 2) * e * (.25 + .3 * rng.random())
        p = rng.random() * 2 - 1; put(x, np.stack([s * np.linspace(1 - p, 1 + p, len(t)) / 2, s * np.linspace(1 + p, 1 - p, len(t)) / 2]), at)
    for _ in range(2):             # a distant horn now and then
        at = rng.random() * (d - 1); t = t_(.35); h = (np.sign(np.sin(2 * np.pi * 410 * t)) + np.sign(np.sin(2 * np.pi * 520 * t))) * .03 * env(len(t), .01, .3, .7, .05)
        put(x, pan(lp(h, 2000), rng.random() - .5), at)
    return norm(loopify(reverb(x, 1.2, .2)), .7)
def chirp(f0, f1, d, v):
    t = t_(d); f = np.linspace(f0, f1, len(t)); return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / d) ** 2 * v
def amb_birds(d=30):
    n = int((d + 2) * SR); w = lp(pink(n), 600) * .05; x = np.stack([w, np.roll(w, 4000)])
    for _ in range(int(d * 1.4)):
        at = rng.random() * d; p = rng.random() * 1.6 - .8; f = 2500 + rng.random() * 2500; song_ = np.zeros(int(1.2 * SR))
        for k in range(rng.integers(2, 6)):
            c = chirp(f * (1 + .2 * rng.random()), f * (.7 + .6 * rng.random()), .05 + .07 * rng.random(), .25)
            i = int(k * .13 * SR); song_[i:i + len(c)] += c[:len(song_) - i]
        put(x, pan(song_, p), at)
    return norm(loopify(reverb(x, 1.5, .3, 6000)), .6)
def amb_night(d=24):
    n = int((d + 2) * SR); w = lp(pink(n), 500) * .04; x = np.stack([w, np.roll(w, 4000)])
    for c in range(5):
        f = 4200 + rng.random() * 900; p = rng.random() * 1.6 - .8; per = .55 + rng.random() * .4; ph = rng.random() * per
        at = ph
        while at < d + 1:
            t = t_(.12); s = np.sin(2 * np.pi * f * t) * (np.sin(2 * np.pi * 30 * t) > 0) * np.sin(np.pi * t / .12) * .08
            put(x, pan(s, p), at); at += per
    return norm(loopify(reverb(x, 1.8, .35, 5000)), .55)
def amb_rain(d=24):
    # natural rain: a soft wash (mostly low-mid, no high hiss), thousands of tiny drops on leaves and pavement,
    # little bubble "plips" in puddles, a few heavier drips from gutters, a slow rise and fall with the gusts
    n = int((d + 2) * SR); t = np.arange(n) / SR
    gust = lp(noise(n), .15, 1); gust = .78 + .22 * gust / (np.abs(gust).max() + 1e-9)
    x = np.zeros((2, n))
    for ch in range(2):
        wash = lp(hp(pink(n), 250), 4200, 2) * .5 + lp(brown(n), 220) * .08 + bp(noise(n), 5000, 9000) * .012
        # drop patter: random impulses (with random strength) rung through a few soft resonances
        pat = np.zeros(n)
        for lo, hi, rate, a in ((700, 1600, 900, .7), (1500, 3200, 1600, .75), (3000, 6000, 1100, .4)):
            k = rng.poisson(rate * n / SR); idx = rng.integers(0, n, k); amp = rng.lognormal(-1.2, .7, k)
            imp = np.zeros(n); np.add.at(imp, idx, amp); pat += bp(imp, lo, hi, 2) * a
        x[ch] = (wash + pat * .55) * gust
    # puddle bubbles: short rising tones that die away quickly
    for _ in range(int(d * 55)):
        at = rng.random() * d; dur = .025 + rng.random() * .03; tt = t_(dur); f0 = 1100 + rng.random() * 2200
        s = np.sin(2 * np.pi * np.cumsum(f0 * (1 + .35 * tt / dur)) / SR) * np.exp(-tt * (90 + rng.random() * 80)) * (.02 + .05 * rng.random())
        put(x, pan(s, rng.random() * 1.6 - .8), at)
    # gutter drips close by
    for _ in range(int(d * 1.2)):
        at = rng.random() * d; tt = t_(.12); f0 = 520 + rng.random() * 380
        s = np.sin(2 * np.pi * np.cumsum(f0 * (1 + .6 * np.exp(-tt * 40))) / SR) * np.exp(-tt * 38) * .09
        put(x, pan(s, rng.random() * 1.2 - .6), at)
    x = loopify(reverb(x, 1.2, .18, 3500)); return x * (.04 / np.sqrt((x ** 2).mean()))  # as loud as before, not louder
def amb_sea(d=28):
    n = int((d + 2) * SR); t = np.arange(n) / SR; x = np.zeros((2, n))
    for k in range(6):
        per = 5.5 + rng.random() * 3; ph = rng.random() * per
        e = np.clip(np.sin(2 * np.pi * (t + ph) / per), 0, 1) ** 3
        s = lp(pink(n), 700 + 600 * rng.random()) * e; x += pan(s, rng.random() - .5)
    x += np.stack([lp(brown(n), 200), lp(brown(n), 200)]) * .3
    return norm(loopify(reverb(x, 1.5, .2)), .65)

# ---------------------------------------------------------------- sound effects (mono)
def sfx():
    S = {}
    S['click'] = np.sin(2 * np.pi * 1300 * t_(.04)) * np.exp(-t_(.04) * 90) * .5 + hp(noise(int(.04 * SR)), 3000) * np.exp(-t_(.04) * 200) * .2
    t = t_(.5); thud = np.sin(2 * np.pi * np.cumsum(90 + 60 * np.exp(-t * 20)) / SR) * np.exp(-t * 10)
    def mix(base, x, at):
        i = int(at * SR); j = min(len(base), i + len(x)); base[i:j] += x[:j - i]; return base
    knk = lambda: bp(noise(int(.05 * SR)), 800, 3000) * np.exp(-t_(.05) * 60) + np.sin(2 * np.pi * 420 * t_(.05)) * np.exp(-t_(.05) * 50) * .6
    b = thud * .8; mix(b, knk() * .5, .12); mix(b, knk() * .5, .26); S['build'] = b
    t = t_(.45); S['road'] = lp(noise(len(t)), 1200) * env(len(t), .02, .45) * .5 + np.sin(2 * np.pi * 70 * t) * np.exp(-t * 8) * .4
    S['zone'] = np.concatenate([marimba(76, .25, .5), marimba(83, .4, .45)])
    t = t_(1.3); S['demolish'] = (lp(brown(len(t)), 300) * 1.2 + bp(noise(len(t)), 800, 4000) * .3 * (rng.random(len(t)) < .02).cumsum() % 2) * np.exp(-t * 2.5) + np.sin(2 * np.pi * np.cumsum(60 + 40 * np.exp(-t * 6)) / SR) * np.exp(-t * 4) * .8
    t = t_(.6); coin = lambda f: (np.sin(2 * np.pi * f * t) + .5 * np.sin(2 * np.pi * f * 2.76 * t) + .3 * np.sin(2 * np.pi * f * 5.4 * t)) * np.exp(-t * 9)
    S['cash'] = mix(np.concatenate([coin(2100) * .4, np.zeros(int(.1 * SR))]), coin(2650) * .35, .09)
    fan = np.zeros(int(2.2 * SR))
    for i, m in enumerate([60, 64, 67, 72]):
        t = t_(1.6 - i * .2); f = mtof(m); br = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 7)) * env(len(t), .03, 1.2, .5, .3)
        i0 = int(i * .16 * SR); fan[i0:i0 + len(t)] += lp(br, 3000) * .3
    S['milestone'] = reverb(fan, 1.6, .3)[0]
    t = t_(.4); S['error'] = (np.sign(np.sin(2 * np.pi * 190 * t)) * .2 * (t < .15) + np.sign(np.sin(2 * np.pi * 150 * t)) * .2 * (t > .18)) * env(len(t), .005, .4, .8, .05)
    S['error'] = lp(S['error'], 2500)
    t = t_(1.8); horn = sum(np.sign(np.sin(2 * np.pi * mtof(m) * t)) * .2 for m in (57, 61, 64)); S['trainhorn'] = lp(horn, 1800) * env(len(t), .06, 1.8, .9, .3)
    t = t_(3.0); S['shiphorn'] = lp(sum(2 * ((f * t) % 1) - 1 for f in (73.4, 110)) * .4, 500) * env(len(t), .25, 3, .95, .8)
    t = t_(4.5); jet = bp(noise(len(t)), 300, 5000) * np.sin(np.pi * t / 4.5) ** 2 + np.sin(2 * np.pi * np.cumsum(900 - 300 * t / 4.5) / SR) * .05 * np.sin(np.pi * t / 4.5)
    S['plane'] = lp(jet, 3500) * .6
    t = t_(2.2); rattle = (np.sin(2 * np.pi * 38 * t) > .7) * bp(noise(len(t)), 600, 3000) * .5 + lp(noise(len(t)), 400) * .2
    S['door'] = rattle * env(len(t), .1, 2.2, .9, .4) + np.concatenate([np.zeros(len(t) - int(.2 * SR)), np.sin(2 * np.pi * 120 * t_(.2)) * np.exp(-t_(.2) * 25) * .5])
    t = t_(.5); S['barrier'] = np.sin(2 * np.pi * 1600 * t) * ((t < .12) | ((t > .22) & (t < .34))) * .25 + lp(noise(len(t)), 900) * np.exp(-((t - .4) / .08) ** 2) * .2
    t = t_(1.6); w = 640 + 320 * np.sin(2 * np.pi * .65 * t); S['siren'] = lp(2 * ((np.cumsum(w) / SR) % 1) - 1, 2500) * .25 * env(len(t), .05, 1.6, .95, .2)
    t = t_(.9); S['bell'] = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * (3 + i)) / (i + 1) for i, f in enumerate([1250, 1250 * 2.4, 1250 * 4.1])) * .4
    t = t_(.7); S['chime'] = (np.sin(2 * np.pi * 988 * t) * np.exp(-t * 5) + np.sin(2 * np.pi * 1318 * t) * np.exp(-np.maximum(0, t - .12) * 5) * (t > .12)) * .35
    t = t_(.6); S['horn'] = lp(sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (392, 494)) * .15, 2200) * env(len(t), .01, .6, .9, .05)
    return {k: norm(v, .85) for k, v in S.items()}

# ---------------------------------------------------------------- write
def ogg(x, path, q=3, sr=SR):
    with tempfile.NamedTemporaryFile(suffix='.f32', delete=False) as f:
        a = x.T if x.ndim == 2 else x[:, None]; f.write(np.ascontiguousarray(a, dtype=np.float32).tobytes()); raw = f.name
    ch = 2 if x.ndim == 2 else 1
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(sr), '-ac', str(ch), '-i', raw, '-c:a', 'libvorbis', '-q:a', str(q), str(path)], check=True)
    os.unlink(raw)

if __name__ == '__main__':
    out = root / 'game/audio'; out.mkdir(parents=True, exist_ok=True)
    M = [  # name, bpm, key, progression (root offset, chord tones), bars, keys, drums, melody, octave, seed, swing, crackle
        ('mus_morning', 104, 'C maj', [(0, [0, 4, 7, 11]), (9, [0, 3, 7, 10]), (5, [0, 4, 7, 11]), (7, [0, 4, 7, 10])], 56, piano, 'pop', marimba, 12, 1, .0, 0),
        ('mus_skyline', 92, 'F maj', [(0, [0, 4, 7, 14]), (7, [0, 4, 7, 11]), (9, [0, 3, 7, 10]), (5, [0, 4, 7, 14])], 52, pluck, 'pop', piano, 12, 2, .0, 0),
        ('mus_citylights', 78, 'Eb maj', [(0, [0, 4, 7, 11, 14]), (5, [0, 3, 7, 10]), (10, [0, 4, 7, 10]), (3, [0, 4, 7, 11])], 48, epiano, 'brush', epiano, 12, 3, .18, .6),
        ('mus_breeze', 112, 'G maj', [(0, [0, 4, 7]), (5, [0, 4, 7]), (9, [0, 3, 7]), (7, [0, 4, 7, 10])], 56, marimba, 'brush', pluck, 12, 4, .12, 0),
        ('mus_monsoon', 72, 'A min', [(0, [0, 3, 7, 10]), (8, [0, 4, 7, 11]), (3, [0, 4, 7, 11]), (10, [0, 4, 7, 9])], 44, epiano, 'brush', piano, 12, 5, .1, .4),
        ('mus_jeepney', 120, 'D maj', [(0, [0, 4, 7]), (7, [0, 4, 7]), (9, [0, 3, 7]), (5, [0, 4, 7, 11])], 60, pluck, 'pop', marimba, 12, 6, .0, 0),
    ]
    files = {}
    # --only a,b : remake just those sounds and keep every other file as it is (the pack is rebuilt from all of them)
    only = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else None
    if only:
        for name, fn in [('amb_traffic', amb_traffic), ('amb_birds', amb_birds), ('amb_night', amb_night), ('amb_rain', amb_rain), ('amb_sea', amb_sea)]:
            if name in only: x = fn(); ogg(x, out / f'{name}.ogg', 1); print(name, 'remade')
        order = [m[0] for m in M] + ['amb_traffic', 'amb_birds', 'amb_night', 'amb_rain', 'amb_sea'] + sorted(q.stem for q in out.glob('sfx_*.ogg'))
        files = {k: out / f'{k}.ogg' for k in order}
        items = [f'"{k}":"data:audio/ogg;base64,{base64.b64encode(p.read_bytes()).decode()}"' for k, p in files.items()]
        (root / 'game/audiopack.js').write_text('/* Metro Builder audio: original music, ambience and sound effects, synthesized by tools/gen_audio.py */\nwindow.AUDIOPACK={' + ',\n'.join(items) + '};\n')
        print('audiopack', (root / 'game/audiopack.js').stat().st_size // 1024, 'KB'); sys.exit(0)
    for name, bpm, key, prog, bars, ins, dr, mel, octv, seed, sw, cr in M:
        x = song(name, bpm, key, prog, bars, ins, dr, mel, octv, seed, sw, cr); p = out / f'{name}.ogg'; ogg(x, p, 3); files[name] = p
        print(name, round(x.shape[1] / SR), 's', p.stat().st_size // 1024, 'KB')
    for name, fn in [('amb_traffic', amb_traffic), ('amb_birds', amb_birds), ('amb_night', amb_night), ('amb_rain', amb_rain), ('amb_sea', amb_sea)]:
        x = fn(); p = out / f'{name}.ogg'; ogg(x, p, 1); files[name] = p; print(name, p.stat().st_size // 1024, 'KB')
    for k, x in sfx().items():
        p = out / f'sfx_{k}.ogg'; ogg(x, p, 3); files['sfx_' + k] = p
    items = [f'"{k}":"data:audio/ogg;base64,{base64.b64encode(p.read_bytes()).decode()}"' for k, p in files.items()]
    (root / 'game/audiopack.js').write_text('/* Metro Builder audio: original music, ambience and sound effects, synthesized by tools/gen_audio.py */\nwindow.AUDIOPACK={' + ',\n'.join(items) + '};\n')
    print('audiopack', (root / 'game/audiopack.js').stat().st_size // 1024, 'KB')

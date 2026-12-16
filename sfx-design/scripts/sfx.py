#!/usr/bin/env python3
"""Moteur de création de SFX. Tout est fabriqué ici, rien n'est téléchargé. Requiert numpy.

    python3 sfx.py explosion --taille 1.5 --feu 1 -o explosion.wav
    python3 sfx.py sabots --allure pas --duree 6 -o cheval.wav
    python3 sfx.py impact --matiere bois --variations 5 -o coup.wav
    python3 sfx.py --liste

Idée centrale : un son crédible est surtout du BRUIT ORGANISÉ par un geste. Chaque brique
ajoute ce que les sons « IA » oublient : turbulence, contacts multiples, extinction plus
rapide des aigus, lieu commun, et aucun événement identique au précédent.
"""
import argparse
import os
import sys
import wave

try:
    import numpy as np
except ImportError:
    sys.exit("numpy manque : pip install numpy (avec l'accord de l'utilisateur).")

SR = 48000
rng = np.random.default_rng(1)


# ============================================================ briques de base
def temps(d): return np.arange(int(d * SR)) / SR
def db(g): return 10 ** (g / 20)
def normer(x): return x / (np.max(np.abs(x)) + 1e-12)


def courbe(d, *pts):
    """Enveloppe lissée : courbe(2, (0, 0), (0.1, 1), (2, 0))."""
    t, (a, b) = temps(d), np.array(pts, float).T
    k = np.clip(np.searchsorted(a, t, "right") - 1, 0, len(a) - 2)
    u = np.clip((t - a[k]) / (a[k + 1] - a[k] + 1e-9), 0, 1)
    return b[k] + (b[k + 1] - b[k]) * (0.5 - 0.5 * np.cos(np.pi * u))


def filtrer(x, bas=None, haut=None, pente=12, bosses=()):
    """Filtre doux (pente en dB/octave). bosses = [(hz, dB, largeur_octaves)]."""
    n = len(x) + SR // 10
    f = np.fft.rfftfreq(n, 1 / SR) + 1e-3
    o = pente / 6
    g = np.ones_like(f)
    if bas: g /= np.sqrt(1 + (f / bas) ** (2 * o))
    if haut: g /= np.sqrt(1 + (haut / f) ** (2 * o))
    for h, d, l in bosses:
        g *= db(d * np.exp(-0.5 * (np.log2(f / h) / l) ** 2))
    return np.fft.irfft(np.fft.rfft(x, n) * g, n)[:len(x)]


def turbulence(d, vitesse=8, force=0.5):
    """Modulation irrégulière à plusieurs échelles : ce qui rend l'air et le feu vivants."""
    n, m = int(d * SR), 0
    for k in range(5):
        p = max(4, int(d * vitesse * 2 ** k) + 3)
        m = m + np.interp(np.linspace(0, p - 1, n), np.arange(p), rng.standard_normal(p)) * 0.75 ** k
    return np.exp(force * m / 1.6)


def texture(d, gain):
    """Bruit dont le spectre évolue. gain(t, f) renvoie l'amplitude (tableaux diffusés)."""
    N, H = 1024, 256
    n = int(d * SR)
    b = rng.standard_normal(n + 2 * N)
    w = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N))
    i = np.arange(0, n + N, H)
    T = np.fft.rfft(b[i[:, None] + np.arange(N)] * w, axis=1)
    f = np.fft.rfftfreq(N, 1 / SR)[None, :] + 20
    T *= gain(np.clip((i[:, None] - N / 2) / SR, 0, d), f)
    y = np.fft.irfft(T, N, axis=1) * w
    out = np.zeros(n + 2 * N)
    for a, s in zip(i, y): out[a:a + N] += s
    return out[N:N + n]


def bande(f, centre, octaves): return np.exp(-0.5 * (np.log2(f / centre) / octaves) ** 2)


def grains(d, densite, hz=(800, 5000), ms=(0.3, 4), durete=1.6):
    """Petits chocs indépendants (crépitement, gravier). densite(t) par seconde ou nombre.
    Amplitudes très inégales : beaucoup de petits, peu de gros."""
    out = np.zeros(int(d * SR) + SR // 4)
    t = 0.0
    while True:
        r = densite(t) if callable(densite) else densite
        t += rng.exponential(1 / max(r, 0.2))
        if t >= d: return out[:int(d * SR)]
        l = rng.uniform(*ms) / 1000
        f = np.exp(rng.uniform(*np.log(hz)))
        u = temps(l * 6)
        g = rng.standard_normal(len(u)) * 0.6 + np.sin(2 * np.pi * f * u + rng.uniform(0, 6))
        g = filtrer(g, bas=f * 1.6, haut=f * 0.5, pente=9) * np.exp(-u / l) * np.minimum(1, u / 2e-4)
        a = min(8, rng.pareto(durete) + 0.15)
        i = int(t * SR)
        out[i:i + len(g)] += a * g


MATIERES = {  # centre Hz, étendue (octaves), nb de modes, T60 grave s, perte des aigus, part de bruit
    "bois": (420, 1.3, 14, 0.16, 0.9, 0.55), "pierre": (1500, 1.2, 16, 0.07, 0.5, 0.75),
    "metal": (1500, 1.5, 26, 0.9, 0.45, 0.30), "verre": (2400, 1.0, 14, 0.6, 0.7, 0.25),
    "ceramique": (2100, 1.0, 14, 0.16, 0.7, 0.45), "terre": (170, 1.0, 8, 0.10, 1.1, 0.90),
    "corne": (760, 0.65, 14, 0.13, 0.8, 0.40), "plastique": (900, 1.1, 10, 0.06, 0.8, 0.60),
    "chair": (150, 0.9, 6, 0.08, 1.2, 0.90)}


class Objet:
    """Un objet garde ses modes ; chaque coup les excite autrement (force, point de contact)."""
    def __init__(self, matiere, taille=1.0):
        c, o, n, self.t60, self.perte, self.bruit = MATIERES[matiere]
        self.f = np.sort(c / taille * 2 ** rng.normal(0, o / 1.6, n))
        self.a = rng.lognormal(0, 0.7, n) * np.exp(-0.5 * (np.log2(self.f * taille / c) / o) ** 2)
        self.c, self.taille = c / taille, taille
        self.t = self.t60 * taille ** 0.5 * (self.f / self.c) ** -self.perte

    def coup(self, force=0.6, contact_ms=None):
        ms = contact_ms or (0.9 - 0.6 * force) * self.taille ** 0.3 * (600 / self.c) ** 0.3
        d = max(0.12, min(3, self.t.max() * 1.1))
        t = temps(d)
        a = self.a * rng.lognormal(0, 0.35, len(self.f)) / (1 + (self.f * ms / 1400) ** 2)
        f = self.f * rng.normal(1, 0.003, len(self.f))
        x = np.zeros_like(t)
        for fi, ai, ti in zip(f, a, self.t):
            if fi < SR * 0.45: x += ai * np.exp(-6.9 * t / ti) * np.sin(2 * np.pi * fi * t + rng.uniform(0, 1))
        # Le frottement et l'écrasement du contact : large bande, bref, aigus d'abord éteints.
        b = texture(d, lambda t, f: bande(f, self.c * 1.5, 1.7) / (1 + (f * ms / 2500) ** 2)
                    * np.exp(-t * (26 + 30 * (f / self.c) ** 0.6)))
        x = (1 - self.bruit) * normer(x) + self.bruit * 1.1 * normer(b)
        return x * np.sin(np.pi / 2 * np.minimum(1, t / (ms / 1600))) ** 2 * (0.25 + 0.75 * force)


# ============================================================ lieu, distance, montage
LIEUX = {  # (retards des premiers échos ms, niveau, T60 grave s, niveau diffus, aigus Hz)
    "sec": None, "dehors": ((9, 23), 0.10, 0.5, 0.035, 2500), "rue": ((14, 31, 52), 0.24, 0.9, 0.13, 4200),
    "piece": ((4, 7, 11, 17), 0.28, 0.35, 0.16, 5000), "salle": ((12, 21, 34, 47), 0.22, 1.5, 0.15, 4000),
    "grotte": ((25, 44, 71), 0.30, 3.0, 0.22, 2200), "vallee": ((330, 610, 1150), 0.30, 2.6, 0.10, 900)}


def convoluer(x, h):
    n = len(x) + len(h)
    return np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)


def lieu(x, nom="dehors", dose=1.0):
    """Place TOUT le son dans un même endroit et renvoie du stéréo (2, n)."""
    x = np.atleast_2d(x)
    g, d = x[0], x[-1]
    if LIEUX[nom] is None or dose == 0: return np.vstack([g, d])
    ech, ne, t60, nd, aig = LIEUX[nom]
    out = []
    for c in (g, d):
        t = temps(t60 * 1.2)
        h = texture(t60 * 1.2, lambda t, f: np.exp(-6.9 * t / (t60 * (f / 200 + 0.5) ** -0.45))
                    / (1 + (f / aig) ** 2) / (1 + (110 / f) ** 2)) * np.minimum(1, t / (ech[0] / 400))
        h *= nd / np.sqrt(np.sum(h ** 2))
        for k, e in enumerate(ech):
            i = int(e * rng.uniform(0.88, 1.12) / 1000 * SR)
            l = int(SR * e / 1000 * 0.12) + 24
            if i + l < len(h):   # un écho réel est étalé, jamais une copie nette
                b = rng.standard_normal(l) * np.hanning(l)
                h[i:i + l] += ne * 0.75 ** k * b / np.sqrt(np.sum(b ** 2))
        out.append(filtrer(convoluer(c, h), bas=aig * 2.2, pente=6) * dose)
    n = max(map(len, out))
    return np.vstack([np.pad(c, (0, n - len(c))) + o for c, o in zip((g, d), out)])


def eloigner(x, metres):
    """L'air et le sol mangent les aigus et arrondissent l'attaque."""
    return x if metres <= 2 else filtrer(x, bas=14000 / (metres / 2) ** 0.55, pente=8)


def poser(d, *couches):
    """couches = (signal mono ou stéréo, dB, départ s[, panoramique -1..1]) -> stéréo."""
    out = np.zeros((2, int(d * SR)))
    for c in couches:
        x, g, dep = np.atleast_2d(c[0]), db(c[1]), int(c[2] * SR)
        p = c[3] if len(c) > 3 else 0.0
        n = min(x.shape[1], out.shape[1] - dep)
        if n > 0:
            out[0, dep:dep + n] += x[0, :n] * g * np.sqrt((1 - p) / 2 * 2 if p > 0 else 1)
            out[1, dep:dep + n] += x[-1, :n] * g * np.sqrt((1 + p) / 2 * 2 if p < 0 else 1)
    return out


def large(f): return np.vstack([f(), f()])       # deux tirages = vraie largeur stéréo
def saturer(x, k=1.5): return np.tanh(x * k) / np.tanh(k)


def air(d, niveau=-58):
    """Fond d'air : évite le vide numérique entre les événements."""
    return large(lambda: texture(d, lambda t, f: (f / 100) ** -0.75) * 0.2 * turbulence(d, 0.6, 0.35)) * db(niveau + 24)


# ============================================================ recettes
def explosion(o):
    """Choc, masse, boule de feu, flammes, débris, écho. --taille, --feu 0..1, --amorce s."""
    T, feu = max(0.3, o.taille), o.feu
    pre = o.amorce if o.amorce is not None else (0.65 if feu > 0 else 0)
    q = T ** 0.45
    D = pre + o.duree if o.duree else pre + 4.2 * q + 1.2
    d = D - pre
    # Choc : plusieurs fronts d'onde serrés, jamais un clic unique.
    t = temps(0.35 * q)
    choc = np.zeros_like(t)
    for k in range(7):
        r, p = (0 if k == 0 else rng.exponential(0.022 * q)), 0.0045 * q * rng.uniform(0.6, 1.5)
        u = np.maximum(0, t - r)
        choc += (t >= r) * (1 - u / p) * np.exp(-1.3 * u / p) * (1 if k == 0 else rng.uniform(0.25, 0.8))
    crac = texture(0.35 * q, lambda t, f: (f / 300) ** -0.35 / (1 + (f / 5000) ** 2) * np.exp(-t * (11 + (f / 260) ** 0.75) / q))
    choc = normer(filtrer(choc, bas=2800)) + normer(crac)
    # Masse : grave qui traîne, aigus qui meurent, bousculé par la turbulence.
    masse = lambda: texture(d, lambda t, f: bande(f, 175 / q ** .7, 0.95) * np.exp(-t * (1.6 + (f / 170) ** 0.6) / q)) \
        * turbulence(d, 7, 0.45) * courbe(d, (0, 0.3), (0.02, 1), (0.25 * q, 0.6), (d, 0))
    # Boule de feu : s'ouvre APRÈS le choc ; la flamme bat vite et irrégulièrement.
    boule = lambda: texture(d, lambda t, f: (f / 200) ** -0.30 / (1 + (130 / f) ** 2)
                            / (1 + (f / (1300 + 3000 * np.exp(-t / (0.6 * q)))) ** 2)) \
        * turbulence(d, 14, 0.55) * turbulence(d, 2.5, 0.35) \
        * courbe(d, (0, 0), (0.15 * q, 1), (0.8 * q, 0.6), (2.0 * q, 0.16), (min(d, 3.6 * q), 0), (d + .01, 0))
    flammes = lambda: feu_brut(d, 26, 0.7) * courbe(d, (0, 0), (0.9 * q, 0.5), (1.6 * q, 1), (d, 0))
    def debris():
        x = np.zeros(int(d * SR))
        for _ in range(int(26 * T)):
            a = 0.35 + rng.gamma(2.2, 0.45) * q
            g = Objet(rng.choice(["pierre", "terre", "pierre"]), rng.uniform(0.6, 2.2)).coup(rng.uniform(0.2, 0.8))
            i = int(a * SR)
            if i + len(g) < len(x): x[i:i + len(g)] += g * rng.pareto(2) * np.exp(-a / 2.5)
        return x + 0.5 * normer(grains(d, lambda t: 90 * T * min(1, t / 0.5) * np.exp(-t / (0.9 * q)), (500, 4000), (0.4, 3)))
    s = poser(D, (normer(choc), 3, pre), (normer(large(masse)), -4, pre),
              (normer(large(debris)), -16, pre))
    if feu > 0:
        s += poser(D, (normer(large(boule)), -3 + 6 * np.log2(feu + 1e-3) / 2, pre + 0.012),
                   (normer(large(flammes)), -7 + 8 * (feu - 1), pre))
        if pre > 0.15:   # le feu aspire, gonfle, puis se retient avant le choc
            def asp():
                return texture(pre, lambda t, f: bande(f, 250 * 2 ** (2.2 * t / pre), 1.3)) * turbulence(pre, 12, 0.5) \
                    * courbe(pre, (0, 0), (pre * 0.45, 0.15), (pre * 0.88, 1), (pre * 0.97, 0.06), (pre, 0.03))
            s += poser(D, (normer(large(asp)), -13, 0))
    s = saturer(s / np.max(np.abs(s)), 1.7)      # le micro et l'air saturent : c'est ce qui fait « gros »
    return s, "vallee"


def feu_brut(d, crepite=14, souffle=1.0):
    r = texture(d, lambda t, f: (f / 120) ** -0.9 / (1 + (60 / f) ** 2)) * turbulence(d, 9, 0.6) * turbulence(d, 1.2, 0.3)
    c = grains(d, lambda t: crepite, (900, 6000), (0.2, 2.2), 1.5)
    return souffle * r / np.std(r) * 0.12 + c / (np.max(np.abs(c)) + 1e-9) * 0.5


def feu(o):
    """Feu qui brûle. --taille : braises 0.3, camp 1, incendie 3."""
    d, T = o.duree or 8, o.taille
    return large(lambda: feu_brut(d, 12 * T ** 0.7, 0.5 + 0.8 * T)), "dehors"


ALLURES = {  # durée d'une foulée, instants et poids de chaque pied
    "pas": (1.10, ((0, .75), (.235, 1), (.5, .72), (.74, .96))),
    "trot": (0.72, ((0, .9), (.018, 1), (.5, .88), (.52, .97))),
    "galop": (0.52, ((0, .8), (.13, .9), (.30, 1), (.42, .95)))}


def sabots(o):
    """Cheval ferré. --allure pas|trot|galop, --sol pierre|terre."""
    per, pieds = ALLURES[o.allure]
    d, T = o.duree or 6, o.taille
    dur = o.sol != "terre"
    corne = [Objet("corne", T * rng.uniform(0.9, 1.12)) for _ in pieds]
    fer = [Objet("metal", 0.75 * T * rng.uniform(0.9, 1.1)) for _ in pieds]
    sol = Objet("pierre" if dur else "terre", 1.6 if dur else 1.0)
    couches, t0 = [], 0.05
    while t0 < d - 0.5:
        p = per * rng.normal(1, 0.025)
        for k, (ph, poids) in enumerate(pieds):
            f = float(np.clip(poids * rng.normal(0.62, 0.12), 0.2, 1))
            t = t0 + p * ph + rng.normal(0, 0.018)
            if t < 0 or t > d - 0.3: continue
            pan = (-0.18 if k < 2 else 0.18)
            e = rng.uniform(0.010, 0.032) if o.allure == "pas" else rng.uniform(0.003, 0.012)
            g = 9 * (f - 0.7)
            for dt, kf in ((0, rng.uniform(0.3, 0.7)), (e, 1.0)):       # talon, puis pince
                if dur:
                    couches += [(corne[k].coup(f * kf), g, t + dt, pan),
                                (fer[k].coup(f * kf)[:int(.07 * SR)] * np.exp(-temps(.07) * 70), g - 10, t + dt, pan)]
                couches.append((sol.coup(f * kf), g - (12 if dur else 0), t + dt, pan))
            m = 0.16                                                       # masse du cheval dans le sol
            couches.append((normer(texture(m, lambda t, f: bande(f, 95, 0.8) * np.exp(-t * 26)) * np.minimum(1, temps(m) / 0.006)), g - (24 if dur else 5), t + e, pan))
            r = rng.uniform(0.05, 0.12)                                    # la pince racle en repartant
            c = texture(r, lambda t, f: bande(f, 2300 if dur else 900, 1.3)) * turbulence(r, 60, 0.8) * courbe(r, (0, 0), (r * .4, 1), (r, 0))
            couches.append((normer(c), g - rng.uniform(19, 28), min(d - .2, t + per * rng.uniform(0.18, 0.24)), pan))
            couches.append((normer(grains(0.13, lambda t: 160 * np.exp(-t * 22), (900, 5000), (0.2, 1.5))), g - (17 if dur else 12), t, pan))
        t0 += p
    return poser(d, *couches) / 2, "rue" if dur else "dehors"


def ebrouement(o):
    """Cheval qui s'ébroue : souffle haché par les naseaux qui battent."""
    d = o.duree or 1.1
    t = temps(d)
    f0 = np.interp(t, [0, .2, d], [36, 31, 22]) * turbulence(d, 5, 0.10)
    ph = np.cumsum(f0) / SR + np.interp(t, np.linspace(0, d, 40), rng.normal(0, 0.06, 40))
    bat = np.clip(np.sin(2 * np.pi * ph) * 0.5 + 0.5, 0, 1) ** 2.2
    env = courbe(d, (0, 0), (0.10, 0.5), (0.22, 1), (0.55 * d, 0.75), (0.8 * d, 0.2), (d, 0))
    n = texture(d, lambda t, f: 0.25 / (1 + (f / 5500) ** 2) + bande(f, 620 / o.taille, .4) + .75 * bande(f, 1500 / o.taille, .35) + .4 * bande(f, 3100 / o.taille, .4))
    gr = texture(d, lambda t, f: bande(f, 170, 0.8))
    return (normer(n) * (0.28 + 0.72 * bat) * turbulence(d, 30, 0.35) + 0.7 * normer(gr) * bat ** 1.5) * env, "dehors"


def impact(o):
    """Objet qui frappe. --matiere, --sur (support), --force, --taille. Rebonds naturels."""
    a, b = Objet(o.matiere, o.taille), Objet(o.sur, 1.5 * o.taille) if o.sur else None
    d = o.duree or 1.6
    c, t, f = [], 0.0, o.force
    while f > 0.06 and t < d - 0.2:
        c.append((a.coup(f), 12 * (f - 1), t, rng.uniform(-.1, .1)))
        if b: c.append((b.coup(f), 12 * (f - 1) - 3, t + 0.0004))
        t += 0.035 + 0.16 * f * rng.uniform(0.7, 1.2)
        f *= rng.uniform(0.28, 0.5)
    return poser(d, *c), "piece"


def whoosh(o):
    """Passage dans l'air. --taille (petit = vif, grand = lourd), --feu 0..1 pour une boule de feu."""
    d = o.duree or 0.45 * o.taille ** 0.6
    s = rng.uniform(0.52, 0.64)                       # sommet décalé : un geste n'est pas symétrique
    def v():
        m = lambda t: np.exp(-0.5 * ((t / d - s) / np.where(t / d < s, 0.20, 0.13)) ** 2)
        x = texture(d, lambda t, f: bande(f, (260 + 1500 * m(t)) / o.taille ** 0.7, 0.7 + 0.5 * m(t)) * m(t) ** 1.3)
        x = normer(x * turbulence(d, 18, 0.35))
        return x + o.feu * 0.8 * normer(feu_brut(d, 30, 1) * np.interp(temps(d), [0, d * s, d], [0, 1, 0])) if o.feu else x
    return large(v), "dehors"


def pas(o):
    """Pas humains. --sol pierre|terre|bois|neige|gravier."""
    d, per = o.duree or 5, 0.56
    corps = Objet({"pierre": "pierre", "bois": "bois"}.get(o.sol, "terre"), 1.3 if o.sol == "bois" else 1.0)
    sem = Objet("plastique", 1.5)
    c, t, k = [], 0.08, 0
    while t < d - 0.4:
        f = float(np.clip(rng.normal(0.5, 0.1), 0.2, 0.9)); e = rng.uniform(0.09, 0.14); p = 0.12 * (-1) ** k
        c += [(corps.coup(f, 2.2), 10 * f - 5, t, p), (sem.coup(f, 1.8), 10 * f - 13, t, p), (corps.coup(f * .5, 4), 10 * f - 11, t + e, p)]
        r = 0.22
        if o.sol in ("neige", "gravier", "terre"):
            hz, den = {"neige": ((1200, 6000), 900), "gravier": ((700, 5000), 420), "terre": ((400, 2500), 160)}[o.sol]
            g = grains(r, lambda u: den * (np.exp(-((u - .02) / .03) ** 2) + .8 * np.exp(-((u - e) / .045) ** 2)) + 1, hz, (0.3, 3), 2.2)
            c.append((normer(g), 10 * f - 6, t, p))
        fr = texture(r, lambda t, f: bande(f, 2600, 1.2)) * courbe(r, (0, 0), (.07, 1), (r, 0)) * turbulence(r, 40, .6)
        c.append((normer(fr), 10 * f - 27, t + .02, p))
        t += per * rng.normal(1, 0.035); k += 1
    return poser(d, *c) / 2, "dehors"


def clic(o):
    """Son d'interface : petit contact réel, jamais un bip. --matiere, --force."""
    a = Objet(o.matiere, 0.55 * o.taille)
    d = o.duree or 0.16
    return poser(d, (a.coup(o.force * .6), -9, 0.0), (a.coup(o.force), 0, rng.uniform(.009, .016))), "sec"


def ramassage(o):
    """Objet précieux pris en main : deux touches, la seconde plus haute. --matiere verre|metal|pierre."""
    d = o.duree or 0.9
    a = Objet(o.matiere, 1.5 * o.taille); b = Objet(o.matiere, 1.5 * o.taille / 1.335)
    b.f, b.a, b.t = a.f * 1.335, a.a, a.t * 0.85
    main = Objet("pierre", 1.3)
    x = poser(d, (main.coup(.35, 1.4), -9, 0), (a.coup(.35, 1.3), 0, .006), (b.coup(.4, 1.3), -3, .085))
    return filtrer(x[0], bas=3800, pente=8), "sec"


RECETTES = dict(explosion=explosion, feu=feu, sabots=sabots, ebrouement=ebrouement, impact=impact,
                whoosh=whoosh, pas=pas, clic=clic, ramassage=ramassage)


def finir(s, nom_lieu, o):
    """Distance, lieu commun, fond d'air, bords propres. Aucune compression."""
    s = np.vstack([eloigner(c, o.distance) for c in np.atleast_2d(s)])
    s = lieu(s, o.lieu or nom_lieu, o.dose)
    e = np.max(np.abs(s), axis=0)
    fin = np.nonzero(e > np.max(e) * db(-62))[0][-1] + int(0.05 * SR)
    deb = max(0, np.nonzero(e > np.max(e) * db(-45))[0][0] - int(0.004 * SR))
    s = s[:, deb:fin] / np.max(e)
    s = np.vstack([filtrer(c, haut=25) for c in s])
    if o.air and (o.lieu or nom_lieu) != "sec": s = s + air(s.shape[1] / SR + 0.01, o.air)[:, :s.shape[1]]
    n, m = s.shape[1], int(min(0.35, s.shape[1] / SR * 0.25) * SR)
    s[:, -m:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(m) / m)
    k = min(24, n); s[:, :k] *= np.linspace(0, 1, k)
    return s / np.max(np.abs(s)) * db(o.crete)


def rendre(s, chemin, lieu_nom="dehors", graine=None, mono=False, **reglages):
    """Pour un son sur mesure : finit et écrit. Réglages : distance, dose, air, crete."""
    o = dict(distance=2.0, dose=1.0, air=-46.0, crete=-2.0, lieu=None); o.update(reglages)
    ecrire(chemin, finir(s, lieu_nom, argparse.Namespace(**o)), mono)


def ecrire(chemin, s, mono=False):
    s = s.mean(0, keepdims=True) if mono else s
    q = np.clip(np.round(s.T.ravel() * 8388607), -8388607, 8388607).astype("<i4")
    with wave.open(chemin, "wb") as w:
        w.setnchannels(s.shape[0]); w.setsampwidth(3); w.setframerate(SR)
        w.writeframes(q.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())


def main():
    global rng
    p = argparse.ArgumentParser(description="Crée des SFX de zéro.")
    p.add_argument("son", nargs="?", choices=RECETTES); p.add_argument("--liste", action="store_true")
    for n, v in dict(taille=1.0, force=0.7, feu=0.0, distance=2.0, dose=1.0, crete=-2.0, air=-46.0).items():
        p.add_argument("--" + n, type=float, default=v)
    p.add_argument("--duree", type=float); p.add_argument("--amorce", type=float)
    p.add_argument("--matiere", default="bois", choices=MATIERES); p.add_argument("--sur", choices=MATIERES)
    p.add_argument("--sol", default="pierre", choices=["pierre", "terre", "bois", "neige", "gravier"])
    p.add_argument("--allure", default="pas", choices=ALLURES); p.add_argument("--lieu", choices=LIEUX)
    p.add_argument("--graine", type=int, default=1); p.add_argument("--variations", type=int, default=1)
    p.add_argument("--mono", action="store_true"); p.add_argument("-o", "--sortie")
    o = p.parse_args()
    if o.liste or not o.son:
        for n, f in RECETTES.items(): print("%-11s %s" % (n, f.__doc__.split("\n")[0]))
        return
    base, ext = os.path.splitext(o.sortie or o.son + ".wav")
    for v in range(o.variations):
        rng = np.random.default_rng(o.graine)                # même objet...
        r2 = np.random.default_rng([o.graine, v + 1])
        oo = argparse.Namespace(**vars(o))
        if v:                                                # ...geste différent
            oo.force = float(np.clip(o.force * r2.normal(1, 0.12), 0.1, 1)); oo.taille = o.taille * r2.normal(1, 0.025)
            rng = r2 if o.son not in ("impact", "clic", "ramassage") else rng
        s, l = RECETTES[o.son](oo)
        f = base + ("_%02d" % (v + 1) if o.variations > 1 else "") + (ext or ".wav")
        ecrire(f, finir(s, l, oo), o.mono); print(f)


if __name__ == "__main__":
    main()

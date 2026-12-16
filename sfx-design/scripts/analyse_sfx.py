#!/usr/bin/env python3
"""Mesure un ou plusieurs SFX. Bibliothèque standard uniquement.

    python3 analyse_sfx.py son.wav                  rapport lisible
    python3 analyse_sfx.py son.wav --json           mesures brutes
    python3 analyse_sfx.py pas_*.wav --variations   compare une série
    python3 analyse_sfx.py son.wav --reference vrai.wav   écart avec une vraie prise

Lit le WAV (PCM 8/16/24/32 bits, flottant 32/64). Les autres formats passent
par ffmpeg s'il est installé.

Ce script mesure, il n'écoute pas. Les « points à examiner » signalent où
regarder : un même chiffre peut être un défaut sur un clic d'interface et une
qualité sur un bris de verre. Les seuils sont des repères empiriques.
"""
import argparse
import cmath
import json
import math
import shutil
import struct
import subprocess
import sys

PLANCHER = -120.0
BANDES = [("grave <150", 0, 150), ("bas-medium 150-500", 150, 500),
          ("medium 500-2k", 500, 2000), ("presence 2-5k", 2000, 5000),
          ("aigu 5-10k", 5000, 10000), ("air >10k", 10000, 1e9)]


def db(x):
    return 20 * math.log10(x) if x > 1e-6 else PLANCHER


def db_p(x):
    return 10 * math.log10(x) if x > 1e-12 else PLANCHER


# ---------------------------------------------------------------- lecture

def lire_wav(octets):
    """Renvoie (frequence, [canal, ...]) avec des flottants dans [-1, 1]."""
    if octets[:4] != b"RIFF" or octets[8:12] != b"WAVE":
        raise ValueError("ce n'est pas un fichier WAV RIFF")
    pos, fmt, donnees = 12, None, None
    while pos + 8 <= len(octets):
        nom, taille = octets[pos:pos + 4], struct.unpack("<I", octets[pos + 4:pos + 8])[0]
        corps = octets[pos + 8:pos + 8 + taille]
        if nom == b"fmt ":
            code, nc, sr, _, _, bits = struct.unpack("<HHIIHH", corps[:16])
            if code == 0xFFFE and len(corps) >= 26:
                code = struct.unpack("<H", corps[24:26])[0]
            fmt = (code, nc, sr, bits)
        elif nom == b"data":
            donnees = corps
        pos += 8 + taille + (taille & 1)
    if fmt is None or donnees is None:
        raise ValueError("WAV incomplet (bloc fmt ou data manquant)")
    code, nc, sr, bits = fmt
    pas = bits // 8
    n = len(donnees) // pas
    donnees = donnees[:n * pas]
    if code == 3 and bits in (32, 64):
        v = struct.unpack("<%d%s" % (n, "f" if bits == 32 else "d"), donnees)
    elif code == 1 and bits == 16:
        v = [s / 32768 for s in struct.unpack("<%dh" % n, donnees)]
    elif code == 1 and bits == 32:
        v = [s / 2147483648 for s in struct.unpack("<%di" % n, donnees)]
    elif code == 1 and bits == 24:
        v = [int.from_bytes(donnees[i:i + 3], "little", signed=True) / 8388608
             for i in range(0, n * 3, 3)]
    elif code == 1 and bits == 8:
        v = [(s - 128) / 128 for s in donnees]
    else:
        raise ValueError("codage WAV non géré (code %d, %d bits)" % (code, bits))
    return sr, [list(v[c::nc]) for c in range(nc)]


def charger(chemin):
    with open(chemin, "rb") as f:
        octets = f.read()
    try:
        return lire_wav(octets)
    except ValueError as e:
        if not shutil.which("ffmpeg"):
            raise ValueError("%s ; ffmpeg est absent, impossible de convertir" % e)
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", chemin, "-map", "0:a:0",
                            "-c:a", "pcm_f32le", "-f", "wav", "-"], capture_output=True)
        if r.returncode:
            raise ValueError("illisible par ffmpeg (%s)"
                             % r.stderr.decode(errors="replace").strip().splitlines()[0])
        # En flux, ffmpeg ne connaît pas la taille finale : on la réécrit.
        o, i = bytearray(r.stdout), r.stdout.find(b"data")
        o[i + 4:i + 8] = struct.pack("<I", len(o) - i - 8)
        return lire_wav(bytes(o))


# ---------------------------------------------------------------- outils

_rot = {}


def fft(x):
    n = len(x)
    if n == 1:
        return [complex(x[0])]
    if n not in _rot:
        _rot[n] = [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)]
    p, i = fft(x[0::2]), fft(x[1::2])
    t = [w * b for w, b in zip(_rot[n], i)]
    return [a + b for a, b in zip(p, t)] + [a - b for a, b in zip(p, t)]


def rms_glissant(x, larg, pas):
    """RMS sur une fenêtre de `larg` échantillons, tous les `pas`."""
    cum, s = [0.0], 0.0
    for v in x:
        s += v * v
        cum.append(s)
    n = len(x)
    return [math.sqrt(max(0.0, cum[min(n, i + larg)] - cum[i]) / larg)
            for i in range(0, max(1, n), pas)]


def biquad(x, b, a):
    x1 = x2 = y1 = y2 = 0.0
    out = []
    for v in x:
        y = b[0] * v + b[1] * x1 + b[2] * x2 - a[0] * y1 - a[1] * y2
        x2, x1, y2, y1 = x1, v, y1, y
        out.append(y)
    return out


def ponderer_k(x, sr):
    """Pondération K (ITU-R BS.1770), coefficients recalculés pour sr."""
    k = math.tan(math.pi * 1681.9744509555319 / sr)
    q, vh = 0.7071752369554193, 10 ** (3.99984385397 / 20)
    vb = vh ** 0.499666774155
    a0 = 1 + k / q + k * k
    x = biquad(x, [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0,
                   (vh - vb * k / q + k * k) / a0],
               [2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])
    k, q = math.tan(math.pi * 38.13547087613982 / sr), 0.5003270373253953
    a0 = 1 + k / q + k * k
    return biquad(x, [1, -2, 1], [2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])


def crete_vraie(x):
    """Crête inter-échantillons : interpolation sinc x4 autour des maxima."""
    m = max((abs(v) for v in x), default=0.0)
    if m == 0:
        return 0.0
    idx = sorted((i for i, v in enumerate(x) if abs(v) > 0.7 * m),
                 key=lambda i: -abs(x[i]))[:400]
    best = m
    for i in idx:
        for f in (-0.5, -0.25, 0.25, 0.5):
            s = 0.0
            for j in range(max(0, i - 16), min(len(x), i + 17)):
                d = i + f - j
                s += x[j] * math.sin(math.pi * d) / (math.pi * d) \
                    * (0.5 + 0.5 * math.cos(math.pi * d / 17))
            best = max(best, abs(s))
    return best


# ---------------------------------------------------------------- réel ou fabriqué ?

def indices_synthese(x, sr, env, pas):
    """Ce qui distingue une vraie prise d'un son fabriqué, sans prétendre trancher.

    souffle_pct : part de l'énergie (200 Hz-8 kHz) hors des raies les plus fortes,
                  mesurée dans les coups. Un vrai contact est rempli de bruit ; une
                  somme de modes se réduit à quelques raies.
    fond_db     : niveau des creux entre les coups. Une vraie prise garde de l'air.
    ecart_rythme_pct, ressemblance : régularité et similitude des coups successifs.
    """
    t, emax = pas / sr, max(env)
    demi = max(1, int(0.06 / t))
    coups = [i for i, v in enumerate(env) if v > 0.12 * emax
             and v == max(env[max(0, i - demi):i + demi + 1])]
    coups = [c for k, c in enumerate(coups) if k == 0 or c - coups[k - 1] > demi]
    N = 2048
    fen = [0.5 - 0.5 * math.cos(2 * math.pi * i / N) for i in range(N)]
    lo, hi = int(200 * N / sr), int(min(8000, sr * 0.45) * N / sr)
    spectres, souffles = [], []
    for c in coups[:24]:
        a = max(0, c * pas - N // 8)
        seg = x[a:a + N]
        seg = seg + [0.0] * (N - len(seg))
        p = [abs(z) ** 2 for z in fft([v * w for v, w in zip(seg, fen)])[lo:hi]]
        tot = sum(p)
        if tot <= 0:
            continue
        # On retire les 5 raies dominantes (+/- 3 cases) et on regarde ce qui reste.
        reste = list(p)
        for _ in range(5):
            m = reste.index(max(reste))
            for j in range(max(0, m - 3), min(len(reste), m + 4)):
                reste[j] = 0.0
        souffles.append(100 * sum(reste) / tot)
        b = [sum(p[int(len(p) * (q / 24) ** 2):int(len(p) * ((q + 1) / 24) ** 2) + 1])
             for q in range(24)]
        spectres.append([db_p(v / tot) for v in b])
    r = {"nb_coups": len(coups), "fond_db": None, "ecart_rythme_pct": None,
         "ressemblance": None,
         "souffle_pct": round(sorted(souffles)[len(souffles) // 2], 1) if souffles else None}
    if len(coups) >= 4:
        creux = sorted(min(env[a:b]) for a, b in zip(coups, coups[1:]))
        r["fond_db"] = round(db(creux[len(creux) // 2] / emax), 1)
        ecarts = [b - a for a, b in zip(coups, coups[1:])]
        m = sum(ecarts) / len(ecarts)
        r["ecart_rythme_pct"] = round(
            100 * math.sqrt(sum((e - m) ** 2 for e in ecarts) / len(ecarts)) / m, 1)
        d = [math.sqrt(sum((u - v) ** 2 for u, v in zip(a, b)) / len(a))
             for a, b in zip(spectres, spectres[1:])]
        r["ressemblance"] = round(sum(d) / len(d), 1)
    return r


# ---------------------------------------------------------------- mesures

def mesurer(chemin):
    sr, canaux = charger(chemin)
    nc, n = len(canaux), len(canaux[0])
    if n < 64:
        raise ValueError("fichier vide ou trop court")
    mono = canaux[0] if nc == 1 else [sum(v) / nc for v in zip(*canaux)]
    crete = max(max(abs(v) for v in c) for c in canaux)
    r = {"fichier": chemin, "frequence_hz": sr, "canaux": nc,
         "duree_s": round(n / sr, 4), "crete_dbfs": round(db(crete), 2)}
    if crete < 1e-5:
        r["silencieux"] = True
        return r
    r["crete_vraie_dbtp"] = round(db(max(crete_vraie(c) for c in canaux)), 2)
    r["decalage_continu"] = round(max(abs(sum(c) / n) for c in canaux), 5)

    # Saturation numérique : paliers d'au moins 3 échantillons collés au maximum.
    paliers = 0
    for c in canaux:
        suite = 0
        for k in range(1, n):
            if abs(c[k]) > 0.98 * crete and abs(c[k] - c[k - 1]) < 1e-5:
                suite += 1
                paliers += suite == 2
            else:
                suite = 0
    r["paliers_ecretage"] = paliers

    # Enveloppe : fenêtre 2 ms, pas 0,5 ms. On prend le canal le plus fort si la
    # somme mono s'annule, pour ne pas mesurer un silence dû à la phase.
    forte = max(canaux, key=lambda c: sum(v * v for v in c))
    e_mono, e_forte = (math.sqrt(sum(v * v for v in c) / n) for c in (mono, forte))
    ref = mono if e_mono > 0.35 * e_forte else forte
    pas = max(1, sr // 2000)
    env = rms_glissant(ref, max(2, sr // 500), pas)
    emax = max(env)
    ipic = env.index(emax)
    t = pas / sr
    seuil = emax * 10 ** (-50 / 20)
    actifs = [i for i, v in enumerate(env) if v > seuil]
    deb, fin = actifs[0], actifs[-1]
    r["silence_debut_ms"] = round(deb * t * 1000, 1)
    r["silence_fin_ms"] = round(max(0.0, n / sr - fin * t) * 1000, 1)
    # Attaque : fenêtre 1 ms, pas 0,25 ms, silence ajouté devant. En dessous de
    # 1 ms, la mesure ne distingue plus rien.
    l1, p1 = max(2, sr // 1000), max(1, sr // 4000)
    ea = rms_glissant([0.0] * l1 + ref[:(ipic + 4) * pas + l1], l1, p1)
    i90 = next(i for i, v in enumerate(ea) if v >= 0.9 * max(ea))
    i10 = next(i for i, v in enumerate(ea) if v >= 0.1 * max(ea))
    r["attaque_10_90_ms"] = round((i90 - i10) * p1 / sr * 1000, 1)
    for d in (20, 40):
        s = emax * 10 ** (-d / 20)
        dern = max((i for i, v in enumerate(env) if v > s), default=ipic)
        r["chute_%ddb_ms" % d] = round((dern - ipic) * t * 1000, 1)

    actif = ref[deb * pas:min(n, (fin + 1) * pas + 1)]
    rms = math.sqrt(sum(v * v for v in actif) / len(actif))
    cref = max(abs(v) for v in ref)
    r["rms_actif_dbfs"] = round(db(rms), 2)
    r["facteur_crete_db"] = round(db(cref) - db(rms), 1)

    # Transitoire contre corps : RMS 3 ms max contre RMS de 20 à 100 ms après.
    e3 = rms_glissant(ref, max(2, int(0.003 * sr)), pas)
    ip = e3.index(max(e3))
    a, b = ip * pas + int(0.02 * sr), ip * pas + int(0.10 * sr)
    corps = ref[a:b]
    r["transitoire_sur_corps_db"] = None
    if len(corps) > 0.02 * sr:
        rc = math.sqrt(sum(v * v for v in corps) / len(corps))
        if rc > 1e-5:
            r["transitoire_sur_corps_db"] = round(db(max(e3)) - db(rc), 1)

    # Bords : saut au premier/dernier échantillon, relatif à la crête.
    r["bord_debut_db"] = round(max(db(abs(c[0]) / crete) for c in canaux), 1)
    r["bord_fin_db"] = round(max(db(abs(c[-1]) / crete) for c in canaux), 1)
    q = ref[-max(8, int(0.005 * sr)):]
    r["niveau_5_dernieres_ms_db"] = round(
        db(math.sqrt(sum(v * v for v in q) / len(q)) / emax), 1)

    # Sauts internes : dérivée seconde isolée, très au-dessus de son voisinage.
    d2 = [abs(ref[i + 1] - 2 * ref[i] + ref[i - 1]) for i in range(1, n - 1)]
    lv, sauts, dernier = max(16, sr // 1000), [], -1e9
    cum, s = [0.0], 0.0
    for v in d2:
        s += v
        cum.append(s)
    for i in range(lv, len(d2) - lv):
        if d2[i] > 0.05 * crete and i - dernier > sr // 200:
            autour = (cum[i + lv] - cum[i - lv] - sum(d2[i - 1:i + 2])) / (2 * lv - 3)
            if d2[i] > 25 * autour + 1e-9:
                sauts.append(round((i + 1) / sr * 1000, 1))
                dernier = i
    r["sauts_internes_ms"] = sauts[:10]

    # Intensité perçue (K), fenêtres de 400 ms, fichier complété par du silence.
    total = None
    for c in canaux:
        e = [v * v for v in rms_glissant(ponderer_k(c, sr) + [0.0] * int(0.4 * sr),
                                         int(0.4 * sr), int(0.05 * sr))]
        total = e if total is None else [u + v for u, v in zip(total, e)]
    r["lufs_m_max"] = round(-0.691 + db_p(max(total)), 1)

    # Spectre moyen en puissance, 2048 points, 400 trames au plus.
    N = 2048
    # Silence ajouté aux deux bords : sans lui, la fenêtre effacerait une attaque
    # placée au tout début du fichier, donc justement les aigus du transitoire.
    sig = [0.0] * (N // 2) + ref + [0.0] * N
    saut = max(512, len(sig) // 400)
    fen = [0.5 - 0.5 * math.cos(2 * math.pi * i / N) for i in range(N)]
    moy = [0.0] * (N // 2)
    trames = []
    for i in range(0, max(1, len(sig) - N + 1), saut):
        sp = fft([v * w for v, w in zip(sig[i:i + N], fen)])
        p = [abs(z) ** 2 for z in sp[:N // 2]]
        trames.append(p)
        moy = [u + v for u, v in zip(moy, p)]
    hz = sr / N
    tot = sum(moy[1:]) or 1e-30
    r["energie_par_bande_pct"] = {
        nom: round(100 * sum(p for k, p in enumerate(moy) if k and lo <= k * hz < hi) / tot, 1)
        for nom, lo, hi in BANDES}
    r["centroide_hz"] = round(sum(k * hz * p for k, p in enumerate(moy)) / tot)
    haut = sum(p for k, p in enumerate(moy) if 2500 <= k * hz < 9000)
    bas = sum(p for k, p in enumerate(moy) if 200 <= k * hz < 2500)
    r["aigus_sur_medium_db"] = round(db_p(haut / tot) - db_p(bas / tot), 1)

    # Limite haute : dernière fréquence à moins de 70 dB du maximum.
    mx = max(moy)
    hautes = [k for k, p in enumerate(moy) if p > mx * 1e-7]
    r["bande_utile_hz"] = round(hautes[-1] * hz)

    # Résonances étroites : pic local contre médiane à +/- 1/3 d'octave.
    pics = []
    for k in range(max(3, int(1000 / hz)), min(N // 2 - 2, int(14000 / hz))):
        if moy[k] < mx * 10 ** (-3) or moy[k] != max(moy[k - 2:k + 3]):
            continue
        vois = sorted(moy[int(k / 1.26):int(k * 1.26) + 1])
        ecart = db_p(moy[k] / tot) - db_p(vois[len(vois) // 2] / tot)
        if ecart < 15:
            continue
        # Temps passé à moins de 20 dB du maximum de ce même pic.
        suite = [max(p[k - 1:k + 2]) for p in trames]
        duree = sum(v > max(suite) * 0.01 for v in suite) * saut / sr * 1000
        pics.append({"hz": round(k * hz), "saillance_db": round(ecart, 1),
                     "niveau_rel_db": round(db_p(moy[k] / mx), 1),
                     "tenue_ms": round(duree)})
    r["pics_etroits"] = sorted(pics, key=lambda p: -p["niveau_rel_db"])[:6]

    r.update(indices_synthese(ref, sr, env, pas))

    if nc == 2:
        g, d = canaux
        num = sum(u * v for u, v in zip(g, d))
        den = math.sqrt(sum(u * u for u in g) * sum(v * v for v in d))
        r["correlation_stereo"] = round(num / den, 2) if den > 0 else None
        moyen = math.sqrt((sum(u * u for u in g) + sum(v * v for v in d)) / (2 * n))
        r["perte_en_mono_db"] = round(db(moyen) - db(e_mono), 1)
    r["_env"] = env
    r["_spectre"] = moy
    return r


# ---------------------------------------------------------------- lecture des chiffres

def points(r):
    """(certitude, texte). « defaut » = technique ; « ecouter » = dépend du contexte."""
    if r.get("silencieux"):
        return [("defaut", "Fichier silencieux.")]
    p = []

    def defaut(t):
        p.append(("defaut", t))

    def ecouter(t):
        p.append(("ecouter", t))

    if r["paliers_ecretage"]:
        defaut("%d palier(s) d'écrêtage : reprendre la source ou baisser AVANT la "
               "saturation. Baisser le fichier final ne répare rien." % r["paliers_ecretage"])
    if r["crete_vraie_dbtp"] > -0.3:
        defaut("Crête vraie à %.1f dBTP : risque d'écrêtage à la conversion ou à "
               "l'encodage." % r["crete_vraie_dbtp"])
    if r["bord_debut_db"] > -40:
        defaut("Le fichier commence hors de zéro (%.0f dB de la crête) : clic probable, "
               "couper au passage par zéro ou fondu de 0,5 à 2 ms." % r["bord_debut_db"])
    if r["bord_fin_db"] > -45 or r["niveau_5_dernieres_ms_db"] > -40:
        defaut("Fin coupée : les 5 dernières ms sont à %.0f dB du maximum seulement. Laisser "
               "la queue finir ou fondre sur sa longueur naturelle (normal pour une boucle)."
               % abs(r["niveau_5_dernieres_ms_db"]))
    if r["decalage_continu"] > 0.005:
        defaut("Décalage continu de %.3f : passe-haut très bas (10-20 Hz)."
               % r["decalage_continu"])
    if r["sauts_internes_ms"]:
        ecouter("Discontinuité(s) isolée(s) à %s ms : montage ou artefact, sauf si un contact "
                "net est voulu à cet instant."
                % ", ".join(str(v) for v in r["sauts_internes_ms"]))
    if r["silence_debut_ms"] > 15:
        ecouter("%.0f ms de silence au début : retard perceptible sur un son déclenché."
                % r["silence_debut_ms"])
    if r["silence_fin_ms"] > 500:
        ecouter("%.0f ms presque silencieuses à la fin : raccourcir si une voix de lecture "
                "reste occupée." % r["silence_fin_ms"])
    if r["souffle_pct"] is not None and r["souffle_pct"] < 2.5:
        ecouter("Coups réduits à quelques raies pures (%.0f%% d'énergie hors raies) : signature "
                "d'une synthèse trop pauvre : ajouter du bruit organisé par le geste. Normal pour "
                "une cloche, du verre ou un son tonal voulu." % r["souffle_pct"])
    if r["fond_db"] is not None and r["fond_db"] < -50:
        ecouter("Vide entre les coups (%.0f dB) : aucun air, aucun sol. Artificiel si le son est "
                "livré seul ; normal pour des coups isolés que le moteur posera sur une ambiance."
                % r["fond_db"])
    if r["energie_par_bande_pct"]["grave <150"] > 60:
        ecouter("%.0f%% de l'énergie sous 150 Hz : trop lourd pour un petit objet, et presque "
                "muet sur téléphone ou portable. Normal pour une masse réelle (porte, "
                "explosion, pas de géant)." % r["energie_par_bande_pct"]["grave <150"])
    if r["aigus_sur_medium_db"] > 3:
        ecouter("2,5-9 kHz dépasse le médium de %.0f dB : agressif si le son est proche, fort "
                "ou répété ; attendu pour du verre, des clés, un frottement fin."
                % r["aigus_sur_medium_db"])
    genants = [q for q in r["pics_etroits"] if q["hz"] > 2000 and q["niveau_rel_db"] > -18
               and q["tenue_ms"] > 80]
    if genants:
        ecouter("Pic(s) étroit(s) tenu(s) : %s. Sifflement possible si ce n'est pas un mode "
                "voulu du matériau ou une note choisie."
                % ", ".join("%d Hz (%d ms)" % (q["hz"], q["tenue_ms"]) for q in genants))
    ts = r["transitoire_sur_corps_db"]
    if ts is not None and ts > 20 and r["chute_20db_ms"] < 15 and r["chute_40db_ms"] > 60:
        ecouter("L'attaque dépasse la suite du son de %.0f dB en moins de 15 ms : pointe "
                "claquante à fort volume. Normal pour un clic ou un impact très sec." % ts)
    if r["facteur_crete_db"] < 8 and r["duree_s"] > 0.15:
        ecouter("Facteur de crête de %.0f dB : peu de dynamique. Normal pour un ton tenu, "
                "suspect pour un impact ou un geste." % r["facteur_crete_db"])
    if r["frequence_hz"] >= 44100 and r["bande_utile_hz"] < 17000 \
            and r["energie_par_bande_pct"]["aigu 5-10k"] > 3:
        ecouter("Plus rien au-dessus de %d Hz malgré des aigus présents : source compressée "
                "ou générée en basse résolution ? Ne pas compenser par un boost d'air."
                % r["bande_utile_hz"])
    if r.get("perte_en_mono_db", 0) > 3:
        defaut("Perte de %.0f dB en mono : problème de phase, vérifier l'élargissement "
               "stéréo." % r["perte_en_mono_db"])
    return p


def afficher(r):
    print("== %s" % r["fichier"])
    if not r.get("silencieux"):
        print("  format      %d Hz, %d canal(aux), %.3f s"
              % (r["frequence_hz"], r["canaux"], r["duree_s"]))
        print("  niveaux     crête %.1f dBFS, vraie %.1f dBTP, LUFS-M max %.1f, facteur de "
              "crête %.0f dB" % (r["crete_dbfs"], r["crete_vraie_dbtp"], r["lufs_m_max"],
                                 r["facteur_crete_db"]))
        ts = r["transitoire_sur_corps_db"]
        print("  enveloppe   silence %.0f ms, attaque %s, -20 dB en %.0f ms, -40 dB en "
              "%.0f ms" % (r["silence_debut_ms"],
                           "≤ 1 ms" if r["attaque_10_90_ms"] <= 1
                           else "%.1f ms" % r["attaque_10_90_ms"], r["chute_20db_ms"],
                           r["chute_40db_ms"]))
        print("  attaque     %s" % ("au-dessus du corps de %.0f dB" % ts if ts is not None
                                    else "pas de corps mesurable après 20 ms"))
        print("  spectre     centroïde %d Hz, aigus/médium %+.0f dB, bande utile %d Hz"
              % (r["centroide_hz"], r["aigus_sur_medium_db"], r["bande_utile_hz"]))
        print("  bandes      " + "  ".join("%s: %.0f%%" % kv
                                            for kv in r["energie_par_bande_pct"].items()))
        if r["souffle_pct"] is not None:
            t = "  réalisme    souffle hors raies %.0f%%" % r["souffle_pct"]
            if r["fond_db"] is not None:
                t += (", %d coups, fond %.0f dB, rythme ±%.0f%%, écart entre coups %.1f dB"
                      % (r["nb_coups"], r["fond_db"], r["ecart_rythme_pct"], r["ressemblance"]))
            print(t)
        if r["pics_etroits"]:
            print("  pics        " + ", ".join(
                "%d Hz (%.0f dB, %d ms)" % (q["hz"], q["niveau_rel_db"], q["tenue_ms"])
                for q in r["pics_etroits"]))
        if "perte_en_mono_db" in r:
            print("  stéréo      corrélation %s, perte en mono %.1f dB"
                  % (r["correlation_stereo"], r["perte_en_mono_db"]))
    pts = points(r)
    for cle, titre in (("defaut", "Défauts techniques"),
                       ("ecouter", "À examiner selon le contexte")):
        lot = [t for c, t in pts if c == cle]
        if lot:
            print("  %s :" % titre)
            for t in lot:
                print("    - " + t)
    if not pts:
        print("  Aucun signal technique. Cela ne dit pas que le son est beau ni adapté.")
    print()


def pearson(a, b):
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    dbb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if da == 0 or dbb == 0:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (da * dbb)


def comparer(res):
    res = [r for r in res if not r.get("silencieux")]
    if len(res) < 2:
        print("Il faut au moins deux fichiers non silencieux pour comparer.")
        return
    print("== Cohérence de la série (%d fichiers)" % len(res))
    for cle, nom, u in (("lufs_m_max", "intensité", "LU"), ("centroide_hz", "centroïde", "Hz"),
                        ("chute_20db_ms", "chute -20 dB", "ms"),
                        ("attaque_10_90_ms", "attaque", "ms")):
        v = [r[cle] for r in res]
        print("  %-13s %8.1f à %8.1f %s" % (nom, min(v), max(v), u))
    v = [r["lufs_m_max"] for r in res]
    if max(v) - min(v) > 4:
        print("  - Écart d'intensité de %.1f LU : une variation risque de ressortir du lot."
              % (max(v) - min(v)))
    v = [r["centroide_hz"] for r in res]
    if min(v) > 0 and max(v) / min(v) > 1.6:
        print("  - Brillance très dispersée (x%.1f) : l'objet peut sembler changer de matière."
              % (max(v) / min(v)))
    for i in range(len(res)):
        for j in range(i + 1, len(res)):
            a, b = res[i], res[j]
            if a["frequence_hz"] != b["frequence_hz"]:
                continue
            la, lb = ([math.log10(x + 1e-9 * max(r["_spectre"])) for x in r["_spectre"]]
                      for r in (a, b))
            if pearson(a["_env"], b["_env"]) > 0.998 and pearson(la, lb) > 0.998:
                print("  - %s et %s sont quasi identiques (hors niveau)."
                      % (a["fichier"], b["fichier"]))
    print("  La série se juge à l'oreille, enchaînée au rythme réel du jeu.\n")


def ecart_reference(r, v):
    """Compare un son à une vraie prise : où s'en éloigne-t-il, et dans quel sens ?"""
    print("== Écart avec la référence %s" % v["fichier"])
    for nom in r["energie_par_bande_pct"]:
        a, b = (db_p(q["energie_par_bande_pct"][nom] / 100 + 1e-4) for q in (r, v))
        print("  %-20s %+5.0f dB%s" % (nom, a - b, "   <- à expliquer" if abs(a - b) > 8 else ""))
    for cle, nom, u in (("souffle_pct", "souffle hors raies", "%"), ("fond_db", "fond", "dB"),
                        ("ecart_rythme_pct", "irrégularité", "%"),
                        ("ressemblance", "écart entre coups", "dB"),
                        ("facteur_crete_db", "facteur de crête", "dB"),
                        ("centroide_hz", "centroïde", "Hz")):
        if r.get(cle) is not None and v.get(cle) is not None:
            print("  %-20s %8.1f contre %8.1f %s" % (nom, r[cle], v[cle], u))
    print("  Un écart peut être voulu (autre sol, autre distance). Le but n'est pas la copie.\n")


def main():
    ap = argparse.ArgumentParser(description="Mesure des SFX (n'écoute pas).")
    ap.add_argument("fichiers", nargs="+")
    ap.add_argument("--court", action="store_true", help="une ligne par fichier, plus les alertes")
    ap.add_argument("--json", action="store_true", help="mesures brutes")
    ap.add_argument("--variations", action="store_true", help="compare les fichiers entre eux")
    ap.add_argument("--reference", help="vraie prise à laquelle comparer chaque fichier")
    o = ap.parse_args()
    res, erreurs = [], 0
    for f in o.fichiers:
        try:
            res.append(mesurer(f))
        except (OSError, ValueError, struct.error) as e:
            erreurs += 1
            print("!! %s : %s" % (f, e), file=sys.stderr)
    if o.json:
        print(json.dumps([dict({k: v for k, v in r.items() if k[0] != "_"},
                               points=[{"type": c, "texte": t} for c, t in points(r)])
                          for r in res], ensure_ascii=False, indent=2))
    else:
        for r in res:
            if not o.court or r.get("silencieux"):
                afficher(r)
                continue
            print("%s : %.2f s, LUFS-M %.0f, attaque %.0f ms, -20 dB en %.0f ms, graves %.0f%%, "
                  "aigus/medium %+.0f dB, souffle %s%%, fond %s dB" % (
                      r["fichier"], r["duree_s"], r["lufs_m_max"], r["attaque_10_90_ms"],
                      r["chute_20db_ms"], r["energie_par_bande_pct"]["grave <150"],
                      r["aigus_sur_medium_db"], r["souffle_pct"], r["fond_db"]))
            for _, t in points(r):
                print("  - " + t)
        if o.variations:
            comparer(res)
        if o.reference:
            try:
                v = mesurer(o.reference)
            except (OSError, ValueError, struct.error) as e:
                sys.exit("!! référence %s : %s" % (o.reference, e))
            if v.get("silencieux"):
                sys.exit("!! référence silencieuse")
            for r in res:
                if not r.get("silencieux"):
                    ecart_reference(r, v)
    sys.exit(1 if erreurs else 0)


if __name__ == "__main__":
    main()

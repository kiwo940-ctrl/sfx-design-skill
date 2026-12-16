# Créer un son sur mesure

## Ce que les pros font, traduit en synthèse

| Méthode de bruiteur | Dans le moteur |
|---|---|
| Un geste = plusieurs contacts, jamais un seul | 2 à 6 coups décalés de 5 à 120 ms, de forces inégales |
| L'accessoire est tenu, donc étouffé | extinctions courtes ; les aigus meurent avant les graves |
| On enregistre le sol autant que l'objet | un `Objet` pour chaque corps qui se touche |
| Prises séparées : sourd, net, matière | masse (`texture` grave), attaque (`coup`), grain (`grains`) |
| Cuir, tissu, débris à peine audibles | couches entre -18 et -28 dB |
| Tout se passe au même endroit | un seul `lieu` pour l'ensemble, jamais couche par couche |
| Le feu seul est plat | `turbulence` rapide et lente, plus crépitement |
| Un grand événement se déploie | choc, puis corps 50 à 200 ms après, puis retombées |

Trois erreurs qui « font IA » : des sinus propres sans bruit, un bruit blanc d'amplitude constante, des
événements identiques à intervalles égaux.

## Briques

`texture(d, lambda t, f: ...)` bruit dont le spectre évolue · `bande(f, hz, octaves)` · `turbulence(d,
vitesse, force)` · `grains(d, densite, (hz_min, hz_max), (ms_min, ms_max))` · `Objet(matiere,
taille).coup(force, contact_ms)` · `courbe(d, (t, g), ...)` · `filtrer(x, bas, haut, pente)` ·
`large(f)` stéréo par double tirage · `saturer(x, k)` · `poser(d, (son, dB, depart, pan), ...)` ·
`rendre(s, fichier, lieu_nom)`

## Exemple simple : poser une tasse sur une table

Intention : une tasse pleine posée avec soin, sans choc de vaisselle.

```python
import sys; sys.path.insert(0, "CHEMIN_DU_SKILL/scripts")
import sfx, numpy as np
sfx.rng = np.random.default_rng(4)
tasse, table = sfx.Objet("ceramique", 1.3), sfx.Objet("bois", 1.6)
s = sfx.poser(0.6, (table.coup(.5), 0, 0), (tasse.coup(.45), -5, 0),        # le bord touche
                   (table.coup(.3), -9, .034), (tasse.coup(.3), -12, .034)) # le pied se stabilise
sfx.rendre(s, "tasse.wav", "piece", dose=0.6)
```

À l'écoute : « posée » ou « cognée » ? Céramique ou verre ?

## Exemple stylisé : bouclier d'énergie qui s'active

Intention : une membrane d'air tendue qui se referme, rassurante, sans laser. Ancre physique : une coupe
de verre frottée, plus un souffle.

```python
import sys; sys.path.insert(0, "CHEMIN_DU_SKILL/scripts")
import sfx, numpy as np
sfx.rng = np.random.default_rng(7)
d = 1.4
souffle = lambda: sfx.texture(d, lambda t, f: sfx.bande(f, 300 * 2 ** (2 * np.minimum(1, t / .35)), .8)) \
    * sfx.turbulence(d, 10, .4) * sfx.courbe(d, (0, 0), (.32, 1), (.6, .25), (d, 0))
verre = lambda: sfx.texture(d, lambda t, f: sum(sfx.bande(f, h, .035) / k for k, h in
    enumerate((410, 655, 1090, 1730), 1))) * sfx.turbulence(d, 6, .3) * sfx.courbe(d, (0, 0), (.4, 1), (d, 0))
n = sfx.normer
s = sfx.poser(d, (n(sfx.large(souffle)), 0, 0), (n(sfx.large(verre)), -5, 0),
              (n(sfx.Objet("verre", 2).coup(.4, 1.5)), -10, .33))
sfx.rendre(s, "bouclier.wav", "salle", dose=0.6)
```

À l'écoute : énergie ou simple vent ? Reste-t-il agréable dix fois de suite ?

Le verre est du bruit filtré très étroit, pas des sinus : il garde un frémissement naturel.

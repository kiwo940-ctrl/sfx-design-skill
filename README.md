# sfx-design

**Un skill Claude Code qui crée des effets sonores de zéro, en local, sans rien télécharger.**

[English version](README.en.md)

![Forme d'onde et spectre de trois sons créés par le moteur](exemples/apercu.png)

Tu décris un son (« une grosse explosion de sort de feu », « des pas dans la neige »), Claude choisit la
recette, la règle, crée le fichier WAV et le contrôle. Pas de banque de sons, pas d'API, pas de clé.

## Pourquoi

Beaucoup de SFX générés « font IA » : aigus sifflants, attaques qui claquent, notes trop pures, silence
artificiel, répétitions identiques. Ce skill part des méthodes des bruiteurs : plusieurs petits contacts
par geste, du frottement irrégulier, des aigus qui s'éteignent avant les graves, un même lieu pour tout
le son, et jamais deux coups identiques.

## Écouter

| Son | Commande |
|---|---|
| [Explosion de sort de feu](exemples/explosion-feu.mp3) | `sfx.py explosion --taille 1.6 --feu 1` |
| [Cheval au pas](exemples/cheval-pas.mp3) | `sfx.py sabots --duree 7` |
| [Cheval au galop sur terre](exemples/cheval-galop.mp3) | `sfx.py sabots --allure galop --sol terre --duree 4` |
| [Boule de feu qui passe](exemples/boule-de-feu.mp3) | `sfx.py whoosh --taille 3 --feu 1` |
| [Pas dans la neige](exemples/pas-neige.mp3) | `sfx.py pas --sol neige` |
| [Verre posé sur du bois](exemples/verre-sur-bois.mp3) | `sfx.py impact --matiere verre --sur bois` |
| [Cristal ramassé](exemples/cristal.mp3) | `sfx.py ramassage --matiere verre` |

## Installer

Il faut Python 3 et numpy.

```bash
git clone https://github.com/TON-PSEUDO/sfx-design-skill.git
cd sfx-design-skill
pip install -r requirements.txt
mkdir -p ~/.claude/skills
cp -r sfx-design ~/.claude/skills/
```

Pour un seul projet, copie plutôt le dossier dans `.claude/skills/` à la racine du projet.

## Utiliser avec Claude Code

Demande simplement un son, ou tape `/sfx-design` :

> Fais-moi 5 variantes d'un coup d'épée en bois, son sec et mono pour un jeu.

> Ce son est trop métallique, adoucis-le.

Claude répond avec l'intention, les couches créées, les fichiers, ce qu'il faut vérifier à l'écoute et
les limites.

## Utiliser sans Claude

```bash
python3 sfx-design/scripts/sfx.py --liste
python3 sfx-design/scripts/sfx.py impact --matiere bois --variations 5 --lieu sec --mono -o coup.wav
python3 sfx-design/scripts/analyse_sfx.py --court coup_*.wav --variations
```

**Recettes** : `explosion`, `feu`, `sabots`, `ebrouement`, `impact`, `pas`, `whoosh`, `clic`, `ramassage`.

| Réglage | Effet |
|---|---|
| `--taille`, `--force`, `--duree` | ampleur du son |
| `--matiere`, `--sur`, `--sol` | matériaux |
| `--distance`, `--lieu`, `--dose` | éloignement et espace |
| `--graine` | autre tirage du même son |
| `--variations N` | série cohérente pour un jeu |
| `--mono`, `--crete` | format et niveau |

Les fichiers sont en WAV 48 kHz, 24 bits. La même commande avec la même graine redonne le même son.

Pour un son sans recette, voir [`sur-mesure.md`](sfx-design/references/sur-mesure.md) : les briques du
moteur et deux exemples complets.

## Contenu

```
sfx-design/
├── SKILL.md                 instructions lues par Claude
├── references/sur-mesure.md créer un son qui n'a pas de recette
└── scripts/
    ├── sfx.py               moteur de création
    └── analyse_sfx.py       mesures et alertes
```

## Limites

- Voix, hennissements, foules et animaux expressifs restent peu crédibles en synthèse.
- L'analyse mesure, elle n'écoute pas : l'oreille a le dernier mot.
- Le skill et les options sont en français ; Claude répond dans ta langue.
- Sans Python ou numpy, le skill donne une recette de bruitage ou un prompt, pas de fichier audio.

## Contribuer

Les retours d'écoute sont les plus utiles : ouvre une issue avec la commande exacte, la graine et ce qui
gêne (« siffle », « trop sec », « on dirait du plastique »). Pour ajouter une recette, écris une fonction
dans `sfx.py` et inscris-la dans `RECETTES`.

## Licence

[MIT](LICENSE) © 2026 Kiwo. Les sons que tu crées avec le moteur sont à toi.

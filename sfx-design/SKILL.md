---
name: sfx-design
description: Crée de zéro des effets sonores (SFX) crédibles pour jeux, vidéos et interfaces avec un moteur de synthèse local rapide, sans rien chercher ni télécharger, en évitant le rendu « IA » (sifflant, claquant, plat, artificiel). À utiliser dès qu'il est question de SFX, bruitage, sound design, explosion, sort, feu, impact, coup, pas, sabots, cheval, whoosh, clic ou notification d'interface, ramassage d'objet, ambiance courte, ou quand un son « fait IA », sonne faux, siffle, claque, fatigue ou se répète. Also use for sound effects, game audio and UI sounds requests in English. Si Python ou numpy manque, fournit une recette ou un prompt. Ne concerne pas la musique, la voix off ni le mixage d'un morceau.
---

# Création d'effets sonores

**Fabriquer le son soi-même, vite et à peu de frais.** Pas de recherche web, pas de téléchargement de
sons, sauf demande explicite. Répondre dans la langue de l'utilisateur.

## Budget

Un son courant = **un rendu, une mesure courte, au plus une retouche**. Ne pas relire les scripts, ne pas
afficher de spectrogramme, ne pas produire de rapport long. Ne lire `references/sur-mesure.md` que si
aucune recette ne convient.

## 1. Comprendre (sans interroger inutilement)

Action, matériau, taille, émotion, distance, lieu, répétition. S'il manque une information qui changerait
complètement le son, poser 1 à 3 questions courtes. Sinon, une ligne d'hypothèses et avancer.

Fixer l'intention : « On doit entendre [événement], perçu comme [qualité], sans [piège]. » L'ampleur suit
l'action : un petit geste reste petit.

## 2. Créer

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/sfx.py" explosion --taille 1.6 --feu 1 -o explosion.wav
```

(Si la variable n'est pas remplacée, utiliser le dossier de ce skill.)

| Recette | Réglages utiles |
|---|---|
| `explosion` | `--taille` 0.5 à 3, `--feu` 0 à 1, `--amorce` secondes avant le choc (0 pour un jeu) |
| `feu` | `--taille` 0.3 braises, 1 camp, 3 incendie |
| `sabots` | `--allure pas\|trot\|galop`, `--sol pierre\|terre` |
| `ebrouement` | `--taille` |
| `impact` | `--matiere`, `--sur`, `--force`, `--taille` |
| `pas` | `--sol pierre\|terre\|bois\|neige\|gravier` |
| `whoosh` | `--taille`, `--feu` pour une boule de feu qui passe |
| `clic` | `--matiere`, `--force` |
| `ramassage` | `--matiere verre\|metal\|pierre`, `--taille` |

Matières : bois, pierre, metal, verre, ceramique, terre, corne, plastique, chair.
Pour tous : `--duree`, `--distance` (m), `--lieu sec|dehors|rue|piece|salle|grotte|vallee`, `--dose`
(quantité de lieu), `--air` (fond d'air en dB, 0 pour aucun), `--crete`, `--graine`, `--variations N`,
`--mono`.

- Le tirage compte : pour un autre « jeu » du même son, changer `--graine` avant de toucher au reste.
- Son répété dans un jeu : `--variations 5`, et `--lieu sec --mono` si le moteur gère l'espace.
- Plus fort, plus grave ou plus long n'est pas mieux. Viser juste.

## 3. Mesurer, puis retoucher une seule chose

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/analyse_sfx.py" --court explosion.wav
```

| Signal | Retouche |
|---|---|
| souffle sous 3 % | trop de notes pures : sur mesure, ajouter du bruit organisé |
| fond sous -50 dB | remonter `--air` ou `--dose`, sauf son isolé pour un moteur |
| aigus/medium au-dessus de +3 dB | matière plus douce, `--force` plus basse ou `--distance` plus grande |
| pic étroit tenu | autre `--graine`, ou matière plus amortie |
| graves au-dessus de 60 % sur un petit objet | réduire `--taille` |

Une alerte peut être voulue (verre qui tinte, clic sec) : le dire en une phrase au lieu de la corriger.
Pas d'égalisation ni de compression par réflexe.

Retours d'écoute : « métallique, siffle » → `--distance` ou matière ; « trop sec » → `--dose` ;
« mou » → `--force` ; « faux, répétitif » → `--graine`, puis sur mesure ; « trop énorme » → `--taille`.

## 4. Honnêteté

Dire « mesuré », jamais « écouté », sauf si un outil a vraiment transmis l'audio. Ne citer que des
fichiers présents sur le disque. Dire quand la synthèse atteint sa limite : voix humaine, hennissement,
foule et animaux expressifs restent peu crédibles. Dans ce cas, proposer une recette de bruitage ou un
prompt plutôt qu'un son raté.

**Sans Python ou sans numpy** : proposer `pip install numpy`. Sinon, livrer une recette (couches, sources à
enregistrer, niveaux de départ) ou un prompt décrivant un événement filmé par un micro, et écrire
« Aucun fichier audio n'a été créé ».

## 5. Réponse

Courte, cinq points : **Intention** (avec hypothèses) · **Sources et traitement** (couches fabriquées) ·
**Livré** · **À vérifier à l'écoute** (2 à 4 tests concrets) · **Limites**.

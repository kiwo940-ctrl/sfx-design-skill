# sfx-design

**A Claude Code skill that creates sound effects from scratch, locally, without downloading anything.**

[Version française](README.md)

![Waveform and spectrum of three sounds made by the engine](exemples/apercu.png)

Describe a sound ("a big fire spell explosion", "footsteps in snow"). Claude picks a recipe, tunes it,
renders a WAV file and checks it. No sample library, no API, no key.

## Why

Many generated SFX sound artificial: hissing highs, harsh clicks, overly pure tones, digital silence,
identical repeats. This skill borrows from foley artists instead: several small contacts per gesture,
irregular friction, highs that fade before lows, one shared space, and no two identical hits.

Listen to the demos in [`exemples/`](exemples).

## Install

Requires Python 3 and numpy.

```bash
git clone https://github.com/TON-PSEUDO/sfx-design-skill.git
cd sfx-design-skill
pip install -r requirements.txt
mkdir -p ~/.claude/skills
cp -r sfx-design ~/.claude/skills/
```

## Use

Ask Claude Code for a sound, or type `/sfx-design`. The engine also works on its own:

```bash
python3 sfx-design/scripts/sfx.py --liste
python3 sfx-design/scripts/sfx.py explosion --taille 1.6 --feu 1 -o explosion.wav
python3 sfx-design/scripts/analyse_sfx.py --court explosion.wav
```

Option names are in French: `taille` size, `force` strength, `duree` duration, `matiere` material, `sur`
surface hit, `sol` ground, `lieu` space, `dose` amount of space, `graine` seed, `crete` peak level.

| Recipe | Sound | Recipe | Sound |
|---|---|---|---|
| `explosion` | blast, optional fireball | `pas` | human footsteps |
| `feu` | burning fire | `whoosh` | pass-by, optional flames |
| `sabots` | horse hooves | `clic` | interface click |
| `ebrouement` | horse snort | `ramassage` | item pickup |
| `impact` | object hit | | |

## Limits

- Voices, neighs, crowds and expressive animals are not convincing in synthesis.
- The analyzer measures, it does not listen. Your ears decide.
- Skill instructions and options are in French; Claude replies in your language.

## License

[MIT](LICENSE) © 2026 Kiwo. Sounds you create with the engine are yours.

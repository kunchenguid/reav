# reav launch film

A 40-second film that announces reav's recipe. reav planned it and checked it: the plan is a recipe written from reav's reading of a three-minute phone launch film, and the finished film was measured against that plan and against the reference.

[![Strips of film laid side by side on a glowing light table in a dark room, with a loupe resting on them](poster.jpg)](reav-launch.mp4)

[Watch the film (MP4, 40 s, 1920x1080, 15 MB)](reav-launch.mp4)

The subject is a skill, which has no body, so the film gives it one: an old film is taken apart on a light table, measured with a rule and a loupe, and reduced to one card; a new film is made from the card.

## Why this is the second take

The first take passed every timing check its recipe declared and still sat far below its reference. It was flat cards drawn in code, with a synthesised score and no voice. reav could not say so, because it measured cuts, pace and loudness and nothing about finish.

reav now measures finish and compares it. The same readings on the reference, the first take and this take:

| Reading | Reference | First take | This take |
|---|---|---|---|
| Shaded share of the median frame | 34% | 9% | 37% |
| Flat share of the median frame | 53% | 78% | 48% |
| Tones in use, bits | 4.0 | 2.4 | 4.9 |
| Seconds with no movement inside a shot | 25% | 68% | 13% |
| Third-octave bands within 20 dB of the loudest, of 30 | 27 | 12 | 28 |
| Side level against mid | -8.6 dB | -22.5 dB | -9.5 dB |
| Words a minute | 116 | none | 108 |

These read texture, movement and spectrum, never taste. They show the kind of gap the first take had and that this take does not have it; they do not say this take is as good as its reference. See [What still falls short](#what-still-falls-short).

## What it carries from the reading

The recipe carries the reference's choices as rules, not its shots. No frame, sound or word of the reference is in the film.

| Choice | Rule | In this film | Checked |
|---|---|---|---|
| Hold, then pull back | Hold one full-frame picture for 5 s or more, then pull back to the device that made it | A landscape fills the frame for 3.5 s, then the camera pulls back until it is one frame of film on a light table | Measured: no shot change in the first 6 s |
| Teardown, then assembly | Lay the parts flat near the start and bring them together near the end | The old film cut into its shots on pale paper at 0:06; three pieces of the new film and its sound strip lock into one strip at 0:31 | Looked: a frame of each |
| Pace swing | Cut building passages at least three times faster than explaining | Thirteen shots in 5.7 s while measuring, then two shots of 3.7 s while explaining | Measured: 138 changes a minute against 16, 8.4 times |
| Burst, then hold | Flash eight or more versions in about a second, then hold the new one with no cut | Eight earlier kinds of film notes at three frames each, then the recipe card held 2.3 s under a moving light | Measured: 8 changes in the burst, none in the hold |
| Capture, then the result boxed | Show the capture, then its result alone on black | A new frame under the loupe, then that picture alone in a black card's window; a steel rule against the new film, then the slip of checked rules alone on the dark desk | Looked: both pairs |
| Lineup on hits | Show four variants in one framing, cut on music hits within 2 frames | The recipe card in four paper stocks | Measured: 4 of 4 cuts on an onset |

## Look and sound

The recipe now says, before anything is made, how each kind of picture and each layer of sound will be made and what gap the route leaves.

| Picture class | Made as | Gap the plan declared |
|---|---|---|
| Film on a light table in a dark room | A modelled light table, film strips, a glass loupe and a steel rule, path traced; the table is the main light | The pictures on the film are generated stills: nothing moves inside a frame of film, and no hand or person appears |
| Flat lay and drawing on pale paper | Film pieces, colour chips, a pencil and a measured drawing of the cuts on cream paper under a soft top light and a low warm key | Objects lie still; only the camera moves |
| Cards on a dark desk | Thick card stock with pressed type on a dark desk; a strip light sweeps across the held card | None |
| Name on black | Drawn type under the film's grain | None |

| Sound layer | Made as | Gap the plan declared |
|---|---|---|
| Voice | Thirteen lines, 59 words, from an open-licence speech model run on the computer | A synthetic voice: even pace and little feeling |
| Music | Sampled piano, strings, guitar, marimba, taiko and glockenspiel from a free soundfont, with synthesised sub, pad and pulse at 180 BPM | Sampled and synthesised instruments, not players |
| Effects | Synthesised shutter clicks on the burst, an impact on the hold, a click as each part locks, four rising hits on the lineup | No recorded sound of the objects on screen |

## What the checks found

`verify.py` runs the recipe's rules on the reference first, then on the film. All six measured rules pass on both, and the two rules that can only be looked at are listed for the eye, never as a pass. All six claims that the edit follows its plan pass: 36 of 36 cuts on their planned frames, 37 shots, an average shot of 1.081 s, no cut in the first 5 s, -16 LUFS and 40.000 s.

`compare.py` puts the film beside its reference. It names no finish gap, where the first take had five: flatter pictures, more held seconds, less of the spectrum, nearer mono and no voice. It also pairs a frame of the reference with a frame of the film for each beat, to be judged by eye.

The busiest second, around the burst, has 6 brightness swings in one region of the picture. That is three flashes, which is the WCAG 2.3.1 limit and not over it. `assemble.py` measures this on the encoded film and refuses a film over the limit. The burst shows one card per step, each in a different quarter of the frame, so no part of the picture flashes at the rate of the cuts.

## What still falls short

- Nothing is filmed. The reference has people, hands and a product in real light; this film is a rendered table top.
- The pictures on the film strips are stills from an image model. They do not move.
- The voice is synthetic and the instruments are sampled.
- The film was judged by its maker's eye and by measurement, not by an audience.

## How it was made

One desktop computer made everything, on its built-in graphics processor. Rendering the 864 frames of the sets took 71 minutes.

- **Sets, light and camera:** Blender 4.5, run without its window from `scene.py`. Three sets at one scale (1 unit is 100 mm), path traced with denoising, depth of field, motion blur and bloom.
- **Pictures on the film:** seven stills from an image model, prompted for original subjects with no text. The copies in `pictures/` are JPEG; the film was rendered from the PNG originals.
- **Textures and type:** `textures.py` draws the film strips, cards, rule, slip and the measured drawing from the pictures and the cue sheet. The drawing is the film's own cue sheet.
- **Sound:** `sound.py` makes the narration, score, effects and mix from the cue sheet, at -16 LUFS.
- **Edit and finish:** `assemble.py` lays the shots on the cue sheet's cuts, adds darker corners and grain to every frame, draws the name card and joins the sound.

Licences of what the film uses: Blender is GPL (its renders are not covered by it, and `scene.py` is shared under this project's MIT licence). The speech model is Kokoro v1.0 (Apache-2.0). The soundfont is GeneralUser GS 2.0.3 (free for any use; `sound.py` saves its licence beside it). Among `sound.py`'s Python packages, num2words is LGPL-2.1 and the rest are MIT, BSD or Apache-2.0. The fonts are Noto Sans, Noto Serif Display and Roboto Condensed (SIL Open Font License 1.1) and Hack Nerd Font Mono (MIT). No operating system voice was used.

## Make it again

`cues.json` is the clock: beats, cuts, hits and narration. `recipe.json` is the plan `verify.py` checks. The steps need [uv](https://docs.astral.sh/uv/), ffmpeg, Blender 4.5 and the fonts above (set `FILM_FONTS` to their folder if they are not installed). `sound.py` downloads about 390 MB of model weights and a soundfont into its work folder on first run.

```sh
W=/tmp/reav-film && mkdir -p "$W"
uv run textures.py pictures cues.json "$W/tex"
uv run sound.py --cues cues.json --work "$W/sound" --out "$W/sound.wav"
blender -b --factory-startup -P scene.py -- --tex "$W/tex" --out "$W/frames" \
    --shots all --size 1920x1080 --samples 96
uv run assemble.py "$W/frames" cues.json "$W/sound.wav" "$W/reav-launch.mp4"
```

Add `--preview --size 640x360` to the Blender line for a small animatic in a few minutes. To check a film against the plan and the reference, measure it into a new evidence folder and run `verify.py` and `compare.py` from `skills/reav/scripts` with the reference's evidence folder, as [the recipe guide](../../skills/reav/references/recipe.md) describes.

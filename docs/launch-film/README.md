# reav launch film

A 40-second film that announces reav's recipe. reav planned it and checked it: the plan is a recipe written from reav's reading of a three-minute phone launch film, and the finished film was measured against that plan.

[![The reav studio's Recipe tab showing one choice to carry with its rule, how to make it, how to check it and what is free to change](poster.png)](reav-launch.mp4)

[Watch the film (MP4, 40 s, 1280x720, 5.3 MB)](reav-launch.mp4)

## What it carries from the reading

The recipe carries the reference's choices as rules, not its shots. Every picture is drawn in code and the music is synthesised, so no frame, sound or word of the reference is in the film.

| Choice | Rule | In this film | Checked |
|---|---|---|---|
| Burst, then hold | Flash eight or more versions in about a second, then hold the new one with no cut | Eight earlier recipe layouts at three frames each, then the new choice card held 2 s under a moving light | Measured: seven changes inside the burst after its first cut, none in the hold |
| Pace swing | Cut building passages at least three times faster than explaining and proving | Sketches every half second from 0:10, one long explanation shot from 0:17, then four proof shots | Measured: 137 shot changes a minute while building, 15 while explaining, 26 while proving |
| Hold, then pull back | Hold one full-frame picture for 5 s or more, then pull back to the device that made it | reav's shot sheet of an earlier take fills the frame and pulls back into the reav studio over one 6 s shot | Measured: the first cut is at 0:06 |
| Teardown, then assembly | Lay the parts flat near the start and on the same grid near the end | An old shoot's kit at 0:06.5; the recipe's parts at 0:32, then sliding into one page | Looked: same grid and framing |
| Capture, then the result boxed | Show the capture, then its result boxed on black | A terminal measuring an earlier take, then its shot sheet; a terminal checking that take, then the result | Looked: both pairs |
| Lineup on hits | Show four variants in a locked frame, cut on music hits within 2 frames | The install command for four agents | Measured: each cut within 8.3 ms of a music onset |

## What `verify.py` found

The finished film passes all six claims the recipe declares: 35 of 35 planned cuts within 2 frames (the largest offset is 0 frames), 36 shots, an average shot of 1.111 s, no cut in the first 5 s, -16.0 LUFS and 40.000 s. A pass covers only these claims.

## Choices made for this film

- No narration. On-screen type carries the words, at three words a second or fewer.
- No region of the picture flashes more than twice in any second. `make.py` measures this on the finished picture, over regions a quarter of a 10° field wide, and stops if any region flashes more than three times in a second (the WCAG 2.3.1 limit). The burst comes closest, with two flashes.
- Made with Pillow, numpy and ffmpeg on one computer. No generative model, paid service or download was used. The fonts are Noto Sans (SIL Open Font License) and Hack Nerd Font Mono (MIT).

## Make it again

`recipe.json` is the edit list: shot starts, text cards, tempo, loudness and the claims `verify.py` checks. `make.py` draws, scores and assembles the film from it. The film shows its own shot sheet and check result, so it is made twice: once with stand-ins, which is measured and checked, then again with that measurement.

```sh
S=../../skills/reav/scripts
uv run make.py recipe.json take1 --sans NotoSans.ttf --mono HackNerdFontMono-Regular.ttf
uv run "$S/fetch.py" m1 -- take1/reav-launch.mp4 && uv run "$S/measure.py" m1
uv run "$S/verify.py" m1 m1 --recipe recipe.json
uv run make.py recipe.json take2 --sans NotoSans.ttf --mono HackNerdFontMono-Regular.ttf \
    --measured m1 --verify m1/verify.json
uv run "$S/fetch.py" m2 -- take2/reav-launch.mp4 && uv run "$S/measure.py" m2
uv run "$S/verify.py" m2 m2 --recipe recipe.json
```

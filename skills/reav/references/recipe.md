# Make one like it

Pick a different subject with the same production problem. For each ranked choice, turn its **relationship** into an instruction and a check, tagged with its ID. For example, translate a colour reset into “Lock exposure. Swap only the backdrop on the return. Compare the two thumbnails: the silhouette should still line up.” Not “make it cinematic”. Never direct reuse of source footage, music, logos, brand assets, scripts or designs. Shoot, draw and write original material; compose or license new sound.

## One edit plan across three budgets

Offer all three tiers in starter order. Each needs a concrete `kit` (tools and roles), `time` (estimate with scope, prep, capture, edit and finish; distinguish crew effort from elapsed time) and ordered `steps`. Include sound and delivery. State the compromise and how to check it. Substitute methods, not just prices:

1. **Phone** — phone and free apps. For example brace the phone on books, mark positions with tape, bounce window light off card, record room tone, trim to action in a free editor. For graphics, photograph paper states and time holds in a free timeline. Check legibility on the phone with sound off.
2. **Creator** — a small repeatable kit. Specify e.g. tripod, one soft source and lav, or a drawing tablet and Blender. Block the moves, record a clean plate and isolated audio, build a reusable scene or title preset, compare takes and match levels. Name the step that saves a reshoot.
3. **As made (estimate)** — best guess at a plausible route to comparable polish, **not** a gear identification. Budget people, iterations and handoffs: e.g. animatic approval before layout, lighting tests before a batch render, then composite, grade, mix and review. Scale down if the piece is simple. Explain which observed constraint justifies extra labour.

## Two tables, not a list of source cuts

Use seconds on the proposed edit clock within the source duration, chronological positive intervals. Give both tables the same planned end. A shorter original exercise is fine; state its scope. One continuous take can serve multiple beats. A graphics shot can be a canvas state. Show the relationship through times or named cues.

- `beat_sheet`: `{start,end,beat,action}`. What must the viewer learn or feel now, and what change in picture, speech or sound cues it? Example: `{"start":0,"end":3,"beat":"Pose the puzzle","action":"Show an empty pot; stop the ticking as a leaf enters."}`
- `shot_list`: `{start,end,shot,setup}`. What to capture or animate, framing, movement or hold, light or layer, sound and exit cue. Example: `{"start":0,"end":3,"shot":"A · pot overhead","setup":"Lock top-down by a window. Slide a paper leaf in from left; cut on contact. Record a separate tap."}`

Replace the examples. Check continuity, achievable timing and where each choice enters; allow handles outside the edit slots. Every tier should explain how to execute this plan without requiring the next tier's equipment.

## The recipe file

The three tiers and both tables above are for the person. `recipe.json` in the evidence folder carries the same plan as numbers, so `animatic.py` can render it and `verify.py` can measure it. Use the same shot starts as `shot_list` and the same beats as `beat_sheet`. Times are seconds or `M:SS.mmm`.

```json
{
  "title": "30 s product short, after the reference's pacing",
  "fps": 30, "width": 360, "height": 640, "duration": 30,
  "tempo_bpm": 120, "beat_offset": 0.0,
  "loudness_lufs": -14,
  "beat_sheet": [
    {"start": 0, "end": 4, "beat": "Result first", "action": "Show the finished thing", "follows": "reference hook, 0:00-0:03.9 (summary.md)"}
  ],
  "shots": [
    {"start": 0, "label": "hook: result first", "setup": "Overhead, locked; cut on contact"},
    {"start": 1.0, "label": "problem"},
    {"start": 2.5, "label": "product in hand"},
    {"start": 4.0, "label": "demo 1"},
    {"start": 29.5, "label": "black", "color": [0, 0, 0]}
  ],
  "script": {"words_per_minute": 150, "lines": [{"start": 0.3, "end": 2.4, "speaker": "you", "words": 5, "does": "names the result"}]},
  "text_cards": [{"start": 0.1, "end": 1.0, "text": "Done in 3 s"}],
  "silences": [{"start": 26.0, "end": 26.5}],
  "sound_plan": ["Music lands on the cut at 4.0 s", "Drop out for half a second at 26 s"],
  "claims": {"cut_tolerance_frames": 2, "asl_tolerance_pct": 10, "loudness_tolerance_lu": 1, "hook_window_s": 5, "tempo": false}
}
```

- `shots`: the first starts at 0, each at least one frame after the last, and each ends where the next starts; the last ends at `duration`. A shot with `color` renders as that flat colour with no label, so a planned black is black. The shot detector reads brightness, so two neighbouring shots with their own `color` must differ by at least 12 grey levels, or the animatic would hide the cut; shots without `color` get palette colours chosen to stand apart from their neighbours. A text card that starts or ends inside a shot with its own `color` must leave at least 1.75 s of that plain colour beside it, or run to the shot's edge: the detector reads a shorter flat stretch as a fade and moves the cut, so `animatic.py` refuses it.
- `beat_sheet`: the timed beats, with what each follows: a reference measurement with its timecode, or a design choice.
- `script`: lines with their times and word counts, and the target words per minute measured on the reference. The animatic reports the planned pace against the target.
- `text_cards`: wording slots and timing. Keep each to about three words a second at most; the animatic flags faster ones. A card appearing or leaving on a flat colour can read as a boundary; verify sets aside unplanned boundaries within the cut tolerance of a declared card's start or end and names them.
- Sound plan: `tempo_bpm` with `beat_offset`, or an explicit `beats` list, gives the animatic its clicks; `loudness_lufs` is the target; `silences` are true silence; `sound_plan` holds the rest as lines.
- `claims`: each check can be switched off with `false` (`cut_times`, `shot_count`, `asl`, `hook_cuts`, `loudness`, `duration`). `tempo` is off unless set to `true`, because the tempo estimate can read half or double time and reads poorly under speech. A measured cut matched to a planned one counts on the planned cut's side of the hook window's edge.
- Keep the animatic small (such as 640 by 360, or 360 by 640 for vertical); the claims do not depend on size.

The animatic's sound is a steady tone with clicks, so verify checks the overall level and silences, not loud and quiet sections or sound design. Measured structure (lengths, timings, densities) carries over; the original's content never does.

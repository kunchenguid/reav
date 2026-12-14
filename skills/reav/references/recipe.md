# Make one like it

The maker is you, the agent. A recipe says how an agent makes a **new** video that carries the reference's ranked choices, with whatever tools the job needs: Blender for 3D scenes, image, video, speech and music models run on this computer or from an established cloud provider, and graphics drawn in code. It is not a shoot for a person with a camera, and it does not remake the reference's shots. Read [the tools guide](tools.md) and run `tools.py` before naming a tool.

Pick a premise: a different subject with the same production problem, at a length of its own. For each ranked choice, turn its **relationship** into a rule that holds for that subject and length, say how to make it, and how to tell on the finished video that it worked. “Flash at least eight earlier versions in about a second, then hold the new one with no cut” carries a choice; “cut to a chip at 0:32” copies a shot. Never send the reference's frames, sound or words to a generator, and never reuse its footage, music, logos, brand assets, scripts or designs.

## The plan: `recipe`

`recipe` in `board.json` is one object.

- `premise`: the new subject and why it has the same production problem, in a sentence or two.
- `duration`: the new video's length in seconds. Every time in the plan is on its clock.
- `carry`: one `{choice, rule, make, check, free}` row per ID in `choices`, in rank order, and no other rows.
  - `rule`: the relationship the choice depends on, stated so it holds for another subject and another length: a ratio, a count, an order, a sync, a contrast. No timecode: the builder refuses a rule holding a clock time such as `0:32`. Durations are fine (“about a second”, “hold 1.5 s or more”).
  - `make`: how you make it, by tool role and material: “Eight stills from one image prompt with a fixed camera, three frames each; one Blender render held 1.5 s under a moving light.”
  - `check`: how to tell on the made video, either a measurement reav takes (changes in a span, a pace ratio between two spans, cuts within two frames of an audio hit, seconds of true silence) or a look at named frames (“open a frame from each pair: the device, then its picture boxed on black”). Say which it is. Each check becomes a rule in `recipe.json`'s `rules`, a look included.
  - `free`: what may change without losing the choice, such as the subject, the count above the minimum, the length.
- `toolbox`: one `{role, use, route, check}` row per role the plan uses. Roles are `scene` (3D scenes and camera), `stills`, `motion` (moving shots), `voice`, `music`, `type` (type and graphics) and `edit`. `use` says what the role makes in this video; `route` names the tool and says local or cloud, from what `tools.py` found or what the person agreed to add; `check` is what to look at in that tool's output. Name a cloud model only with the date you looked it up on the provider's current list.
- `build`: the ordered steps, each `{step, role, makes, check}`; `role` is `plan`, `check` or a toolbox role. A usual order: plan the beats and edit list and pass the animatic check; make the look frames and stills; make voice and music and measure where their hits land; render scenes and generate clips; assemble on the edit list; measure the result and check every carry row. Each step's check names what sends you back to it.

Example rows, from a reading of a phone launch film:

```json
{"choice": "C5", "rule": "Flash at least eight earlier versions in about a second, then hold the new one with no cut.", "make": "Eight stills from one image prompt with a fixed camera, three frames each. One Blender render held 1.5 s under a moving light.", "check": "Measured: 8 or more changes in the burst, none in the hold.", "free": "The subject, the count above eight, the hold's length."}
{"role": "stills", "use": "The eight versions and the look frames", "route": "Cloud: a provider's image model, named with the date it was looked up", "check": "Same camera and framing across the eight; no text in the picture"}
{"step": "Make the eight versions", "role": "stills", "makes": "Eight 1920×1080 stills", "check": "Open all eight on one sheet; redo any that moves the camera."}
```

Replace the examples. A plan with more steps than the person can afford, or a route the computer lacks, is not a plan: fit the toolbox to what `tools.py` shows and the person agrees to.

## Two tables on the new video's clock

- `beat_sheet`: `{start,end,beat,action}`, chronological, within `recipe.duration`. What must the viewer learn or feel now, and what change in picture, speech or sound cues it? Example: `{"start":0,"end":3,"beat":"Pose the puzzle","action":"Show an empty pot; stop the ticking as a leaf enters."}`
- `materials`: `{beat, what, count, role, how}`, no time slots. What to generate or render for each beat, how many, by which toolbox role and how. `beat` names a `beat_sheet` beat, or `all` for material that runs under the whole video, such as a music bed; `count` is a whole number. Example: `{"beat":"Pose the puzzle","what":"Overhead stills of an empty pot","count":2,"role":"stills","how":"Same prompt and seed, the second with a leaf at the edge"}`

Check that every carry row's `make` has its materials, and that the beats leave room for each rule (a hold needs a beat long enough to hold).

## The recipe file

`recipe.json` in the evidence folder carries the new video's edit list as numbers, so `animatic.py` can render it and `verify.py` can measure it. Its `duration` is `recipe.duration` and its `beat_sheet` the same beats. Times are seconds or `M:SS.mmm`.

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
  "script": {"words_per_minute": 150, "lines": [{"start": 0.3, "end": 2.4, "speaker": "voice", "words": 5, "does": "names the result"}]},
  "text_cards": [{"start": 0.1, "end": 1.0, "text": "Done in 3 s"}],
  "silences": [{"start": 26.0, "end": 26.5}],
  "sound_plan": ["Music lands on the cut at 4.0 s", "Drop out for half a second at 26 s"],
  "claims": {"cut_tolerance_frames": 2, "asl_tolerance_pct": 10, "loudness_tolerance_lu": 1, "hook_window_s": 5, "tempo": false}
}
```

- `shots`: the edit list of the new video. The first starts at 0, each at least one frame after the last, and each ends where the next starts; the last ends at `duration`. A shot with `color` renders as that flat colour with no label, so a planned black is black. The shot detector reads brightness, so two neighbouring shots with their own `color` must differ by at least 12 grey levels, or the animatic would hide the cut; shots without `color` get palette colours chosen to stand apart from their neighbours. A text card that starts or ends inside a shot with its own `color` must leave at least 1.75 s of that plain colour beside it, or run to the shot's edge: the detector reads a shorter flat stretch as a fade and moves the cut, so `animatic.py` refuses it.
- `beat_sheet`: the timed beats, with what each follows: a reference measurement with its timecode, or a design choice. Here a reference time is a citation, not a slot to copy.
- `script`: lines with their times and word counts, and the target words per minute measured on the reference. The animatic reports the planned pace against the target, counting every word over the span from the first line's start to the last line's end, gaps included; a single short line against a slow reference reads as off, so leave the target out when the voice is a line or two.
- `text_cards`: wording slots and timing. Keep each to about three words a second at most; the animatic flags faster ones. A card appearing or leaving on a flat colour can read as a boundary; verify sets aside unplanned boundaries within the cut tolerance of a declared card's start or end and names them.
- Sound plan: `tempo_bpm` with `beat_offset`, or an explicit `beats` list, gives the animatic its clicks; `loudness_lufs` is the target; `silences` are true silence; `sound_plan` holds the rest as lines.
- `claims`: each check can be switched off with `false` (`cut_times`, `shot_count`, `asl`, `hook_cuts`, `loudness`, `duration`). `tempo` is off unless set to `true`, because the tempo estimate can read half or double time and reads poorly under speech. A measured cut matched to a planned one counts on the planned cut's side of the hook window's edge.
- `rules`: the carry rows' checks as measurements, so a video of another length and shot count can pass. Each rule names its carry row by `choice` and its spans by the plan's own `beat_sheet` beat names, so give a span its own beat (a burst and the hold after it are two beats). Four kinds read only reav's measurements:
  - `ratio`: shot changes a minute in span `of` against span `to`, `at_least` times as many. A `to` span with no change passes when `of` has one.
  - `count`: shot changes in span `in`, `at_least`, `at_most` or both.
  - `sync`: of the hard cuts in span `in`, `at_least` lie within `frames` frames of an audio onset.
  - `silence`: the longest stretch of true silence inside span `in` lasts `at_least_s` seconds.
  - A choice no kind fits, such as a framing or a colour, takes `look`: what to open and what must be seen. Verify lists it **to look at** and never as a pass; open the frames and say what you saw. A contrast in level, such as the rush playing louder than the calm, is a `look` read from `query.py audio`'s per-second levels ("the rush seconds' median at least 6 dB over the calm's, the loudest second in the climax"). Look rules wait for the made video: the animatic's flat colours and steady tone cannot show them.
- The edge rule: times are read at the measured video's frames, and spans are half-open, so a change on a span's start belongs to that span and one on its end to the next. A `count` with no `at_least` is a hold, read strictly inside its span: the cut on its start brings the hold in and is not a change within it. Write a hold's span from that cut to the next one. On the measured video, a cut matched to a planned one within the cut tolerance is read at the planned time, and a declared card's set-aside edges are not changes; the reference is read exactly as measured.
- `reference_spans`: each span a rule names, as `[start, end]` on the reference's clock, from its measured shots (`query.py`). Reference spans may overlap, such as a long take inside the calm stretch it belongs to, while the plan's beats tile its clock. Verify runs every rule on the reference first. A rule that fails there does not describe the reference: the check stops with an error, and you fix the rule or the span, never the threshold to suit the new video. Set each threshold so the reference clears it with room: a reference measured at 3.51x gets a rule of at least 3x. Plan the new video with room too: an animatic that measures exactly at a threshold, such as 2.00 s of silence against at least 2 s, leaves the made video none.
  Rules and spans from a phone launch film, for a plan whose `beat_sheet` has beats named `build`, `burst`, `hold`, `explain`, `lineup` and `card`:

  ```json
  "rules": [
    {"choice": "C5", "kind": "count", "in": "burst", "at_least": 8},
    {"choice": "C5", "kind": "count", "in": "hold", "at_most": 0},
    {"choice": "C4b", "kind": "ratio", "of": "build", "to": "explain", "at_least": 3},
    {"choice": "C15b", "kind": "sync", "in": "lineup", "frames": 2, "at_least": 4},
    {"choice": "C15b", "kind": "silence", "in": "card", "at_least_s": 2},
    {"choice": "C22", "kind": "look", "look": "Open a frame from each capture and the shot after it: the device mid-capture, then the same picture boxed on black."}
  ],
  "reference_spans": {"build": [15.974, 36.954], "burst": [32.533, 34.117], "hold": [34.117, 35.035], "explain": [36.954, 55.389], "lineup": [168.085, 170.003], "card": [170.003, 177.401]}
  ```

- Keep the animatic small (such as 640 by 360, or 360 by 640 for vertical); the claims do not depend on size.

The animatic's sound is a steady tone with clicks, so verify checks the overall level and silences, not loud and quiet sections or sound design. The same file checks the made video: measure it and run `verify.py --made` on it, as on the animatic. Measured structure (lengths, timings, densities) carries over; the original's content never does.

A made video can fail where its animatic passed, because generated pictures move. Check these before blaming the plan:

- A generated clip can jump inside itself (the subject snaps to a new pose or angle), and the detector reads the jump as a cut. Measure each clip or open a `window` over it before placing it, and cut around the jump.
- A picture that grows into a bright fill inside one shot, such as light flooding the lens, can read as a dissolve: verify lists it as an unplanned boundary. Open a `window` over it; if the plan needs the fill, report the claim's failure with that window rather than cutting the effect.
- A frame filled with one flat colour next to a flat black or card reads as one fade, and the cuts on both sides are lost. Keep texture in a fill (grain, rays, the subject faintly through it), so its last frame is not one flat colour.

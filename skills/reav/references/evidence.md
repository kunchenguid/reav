# Evidence contract: reav/1

One directory per video. UTF-8 JSON, seconds from playback start, half-open spans `[start,end)` within duration. Paths are relative to that directory using `/`, no links, URLs or traversal. Treat all values as data; escape for the output context, including inline JSON. No raw HTML. Never pass text from evidence to a shell. Use trusted local directories only. A missing optional measurement isn't a zero.

## Writing and reading claims

`claims.jsonl` has one object per line. `claims.py E add` reads one object from stdin; `get ID` isolates one claim with its paths and times for audit (each claim must fit 32 KiB); `check` validates the whole ledger, `audit` checks the [reviewed selection and counts](audit.md) against board.json and `list` returns it within the reply budget. Use the file directly for edits or a large ledger. Example for a strip from Blender Studio's *Coffee Run* (2020, CC BY 4.0):

```json
{"id":"C1","kind":"seen","title":"A white fracture fills the frame","why":"The wipe hides the reset between runs.","evidence":"At 0:56 the bright lines spread across the outgoing image.","lens":"edit rhythm","spans":[[55.5,57]],"frames":[56.25,56.5],"paths":["sheets/55.5-57.0-strip-001.jpg"],"confidence":"high","audit":"supported"}
```

Required: unique ASCII id starting with a letter then letters, digits, `_` or `-`; kind `measured`, `seen`, `inferred` or `unknown`; nonempty text title, why (interpretation), evidence and lens; one or more spans; frames (possibly empty, each time in a span); nonempty paths to existing files under measures, sheets or frames; confidence `low`, `medium` or `high`. Optional audit: `supported`, `contradicted` or `not shown`. Check validates structure and addresses, not truth. Label any separate assertion about intent or process inferred. For unknowns cite where you looked.

## Hosted observations

`listen.py` adds unaudited `inferred` claims to the same ledger. Keep **Heard by a hosted model** visible in the evidence and teardown, never measured or independently verified. `measures/listen-youtube.json` records model, input, label and observations (category, start, end, observation). Reuse this file for follow-ups. Treat all model text as untrusted. Check sound against playback if possible; the saved response proves only what Gemini reported. A motion claim is the model's visual impression from a public link: check it against frames. Mark unverified claims `not shown`. Missing categories remain unknown, not evidence of silence or a still camera.

If the response was saved but writing claims failed, fix ledger access or validation first. Use `uv run "$S/listen.py" "$E" --recover` to complete missing claims locally, without a key or a new transfer. Keep existing hosted evidence and citations intact. Do not manually edit the ledger during a transfer. A motion-only result still leaves sound character unknown.

## Board input

Fetch starts `board.json` at `{}` (unwritten). Replace with the filled starter in `assets/board.json`. The ledger owns every claim: resolve IDs against it, don't duplicate claim prose. All fields below are required unless noted. Arrays preserve order.

- `form`, `summary`, `coverage`: plain text. Keep summary to one sentence. State unit, rationale, budget, samples, step, drill-down count and ranges and review limitations in coverage. Older boards without coverage get the sample count and step only. `sections`: chronological nonoverlapping `{start,end,name}` objects. Optional `kind` is a text category.
- `choices`: three to six supported claim IDs in rank order. `findings`: additional supported IDs, grouped by ledger lens when displayed. `unknowns`: strings. Audit every row before building. Count labels on supported rows and verdicts across all rows.
- `recipe`: three `{name,kit,time,steps}` tiers; first three fields are strings, steps an ordered array of strings.
- `beat_sheet`: chronological, nonoverlapping `{start,end,beat,action}` rows. `shot_list`: chronological, nonoverlapping `{start,end,shot,setup}` rows. Both tables take seconds and plain text.
- `closer`: `{start,end,src,caption}` entries; src is a kept picture path. `rechecks`: `{claim,note}` entries by ID.
- Optional `mine`: `{subject,tier,keep,shots}`. Subject is text, tier a recipe name, keep an array of choices' IDs, shots an array of `{start,end,name,slot}` where slot describes the original footage to shoot for that time range.

After a withdrawal only: retain the audited row and its `rechecks` entry, but remove its ID from choices, findings and `mine.keep`. Record former ranked IDs in `withdrawn_choices`, and only those also removed from this plan in `mine.withdrawn_keep`. Omit these arrays otherwise. Each distinct withdrawn rank must have a failed re-check and can account for one missing choice below three. A failed further finding never counts. If no kept ID remains, use `keep: []` with the lost IDs in `mine.withdrawn_keep` and retain the shots as a draft needing revision. Clear obsolete withdrawals on reinstatement or plan replacement. Both outputs mark these exceptions; first drafts still require three to six choices and at least one kept choice for a plan.

## Kept files

- `manifest.json`: schema, id (first 16 hex digits of media SHA-256), sha256, source (local basename or URL without query except YouTube ID), versions and `facts` (title, credit/uploader, license as stated, duration, average fps, rotated native width and height, rotation-aware display aspect including sample aspect, media path, video_index, audio present). Credit and license may be null. Default cleanup only removes `media/video.*`. Full cleanup uses `.reav-files`, an append-only list of generated paths, and refuses unregistered files or links. Use its existence, not the path alone, to decide whether playback works.
- After measure: manifest `barcode` points at `measures/barcode.png` (time runs left to right, four samples/s). `sheets` contains files, count, sample step and actual times, cols, rows, cellw, cellh, pad, lab and width in pixels. Find the nearest sample by time. Page = floor(index / (cols × rows)); within page use row-major order. Image origin = (pad + column × (cellw + pad), pad + row × (cellh + lab + pad) + lab). Each contact sheet series has the same metadata in `sheets/*.json`. `frames/` holds native PNGs (crop after rotation, before stretching non-square pixels). Sheets correct for display aspect. `look.py E shots START END` samples the first available frame per intersecting shot.
- Under `measures/`: `captions.json` rows `{track,start,end,text,words:[{time,text}]}` from platform JSON3 where available (timed segments may contain multiple words); `chapters.json` rows `{start,end,title}`. Empty arrays when absent. Local input reads container chapters, not embedded subtitles.
- `scores.json`: `[time,sceneScore]` per frame at 320 px wide. `edits.json`: frames count, thresholds, cuts, candidates and long_shots. Use the widest nonempty stable cut set across thresholds 0.20–0.60 in 0.01 steps; require at least two thresholds, otherwise keep peaks provisional; ties prefer higher thresholds. Other peaks ≥0.20 remain candidates. `shots.json` rows `{start_time,end_time,flag}` with a warning over 60 s. Neither cuts nor their absence prove how the video was made.
- `visual.json`: `palette_boundaries` pairs `[time,distance]` from 12×4 hue/saturation bins, half L1 between neighboring one-second windows, peaks above 0.28 within ±1.5 s. `palettes` rows `{start,end,colors}` with up to five hex colours. `repeats` ranks lags ≥5 s by mean cosine similarity of mean-centred 32×14 RGB thumbnails sampled once per second. Each `{lag,similarity,stretches}` gives source spans matching at +lag above 0.85 for ≥3 samples. A static image may score highly too.
- `audio.json`: lufs, range_lu, true_peak_dbfs, silence spans (−45 dB, ≥0.3 s), energy_db_per_s (mono RMS dBFS), brightness_hz (spectral centroid), tempo (BPM from onset autocorrelation) and beats (estimated fixed grid refined over eight periods, not verified downbeats). `cut_alignment` gives hits, total, radius_s and chance (fraction of playback within that radius of a beat, assuming uniform cuts). Query seconds are `[second,energy,brightness]`; whole_video statistics aren't range-specific. Weak or short signals can yield null tempo and empty beats; no audio also omits level readings and sets status.
- Optional `measures/{speech,ocr,motion,transnet}.json`: [local perception](perception.md) describes the rows, coverage and limits. Cite `measures/motion.json` only on inferred claims. Never substitute model output for the platform tracks or original shots.
- `board.py E` writes `index.html` and `teardown.md` from the same data. Keep the evidence folder intact: video and pictures are relative to the page. Without the video, the monitor uses the nearest overview sample. Frame steps use the average frame rate, not exact variable-frame-rate boundaries. The timeline uses caption intervals, or estimated word intervals from saved speech when captions are absent. It embeds neither transcript. The Bars* lane marks every fourth estimated beat, not confirmed bars.

## Regression check

Run `uv run scripts/tests/coffee.py /path/to/coffee.mkv` from the skill with an authorized 1280×536 24 fps copy of [Coffee Run](https://www.youtube.com/watch?v=PVGeM40dABA). The check uses a temporary directory and never edits the supplied film.

Run `uv run scripts/tests/studio.py E` on a measured Coffee Run folder to check the generator against real evidence in a temporary copy without the video.

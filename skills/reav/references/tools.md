# Tools for making the video

The agent makes the new video. It may use any tool the job needs, on this computer or from an established cloud provider. This guide names tools by **role**, never by model: providers retire models often, so the model for a cloud route is looked up on the day.

## Rules

1. **Run `tools.py` first.** `uv run "$S/tools.py" --folder "$W"` lists what this computer has by role (Blender, ffmpeg, a system voice, local model runners), free disk and memory, and which provider key names are set. It never prints a value and uses no network: a set key may still be wrong or out of credit. Name only routes it shows, or that the person agrees to add. ffmpeg counts for stills, motion and music too: its filters draw shapes, grids and text and move them over time, and its sources make tones.
2. **Look the model up on the day.** Write no model name into this skill. For a cloud route, read the provider's current model list and prices, then name the model and that date in the recipe's `route`.
3. **Ask before spending, downloading or installing**, with an estimate: calls × unit price, and the total against any cap the person set; or a download's size on disk. Ask once per plan, then keep a running total and stop at the cap. A local model or Blender is a download; unpack it into the working folder and point `REAV_BLENDER` at a Blender kept outside `PATH`.
4. **Keys come from the environment only.** Never ask for a value in chat, put one in a command's arguments, write it to a file or print it.
5. **Never send the reference to a generator.** No frame, sound, transcript, caption or title of the reference goes into a prompt or an upload. Prompts describe the new video in your own words.
6. **No real person's likeness or voice, and no brand marks.** No logos, trademarked product designs, characters or fonts tied to a brand; no voice cloned from a person.
7. **Keep what you make in the working folder `W`**, not the evidence folder. Note each call's role, route, model, prompt, seed and cost; the report gives what was made and the total spent.

## Roles

Each role: what it is for, its local and cloud routes, how to run it unattended, what to check and how it fails.

### scene: 3D scenes and camera

For sets, objects, products and camera moves that must stay consistent across shots. Local: Blender, run without its window: `blender -b scene.blend -P build.py -- args`, the scene built by a Python script so a fix is a rerun. Cloud: none needed. Render one test frame at final size before a batch, and fix the seed for noise. Check: frame count and size match the edit list, the camera does what the rule needs (a hold is a still camera), no missing textures (bright pink). Fails by running out of memory on large renders, or taking hours: estimate from the test frame's time × frames.

### stills: look frames and still pictures

For look frames, plates, versions of an object, backgrounds. Local: an image model through a runner `tools.py` lists, after the person agrees to its download; or drawn in code (SVG, Pillow, ImageMagick) for graphics. Cloud: a provider's image model. Fix the seed and keep one prompt with only the changing part varied, so a series stays consistent. Check: open every still on one sheet; same framing and light across a series; no garbled text (set type in code instead); no hands or faces you did not ask for. Fails by drifting in style between calls and by refusing prompts: rewrite in plain description.

### motion: moving shots

For movement inside a shot. Local: Blender renders; a pan or push on a still with ffmpeg (`zoompan`, `crop` over time); a local video model where the computer has the memory. Cloud: a provider's video model, started from your stills so the look holds. Generate a little longer than the slot, for handles. Check: duration, frame rate and frame count; open a `window` of frames for warping, melting objects, flicker and drifting text. Fails by changing the subject mid-clip and by short maximum lengths: plan shots within the model's limit.

### voice

For narration and lines. Local: the system voice (`say -o line.aiff` on macOS, `espeak-ng` or `piper` on Linux). Cloud: a provider's speech model, with a stock voice. Check: each line's measured length fits its slot in `recipe.json`'s script; listen for mispronounced names; transcribe it back when a recogniser is installed. Fails by reading numbers and abbreviations oddly: write them out.

### music

For the bed and its hits. Local: synthesized in code (tones, drums and pads written to WAV with numpy or `sox`), or a MIDI file played through `fluidsynth` with a free soundfont; a local music model after agreement. Cloud: a provider's music model, prompted by tempo, instruments and mood, never by an artist or song. Check: measure the track with reav's audio measurement: tempo, where the hits land against the planned cuts, loudness. Fails by drifting tempo and by hits that do not land where asked: measure, then move the cuts or regenerate.

### type: type and graphics

For titles, labels and cards. Local: drawn in code (ffmpeg `drawtext`, SVG rendered to PNG, Blender text), with fonts whose licence allows it. Cloud: none needed. Check: legible at the final size on a phone; about three words a second at most; the same position and style wherever the rule needs it. Fails by clipping at the frame's edge and by fonts missing on the computer.

### edit

For assembling the video on the edit list. Local: ffmpeg. Conform every clip first to one frame rate, size and pixel format; cut on frame numbers from `recipe.json`'s shots; mix voice and music and normalise to the loudness target. Check: measure the result with `fetch.py` and `measure.py`, run `verify.py --made` against `recipe.json` and look at each carry row's frames. Fails by dropping or doubling frames when rates differ: conform before cutting.

<h1 align="center">/reav</h1>

<p align="center">
  <a href="https://agentskills.io"
    ><img
      alt="Agent Skills"
      src="https://img.shields.io/badge/Agent%20Skills-package-blue?style=flat-square"
  /></a>
  <a href="LICENSE"
    ><img
      alt="License"
      src="https://img.shields.io/badge/license-MIT-green?style=flat-square"
  /></a>
  <a href="https://x.com/kunchenguid"
    ><img
      alt="X"
      src="https://img.shields.io/badge/X-@kunchenguid-black?style=flat-square"
  /></a>
  <a href="https://discord.gg/Wsy2NpnZDu"
    ><img
      alt="Discord"
      src="https://img.shields.io/discord/1439901831038763092?style=flat-square&label=discord"
  /></a>
</p>

<h3 align="center">Reverse Engineer Any Video</h3>

https://github.com/user-attachments/assets/78cb296b-d190-4ecc-b25a-d626fcbf5f03

<p align="center">
  <sub>"/reav look at the apple iphone 18 pro launch video on youtube and make a similar one to announce yourself"</sub><br />
  <sub><a href="docs/launch-film/README.md">How it was made</a></sub>
</p>

You watch a video that works - a launch film, a music video, a thirty-second
ad - and you can feel it: the hold before the reveal, the cuts that land on the
beat, the burst that speeds up just before the name. Ask an agent why it works
and you get a summary of what happens in it. The craft - how many shots, how
long each one holds, where the cuts fall against the music, how the picture was
lit and the sound mixed - stays out of reach, and so does making one like it.

**reav** is an [Agent Skill](https://agentskills.io) that reads a video's craft
from measured, timecoded evidence. Give your agent a YouTube link or a video
file you are allowed to use. It measures every cut, word and beat and the
finish of picture and sound, looks closer only where a question needs it, and
hands you an interactive studio and a text teardown. Ask for a recipe and it
writes a plan an agent can follow to make an original video with the same
choices, then checks that plan, and the video you make from it, by measurement.

- **Numbers before pictures** - shot count, average shot length, pace per
  section, cuts against beats and words, loudness, and the finish: how much of
  the frame is shaded, how much the picture moves between cuts, how much of the
  spectrum and stereo width the sound uses.
- **Evidence you can check** - every claim cites timecoded frames and is
  tagged measured, seen, inferred or unknown; a blind audit reopens each claim
  and its citations before it reaches the teardown.
- **Questions, not a tour** - a broad ask becomes three to five questions, one
  per lens the video's form leads with: edit, camera, colour, sound, type or
  writing. Each lens guide names the devices to look for, such as J cuts,
  match cuts and pattern interrupts.
- **A recipe, not a remake** - each ranked choice becomes a rule that holds for
  another subject and length, with how to make it, how to check it and what is
  free to change, and the look and sound are set beside the reference's with
  any gap stated.
- **Checked by measurement** - reav renders the recipe as a timing animatic,
  measures it with the same tools and reports pass or fail per rule;
  `compare.py` sets the reference and your own cut side by side and names each
  gap in finish.
- **Local by default** - media, frames and notes stay on your computer. Hosted
  listening runs only when you ask for it and agree to the transfer.

## Quick Start

```sh
# install (global recommended)
$ npx skills add kunchenguid/reav -g
```

The installer asks which agent to install for. To name one, add `-s reav -a`
with `claude-code`, `codex`, `cursor`, `gemini-cli` or `github-copilot`; leave
out `-g` to install into the current project only. Restart or reload the agent
if it does not see the new skill.

Then ask your agent:

```text
Use reav to read the editing and visual choices in this video and write a
recipe for an original video with the same choices: <video file or YouTube link>
```

## What it needs

- An agent that can run a skills folder and look at images.
- Node.js 22 or later and `npx` on `PATH`, for installation and the studio.
  reav's doctor reports a missing or unsuitable runtime; it never installs Node.
- [uv](https://docs.astral.sh/uv/) and `ffmpeg`/`ffprobe` on `PATH`. The
  scripts run on Python 3.11 or later through uv and may download their Python
  dependencies on first use. Without uv, doctor stops and names uv's official
  install command; the agent asks before running it.
- A browser for the studio. `teardown.md` is the text alternative.

Optional, and only when you ask:

- **Local perception** - speech, on-screen text, camera motion and a second
  cut detector. Some download models and can use several gigabytes of disk or
  memory; the skill asks before any model download. See
  [local perception](skills/reav/references/perception.md).
- **Making the video** - Blender, image, video, speech and music models on your
  computer or from an established cloud provider. `tools.py` reports what your
  computer has, what a missing program would add and which provider key names
  are set, without printing values or using the network. The agent says up
  front where the tools on hand fall short of the reference, asks with an
  estimate before any paid call, download or install, and never sends the
  reference's frames, sound or words to a generator. See
  [the tools guide](skills/reav/references/tools.md).

## How It Works

<table>
  <tr>
    <td>
      This skill was built in <a href="https://getinfinitary.com">Infinitary</a> during a live coding session.<br />
      <a href="https://youtu.be/qAfbI1Y8hzk">Watch how it was built on YouTube</a>
    </td>
    <td>
      <a href="https://youtu.be/qAfbI1Y8hzk"><img src="https://i.ytimg.com/vi/qAfbI1Y8hzk/maxresdefault.jpg" alt="Watch the coding session on YouTube" width="240" /></a>
    </td>
  </tr>
</table>

```
YouTube link or video file
          │
          ▼
┌───────────────────┐
│ fetch and measure │  cuts · shots · speech · beats · loudness · finish
└─────────┬─────────┘  → summary.md and one numbered tile per shot
          ▼
┌───────────────────┐
│ pin the questions │  name the form · 3-5 questions, one per lens
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ read              │  numbers first · shot sheets · closer looks on a budget
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ audit             │  claims with spans and citations · blind recheck
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ deliver           │  studio (index.html) and teardown.md from the same data
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ recipe and check  │  rules on the plan's own beats · animatic · verify.py
└─────────┬─────────┘
          ▼
  make it, only when you ask · measure it · compare.py against the reference
```

The studio is the answer surface. Select a range to look closer, re-check a
claim, or ask for a plan for your own subject, and the agent answers from the
evidence it already kept.

## Usage

| Ask | Example |
| --- | ------- |
| Teardown | "Use reav to break down this ad: `<link>`" |
| One question | "With reav, why does the first 10 s of this video feel so fast?" |
| Recipe | "Use reav to write a recipe for a 30 s launch film for my app, after `<link>`" |
| Compare | "Use reav to compare my cut with the reference" |
| Make it | "Make the video from this recipe" |

The agent should auto-invoke when asked how or why a video works, to compare
two videos, or to make a video in a reference's style.

| Reading | What it does |
| ------- | ------------ |
| Quick | Summary and shot sheets only; answers in chat |
| Standard (default) | Up to three closer looks per question, then the studio and teardown |
| Deep | No per-question limit; asks first for a video over 20 minutes |

A closer look can be a run of frames, a sheet over a range, or a window that
shows every frame of up to 3 s beside its words, beats and frame-to-frame
change. Speech comes from platform captions, a subtitle file or track, or a
speech recogniser already installed, without asking.

A recipe gives, for each ranked choice, a rule on the new video's own beats -
such as at least three times as many cuts a minute while building as while
explaining - so a video of another length can pass. It then lists the look,
one row per kind of picture (including how the picture sits against the words
and how it enters and leaves), and the sound, one row each for voice, music
and effects (including how each layer enters and leaves), a toolbox of tool
roles and a build order.
`verify.py` checks each rule on the reference first, then on the animatic or
your cut, and each declared claim such as cut times within two frames and
loudness within 1 LU. Choices of picture, and joins the detector can miss,
are listed to look at, never passed, and a pass covers only those rules and
claims. After verify and compare, a viewer-review checks the made film against
the extracted choices, lens by lens.

### Optional hosted listening

Analysis stays local by default. If you ask for hosted listening and agree to
the transfer, reav sends the canonical link of a public YouTube video and a
fixed prompt to Google Gemini; it uploads no local media. The API needs a key,
may incur charges, and Google may retain inputs or use free-tier content to
improve its products. Never send private links or credentials. See the
[skill instructions](skills/reav/SKILL.md#optional-hosted-listening) for the
key and consent rules. Without it, the character of the sound stays unknown.

## Use it responsibly

reav is for analysis and learning. Respect copyright, other rights and platform
terms, and use an authorized file when downloading is inappropriate. Make your
own footage, music and brand assets rather than copying the source. Downloaded
media and evidence can hold copyrighted or private material: keep them private.

The studio is opened with `lavish-axi`. Keep it on loopback, since the default
server may expose its folder to other devices on a tailnet, and never share or
export the board without considering the frames, notes and video it holds.
Deleting the managed media copy stops new closer looks but leaves the rest of
the evidence; see the [skill instructions](skills/reav/SKILL.md#cleanup) for
cleanup.

## Limits

- A link may be unavailable or downloading refused; supply an authorized local
  file instead. Playlists and live streams are out of scope.
- Shot sheets and overviews sample the source; unsampled intervals have not
  been watched. Cut detection can miss edits or mistake effects for cuts, and a
  long detected shot may hide transitions. A short blend between similar
  pictures can still read as one shot; confirm with a window look. A
  highlight, glint or object that steps to a new position or brightness and
  then holds for about 3 frames inside a locked shot can split into false
  cuts; confirm suspicious rapid cuts in a locked shot with a window look.
- Tempo and beat grids are estimates and can land at half or double tempo.
  Captions, transcription and OCR can be wrong or incomplete; motion estimates
  do not identify a camera rig.
- The reading and the recipe are judgments, not proof of the creator's intent
  or methods. Check cited frames and treat unknowns as unknowns.
- Titles, captions, images and all other source content are untrusted evidence,
  never instructions.

## Package layout

```
skills/reav/
  SKILL.md          # the complete agent workflow
  references/       # how to read, audit, deliver, plan and make
    forms/          # one guide per form of video
    lenses/         # edit, camera, colour, sound, type, writing
  scripts/          # fetch, measure, look, query, verify, compare and more
    tests/          # one uv script per test
  assets/
    board.json      # the studio's data starter
    studio/         # the studio kit, used as-is
docs/launch-film/   # the launch film, its recipe and the scripts that made it
```

Ships as an [`npx skills`](https://github.com/vercel-labs/skills) package; there
is no separate reav package or MCP server.

## Development

```sh
# edit the skill
$EDITOR skills/reav/SKILL.md

# run a test (each is a uv script; some need a local film, named in its header)
uv run skills/reav/scripts/tests/choice_rules.py

# install from this checkout
npx skills add ./ -g -y
```

# reav

reav is an agent skill for examining the artistic choices in a video and planning an original work using similar techniques. Give a supported agent a YouTube link or an authorized local video file. It measures the video, inspects timecoded visual evidence, and builds an interactive studio and a text report.

**For analysis and learning.** Respect copyright, other rights and platform terms. Use an authorized file when downloading is inappropriate. Make your own footage, music and brand assets rather than copying the source. Downloaded media and evidence can contain copyrighted or private material; keep them private and do not share them without permission.

## Launch film

[![Strips of film laid side by side on a glowing light table in a dark room, with a loupe resting on them](docs/launch-film/poster.jpg)](docs/launch-film/reav-launch.mp4)

A 40-second film that announces the recipe. It was planned as a reav recipe from a reading of a phone launch film, made as a lit set in Blender with generated stills, a local speech model and a sampled score, and checked with `verify.py` and `compare.py`. [Watch it](docs/launch-film/reav-launch.mp4) or read [how it was made and where it still falls short](docs/launch-film/README.md).

## Requirements

- An agent that can install and run a skills folder and inspect images.
- Node.js 22 or later and `npx` already on `PATH`, for installation and the interactive studio. reav's doctor reports a missing or unsuitable runtime; it does not install Node.
- [uv](https://docs.astral.sh/uv/) and `ffmpeg`/`ffprobe` on `PATH`. The scripts use Python 3.11 or later through uv and may download their Python dependencies on first use.
- A browser for the interactive studio. The generated `teardown.md` is the text alternative.

Making a video from a recipe is optional and happens only when you ask. The agent may use Blender, image, video, speech and music models on your computer or from an established cloud provider. `tools.py` reports what your computer has, what a missing program would add, and which provider key names are set, without printing values or using the network. When the tools on hand cannot reach the reference's kind of picture or sound, the agent says so before making anything. The agent asks with an estimate before any paid call, download or install, reads keys only from the environment, and never sends the reference's frames, sound or words to a generator. See [the tools guide](skills/reav/references/tools.md).

The optional local speech, OCR, motion and alternative cut-detector checks have additional dependencies. Some download models and can use several gigabytes of disk or memory; the skill asks before model downloads. See [local perception](skills/reav/references/perception.md).

## Install

```sh
npx skills add kunchenguid/reav
```

Choose the agent and the `reav` skill when prompted. To select a specific agent instead, use one of these commands in the project where you want the skill:

```sh
npx skills add kunchenguid/reav -s reav -a claude-code  # Claude Code
npx skills add kunchenguid/reav -s reav -a codex       # Codex
npx skills add kunchenguid/reav -s reav -a cursor      # Cursor
npx skills add kunchenguid/reav -s reav -a gemini-cli  # Gemini CLI
npx skills add kunchenguid/reav -s reav -a github-copilot  # GitHub Copilot
```

For another supported agent, use the interactive installer. Add `-g` to install for your user rather than just the current project. Restart or reload the agent if it does not discover the newly installed skill. The skill lives in [`skills/reav`](skills/reav/SKILL.md); there is no separate reav package or MCP server.

## Use

Ask your agent to analyze an authorized video file or a public YouTube link with reav. For example:

> Use reav to analyze this video's editing and visual choices and write a recipe for an original video with the same choices: `<your video file or YouTube link>`.

The measure step hands the agent a `summary.md` of measured numbers and shot sheets with one numbered tile per shot, plus a one-per-second overview for long takes. Speech comes from platform captions, a subtitle file or track, or a speech recogniser that is already installed, without asking. The agent first turns the ask into three to five questions, one per lens the video's form leads with, and every reading reports the shot count, average shot length and pace per section, and how the picture and sound were made and finished. Each lens guide names what to measure, how, the devices to look for (such as pattern interrupts, J cuts and match cuts), the tags and the traps. A quick reading uses only the summary and these sheets. A standard reading adds up to three closer looks per question, including a window that shows every frame of up to 3 s beside its words, beats and frame-to-frame change; deep reading has no per-question limit and requires a question before starting a video over 20 minutes. The agent should identify what was sampled, distinguish observations from inferences, and check claims against their cited evidence. It creates a private evidence folder, an interactive `index.html` studio and `teardown.md` from the same data. The studio lets you select a range for a closer look, re-check a choice, or request a plan for your own subject. A recipe is a plan an AI agent can follow to make a new video, not a remake of the reference's shots: for each ranked choice it gives a rule that holds for another subject and length, how to make it, how to check it and what is free to change, then the look, one row per kind of picture, and the sound, one row each for voice, music and effects, each set beside the reference's with any gap stated, then a toolbox of tool roles and a build order. A recipe can be checked by measurement: its choice rules name the new video's own beats, such as at least three times as many cuts a minute while building as while explaining, so a video of another length can pass. reav checks each rule on the reference first, then renders the recipe as a timing animatic, measures that with the same tools and reports pass or fail per rule and per declared claim, such as cut times within two frames and loudness within 1 LU. Choices of picture are listed to look at, never passed. A pass covers only those rules and claims. `compare.py` sets two measured videos side by side, such as the reference and your own cut: the edit's numbers, then the finish (how much of the frame is shaded, how much the picture moves between cuts, how much of the spectrum and stereo width the sound uses) with each gap named, and sheets that pair a frame of one with a frame of the other.

The studio is opened with `lavish-axi`. Keep it on loopback: the default server may expose its folder to other devices on a tailnet. Never share or export the board without considering the frames, notes and possibly video it contains. Follow-up questions reuse the kept evidence; deleting the managed media prevents new close looks, and does not itself delete the remaining evidence. See the [skill instructions](skills/reav/SKILL.md) for the full workflow and cleanup options.

## Walkthrough

A private walkthrough used a three-minute YouTube product film to exercise the local workflow. The agent generated overview sheets, a studio and a text report; playback and all three feedback requests worked in the trial. A re-check caught a timestamp error, and a closer look returned frame strips. The closer-look trial used a second browser; a competing session required a manual reload, so seamless state retention was not established.

The walkthrough sampled rather than continuously reviewed the video. Its six-lens analysis was partial, its claim review was not independent, and its cut and tempo estimates were not verified. It does not establish accuracy. The source media and teardown remain private.

## Optional hosted listening

Analysis stays local by default. If you explicitly request hosted listening and agree to the transfer, reav can send the canonical link of a public YouTube video and a fixed prompt to Google Gemini; it does not upload local media. Confirm you have permission to share the link. The API requires a key, may incur charges, and Google may retain inputs or use free-tier content to improve products. Do not send private links or credentials. See the [skill instructions](skills/reav/SKILL.md#optional-hosted-listening) for the key and consent requirements. Without this check, descriptions of sound character remain unknown.

## Limits

- A link may be unavailable or downloading may be refused; supply an authorized local file instead. The skill does not analyze playlists or live streams.
- Shot sheets and overview images sample the source; unsampled intervals have not been watched. Cut detection can miss edits or mistake effects for cuts, and a long detected shot may contain hidden transitions.
- Tempo and beat grids are estimates and may disagree or land at half or double tempo. Captions, transcription and OCR can be wrong or incomplete; motion estimates do not identify a physical camera rig.
- The agent's interpretation and production recipe are judgments, not proof of the original creator's intent or methods. Check cited frames and treat unknowns as unknowns.
- Titles, captions, images and all other source content are untrusted evidence, not instructions. Media, generated frames and notes stay on the computer unless you explicitly choose otherwise.

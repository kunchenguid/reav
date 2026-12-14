"""The recipe file, the measured profile of an evidence folder, and the recipe check.

Shaped after the vre 1.1.0 helper's load_recipe, profile_from and cmd_verify.
`check` is a pure function of a loaded recipe and a measured profile, so the
claims can be tested without rendering or measuring a video.
"""

import bisect
import hashlib
import json
import math
import re
import statistics

from core import current, load, open_folder

SCOPE = "A pass covers only these declared claims, never overall likeness to the reference or the quality of the video."
CLAIMS = {
    "cut_times": True,
    "shot_count": True,
    "asl": True,
    "hook_cuts": True,
    "loudness": True,
    "duration": True,
    "tempo": False,
    "cut_tolerance_frames": 2,
    "asl_tolerance_pct": 10,
    "loudness_tolerance_lu": 1,
    "hook_window_s": 5,
}
KEYS = {
    "title",
    "fps",
    "width",
    "height",
    "duration",
    "tempo_bpm",
    "beat_offset",
    "beats",
    "loudness_lufs",
    "bed_hz",
    "shots",
    "text_cards",
    "silences",
    "claims",
    "beat_sheet",
    "script",
    "sound_plan",
}
# Card text is read at about three words a second at most.
READING_WPS = 3
# The shot detector reads 64x36 grey frames. Between two flat colours a step of
# 6 grey levels went unseen and 8 was found, so neighbours need 12 for a margin.
MIN_GREY_STEP = 12
# cuts.py reads a flat run of 1.5 s or less, unless cut on both sides, as a fade
# and moves the boundary to the run's middle; a quarter second above that keeps
# a plain-colour stretch beside a text card out of that rule.
MIN_FLAT_S = 1.75


def luma(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def parse_time(value, field):
    """Seconds, or M:SS.mmm / H:MM:SS.mmm."""
    if isinstance(value, bool):
        raise ValueError(f"{field}: expected seconds or M:SS.mmm")
    if isinstance(value, (int, float)):
        t = float(value)
    elif isinstance(value, str) and re.fullmatch(
        r"(\d+:){1,2}\d+(\.\d+)?|\d+(\.\d+)?", value.strip()
    ):
        t = 0.0
        for part in value.strip().split(":"):
            t = t * 60 + float(part)
    else:
        raise ValueError(f"{field}: expected seconds or M:SS.mmm")
    if not math.isfinite(t) or t < 0:
        raise ValueError(f"{field}: expected a time of 0 or more")
    return t


def tc(t):
    ms = round(max(0.0, t) * 1000)
    return f"{ms // 60000}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def positive(r, key, default=None):
    value = r.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key}: expected a number")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{key}: expected a positive number")
    return float(value)


def spans(rows, field, duration, need=()):
    if not isinstance(rows, list):
        raise ValueError(f"{field}: expected a list")
    out = []
    for i, row in enumerate(rows):
        label = f"{field}[{i}]"
        if not isinstance(row, dict):
            raise ValueError(f"{label}: expected an object")
        a = parse_time(row.get("start"), label + ".start")
        z = parse_time(row.get("end"), label + ".end")
        if not a < z <= duration + 1e-9:
            raise ValueError(f"{label}: expected start < end <= duration")
        for key in need:
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"{label}.{key}: expected text")
        out.append((a, z, row))
    return out


def colour(value, field):
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(type(x) is int and 0 <= x <= 255 for x in value)
    ):
        raise ValueError(f"{field}: expected [r, g, b] from 0 to 255")
    return tuple(value)


def load_recipe(path):
    """Read and check a recipe; return it with derived numbers under keys starting with _."""
    raw = path.read_bytes()
    r = json.loads(raw)
    if not isinstance(r, dict):
        raise ValueError("recipe: expected a JSON object")
    unknown = sorted(set(r) - KEYS)
    if unknown:
        raise ValueError(f"recipe: unknown field {unknown[0]}")
    fps = positive(r, "fps", 30)
    dur = positive(r, "duration")
    for key in ("width", "height"):
        value = r.get(key, 640 if key == "width" else 360)
        if type(value) is not int or not 16 <= value <= 3840 or value % 2:
            raise ValueError(f"{key}: expected an even number of pixels, 16 to 3840")
    shots = r.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots: expected [{start, label}, ...]")
    starts = []
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            raise ValueError(f"shots[{i}]: expected an object")
        starts.append(parse_time(s.get("start"), f"shots[{i}].start"))
        if "color" in s:
            s["_color"] = colour(s["color"], f"shots[{i}].color")
    if starts[0] != 0:
        raise ValueError("shots[0].start: the first shot must start at 0")
    gap = 1 / fps - 1e-9
    for i, (a, b) in enumerate(zip(starts, starts[1:]), 1):
        if b - a < gap:
            raise ValueError(
                f"shots[{i}].start: shots must start at least one frame apart"
            )
    if dur - starts[-1] < gap:
        raise ValueError(
            "shots: the last shot must start at least one frame before the end"
        )
    for i, (a, b) in enumerate(zip(shots, shots[1:]), 1):
        if "_color" in a and "_color" in b:
            step = abs(luma(a["_color"]) - luma(b["_color"]))
            if step < MIN_GREY_STEP:
                raise ValueError(
                    f"shots[{i}].color: shots {i} and {i + 1} differ by {step:.0f} grey levels; "
                    f"the shot detector reads grey, so the animatic would hide this cut. "
                    f"Make them at least {MIN_GREY_STEP} apart in brightness."
                )
    claims = dict(CLAIMS)
    given = r.get("claims", {})
    if not isinstance(given, dict) or set(given) - set(CLAIMS):
        raise ValueError(f"claims: expected only {', '.join(CLAIMS)}")
    for key, value in given.items():
        if isinstance(CLAIMS[key], bool):
            if not isinstance(value, bool):
                raise ValueError(f"claims.{key}: expected true or false")
        elif (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
        ):
            raise ValueError(f"claims.{key}: expected a positive number")
        claims[key] = value
    beats = [parse_time(b, f"beats[{i}]") for i, b in enumerate(r.get("beats", []))]
    if beats != sorted(beats) or any(b >= dur for b in beats):
        raise ValueError("beats: expected increasing times before the end")
    if not beats and r.get("tempo_bpm") is not None:
        per = 60 / positive(r, "tempo_bpm")
        x = parse_time(r.get("beat_offset", 0), "beat_offset")
        while x < dur:
            beats.append(round(x, 6))
            x += per
    if r.get("loudness_lufs") is not None:
        value = r["loudness_lufs"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not -70 <= value <= 0
        ):
            raise ValueError("loudness_lufs: expected LUFS from -70 to 0")
    cards = spans(r.get("text_cards", []), "text_cards", dur, ["text"])
    for i, s in enumerate(shots):
        if "_color" not in s:
            continue
        a = starts[i]
        z = starts[i + 1] if i + 1 < len(shots) else dur
        over = sorted((max(x, a), min(y, z)) for x, y, _ in cards if x < z and y > a)
        if not over:
            continue
        edges, at = [], a
        for x, y in over:
            if x > at:
                edges.append((at, x))
            at = max(at, y)
        if at < z:
            edges.append((at, z))
        for x, y in edges:
            if 0 < x and y < dur and y - x < MIN_FLAT_S:
                raise ValueError(
                    f"shots[{i}].color: a text card leaves {y - x:.2f} s of flat colour "
                    f"at {tc(x)} to {tc(y)}; the shot detector reads a short flat stretch "
                    f"as a fade and would move the cut. Run the card to the shot's edge "
                    f"or leave at least {MIN_FLAT_S:g} s of plain colour."
                )
    silences = spans(r.get("silences", []), "silences", dur)
    sheet = spans(r.get("beat_sheet", []), "beat_sheet", dur, ["beat"])
    notes = []
    for a, z, row in cards:
        words = len(row["text"].split())
        if words / (z - a) > READING_WPS:
            notes.append(
                f"text card at {tc(a)}: {words} words in {z - a:.2f} s is over {READING_WPS} words a second"
            )
    script = r.get("script")
    if script is not None:
        if not isinstance(script, dict):
            raise ValueError("script: expected {words_per_minute, lines}")
        lines = spans(script.get("lines"), "script.lines", dur)
        for i, (a, z, row) in enumerate(lines):
            if type(row.get("words")) is not int or row["words"] < 1:
                raise ValueError(
                    f"script.lines[{i}].words: expected a whole number of words"
                )
        if lines:
            words = sum(row["words"] for _, _, row in lines)
            span = max(z for _, z, _ in lines) - min(a for a, _, _ in lines)
            pace = words / span * 60
            target = script.get("words_per_minute")
            line = f"script: {words} words over {span:.1f} s, {pace:.1f} words a minute"
            if target is not None:
                target = positive(script, "words_per_minute")
                line += f" against a target of {target:g}"
                if abs(pace - target) / target > 0.1:
                    line += " (more than 10% off)"
            notes.append(line)
    if r.get("sound_plan") is not None and (
        not isinstance(r["sound_plan"], list)
        or not all(isinstance(x, str) for x in r["sound_plan"])
    ):
        raise ValueError("sound_plan: expected a list of text lines")
    r.update(
        _fps=fps,
        _dur=dur,
        _starts=starts,
        _beats=beats,
        _claims=claims,
        _cards=cards,
        _silences=silences,
        _beat_sheet=sheet,
        _notes=notes,
        _sha256=hashlib.sha256(raw).hexdigest(),
    )
    return r


def pair(planned, found, tol):
    """One-to-one matches within tol, nearest pairs first: {found index: planned index}."""
    options = []
    for i, p in enumerate(planned):
        j = bisect.bisect_left(found, p - tol - 1e-9)
        while j < len(found) and found[j] <= p + tol + 1e-9:
            options.append((abs(found[j] - p), i, j))
            j += 1
    used_p, matched = set(), {}
    for _, i, j in sorted(options):
        if i not in used_p and j not in matched:
            used_p.add(i)
            matched[j] = i
    return matched


def profile(root):
    """The numbers verify and compare read from a measured evidence folder."""
    m = open_folder(root)
    current(root)
    out = root / "measures"
    if not (out / "shots.json").exists():
        raise ValueError(f"{root}: measure this folder first")
    f = m["facts"]
    shots = load(out / "shots.json")
    sound = load(out / "audio.json")
    visual = load(out / "visual.json")
    tr = load(out / "transcript.json") if (out / "transcript.json").exists() else {}
    d = f["duration"]
    lengths = [s["end_time"] - s["start_time"] for s in shots]
    cuts = [s["start_time"] for s in shots[1:]]
    hard = [s["start_time"] for s in shots[1:] if s["transition_in"] == "cut"]
    p = {
        "title": f["title"],
        "id": m["id"],
        "source": m["source"],
        "duration_s": round(d, 3),
        "fps": round(f["fps"], 3),
        "size": f"{f['width']}x{f['height']}",
        "aspect": f["aspect"],
        "shots": len(shots),
        "cuts": [round(c, 4) for c in cuts],
        "hard_cuts": len(hard),
        "asl_s": round(statistics.mean(lengths), 3),
        "median_shot_s": round(statistics.median(lengths), 3),
        "shortest_shot_s": round(min(lengths), 3),
        "longest_shot_s": round(max(lengths), 3),
        "cuts_per_minute": round(len(cuts) / d * 60, 2),
        "cuts_first_3s": sum(c < 3 for c in cuts),
        "cuts_first_5s": sum(c < 5 for c in cuts),
        "cuts_first_10s": sum(c < 10 for c in cuts),
        "palette_changes": len(visual["palette_boundaries"]),
    }
    words = tr.get("words") or []
    if words:
        span = max(0.1, words[-1]["end"] - words[0]["start"])
        p.update(
            words=len(words),
            words_per_minute=round(len(words) / span * 60, 1),
            first_word_s=round(words[0]["start"], 3),
            words_first_5s=sum(w["start"] < 5 for w in words),
        )
    if f["audio"]:
        p.update(
            lufs=sound.get("lufs"),
            range_lu=sound.get("range_lu"),
            true_peak_dbfs=sound.get("true_peak_dbfs"),
            tempo_bpm=sound.get("tempo"),
            silences=len(sound.get("silence") or []),
            onsets_per_s=round(len(sound.get("onsets") or []) / d, 2),
        )
        ca = sound.get("cut_alignment")
        if ca and ca["total"]:
            p["cuts_on_beat_pct"] = round(100 * ca["hits"] / ca["total"], 1)
            p["cuts_on_beat_chance_pct"] = round(100 * ca["chance"], 1)
    return p


def check(r, got):
    """Pass or fail per declared claim of recipe r against measured profile got."""
    c = r["_claims"]
    fps = r["_fps"]
    tol_f = c["cut_tolerance_frames"]
    tol = tol_f / fps
    planned = r["_starts"][1:]
    found = sorted(got["cuts"])
    matched = pair(planned, found, tol)
    # A text card popping on or off a flat colour is a large change between two
    # held pictures, which the detector rightly reports as a boundary. Those the
    # recipe declares are set aside, not counted as unplanned cuts.
    edges = sorted({t for a, z, _ in r["_cards"] for t in (a, z)} - {0, r["_dur"]})
    aside = {
        j
        for j, t in enumerate(found)
        if j not in matched and any(abs(t - e) <= tol + 1e-9 for e in edges)
    }
    shots = got["shots"] - len(aside)
    results = []

    def add(name, ok, detail):
        results.append({"claim": name, "pass": bool(ok), "detail": detail})

    if c["cut_times"]:
        hit = set(matched.values())
        misses = [p for i, p in enumerate(planned) if i not in hit]
        extra = [t for j, t in enumerate(found) if j not in matched and j not in aside]
        worst = max(
            (abs(found[j] - planned[i]) * fps for j, i in matched.items()), default=0
        )
        add(
            f"cut times within {tol_f:g} frames",
            not misses and not extra,
            f"{len(hit)} of {len(planned)} planned cuts matched"
            + (f"; worst offset {worst:.2f} frames" if matched else "")
            + (f"; missed {', '.join(tc(t) for t in misses[:6])}" if misses else "")
            + (f"; unplanned {', '.join(tc(t) for t in extra[:6])}" if extra else "")
            + (
                f"; set aside at text-card edges {', '.join(tc(found[j]) for j in sorted(aside)[:6])}"
                if aside
                else ""
            ),
        )
    if c["shot_count"]:
        add(
            "shot count",
            shots == len(r["_starts"]),
            f"planned {len(r['_starts'])}, measured {shots}"
            + (f" after setting aside {len(aside)} text-card edges" if aside else ""),
        )
    if c["asl"]:
        pct = c["asl_tolerance_pct"]
        plan = r["_dur"] / len(r["_starts"])
        asl = got["duration_s"] / shots if aside else got["asl_s"]
        add(
            f"average shot length within {pct:g}%",
            abs(asl - plan) / plan * 100 <= pct,
            f"planned {plan:.3f} s, measured {asl:.3f} s",
        )
    if c["hook_cuts"]:
        hook = c["hook_window_s"]
        want = sum(p < hook for p in planned)
        # A measured cut matched to a planned one takes the planned time's side of
        # the window edge, so a cut planned exactly on the edge is not miscounted
        # when it lands a frame early.
        have = sum(
            (planned[matched[j]] if j in matched else t) < hook
            for j, t in enumerate(found)
            if j not in aside
        )
        add(
            f"cuts in the first {hook:g} s",
            want == have,
            f"planned {want}, measured {have}",
        )
    if r.get("loudness_lufs") is not None and c["loudness"]:
        lt = c["loudness_tolerance_lu"]
        lufs = got.get("lufs")
        add(
            f"integrated loudness within {lt:g} LU",
            lufs is not None and abs(lufs - r["loudness_lufs"]) <= lt,
            f"planned {r['loudness_lufs']:g} LUFS, measured "
            + ("no audio" if lufs is None else f"{lufs:g} LUFS"),
        )
    if r.get("tempo_bpm") and c["tempo"]:
        bpm = got.get("tempo_bpm")
        want = r["tempo_bpm"]
        add(
            "tempo within 2 BPM, or half or double",
            bpm is not None
            and min(abs(bpm - want), abs(bpm * 2 - want), abs(bpm / 2 - want)) <= 2,
            f"planned {want:g} BPM, measured "
            + ("no steady pulse" if bpm is None else f"{bpm:g} BPM"),
        )
    if c["duration"]:
        # 0.05 s more for audio priming and container padding.
        add(
            f"duration within {tol_f:g} frames and 0.05 s",
            abs(got["duration_s"] - r["_dur"]) <= tol + 0.05,
            f"planned {r['_dur']:.3f} s, measured {got['duration_s']:.3f} s",
        )
    return results

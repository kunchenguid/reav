import math
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from core import ff, run, save


def extract(root, f, start, end, step=None, frame=False, crop=None, overview=False):
    media = root / f["media"]
    stream = ["-map", f"0:{f['video_index']}"]
    name = "overview" if overview else f"{start}-{end}-{step or 'strip'}"
    if frame:
        name = (
            f"frames/{start}"
            + ("" if not crop else "-" + "-".join(map(str, crop)))
            + ".png"
        )
        raw = run(
            ff(
                media,
                *stream,
                "-ss",
                str(start),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "-",
            )
        )
        if not raw:
            raise ValueError("No frame at or after this time")
        import io

        image = Image.open(io.BytesIO(raw))
        if crop:
            x, y, w, h = crop
            if (
                min(x, y) < 0
                or min(w, h) <= 0
                or x + w > image.width
                or y + h > image.height
            ):
                raise ValueError("Crop outside frame")
            image = image.crop((x, y, x + w, y + h))
        image.save(root / name)
        return {"files": [name], "size": image.size}
    cw = 188
    ch = min(1500, max(1, round(cw * f["height"] / f["width"])))
    pad = 4
    lab = 20
    cols = 8
    rows = min(7, 1564 // (ch + lab + pad))
    width = cols * (cw + pad) + pad
    per = rows * cols
    files = []
    times = []
    font = ImageFont.load_default(size=14)
    select = f"gte(t,{start})*lt(t,{end})"
    if step:
        select += f"*(isnan(prev_selected_t)+gt(floor((t-{start})/{step}),floor((prev_selected_t-{start})/{step})))"
    with tempfile.TemporaryDirectory() as temp:
        pattern = str(Path(temp) / "%09d.jpg")
        cmd = ff(
            media,
            *stream,
            "-v",
            "info",
            "-t",
            str(end),
            "-vf",
            f"select='{select}',scale={cw}:{ch},showinfo",
            "-fps_mode",
            "passthrough",
            "-q:v",
            "2",
            pattern,
        )
        log = subprocess.run(cmd, check=True, capture_output=True).stderr
        times = [
            float(t)
            for t in re.findall(rb"Parsed_showinfo_[^\n]+?pts_time:\s*([\d.e+-]+)", log)
        ]
        if not times:
            raise ValueError("No frames in range")
        for offset in range(0, len(times), per):
            batch = times[offset : offset + per]
            height = pad + math.ceil(len(batch) / cols) * (ch + lab + pad)
            sheet = Image.new("RGB", (width, height), "#141414")
            draw = ImageDraw.Draw(sheet)
            for i, t in enumerate(batch):
                x = pad + i % cols * (cw + pad)
                y = pad + i // cols * (ch + lab + pad)
                with Image.open(pattern % (offset + i + 1)) as im:
                    sheet.paste(im, (x, y + lab))
                ms = round(t * 1000)
                draw.text(
                    (x + 2, y),
                    f"{ms // 60000}:{ms // 1000 % 60:02}.{ms % 1000:03}",
                    fill="white",
                    font=font,
                )
            file = f"sheets/{name}-{len(files) + 1:03}.jpg"
            sheet.save(root / file, quality=88)
            files.append(file)
    result = {
        "files": files,
        "count": len(times),
        "times": times,
        "step": step,
        "cols": cols,
        "rows": rows,
        "cellw": cw,
        "cellh": ch,
        "width": width,
        "pad": pad,
        "lab": lab,
    }
    save(root / f"sheets/{name}.json", result)
    return result

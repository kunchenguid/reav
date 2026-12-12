# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import hashlib

from core import emit, main, open_folder, parser


def clean():
    p = parser()
    p.add_argument("--confirm", action="store_true")
    a = p.parse_args()
    m = open_folder(a.folder)
    media = a.folder / m["facts"]["media"]
    if not media.name.startswith("video."):
        raise ValueError("Not a managed copy")
    with media.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != m["sha256"]:
            raise ValueError("Media changed; refusing deletion")
    if a.confirm:
        media.unlink()
    emit(
        {
            "media": m["facts"]["media"],
            "removed": a.confirm,
            "note": "Only the media copy; pictures, measurements and writing remain. Pass --confirm to remove.",
        }
    )


main(clean)

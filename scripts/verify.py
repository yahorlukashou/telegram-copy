#!/usr/bin/env python3
"""Compare Telegram's copy of this exact post with its intended ranges."""
import argparse
import io
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import subprocess
from build import PAYLOADS, prepare, summary, units


def unpack(data):
    stream = io.BytesIO(data)

    def take(n):
        block = stream.read(n)
        if len(block) != n:
            raise ValueError("Truncated Telegram data")
        return block

    def number():
        return struct.unpack("<I", take(4))[0]

    fields = {}
    while stream.tell() < len(data):
        name = take(take(1)[0]).decode("ascii")
        kind = take(1)[0]
        if kind == 0:
            value = number()
        elif kind == 1:
            value = struct.unpack("<q", take(8))[0]
        elif kind == 2:
            raw = take(1)[0]
            if raw > 1:
                raise ValueError("Invalid flag")
            value = bool(raw)
        elif kind == 4:
            value = take(number()).decode("utf-8")
        elif kind == 5:
            number()  # Optional custom emoji metadata
            take(number())
            continue
        elif kind == 6:
            value = [number() for _ in range(number())]
        elif kind == 8:
            value = []
            for _ in range(number()):
                number()  # type id
                value.append(unpack(take(number())))
        elif kind == 11:
            value = None
        else:
            raise ValueError(f"Unexpected field type {kind}")
        fields[name] = value
    return fields


def coverage(runs, length):
    # Telegram may split a continuous range into separate emoji and text runs.
    # Compare every UTF-16 position, style and complete link destination.
    covered = set()
    for start, end, kind, payload in runs:
        if not (0 <= start < end <= length):
            raise ValueError("Invalid Telegram range")
        covered.update((i, kind, payload) for i in range(start, end))
    return covered


def decode_run(record):
    kind = record["_rawValue"]
    if kind == 2:
        value = record.get("language") or None
    elif kind == 10:
        value = record.get("collapsed", False)
    elif kind in PAYLOADS:
        value = record[PAYLOADS[kind]]
    else:
        value = None
    return record["start"], record["end"], kind, value


def verify(data, text, runs):
    result = unpack(data)
    if result["t"] != text:
        raise ValueError("Text changed")
    actual = [decode_run(r) for r in result["t.a"]]
    wanted = coverage(runs, units(text))
    found = coverage(actual, units(text))
    if wanted != found:
        kinds = sorted({item[1] for item in wanted ^ found})
        raise ValueError(f"Different style coverage or metadata for attribute types {kinds}")


def check(app, isolated):
    contents = app / "Contents"
    post = json.loads((contents / "Resources/Post.json").read_text(encoding="utf-8"))
    text, runs = (("", []) if post.get("image") and post["segments"] == [] else prepare(post["segments"]))
    info = ""
    if post.get("image"):
        photo = (contents / "Resources/Photo.png").read_bytes()
        if (post["image"] != "Photo.png" or not photo.startswith(b"\x89PNG\r\n\x1a\n")
                or hashlib.sha256(photo).hexdigest() != post.get("imageDigest")):
            raise ValueError("Photo does not match the prepared post")
        width, height = struct.unpack(">II", photo[16:24])
        info = f" with PNG {width}×{height}" if isolated else " in the photo caption"
    if isolated and not plistlib.loads((contents / "Info.plist").read_bytes()).get("TelegramCopyIsolatedTest"):
        raise ValueError("Old build without isolated mode, rebuild before testing")
    option = "--isolated" if isolated else "--readback"
    data = subprocess.check_output([str(contents / "MacOS/TelegramCopy"), option])
    verify(data, text, runs)
    print("Matched", summary(text, runs) + info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--isolated", action="store_true", help="Use a private pasteboard instead of the system clipboard")
    args = parser.parse_args()
    check(args.app.resolve(), args.isolated)

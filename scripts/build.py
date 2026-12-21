#!/usr/bin/env python3
"""Build local macOS actions for one immutable post. No account login or network."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import tempfile
from urllib.parse import urlsplit


def i32(n):
    return struct.pack("<I", n)


def field(name, tag, body):
    return bytes([len(name)]) + name.encode("ascii") + bytes([tag]) + body


def integer(name, number):
    return field(name, 0, i32(number))


def string(name, text):
    encoded = text.encode("utf-8")
    return field(name, 4, i32(len(encoded)) + encoded)


def units(text):
    return len(text.encode("utf-16-le")) // 2


STYLES = {"bold": 0, "italic": 1, "pre": 2, "mention": 3, "code": 4,
          "url": 5, "strikethrough": 6, "spoiler": 7, "underline": 8,
          "customEmoji": 9, "quote": 10, "date": 11}
FLAGS = {"bold", "italic", "underline", "strikethrough", "spoiler", "code", "pre", "quote", "collapsed"}
PAYLOADS = {2: "language", 3: "uid", 5: "url", 9: "fileId", 10: "collapsed", 11: "date"}


def summary(text, runs):
    counts = [f"{name}={sum(k == kind for _, _, k, _ in runs)}"
              for name, kind in STYLES.items() if any(k == kind for _, _, k, _ in runs)]
    return f"{units(text)} UTF-16 units, " + (", ".join(counts) or "plain text")


def attributes(part):
    if not isinstance(part, dict) or part.keys() - STYLES.keys() - {"text", "language", "collapsed"}:
        raise ValueError("Unsupported segment or style")
    for flag in FLAGS.intersection(part):
        if type(part[flag]) is not bool:
            raise ValueError(f"{flag} must be a boolean")
    if "collapsed" in part and not part.get("quote"):
        raise ValueError("collapsed requires a quote")
    if "language" in part and (not part.get("pre") or not isinstance(part["language"], str)
                               or not re.fullmatch(r"[a-zA-Z0-9+#_.-]{1,64}", part["language"])):
        raise ValueError("Use a language like python or c++ on a pre segment")
    if "url" in part:
        url = part["url"]
        if not isinstance(url, str):
            raise ValueError("URL must be a string")
        parsed = urlsplit(url)
        if (parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username is not None
                or any(ord(c) < 33 or ord(c) > 126 for c in url) or len(url) > 4096):
            raise ValueError("Use a percent-encoded HTTP(S) URL without credentials")
    for name, bits in (("mention", 64), ("customEmoji", 64), ("date", 32)):
        if name in part and (type(part[name]) is not int or not 0 < part[name] < 2 ** (bits - 1)):
            raise ValueError(f"{name} requires a positive {bits}-bit integer")
    if sum(name in part for name in ("url", "mention", "date", "customEmoji")) > 1:
        raise ValueError("A segment can have only one link, mention, date or custom emoji")
    active = [key for key in STYLES if part.get(key)]
    if ("code" in active or "pre" in active) and len(active) != 1:
        raise ValueError("Keep inline code and preformatted blocks separate from other styles")
    for key in active:
        payload = None
        if key == "quote":
            payload = part.get("collapsed", False)
        elif key == "pre":
            payload = part.get("language")
        elif key not in FLAGS:
            payload = part[key]
        yield STYLES[key], payload


def prepare(parts):
    if not isinstance(parts, list) or not parts:
        raise ValueError("Provide a non-empty segments array")
    text = ""
    runs = []
    end = 0
    previous = {}
    for part in parts:
        attrs = list(attributes(part))
        value = part.get("text")
        if not isinstance(value, str) or not value or "\x00" in value or "\r" in value:
            raise ValueError("Nonempty text required, use LF line breaks")
        start, end = end, end + units(value)
        if end > 4096:
            raise ValueError("Split the post into shorter messages before building")
        text += value
        current = {}
        for kind, payload in attrs:
            # Keep a quote or link continuous across changes to its inline emphasis.
            # Same-ID emoji next to each other are still two emoji.
            if kind in (3, 5, 10) and (kind, payload) in previous:
                idx = previous[kind, payload]
                runs[idx] = (runs[idx][0], end, kind, payload)
            else:
                idx = len(runs)
                runs.append((start, end, kind, payload))
            current[kind, payload] = idx
        previous = current
    return text, runs


def encode(text, runs):
    # Telegram for Mac, TelegramTextPboardType. Postbox ChatTextInputState
    # stores UTF-8 bytes but indexes the displayed text in UTF-16 code units.
    attrs = bytearray()
    for start, end, kind, value in runs:
        record = integer("start", start) + integer("end", end) + integer("_rawValue", kind)
        if kind in (2, 5) and value is not None:
            record += string(PAYLOADS[kind], value)
        elif kind in (3, 9):
            if kind == 9:
                record += string("id", f"{value}-{start}")
            record += field(PAYLOADS[kind], 1, struct.pack("<q", value))
        elif kind == 10:
            record += field("collapsed", 2, bytes([value]))
        elif kind == 11:
            record += integer("date", value)
        attrs += i32(0xDE37CD32) + i32(len(record)) + record  # ChatTextInputAttribute
    return (string("t", text) + integer("s0", 0) + integer("s1", units(text))
            + field("t.a", 8 if runs else 6, i32(len(runs)) + attrs)
            + field("t.ae", 6, i32(0)))


def sign(app):
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(app)], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(app)], check=True)


def helper_app(compile_command, root, staging, kind):
    # Keep the existing text helper unchanged across media updates.
    if kind not in ("Draft", "Caption"):
        raise ValueError("Invalid helper")
    key = "Telegram" + kind
    source = Path(__file__).with_name(key + ".swift")
    if root is None:
        root = Path.home() / "Library/Application Support/Telegram Copy"
    name = "Telegram " + kind
    app = staging / (name + ".app")
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    exe = contents / "MacOS" / key
    subprocess.run([*compile_command, str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe), "--test-policy"], check=True)
    version = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    info = plistlib.dumps({
        "CFBundleName": name, "CFBundleDisplayName": name, "CFBundleExecutable": exe.name,
        "CFBundleIdentifier": "local.telegramcopy." + kind.lower() + ".v" + version, "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1", "LSUIElement": True,
        "NSHighResolutionCapable": True
    })
    (contents / "Info.plist").write_bytes(info)
    sign(app)
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    directory = root.expanduser().resolve() / digest[:16]
    directory.mkdir(exist_ok=True, parents=True, mode=0o700)
    target = directory / app.name
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            candidate = Path(tmp) / app.name
            shutil.copytree(app, candidate)
            candidate.rename(target)
    binary = target / "Contents/MacOS" / exe.name
    if (target.is_symlink() or binary.is_symlink() or (target / "Contents/Info.plist").read_bytes() != info
            or hashlib.sha256(binary.read_bytes()).hexdigest() != digest):
        raise ValueError(f"Unexpected {name} installation. Choose a clean helper directory.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(target)], check=True)
    return {key + "Path": str(target), key + "Digest": digest}


CAPTION_LIMITS = (1024, 2048, 4096)


def inputs(source, image=None, caption_limit=1024):
    doc = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError("Provide a JSON object")
    if "image" in doc:
        if image is not None:
            raise ValueError("Use either --image or the image field")
        value = doc["image"]
        if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
            raise ValueError("image must be a relative filename beside the post. Use --image for an explicit path")
        root = source.resolve().parent
        image = (root / value).resolve()
        if root not in image.parents:
            raise ValueError("The image must be inside the post directory")
    parts = doc.get("segments", [])
    if image is not None:
        image = Path(image)
        if not image.is_file() or not (0 < image.stat().st_size <= 32 * 1024 * 1024):
            raise ValueError("Choose a nonempty local photo up to 32 MiB")
        if parts == []:
            return parts, "", [], image
    text, runs = prepare(parts)
    if image is not None and (caption_limit not in CAPTION_LIMITS or units(text) > caption_limit):
        raise ValueError(f"Shorten the photo caption to {caption_limit} UTF-16 units. No text was truncated.")
    return parts, text, runs, image


def build(source, folder, instant=False, with_send=False, draft_root=None, image=None, caption_limit=1024):
    parts, text, runs, image = inputs(source, image, caption_limit)
    native = encode(text, runs)
    folder.mkdir(exist_ok=True, parents=True)
    names = ["Copy for Telegram"] + (["Send via Telegram"] if with_send else [])
    if image is not None and text:
        names.append("Copy Caption")
    targets = [folder / (name + ".app") for name in names]
    if any(t.exists() or t.is_symlink() for t in targets):
        raise FileExistsError("Choose a fresh output folder to keep earlier buttons intact.")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        staging = Path(temp)
        cache = os.getenv("CLANG_MODULE_CACHE_PATH") or str(staging / "cache")
        compile_command = ["/usr/bin/swiftc", "-module-cache-path", cache]
        binary = staging / "TelegramCopy"
        subprocess.run([*compile_command, *(["-D", "INSTANT_COPY"] if instant else []),
                        str(Path(__file__).with_name("TelegramCopy.swift")), "-o", str(binary)], check=True)
        photo = None
        caption_helper = {}
        if image is not None:
            prepared = staging / "Photo.png"
            subprocess.run([str(binary), "--prepare-image", str(image.resolve()), str(prepared)], check=True)
            photo = prepared.read_bytes()
            if text:
                caption_helper = helper_app(compile_command, draft_root, staging, "Caption")
        helper = helper_app(compile_command, draft_root, staging, "Draft") if with_send else {}
        for name, target in zip(names, targets):
            app = staging / target.name
            contents = app / "Contents"
            resources = contents / "Resources"
            resources.mkdir(parents=True)
            has_photo = photo is not None and name != "Copy Caption"
            metadata = {"segments": parts}
            fingerprint = hashlib.sha256(native)
            if has_photo:
                fingerprint.update(photo)
                metadata.update(image="Photo.png", imageDigest=hashlib.sha256(photo).hexdigest())
                (resources / "Photo.png").write_bytes(photo)
            (resources / "Post.json").write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
            (resources / "Telegram.bin").write_bytes(native)
            (contents / "MacOS").mkdir()
            shutil.copy2(binary, contents / "MacOS" / binary.name)
            plist = {
                "CFBundleName": name, "CFBundleDisplayName": name,
                "CFBundleIdentifier": "local.telegramcopy.post" + fingerprint.hexdigest()[:16],
                "CFBundleExecutable": binary.name, "CFBundlePackageType": "APPL",
                "CFBundleShortVersionString": "1.1", "CFBundleVersion": "2",
                "NSHighResolutionCapable": True, "TelegramCopyIsolatedTest": True
            }
            if has_photo:
                plist.update(caption_helper)
            if name == "Copy Caption":
                plist["CFBundleIdentifier"] += ".caption"
                plist["TelegramCaptionOnly"] = True
                plist["LSBackgroundOnly"] = True
            elif name == "Send via Telegram":
                plist.update(helper)
                plist["TelegramSendAction"] = True
                plist["CFBundleIdentifier"] += ".send"
                plist["LSUIElement"] = True
            elif instant:
                plist["CFBundleIdentifier"] += ".instant"
                plist["LSBackgroundOnly"] = True
            elif helper:
                plist.update(helper)
            (contents / "Info.plist").write_bytes(plistlib.dumps(plist))
            sign(app)
        for target in targets:
            (staging / target.name).rename(target)
    print(summary(text, runs))
    for target in targets:
        print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output_folder", type=Path)
    parser.add_argument("--instant", action="store_true", help="Copy on launch and exit without opening a window")
    parser.add_argument("--with-send", action="store_true", help="Also open the native Telegram draft workflow")
    parser.add_argument("--draft-root", type=Path, help="Override the local helper directory for isolated builds")
    parser.add_argument("--image", type=Path, help="Local PNG, JPEG, WebP or HEIC still image")
    parser.add_argument("--caption-limit", type=int, choices=CAPTION_LIMITS, default=1024)
    args = parser.parse_args()
    build(args.source, args.output_folder, instant=args.instant, with_send=args.with_send, draft_root=args.draft_root,
          image=args.image, caption_limit=args.caption_limit)

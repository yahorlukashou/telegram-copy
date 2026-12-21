#!/usr/bin/env python3
"""Local bridge for the Claude Code preview. Only prepare accepts post data."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

# Run with python -I. Import helpers only from the installed skill.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import card
import windows


def parse_post(raw):
    doc = json.loads(raw)
    if not isinstance(doc, dict) or set(doc) != {"segments"} or not isinstance(doc["segments"], list):
        raise ValueError("Expected text segments")
    parts = doc["segments"]
    for part in parts:
        if not isinstance(part, dict) or not isinstance(part.get("text"), str):
            raise ValueError("Expected a text segment")
        if re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", part["text"]):
            raise ValueError("Unexpected control character")
        # JSON numbers in the rendering engine cannot represent all Telegram IDs.
        for field in ("mention", "customEmoji"):
            if field in part:
                if not isinstance(part[field], str) or not re.fullmatch(r"[1-9][0-9]{0,18}", part[field]):
                    raise ValueError("Expected a decimal ID")
                part[field] = int(part[field])
    build.prepare(parts)
    return parts


def cache():
    if sys.platform == "win32":
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path.home() / "Library/Caches"
    return base / "Telegram Copy" / "Claude"


def prepare(parts):
    command = windows.compiler() if sys.platform == "win32" else None
    if not command and not (sys.platform == "darwin" and shutil.which("swiftc")):
        return "plain"
    root = cache()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError("Invalid cache")
    if command:
        lang = "ru" if any(re.search("[а-яА-ЯёЁ]", p["text"]) for p in parts) else "en"
        folder = windows.build_actions(parts, root, lang, command)
        return folder.name.removeprefix("telegram-win-")

    os.environ.setdefault("CLANG_MODULE_CACHE_PATH", str(root / "swift-cache"))
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        source = Path(tmp) / "post.json"
        source.write_text(json.dumps({"segments": parts}), encoding="utf-8")
        staging = Path(tmp) / "actions"
        with contextlib.redirect_stdout(io.StringIO()):
            build.build(source, staging, instant=True, with_send=True)
            key = card.post_key(staging)
            if card.verify_pair(staging, key, True) != parts:
                raise ValueError("Preview mismatch")
        target = root / ("telegram-" + key)
        if target.exists() or target.is_symlink():
            card.verify_pair(target, key, False)
        else:
            staging.rename(target)
    return key


def launch(action, key):
    if action not in ("copy", "send") or not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Invalid action or build")
    root = cache()
    if root.is_symlink():
        raise ValueError("Invalid cache")
    send = action == "send"
    if sys.platform == "darwin":
        folder = root / ("telegram-" + key)
        card.verify_pair(folder, key, False)
        app = folder / card.APPLICATIONS[int(send)]
        if send:
            subprocess.run(["/usr/bin/open", "-n", "-g", str(app)], check=True)
        else:
            subprocess.run([str(app / "Contents/MacOS/TelegramCopy"), "--copy"], check=True)
    elif sys.platform == "win32":
        folder = root / ("telegram-win-" + key)
        files = [folder / name for name in windows.ACTIONS]
        if folder.is_symlink() or any(p.is_symlink() for p in files):
            raise ValueError("Linked Windows action")
        digest = hashlib.sha256()
        for path in files:
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        if digest.hexdigest()[:32] != key:
            raise ValueError("Changed Windows action")
        if send:
            subprocess.Popen([str(files[1])], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.run([str(files[0])], check=True)
    else:
        raise ValueError("Unsupported host")


if __name__ == "__main__":
    action, = sys.argv[1:]
    data = sys.stdin.buffer.read().decode("utf-8")
    if action == "prepare":
        print(prepare(parse_post(data)))
    else:
        launch(action, data)

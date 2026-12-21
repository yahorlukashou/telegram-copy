#!/usr/bin/env python3
"""Prepare one Telegram post with direct desktop actions and a phone copy button."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote

from build import build, encode, inputs
from portable import render
from verify import check

APPLICATIONS = ("Copy for Telegram.app", "Send via Telegram.app")


def post_key(folder):
    """Bind the request to this pair of signed applications, including the text."""
    digest = hashlib.sha256()
    for name in APPLICATIONS:
        root = folder / name
        if not root.is_dir() or root.is_symlink():
            raise ValueError("Missing or linked Mac action")
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError("Unexpected link in Mac action")
            if path.is_file():
                digest.update(path.relative_to(folder).as_posix().encode() + b"\0")
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:32]


def verify_pair(folder, key, isolated):
    if folder.is_symlink() or post_key(folder) != key:
        raise ValueError("Action changed, rebuild this post")
    reference = None
    for i, app in enumerate(APPLICATIONS):
        path = folder / app
        subprocess.run(["/usr/bin/codesign","--verify","--strict",str(path)],check=True)
        contents = path / "Contents"
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        if info.get("CFBundleExecutable") != "TelegramCopy" or bool(info.get("TelegramSendAction")) != bool(i):
            raise ValueError("Wrong Mac action")
        resources = contents / "Resources"
        parts, text, runs, photo = inputs(resources / "Post.json")
        if photo or (resources / "Telegram.bin").read_bytes() != encode(text, runs):
            raise ValueError("Expected the same text-only post")
        if reference is not None and parts != reference:
            raise ValueError("Mismatched Copy and Send posts")
        reference = parts
        if isolated:
            check(path, True)
    return reference


def direct_links(folder):
    copy, send = (quote(str((folder / app).absolute()), safe="/-._~") for app in APPLICATIONS)
    return f"[**Copy**]({copy})　 [**Send**]({send})"


def verified_links(directory, key, isolated=False):
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Invalid post ID")
    folder = directory.resolve() / ("telegram-" + key)
    verify_pair(folder, key, isolated)
    return direct_links(folder)


def create(source, output, lang, portable_only=False, *, paired=True, reuse=None):
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a fresh preview filename")
    parts, _, _, photo = inputs(source)
    if photo:
        raise ValueError("This preview takes text only. Attach the image separately.")
    output.parent.mkdir(exist_ok=True, parents=True)
    key = ""
    windows_folder = None
    if reuse:
        if portable_only or not re.fullmatch("[0-9a-f]{32}", reuse):
            raise ValueError("Expected the ID of an existing local Mac build")
        destination = output.parent / ("telegram-" + reuse)
        if verify_pair(destination, reuse, True) != parts:
            raise ValueError("Cannot pair different Mac and mobile posts")
        key = reuse
    elif sys.platform == "darwin" and not portable_only and shutil.which("swiftc"):
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            staging = Path(temp) / "actions"
            build(source, staging, instant=True, with_send=True)
            key = post_key(staging)
            if verify_pair(staging, key, True) != parts:
                raise ValueError("Native post differs from preview")
            destination = output.parent / ("telegram-" + key)
            if destination.exists() or destination.is_symlink():
                verify_pair(destination, key, False)
            else:
                staging.rename(destination)
    elif sys.platform == "win32" and paired and not portable_only:
        import windows
        command = windows.compiler()
        if command:
            try:
                windows_folder = windows.build_actions(parts, output.parent, lang, command)
            except (subprocess.CalledProcessError, PermissionError, FileNotFoundError):
                print("Local Windows build unavailable. Portable Copy only.", file=sys.stderr)
        else:
            print("No .NET Framework compiler or UI Automation references. Portable Copy only.", file=sys.stderr)
    with output.open("x", encoding="utf-8") as file:
        file.write(render(parts, lang, native_row=paired and bool(key or windows_folder),
                          windows_row=bool(windows_folder)))
    if paired and (key or windows_folder):
        # Hand off both controls together, including when reusing an existing Mac build.
        reference = json.dumps({"path": str(output.absolute())}, ensure_ascii=False, separators=(",", ":"))
        row = (f"**Windows**　{windows.direct_links(windows_folder)}" if windows_folder
               else f"**Mac**　{direct_links(destination)}")
        print(f"{row}\n\n\ue200visualize\ue202{reference}\ue201")
    elif key:
        print(direct_links(destination))
    else:
        print(output)


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("create")
    make.add_argument("source", type=Path)
    make.add_argument("output", type=Path)
    make.add_argument("--lang", choices=["ru","en"], default="en")
    mode = make.add_mutually_exclusive_group()
    mode.add_argument("--paired", action="store_true", default=True, help="Include both desktop and mobile actions (default)")
    mode.add_argument("--mac-only", dest="paired", action="store_false", help="Show just the Mac action row")
    mode.add_argument("--portable-only", action="store_true", help="Skip desktop actions for a mobile-only export")
    make.add_argument("--reuse", help="Recheck the signed Mac pair in this directory against the same source")
    for action in ("check","links"):
        entry = commands.add_parser(action)
        entry.add_argument("directory", type=Path)
        entry.add_argument("key")
    args = parser.parse_args()
    if args.action == "create":
        create(args.source,args.output,args.lang,args.portable_only,paired=args.paired,reuse=args.reuse)
    else:
        print(verified_links(args.directory, args.key, isolated=args.action=="check"))

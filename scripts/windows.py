"""Build post-specific Telegram Desktop actions locally on Windows."""
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from urllib.parse import quote

from build import prepare, units
from portable import markup

ACTIONS = ("Copy for Telegram.exe", "Send via Telegram.exe")
STYLES = {"bold": "**", "italic": "__", "underline": "^^", "strikethrough": "~~",
          "spoiler": "||", "code": "`"}


def desktop_payload(parts):
    """Match lib_ui's TagsTextMimeType and SerializeTags (QDataStream Qt_5_1)."""
    text, _ = prepare(parts)
    spans = []
    pos = 0
    for part in parts:
        size = units(part["text"])
        names = [name for key, name in STYLES.items() if part.get(key)]
        if part.get("quote"):
            names.insert(0, ">^" if part.get("collapsed") else ">")
        if part.get("pre"):
            lang = part.get("language", "")
            names.append("```" + (lang if re.fullmatch(r"[a-zA-Z0-9+-]+", lang) else ""))
        if part.get("url"):
            names.append(part["url"].replace("\\", "%5C"))
        if part.get("customEmoji"):
            names.append("custom-emoji://{}?{}".format(part["customEmoji"], pos + 1))
        if part.get("date"):
            names.append("custom-date://{}".format(part["date"]))
        # Mentions need a Telegram account's access hash. Retain the visible label.
        if names:
            tag = "\\".join(names).encode("utf-16-be")
            if spans and spans[-1][2] == tag and spans[-1][0] + spans[-1][1] == pos:
                spans[-1][1] += size
            else:
                spans.append([pos, size, tag])
        pos += size
    tags = bytearray(struct.pack(">i", len(spans))) if spans else bytearray()
    for start, size, tag in spans:
        tags.extend(struct.pack(">iiI", start, size, len(tag)) + tag)
    return text.encode("utf-8"), bytes(tags)


def html_payload(parts):
    # CF_HTML offsets refer to bytes, including the header itself.
    header = ("Version:1.0\r\nStartHTML:%010d\r\nEndHTML:%010d\r\n"
              "StartFragment:%010d\r\nEndFragment:%010d\r\n")
    prefix = b'<html><head><meta charset="utf-8"></head><body><!--StartFragment-->'
    fragment = markup(parts).encode("utf-8")
    suffix = b'<!--EndFragment--></body></html>'
    start = len(header % (0, 0, 0, 0))
    left = start + len(prefix)
    right = left + len(fragment)
    return (header % (start, right + len(suffix), left, right)).encode("ascii") + prefix + fragment + suffix


def compiler():
    if not os.environ.get("SystemRoot"):
        return None
    root = Path(os.environ["SystemRoot"]) / "Microsoft.NET"
    for arch in ("Framework64", "Framework"):
        fx = root / arch / "v4.0.30319"
        exe = fx / "csc.exe"
        refs = [fx / "System.Windows.Forms.dll", fx / "System.Drawing.dll"]
        for name in ("WindowsBase.dll", "UIAutomationClient.dll", "UIAutomationTypes.dll"):
            refs.append(next((p for p in (fx / "WPF" / name, fx / name) if p.is_file()), fx / name))
        if exe.is_file() and all(ref.is_file() for ref in refs):
            return [str(exe), "/reference:System.dll", "/reference:System.Core.dll",
                    *("/reference:" + str(ref) for ref in refs)]
    return None


def build_actions(parts, directory, lang, command):
    text, tags = desktop_payload(parts)
    resources = {"PostText": text, "PostTags": tags, "PostHtml": html_payload(parts)}
    scripts = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        work = Path(tmp).resolve()
        args = [*command, "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+",
                "/langversion:5", "/codepage:65001"]
        if lang == "ru":
            args.append("/define:RUSSIAN")
        for name, value in resources.items():
            (work / name).write_bytes(value)
            args.append("/resource:" + name + "," + name)
        digest = hashlib.sha256()
        for idx, name in enumerate(ACTIONS):
            sources = [str(scripts / "TelegramWindows.cs")]
            if idx:
                sources += ["/define:SEND", str(scripts / "WindowsDraft.cs"), str(scripts / "WindowsPolicy.cs")]
            subprocess.run([*args, "/out:" + name, *sources], cwd=work, check=True)
            data = (work / name).read_bytes()
            if not data.startswith(b"MZ") or any(blob not in data for blob in resources.values()):
                raise ValueError("Unexpected Windows post payload")
            digest.update(hashlib.sha256(data).digest())
        folder = directory.resolve() / ("telegram-win-" + digest.hexdigest()[:32])
        if folder.is_symlink() or folder.exists():
            if folder.is_symlink() or any((folder / n).is_symlink() or
                                          (folder / n).read_bytes() != (work / n).read_bytes() for n in ACTIONS):
                raise ValueError("Changed Windows action, use a fresh directory")
        else:
            actions = work / "actions"
            actions.mkdir()
            for name in ACTIONS:
                (work / name).rename(actions / name)
            actions.rename(folder)
    return folder


def direct_links(folder):
    copy, send = (quote((folder / name).absolute().as_posix(), safe="/:-._~") for name in ACTIONS)
    return f"[**Copy**]({copy})　 [**Send**]({send})"

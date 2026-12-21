#!/usr/bin/env python3
"""Generate a portable Telegram clipboard preview. No account or network required."""
import argparse
import base64
import hashlib
import html
import re
from pathlib import Path

from build import CAPTION_LIMITS, inputs, prepare, summary


def tags(part):
    if part.get("quote"):
        yield 'blockquote data-collapsed="true"' if part.get("collapsed") else "blockquote"
    if part.get("url"):
        yield 'a href="' + html.escape(part["url"], quote=True) + '"'
    if part.get("spoiler"):
        # Desktop and Web read the span. Telegram Android also recognizes spoiler.
        yield 'span class="tg-spoiler" data-entity-type="MessageEntitySpoiler"'
        yield "spoiler"
    for key, name in (("bold", "b"), ("italic", "i"), ("underline", "u"),
                      ("strikethrough", "s")):
        if part.get(key):
            yield name
    if "customEmoji" in part:
        yield 'animated-emoji data-document-id="' + str(part["customEmoji"]) + '"'
    if part.get("code"):
        yield "code"
    if part.get("pre"):
        lang = part.get("language")
        yield f'pre language="{lang}" data-language="{lang}"' if lang else "pre"


def markup(parts):
    prepare(parts)
    opened = []
    out = []
    for part in [*parts, None]:
        next_tags = list(tags(part)) if part else []
        common = 0
        for before, after in zip(opened, next_tags):
            if before != after or before.startswith("animated-emoji "):
                break
            common += 1
        for tag in reversed(opened[common:]):
            out.append("</" + tag.split()[0] + ">")
        for tag in next_tags[common:]:
            out.append("<" + tag + ">")
        if part:
            out.append(html.escape(part["text"], quote=False).replace("\n", "<br>"))
        opened = next_tags
    return "".join(out)


def markdown(parts):
    """Optional iOS fallback for clients with Markdown-on-paste."""
    prepare(parts)
    lines = []
    quoted = False
    for part in parts:
        value = part["text"]
        if part.get("code") or part.get("pre"):
            tick = chr(96)
            longest = max((len(s) for s in re.findall(tick + "+", value)), default=0)
            fence = tick * max(3 if part.get("pre") else 1, longest + 1)
            if part.get("pre"):
                value = fence + part.get("language", "") + "\n" + value + "\n" + fence
            else:
                pad = " " if value.startswith(tick) or value.endswith(tick) else ""
                value = fence + pad + value + pad + fence
        elif value.strip():
            prefix = value[:len(value) - len(value.lstrip())]
            suffix = value[len(value.rstrip()):]
            body = "".join(("\\" if c in "\\*_~[]<>" + chr(96) else "") + c for c in value.strip())
            for flag, start, end in (("italic","*","*"), ("bold","**","**"),
                                     ("underline","<u>","</u>"), ("strikethrough","~~","~~")):
                if part.get(flag):
                    body = start + body + end
            if part.get("url"):
                dest = part["url"].replace("(", "%28").replace(")", "%29")
                body = f"[{body}]({dest})"
            if part.get("customEmoji"):
                body = f'[{body}](tg://emoji?id={part["customEmoji"]})'
            value = prefix + body + suffix
        if part.get("quote"):
            value = ("" if quoted else "> ") + value.replace("\n", "\n> ")
        quoted = bool(part.get("quote"))
        lines.append(value)
    return "".join(lines)


def photo_uri(path):
    # For offline use only. Never fetch media or include local file paths.
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("Offline photo copy needs a still PNG, JPEG or WebP")
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")


def render(parts, lang, caption=False, standalone=False, photo=None, *, paired=False, native_row=False, windows_row=False):
    if windows_row and not native_row:
        raise ValueError("A Windows action row needs native actions")
    if native_row and (standalone or photo or caption or paired):
        raise ValueError("A desktop action row requires one complete inline text preview")
    if paired and (standalone or photo or caption):
        raise ValueError("A paired button is for a text preview in the conversation")
    if lang not in ("ru", "en"):
        raise ValueError("Unsupported interface language")
    if photo and not standalone:
        raise ValueError("Only embed photos in an offline page")
    body = markup(parts) if parts or not photo else ""
    image = photo_uri(photo) if photo else ""
    layout = "native-row" if native_row else ("paired" if paired else "full")
    if windows_row:
        layout = "windows-row"
    identity = hashlib.sha256(("v3" + layout + lang + str(caption) + body).encode())
    identity.update(image.encode("ascii"))
    identifier = identity.hexdigest()[:16]
    template = Path(__file__).with_name("portable.html").read_text(encoding="utf-8")
    if standalone:
        prefix = Path(__file__).with_name("portable-page.html").read_text(encoding="utf-8")
        if caption:
            prefix = prefix.replace("Copy for Telegram", "Copy Caption" if parts else "Copy Image")
        if photo:
            if parts:
                # A second clipboard write for the image would replace the caption.
                prefix += '<figure><img src="IMAGEURL" alt="Telegram"></figure>'
            else:
                prefix += Path(__file__).with_name("photo.html").read_text(encoding="utf-8")
        if not parts:
            template = ""
        template = prefix + template + "</body></html>"
    # Do a single substitution pass so post text cannot inject other fields.
    fields = {"POSTID":identifier, "LOCALE":lang, "POSTBODY":body,
              "NATIVEFAMILY":"Win" if windows_row else "Mac",
              "NATIVEACTIONROW":"windows-row" if windows_row else "native-row",
              "POSTLAYOUT":layout, "ARTICLEVISIBILITY":" hidden" if paired else "",
              "COPYLABEL":"Copy Caption" if caption else "Copy for Telegram",
              "WHOLETEXT":html.escape("".join(p["text"] for p in parts), quote=True).replace("\n", "&#10;"),
              "IMAGEURL":image}
    return re.sub("|".join(fields), lambda match: fields[match[0]], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", choices=["ru", "en"], default="en")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--caption-only", action="store_true")
    group.add_argument("--with-photo", action="store_true", help="Embed the image locally. Copy the caption if present, otherwise the image.")
    group.add_argument("--paired", action="store_true", help="One phone action above a regular chat preview")
    parser.add_argument("--standalone", action="store_true", help="Build an offline browser page")
    parser.add_argument("--caption-limit", type=int, choices=CAPTION_LIMITS, default=1024)
    args = parser.parse_args()
    parts, text, runs, photo = inputs(args.source, caption_limit=args.caption_limit)
    if args.with_photo and (not args.standalone or not photo):
        parser.error("--with-photo requires --standalone and a post with a local image")
    if photo and not (args.caption_only or args.with_photo):
        parser.error("Use --caption-only or --standalone --with-photo for a photo post.")
    if not text and not args.with_photo:
        parser.error("No text to copy")
    result = render(parts, args.lang, args.caption_only or args.with_photo,
                    args.standalone, photo if args.with_photo else None, paired=args.paired)
    with args.output.open("x", encoding="utf-8") as file:
        file.write(result)
    print(summary(text, runs))
    if any("mention" in part or "date" in part for part in parts):
        print("Portable HTML preserves the label of ID mentions and dates only.")
    if any(part.get("spoiler") for part in parts):
        print("Spoilers may be visible on plain paste or unsupported clients. Check before sending.")
    if any(part.get("code") or part.get("pre") or part.get("customEmoji") for part in parts):
        print("Code and custom emoji rendering depend on the receiving Telegram version.")


if __name__ == "__main__":
    main()

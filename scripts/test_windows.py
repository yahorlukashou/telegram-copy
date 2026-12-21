#!/usr/bin/env python3
"""Offline encoder, delivery and simulated paste tests. No real clipboard or Telegram."""
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

import card
import windows
from portable import markup

SCRIPTS = Path(__file__).resolve().parent


def unpack(data):
    data = io.BytesIO(data)
    count, = struct.unpack(">i", data.read(4))
    records = []
    for _ in range(count):
        start, length, size = struct.unpack(">iiI", data.read(12))
        records.append((start, length, data.read(size).decode("utf-16-be")))
    assert data.read() == b""
    return records


def simulate(compiler, execute):
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        program = directory / "check.exe"
        subprocess.run([*compiler, "/nologo", "/langversion:5", "/codepage:65001",
                        "/out:" + str(program), str(SCRIPTS / "WindowsPolicy.cs"),
                        str(SCRIPTS / "WindowsChecks.cs")], check=True, cwd=directory)
        logs = directory / "logs"
        execute(program, logs)
        records = [json.loads(row) for row in (logs / "send.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(records) >= 10
        assert {r["result"] for r in records} >= {"paste_verified", "paste_unconfirmed", "clipboard_changed"}
        for row in records:
            assert set(row) == {"utc", "result"}
            assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{7}Z", row["utc"])
            assert re.fullmatch("[a-z_]+", row["result"])


class TestWindows(unittest.TestCase):
    def test_wire_bytes(self):
        text, tags = windows.desktop_payload([{"text": "🚀\n"}, {"text": "Я", "bold": True}])
        self.assertEqual(text.decode(), "🚀\nЯ")
        self.assertEqual(tags.hex(), "00000001000000030000000100000004002a002a")
        self.assertEqual(windows.desktop_payload([{"text": "a"}]), (b"a", b""))

    def test_styles(self):
        parts = [{"text": "x", **attrs} for attrs in (
            {"bold": True, "italic": True}, {"strikethrough": True}, {"underline": True},
            {"code": True}, {"pre": True, "language": "python"}, {"spoiler": True},
            {"quote": True}, {"quote": True, "collapsed": True}, {"date": 123},
            {"customEmoji": 567}, {"customEmoji": 567}, {"url": "https://example.org/a\\b"},
            {"mention": 555})]
        text, tags = windows.desktop_payload(parts)
        self.assertEqual(text, b"x" * 13)
        self.assertEqual([x[2] for x in unpack(tags)], [
            "**\\__", "~~", "^^", "`", "```python", "||", ">", ">^", "custom-date://123",
            "custom-emoji://567?10", "custom-emoji://567?11", "https://example.org/a%5Cb"])

    def test_ranges(self):
        parts = [{"text": "A", "bold": True}, {"text": "🚀", "bold": True},
                 {"text": "x"}, {"text": "B", "bold": True, "url": "https://example.org/"}]
        self.assertEqual(unpack(windows.desktop_payload(parts)[1]),
                         [(0, 3, "**"), (4, 1, "**\\https://example.org/")])

    def test_limits(self):
        text = "🍎" * 2048
        self.assertEqual(unpack(windows.desktop_payload([{"text": text, "bold": True}])[1]), [(0, 4096, "**")])
        for bad in ({"text": text + "x"}, {"text": "x", "url": "file:///x"}, {"text": "\0"}):
            with self.assertRaises(ValueError):
                windows.desktop_payload([bad])

    def test_html_offsets(self):
        parts = [{"text": "🚀<и>\n&", "bold": True}]
        blob = windows.html_payload(parts)
        start, end, left, right = map(int, re.findall(rb":(\d{10})\r\n", blob))
        self.assertTrue(blob[start:end].startswith(b"<html>"))
        self.assertEqual(end, len(blob))
        self.assertEqual(blob[left:right].decode(), markup(parts))

    def test_windows_delivery(self):
        with tempfile.TemporaryDirectory() as work, patch.object(sys, "platform", "win32"):
            root = Path(work)
            src = root / "post.json"
            parts = [{"text": "NATIVEFAMILY NATIVEACTIONROW", "italic": True}]
            src.write_text(json.dumps({"segments": parts}))
            output = root / "test.html"
            message = io.StringIO()
            with patch.object(windows, "compiler", return_value=["csc"]), \
                    patch.object(windows, "build_actions", return_value=root) as build, redirect_stdout(message):
                card.create(src, output, "ru")
            build.assert_called_once_with(parts, root, "ru", ["csc"])
            actions = message.getvalue()
            self.assertEqual(actions.count(".exe)"), 2)
            self.assertIn("**Windows**", actions)
            self.assertNotIn(".app)", actions)
            html = output.read_text(encoding="utf-8")
            self.assertIn('data-layout="windows-row"', html)
            self.assertIn('/^Win/.test(navigator.platform)', html)
            self.assertIn('<i>NATIVEFAMILY NATIVEACTIONROW</i>', html)
            self.assertEqual(html.count('<article '), 1)
            self.assertEqual(html.count('<button '), 1)
            with patch.object(windows, "compiler", return_value=None), \
                    patch.object(windows, "build_actions") as build, redirect_stdout(io.StringIO()), \
                    redirect_stderr(io.StringIO()):
                card.create(src, root / "portable.html", "en", portable_only=True)
                card.create(src, root / "fallback.html", "en")
            build.assert_not_called()
            with patch.object(windows, "compiler", return_value=["csc"]), \
                    patch.object(windows, "build_actions", side_effect=PermissionError), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                card.create(src, root / "blocked.html", "en")
            self.assertEqual((root / "portable.html").read_bytes(), (root / "blocked.html").read_bytes())
            self.assertEqual((root / "portable.html").read_bytes(), (root / "fallback.html").read_bytes())

    @unittest.skipUnless(sys.platform == "win32", "Native .NET Framework compiler needed")
    def test_windows_build_and_decisions(self):
        compiler = windows.compiler()
        self.assertTrue(compiler)
        simulate(compiler, lambda program, logs: subprocess.run([str(program), str(logs)], check=True))
        with tempfile.TemporaryDirectory() as folder:
            for parts in ([{"text": "Test"}], [{"text": "Тест", "bold": True}]):
                built = windows.build_actions(parts, Path(folder), "ru", compiler)
                self.assertEqual({f.name for f in built.iterdir()}, set(windows.ACTIONS))


if __name__ == "__main__":
    unittest.main()

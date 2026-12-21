#!/usr/bin/env python3
"""Offline bridge checks. No system clipboard writes or Telegram launches."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import claude_preview as bridge


class ClaudePreview(unittest.TestCase):
    def test_numeric_ids_keep_all_digits(self):
        parts = bridge.parse_post(json.dumps({"segments": [
            {"text": "🔥", "customEmoji": "5240207462813765770"},
            {"text": "Title", "bold": True, "url": "https://example.org"},
        ]}))
        self.assertEqual(parts[0]["customEmoji"], 5240207462813765770)
        self.assertTrue(parts[1]["bold"])

    def test_rejects_files_controls_and_malformed_segments(self):
        for part in [{"text": "\x1b[2J"}, {"text": "x", "url": "file:///tmp/x"},
                     {"text": "x", "mention": 5240207462813765770},
                     {"text": "x", "bold": 1}, {"text": "🔥" * 2049}]:
            with self.subTest(fields=part.keys()), self.assertRaises(ValueError):
                bridge.parse_post(json.dumps({"segments": [part]}))
        with self.assertRaises(ValueError):
            bridge.parse_post('{"image":"sample.png","segments":[{"text":"x"}]}')

    def test_invalid_key_or_action_never_launches(self):
        for action, key in [("send", "/tmp/bad"), ("copy", "a" * 32 + "\n"), ("run", "a" * 32)]:
            with self.assertRaises(ValueError):
                bridge.launch(action, key)

    def test_mac_routes_only_after_verification(self):
        with patch.object(sys, "platform", "darwin"), patch.object(bridge, "cache", return_value=Path("cache")), \
                patch.object(bridge.card, "verify_pair") as verify, patch.object(bridge.subprocess, "run") as run:
            key = "a" * 32
            folder = Path("cache") / ("telegram-" + key)
            bridge.launch("copy", key)
            verify.assert_called_once_with(folder, key, False)
            run.assert_called_once_with([str(folder / "Copy for Telegram.app/Contents/MacOS/TelegramCopy"),
                                         "--copy"], check=True)
            bridge.launch("send", key)
            run.assert_called_with(["/usr/bin/open", "-n", "-g", str(folder / "Send via Telegram.app")], check=True)
            verify.side_effect = ValueError()
            with self.assertRaises(ValueError):
                bridge.launch("send", key)
            self.assertEqual(run.call_count, 2)

    def test_windows_pairs_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "platform", "win32"), \
                patch.object(bridge, "cache", return_value=Path(tmp)), \
                patch.object(bridge.subprocess, "run") as run, patch.object(bridge.subprocess, "Popen") as start:
            data = [b"copy", b"send"]
            key = hashlib.sha256(b"".join(hashlib.sha256(d).digest() for d in data)).hexdigest()[:32]
            folder = Path(tmp) / ("telegram-win-" + key)
            folder.mkdir()
            files = [folder / name for name in bridge.windows.ACTIONS]
            for path, content in zip(files, data):
                path.write_bytes(content)
            bridge.launch("copy", key)
            run.assert_called_once_with([str(files[0])], check=True)
            bridge.launch("send", key)
            self.assertEqual(start.call_args.args[0], [str(files[1])])
            files[0].write_bytes(b"changed")
            with self.assertRaises(ValueError):
                bridge.launch("send", key)
            self.assertEqual(start.call_count, 1)


if __name__ == "__main__":
    unittest.main()

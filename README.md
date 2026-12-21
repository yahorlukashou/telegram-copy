# Copy for Telegram

Turn a Codex reply into a formatted Telegram draft. Keep a linked headline, bold text, quotes, code and spoilers together as you revise the post. Pick the chat in Telegram, review the result and send it yourself.

**Copy** puts the post on the clipboard. **Send** opens Telegram on a supported desktop and tries to paste into a new, empty draft after you choose a chat. **Send never presses the final send button.**

The skill uses your installed Telegram client. You do not need a Telegram bot, API credentials or an account session for the agent.

## Install in Codex

Review the [skill instructions](SKILL.md) and [source](scripts/) first. With Git installed, clone this repository into your personal skills directory.

**macOS or Linux**

```sh
git clone https://github.com/yahorlukashou/telegram-copy.git \
  "${CODEX_HOME:-$HOME/.codex}/skills/telegram-copy"
```

**Windows PowerShell**

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
git clone https://github.com/yahorlukashou/telegram-copy.git (Join-Path $codexHome "skills\telegram-copy")
```

Start a new Codex session. If the skill is missing, restart Codex. The generating machine needs Python 3. The native actions also need the platform tools listed below.

## Try it

> Use $telegram-copy to turn the latest changes into a short Telegram post. Make the title bold and link it to https://example.org/. Add three bullets and put the surprise behind a spoiler.

Ask for edits in the same conversation. Use the controls on the latest preview. Each revision has its own files, so an earlier button still refers to the earlier post.

| Where | What to expect |
| --- | --- |
| macOS | Native **Copy** and **Send** for Telegram for macOS. Requires Apple Command Line Tools with Swift 5.7 or later. Automatic paste requires Accessibility access for the local Telegram Draft helper. Manual paste works without that permission. |
| Windows | Experimental **Copy** and **Send** for Telegram Desktop in English or Russian. Requires the .NET Framework 4.8 compiler and UI Automation assemblies. The generated executables are unsigned. Build and simulation checks have passed. Live Windows verification is pending. |
| Android and iPhone | **Copy for Telegram** in a compatible interactive preview or local HTML page. Use the regular Paste command in Telegram. Android has been tested on a device. iPhone behavior is unverified. |
| Other hosts | Portable HTML preview with rich text and plain text clipboard formats. |

The buttons require a host that can render interactive previews or open local actions. Local paths only work on the machine that owns the files. A phone must have access to the preview or an offline copy. Support for links, spoilers, dates and custom emoji varies by Telegram client.

## Drafts and privacy

- Keep the Telegram window active. Choose a different chat with an empty composer. If the helper cannot confirm the transition or detects a clipboard change, it skips automatic paste. Check the draft before pasting manually.
- The default flow builds files locally. The agent still processes your prompt, and Telegram may sync drafts across devices. The generated HTML and native actions contain the post. Keep them private and remove them when you no longer need the buttons.
- On Windows, Send records a UTC timestamp and a result code in `%LOCALAPPDATA%\Telegram Copy\Logs\send.jsonl`. Verification checks text only. It cannot confirm styling or delivery.
- A spoiler is a visual effect. Plain text fallbacks can reveal its contents.

## Development

Run the offline checks from the repository root. They do not send a message or replace the system clipboard.

```sh
python3 -B scripts/test_formats.py
python3 -B scripts/test_windows.py
```

See the [script guide](scripts/README.md) for a standalone preview and [SKILL.md](SKILL.md) for the segment format, optional Mac photo support and isolated verification.

Independent project. No affiliation with Telegram or OpenAI.

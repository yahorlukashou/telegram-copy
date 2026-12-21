# Copy for Telegram

Turn a Claude Code or Codex reply into a formatted Telegram draft. Keep a linked headline, bold text, quotes, code and spoilers together as you revise the post. Pick the chat in Telegram, review the result and send it yourself.

**Copy** puts the post on the clipboard. **Send** opens Telegram on a supported desktop and tries to paste into a new, empty draft after you choose a chat. **Send never presses the final send button.**

The skill uses your installed Telegram client. You do not need a Telegram bot, API credentials or an account session for the agent.

## Install with your agent

Paste this into a local Codex or Claude Code chat on the computer where you use Telegram.

```text
Install https://github.com/yahorlukashou/telegram-copy for my user account in this app. Follow the README instructions for agents, verify the installation and show me how to try it.
```

### Instructions for agents

1. Confirm which app is running locally. Install only for that app. If you have no access to the user's computer, give them the manual steps below. A cloud checkout cannot control the user's local clipboard.
2. Review [SKILL.md](SKILL.md) and the [scripts](scripts/). The **repository root is the skill**. Keep the whole directory together. If an installation already exists, check it first and preserve local edits.
3. Choose the matching installer.
   - **Codex** — Use `$skill-installer` with `--repo yahorlukashou/telegram-copy --path . --name telegram-copy`. The dot selects the root and `--name` sets the folder name. If the installer is unavailable, use [Install in Codex](#install-in-codex).
   - **Claude Code** — Follow [Install in Claude Code](#install-in-claude-code). Include `.claude-plugin/` and `hooks/`. In Claude Desktop, use a local session in the **Code** tab.
4. From the installed folder, check that `SKILL.md` and `scripts/card.py` exist. Run `python3 -B scripts/test_formats.py` or `py -3 -B scripts/test_formats.py` on Windows. For Claude Code, also run `claude plugin validate . --strict`. Leave the clipboard and Telegram untouched.
5. Report the installation path, check results and any missing [desktop prerequisites](#try-it). In a fresh chat, try `$telegram-copy Draft a post with a bold title and three bullets` in Codex or `/telegram-copy Draft a post with a bold title and three bullets` in Claude Code.

## Install in Claude Code

Use a local Claude Code installation with [mods](https://code.claude.com/docs/en/plugins/mods/overview) and Python 3.9 or newer. Tested with Claude Code 2.1.346. Review the [plugin](hooks/register.tsx) and [local helper](scripts/claude_preview.py) before enabling it. Install the entire folder so Claude Code can load the plugin along with the skill.

**macOS or Linux**

```sh
git clone https://github.com/yahorlukashou/telegram-copy.git \
  "$HOME/.claude/skills/telegram-copy"
```

**Windows PowerShell**

```powershell
git clone https://github.com/yahorlukashou/telegram-copy.git (Join-Path $HOME ".claude\skills\telegram-copy")
```

Start a new session and try `/telegram-copy Draft a short announcement with a bold linked headline and a spoiler.` Approve the local preview tool if Claude Code asks. To try a checkout without installing, run `claude --plugin-dir /path/to/telegram-copy`.

- **Copy** and **Send** sit above the formatted preview. They call the local helpers directly, without another model turn. **Reveal spoilers** changes only the preview.
- Each revision keeps its own controls in the current session. After a reload, request a fresh preview. The preview approximates Telegram styles. Special entities such as dates and custom emoji use their fallback text.
- The buttons act on the machine running Claude Code. Use a local session with Telegram on the same computer. On hosts without a supported compiler and on mobile surfaces the Claude card offers **Copy text** only, subject to client clipboard support. Attach photos separately.
- The plugin passes post data through standard input. Claude Code manages its own loopback tool connection. Prepared files include the post and stay in `~/Library/Caches/Telegram Copy/Claude` on macOS or `%LOCALAPPDATA%\Telegram Copy\Claude` on Windows. Delete those files when you no longer need the previews.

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

In Codex, try the following prompt. In Claude Code, start it with `/telegram-copy`.

> Use $telegram-copy to turn the latest changes into a short Telegram post. Make the title bold and link it to https://example.org/. Add three bullets and put the surprise behind a spoiler.

Ask for edits in the same conversation. Use the controls on the latest preview. Each revision has its own files, so an earlier button still refers to the earlier post.

| Where | What to expect |
| --- | --- |
| macOS | Native **Copy** and **Send** for Telegram for macOS. Requires Apple Command Line Tools with Swift 5.7 or later. Automatic paste requires Accessibility access for the local Telegram Draft helper. Manual paste works without that permission. |
| Windows | Experimental **Copy** and **Send** for Telegram Desktop in English or Russian. Requires the .NET Framework 4.8 compiler and UI Automation assemblies. The generated executables are unsigned. Build and simulation checks have passed. Live Windows verification is pending. |
| Android and iPhone with a Codex or standalone preview | **Copy for Telegram** in a compatible interactive preview or local HTML page. Use the regular Paste command in Telegram. Android has been tested on a device. iPhone behavior is unverified. |
| Other hosts | Codex can produce a portable HTML preview. The Claude Code card offers plain text. |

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
python3 -B scripts/test_claude.py
claude plugin validate . --strict
claude plugin test .
```

See the [script guide](scripts/README.md) for a standalone preview and [SKILL.md](SKILL.md) for the segment format, optional Mac photo support and isolated verification.

Independent project. No affiliation with Telegram, Anthropic or OpenAI.

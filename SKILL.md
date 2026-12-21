---
name: telegram-copy
description: Prepare formatted Telegram posts in Claude Code or Codex with a preview and local Mac or Windows Copy and Send actions. Use for Telegram posts, native drafts and «пост для Телеграма».
---

# Copy for Telegram

Default to text only and one preview. Never publish or upload the message or the tool to make a link. Never run a live copy or draft action just to present the post. Each button runs directly on a user click. Do not trigger follow-up prompts, agent requests, clipboard monitoring or share URLs. Keep the preview local. Send prepares a local desktop draft. The user chooses the chat and sends.

## Claude Code

In Claude Code, use `mcp__telegram-copy__preview` once per text post or revision. If the tool is deferred, load it with ToolSearch using `select:mcp__telegram-copy__preview`. Pass only `segments` using the Compose format below. Send `mention` and `customEmoji` as decimal strings to preserve all digits. The tool builds the actions and shows the post inline. Never invoke `claude_preview.py` directly or simulate a button press. Leave Copy and Send to the user. For a formatting sample, label each style in the user's language.

After a successful preview, keep any reply to a short confirmation. Omit repeated text, local paths and Codex visualization markers. If the tool reports plain text only, state the limitation. If the tool is missing, advise installing the entire repository in `~/.claude/skills/telegram-copy` and starting a new session. If the host cannot render controls, show one selectable post and make the limitation clear. Attach images separately. The Codex delivery and native build instructions below apply outside Claude Code.

## Codex delivery

For every text post, including samples, revisions and Android retests, default to the same three actions. Always include both native desktop links, **Copy** and **Send**, together with **Copy for Telegram** for phones when the host can build them. Use the pair for the current host, **Mac** or **Windows**. The device used for testing does not change delivery. Only use a single-platform mode when the user explicitly requests it or the corresponding platform is unavailable.

Set `skill` to this directory and `out` to the thread's writable visualization directory. Use one approved source JSON and a fresh lowercase hyphenated filename each time.

```sh
python3 -B "$skill/scripts/card.py" create "$source_json" "$out/telegram-local-post.html" --lang ru
```

Include the entire final action block from the builder in the same response, from **Mac** or **Windows** through the inline preview reference on its own line. Preserve both percent-encoded app paths. Check the reply contains both links and the phone control for the same post. The preview displays the post once and hides only the extra mobile button on the corresponding desktop. Do not duplicate the post in Markdown. When the user requests a formatting sample, label each example with its own style, such as **Bold text**, *Italic text* and ~~Strikethrough~~, in their language. Keep it short.

- For the same post, reuse previously signed apps by adding `--reuse <key>` in the same output directory. Both signatures, full text and styles are checked in isolated mode. The `--paired` option remains an alias for the default.
- For an explicitly Mac-only message, use `--mac-only`, then the verified native links above one normal formatted message.
- For an explicitly phone-only message, use `--portable-only`. When the host cannot build native desktop actions, show the full portable preview and state that limitation. If the inline controls cannot render, retain both desktop links where available and provide one selectable message. The host command to copy the whole response can include service markers and local paths.
- Generate an offline HTML copy with `portable.py "$source_json" "$out/telegram-offline.html" --lang ru --standalone` if useful. Keep it local and outside the project. Its button works once opened in a compatible browser on the device. A Mac file path alone does not transfer it to a phone.

Use the visualize skill for inline controls. If unavailable, keep the direct desktop actions and selectable text. Report unverified phone behavior explicitly. Distinguish testing a sandboxed browser, a Telegram parser and a physical device. No claim that every client displays controls or preserves rich text.

Preserve approved wording, section order, language, emoji, punctuation and destinations. Use ordinary letters and real Telegram attributes. For a new post prefer concise headings, • bullets and a linked title when a URL was supplied.

## Compose

Choose a fresh writable output directory outside project checkouts, preferably under the chat’s visualization directory. Set `skill` to this skill’s directory. Write UTF-8 JSON with a nonempty `segments` array for text or a caption. For a photo without a caption, omit `segments`. Put spaces, LF line breaks and bullets in the text. Do not copy literal Markdown delimiters or HTML unless they are the intended contents. Split text wherever its styles change. Keep whole emoji and combining character sequences together.

```json
{"segments":[
  {"text":"Release notes","bold":true,"url":"https://example.org/"},
  {"text":"\n\n• "},{"text":"Old name","strikethrough":true},
  {"text":" → "},{"text":"New name","italic":true,"underline":true},
  {"text":"\n\n"},{"text":"A quote with ","quote":true},
  {"text":"emphasis","quote":true,"bold":true},
  {"text":"\n\n"},{"text":"print(42)","pre":true,"language":"python"}
]}
```

| Segment fields | Meaning |
| --- | --- |
| `bold`, `italic`, `underline`, `strikethrough`, `spoiler` | Boolean flags. Combine on the same segment as needed. |
| `url` | Percent-encoded HTTP(S) destination without credentials. Preserve exact URLs. |
| `code: true` | Inline monospace. |
| `pre: true` | Code block, with optional `language` such as `swift` or `c++`. |
| `quote: true` | Block quote. Add `collapsed: true` for an expandable quote. Repeat both flags consistently across styled parts of a single quote. |
| `mention` | Known numeric Telegram user ID with the display name as text. For an ordinary @username use plain text. |
| `customEmoji` | Known numeric Telegram emoji document ID, with one matching Unicode emoji as fallback text. Availability depends on the client and account. |
| `date` | Positive Unix time in seconds fitting signed Int32. Supply readable fallback text. Confirm timezone if ambiguous. |

Keep code separate from all other formatting. Put quote and code blocks on their own lines, with separating newlines outside. Use one of URL, mention, custom emoji or date per segment. Never guess IDs or fetch account data to fill missing IDs. Plain emoji, usernames, hashtags and ordinary list markers need no special flags. Split overly long posts at section boundaries before the 4096 UTF-16 unit guard. Keep spoilers hidden in previews unless the user asks to reveal them. Fallback text is readable outside Telegram, so spoilers cannot protect secrets.

## Optional native photo posts

Use one still image as a Telegram photo with an optional editable caption. Preserve the user's supplied photo. If they ask for a new illustration, generate it using the available image generation tool and save a local copy beside the post. Never turn the caption into pixels. Use the same rich segments as for a text post.

```json
{"image":"cover.png","segments":[
  {"text":"Coffee draw","bold":true,"url":"https://example.org/"},
  {"text":"\nThe winner is "},{"text":"Alex","spoiler":true}
]}
```

Use a relative filename inside the post directory. Alternatively omit the image field and pass `--image "$photo"` to build.py for an explicitly selected local file. Do not fetch paths from untrusted JSON. Support still PNG, JPEG, HEIC and WebP subject to ImageIO decoding. The builder checks dimensions and uses one oriented PNG without the original metadata, up to 4096 pixels on the longest side. It rejects unreadable or animated images and sources over 32 MiB, 50 MP, 16384 pixels per side or a 20:1 ratio. Keep captions within 1024 UTF-16 units. Only override the caption limit on both build.py and portable.py when a higher limit is confirmed for the target account, or for isolated tests. For an unknown account use one 1024-unit sample with an explicit end marker if the user requested a maximum-length test. Never present a length picker. A successful clipboard test does not establish a Telegram caption limit. Copy the full requested post without substituting a short example. Preserve requested wording. Never silently truncate a post or omit an image.

## One post in Saved Messages

For a complete photo and rich caption on a phone, forwarding from Saved Messages can avoid mobile clipboard limitations. This is a real send using the user's own Telegram account. Only do this when the user explicitly authorizes sending and keeping this specific post in their Saved Messages. A request to prepare a draft or to test a button does not authorize delivery. Never reuse consent for another post. Leave recipient choice and forwarding to the user.

1. Prepare and verify the exact native Mac post as described below. Check the selected Saved Messages or Избранное chat and header, an empty composer and no pending attachment. Stop on any uncertainty or user draft. Keep all other chats private.
2. Use Copy for the verified post and paste into that same chat. For photos verify exactly one attached image, then insert the matching native caption only if the caption field is empty. Select and copy back only this draft's text. Run verify.py on the matching app, including a check of the last line. Confirm the same destination and content before sending.
3. Send once. Check delivery and the end of the actual post. If delivery is uncertain, check the chat before any retry. Avoid duplicates. A definite limit rejection keeps the preview open. Never split or shorten approved wording without permission. For a requested generated maximum test, use one complete version within the reported limit and repeat verification.
4. Report what actually arrived, including the time or a short distinguishing line, and tell the user they can forward it directly. Keep the saved post. Never forward automatically.

## Windows desktop drafts

On native Windows, use the same card.py create command with Python 3 (py -3). The Windows builder uses the local .NET Framework 4.8 compiler and WPF UI Automation assemblies. It builds two unsigned, post-specific executables. No elevation, account keys, remote service, extra package installation or background service. If local execution is blocked, respect the restriction and offer the portable Copy preview. Do not direct the user to bypass a Windows warning. A Mac path is not a Windows download.

Copy writes plain Unicode, HTML and, for styled text, Telegram Desktop text and tags to the Windows clipboard. The binary format is client-specific. Numeric mentions retain their visible text. Check the style of dates, emoji, links, code, spoilers and quotes in the draft. The Windows actions are for text only. Send targets Telegram Desktop in English or Russian. Open the main Telegram window with the chat list visible. Choose a different chat in its search within 45 seconds. The helper requires a changed window title, a recognizable empty editor, unchanged clipboard and the original foreground window. It attempts Ctrl+V once. Review the draft and send it yourself. In tray-only mode, with hidden chat titles, an existing draft or missing accessibility information, automatic paste may be unavailable. Check the draft before pasting manually. Mobile Copy stays unchanged.

Only Windows Send records diagnostic results. The local file %LOCALAPPDATA%\Telegram Copy\Logs\send.jsonl contains a UTC timestamp and a status code per attempt. It rotates at 256 KiB with one previous file. No post, chat title, recipient, clipboard history or raw exception is recorded. paste_verified means that the focused editor exposed the expected text, without checking styles or delivery. paste_unconfirmed means the paste may have happened. Check before retrying. Other codes describe why no paste was attempted or the input was blocked. Log failures must never repeat an action.

For local checks run `python -B scripts/test_windows.py` and `python -B scripts/test_formats.py`. Do not run a live action for a build check. Keep compilation, simulated cases and an actual Windows Telegram check distinct. Only with authorization for live testing, use a different starting chat and choose an empty Saved Messages editor. Check the draft including formatting, remove only that test draft and check the log. Never send for a test.

## Portable fallback and testing

On Android keep the synchronous copy event first, with HTML before plain text in one item. Try the asynchronous clipboard API only when that event fails. On iOS keep the native selection first. Check with an actual paste into a draft when device testing is available. Seeing a working linked heading on a short post confirms that case only. For longer posts check the final line, styles inside the message and hidden spoilers too. Do not send a test message to verify a draft.

Use this lower-level command to test the portable fallback or provide a separately requested offline file. Use the same validated post JSON on Android, iPhone, iPad, Windows, Linux, Mac and the web. The portable action uses the clipboard on the device where it is clicked. It runs locally and never reads the clipboard, signs into Telegram, chooses a recipient or sends. Build with Python 3 and the standard library. The old android.py entry point remains available.

```sh
python3 -B "$skill/scripts/portable.py" "$source_json" "$out/telegram-post.html" --lang ru
python3 -B "$skill/scripts/portable.py" "$source_json" "$out/telegram-copy.html" --lang ru --standalone
```

Choose ru or en for controls. Generate a fresh filename for every revision. Never reuse a previous sample. For a cross-device test, include a unique last line. Verify the complete output in the mobile and desktop layouts and compare with the native Mac payload. Test a stale clipboard and an unavailable clipboard. Distinguish browser results from actual Telegram clients. Never link to an earlier preview or combine several copies of a post. Check the full text in data-original and the photo against the latest source. Follow the available inline visualization tool's delivery rules for the first file. Include the separate offline page when useful, especially for clients that cannot display the button. The file needs to be accessible on the device and opened with a JavaScript-enabled browser. A local path alone does not move files to a phone. Never publish or upload content to make it accessible without permission. If the surface cannot display controls or files, give a selectable preview and be explicit about the limits.

A click writes HTML and plain text together. Prefer ClipboardItem where available. A legacy copy event checks only its outgoing payload and cannot verify the device clipboard. Never request clipboard read permission to test a post. On a stale paste, distinguish the previous post from truncation. Test with a different old sample in an isolated browser, then paste once and compare the entire plain text, HTML, link and final line. Test denied access too. A blocked write must not show a success message. Android and Telegram Desktop use different spoiler tags. On iOS and iPadOS, try the native WebKit selection first for rich clipboard formats. Keep the mobile button above the post. Preserve spaces in HTML with nonbreaking spaces when needed. For Android, inline code may import as preformatted text. Do not add a Markdown button or a plain-text share URL. When automated copying fails the post is selected for manual copy. Use regular Paste in Telegram, not Paste as plain text or a keyboard suggestion. Review a bold link and any spoilers before sending.

A portable copy provides best-effort styling. Dates and numeric mentions keep their labels. Code blocks, custom emoji, whitespace, spoilers and quote styles depend on the receiving client. Some WebViews may block clipboard writes or strip styles. Spoilers can become visible in plain text and cannot protect secrets. Report the scope of tests accurately. A desktop browser with a mobile user agent does not establish that the real Telegram app accepted every style.

### Portable photos

Only on an explicit request for a photo preview, display the image separately with the standard text controls. Add --caption-only for the inline command. For a picture without text, omit the caption control. For a local offline page with one primary button use the following command.

```sh
python3 -B "$skill/scripts/portable.py" "$source_json" "$out/telegram-photo.html" --lang ru --standalone --with-photo
```

Use a trusted still PNG, JPEG or WebP file in the JSON image field. The offline page contains the original image, including any embedded metadata. Prefer a metadata-free copy, such as the verified Mac Photo.png for that exact post. Keep the file private. For a captioned photo, the button copies only the formatted caption. Save the image from its menu and attach it in Telegram, then paste the caption. Copying an image can replace the caption in the clipboard. For a photo without text, the sole action copies PNG pixels in supported browsers at up to 4096 pixels per side. Never imply that a mobile browser copies the photo and formatting together. Do not substitute a plain-text share link or send a bare image. For a complete post, use the native Mac draft or an explicitly requested delivery to Saved Messages.

## Optional manual macOS build and verification

Requires local macOS, Python 3, native Telegram for Mac, and Apple Command Line Tools with Swift 5.7 or newer. The standard card assembles both actions. Use the lower-level commands below only for separate tests or specifically requested standalone actions. Keep the same helper root across posts. The helper is installed in ~/Library/Application Support/Telegram Copy and is reused. For disposable tests pass --draft-root with a temporary directory. Reuse a private local Swift module cache to speed up future builds.

```sh
export CLANG_MODULE_CACHE_PATH="$HOME/Library/Caches/telegram-copy/swift"
python3 -B "$skill/scripts/build.py" --instant "$source_json" "$out"
app="$out/Copy for Telegram.app"
/usr/bin/codesign --verify --strict "$app" || exit 1
python3 -B "$skill/scripts/verify.py" --isolated "$app" || exit 1
```

Only for a requested Send action, add --with-send to the build command, set `send="$out/Send via Telegram.app"` and verify its signature and isolated payload as well. For captioned photos, also verify `"$out/Copy Caption.app"` in isolated mode. The photo checks verify the embedded PNG digest and native caption payload. For a repeat request compare both the caption and the image. The isolated check writes to a private pasteboard. To actually copy when requested, run the following. Reuse an existing verified build for a repeat request after checking its Post.json against the approved post. The verifier compares UTF-16 coverage and metadata including link targets, language, collapse state, IDs and date.

```sh
"$app/Contents/MacOS/TelegramCopy" --copy
python3 -B "$skill/scripts/verify.py" "$app"
```

## Native behavior

The Mac delivery consists solely of the two direct links followed by one message. For text-only posts, Copy writes native formatting, RTF and plain text and exits. Send writes only TelegramTextPboardType, then opens native Telegram. No plain-text share link or system share sheet. Neither action selects a recipient, confirms delivery or sends a message. The user reviews the editable draft and sends it in Telegram. Never launch Send on the user's behalf just to present or verify the buttons.

Without Accessibility, Send opens Telegram for manual paste. The temporary hint offers Auto-paste (Автовставка). Only the user can enable Accessibility for Telegram Draft. With access the helper requests Telegram's own quick switcher and attempts Paste only after seeing the search field and a different empty editor in the same foreground window. The helper also supports a start from the chat list. When a previous editor cannot be ruled out, a nonempty field is active, focus changes unexpectedly or a menu command is unavailable, it skips auto-paste. A changed clipboard cancels automatic paste. No chat history, recipient list, token, server or persistent process is needed. Report what was actually tested. Do not promise automatic insertion without checking permissions and a real transition.

For a photo with a caption, Copy and Send provide PNG data on the first paste in Telegram. The one-shot provider lives until use, clipboard replacement or three minutes. The image remains available after timeout. A separate local helper, Telegram Caption, can paste native text only into a recognized empty caption field in the foreground Telegram client. It runs briefly after the image is requested. It never presses Send. The clipboard then contains the caption. To paste the whole photo again, use the action again. If automatic caption paste is unavailable, choose Copy Caption and paste it into the photo's caption field. For a photo with no caption the extra helper is unnecessary. Existing text-only actions keep the same Telegram Draft permission.

Only for a separately requested native preview window, omit --instant when building. Only for a requested standalone HTML preview, run `python3 -B "$skill/scripts/preview.py" "$out"` in a temporary session. Its optional local bridge expires in two hours. Keep its page private. The standalone HTML bridge handles Copy only. The chat actions have no expiry. Keep their local files and helper in place.

## Auto-paste setup

Only on a user request for setup, locate the exact signed helper used by their Send button. Check that the bundle and its executable match the local build and its TelegramDraftDigest. Launch the helper as its own application so macOS applies permission to the correct identity.

```sh
helper=$(plutil -extract TelegramDraftPath raw "$send/Contents/Info.plist") || exit 1
/usr/bin/codesign --verify --strict "$helper" || exit 1
draft_status=$(mktemp)
/usr/bin/open -n -g --stdout "$draft_status" "$helper" --args --access-status || exit 1
for attempt in 1 2 3 4 5; do
  [ -s "$draft_status" ] && break
  sleep 0.3
done
cat "$draft_status"
```

If the status is not-authorized and the user wants setup, explain that Accessibility allows control of the Mac interface. Show the system prompt with `/usr/bin/open -n -W "$helper" --args --setup`. Only the user should enable Telegram Draft under Privacy & Security → Accessibility. If they need to add the app manually, give them the exact helper path. No other permission is needed by the helper. Check status again before testing. A new helper build may require approval again.

Photo auto-paste has a separate permission. To check or set up Telegram Caption use the same commands with TelegramCaptionPath and TelegramCaptionDigest on the photo bundle. Confirm the user wants setup before asking macOS for access. Telegram Draft controls chat selection and the first paste, and Telegram Caption handles only the photo caption. Never grant permissions for the user.

## macOS compatibility and testing

Target native Telegram for Mac (ru.keepcoder.Telegram). The private TelegramTextPboardType payload uses UTF-8 text with UTF-16 offsets. RTF and plain text are best-effort fallbacks. For encoder changes run `python3 -B "$skill/scripts/test_formats.py"` and test a fresh build. The client can change how it interprets native fields.

With authorization for a Telegram check, use only an empty Saved Messages / Избранное composer. To test auto-paste from the chat list, open Send, select only Saved Messages in the picker and verify that the empty editor fills without pressing ⌘V. For a manual test paste using ⌘V. Select and copy back only the test post, then clear it and confirm the draft is empty. Do not send. Run verify.py on the returned data before replacing the clipboard. For a photo, verify a single attachment in the preview and compare its caption by copying only the test caption back. Cancel the media preview without sending and confirm the original composer is empty. Distinguish testing a private pasteboard, testing insertion, and actual sending.

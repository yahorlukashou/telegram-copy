using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

// Keep diagnostics strictly separate from Telegram content and exception messages.
internal enum Outcome {
    paste_verified, paste_unconfirmed, clipboard_failed, clipboard_changed,
    telegram_unavailable, focus_lost, search_unavailable, selection_timeout,
    selection_unclear, editor_not_empty, editor_unreadable, input_blocked,
    automation_unavailable, already_active
}

internal static class WindowsPolicy {
    internal const int Limit = 256 * 1024;

    internal static string Title(string title) {
        // Telegram Desktop adds chat and total unread counters to the title.
        string s = Regex.Replace(title ?? "", @"[\u200E\u200F\u202A-\u202E\u2066-\u2069]", "").Trim();
        s = Regex.Replace(s, @"^\(\d+\)\s+", "");
        return Regex.Replace(s, @"\s+(?:[–-]\s*)?\(\d+\)$", "").Trim();
    }

    internal static bool Changed(string before, string after) {
        return before.Length > 0 && after.Length > 0 && before != after &&
            !String.Equals(after, "Telegram", StringComparison.OrdinalIgnoreCase);
    }

    internal static string Normalize(string s) {
        return s.Replace("\r\n", "\n").Replace('\r', '\n').Replace('\u2029', '\n');
    }

    internal static bool Match(string current, string expected) {
        return current != null && Normalize(current) == expected;
    }

    internal static string Label(string label) {
        return (label ?? "").Trim().TrimEnd('.', '…').Trim().ToLowerInvariant();
    }

    internal static bool Search(string label) {
        string name = Label(label);
        return name == "search" || name == "поиск";
    }

    internal static bool Composer(string label) {
        switch (Label(label)) {
            case "write a message": case "написать сообщение": case "сообщение":
            case "broadcast a message": case "silent broadcast":
            case "публикация": case "тихая публикация": return true;
            default: return false;
        }
    }

    internal static bool Record(string directory, Outcome result) {
        try {
            if (String.IsNullOrEmpty(directory) || !Enum.IsDefined(typeof(Outcome), result)) return false;
            Directory.CreateDirectory(directory);
            string file = Path.Combine(directory, "send.jsonl");
            if (File.Exists(file) && new FileInfo(file).Length >= Limit) {
                File.Delete(file + ".1");
                File.Move(file, file + ".1");
            }
            string stamp = DateTime.UtcNow.ToString("o", System.Globalization.CultureInfo.InvariantCulture);
            File.AppendAllText(file, "{\"utc\":\"" + stamp + "\",\"result\":\"" + result + "\"}\n",
                new UTF8Encoding(false));
            return true;
        } catch (Exception) { return false; }
    }
}

// The same decision path runs with a real UI Automation target and with
// deterministic test inputs. No log or retry can trigger an additional paste.
internal abstract class WindowsSession {
    internal abstract bool Active { get; }
    internal abstract bool OriginalClipboard { get; }
    internal abstract string WindowTitle { get; }
    internal abstract bool Busy { get; }
    internal abstract bool SameEditor { get; }
    internal abstract bool FindEditor();
    internal abstract string Text(int limit);
    internal abstract int PasteOnce();
    internal abstract long Milliseconds { get; }
    internal abstract void Pause(int ms);

    internal Outcome Pick(string initial, string expected) {
        bool tried = false;
        try {
            while (Milliseconds < 45000) {
                Pause(120);
                if (!Active) return Outcome.focus_lost;
                if (!OriginalClipboard) return Outcome.clipboard_changed;
                if (!FindEditor()) continue;
                // Qt may reuse one editor for multiple chats.
                string target = WindowTitle;
                Pause(300);
                if (!WindowsPolicy.Changed(initial, target) || target != WindowTitle)
                    return Outcome.selection_unclear;
                for (int i = 0; i < 10 && Busy; ++i) Pause(60);
                for (int i = 0; i < 2; ++i) {
                    if (i > 0) Pause(150);
                    if (!Active) return Outcome.focus_lost;
                    if (!SameEditor || WindowTitle != target) return Outcome.selection_unclear;
                    string value = Text(1);
                    if (value == null) return Outcome.editor_unreadable;
                    if (value.Length != 0) return Outcome.editor_not_empty;
                }
                if (!SameEditor || WindowTitle != target) return Outcome.selection_unclear;
                if (Milliseconds >= 45000) return Outcome.selection_timeout;
                if (Busy) return Outcome.input_blocked;
                if (!OriginalClipboard) return Outcome.clipboard_changed;
                if (!Active) return Outcome.focus_lost;
                tried = true;
                int count = PasteOnce();
                if (count == 0) return Outcome.input_blocked;
                if (count != 4) return Outcome.paste_unconfirmed;
                for (int i = 0; i < 12; ++i) {
                    Pause(100);
                    if (!Active || WindowTitle != target || !SameEditor) break;
                    if (WindowsPolicy.Match(Text(expected.Length * 2 + 1), expected))
                        return Outcome.paste_verified;
                }
                return Outcome.paste_unconfirmed;
            }
            return Outcome.selection_timeout;
        } catch (Exception) {
            return tried ? Outcome.paste_unconfirmed : Outcome.automation_unavailable;
        }
    }
}

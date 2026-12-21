// Standalone, simulated checks. Excluded from the desktop executables.
using System;
using System.IO;

internal sealed class WindowsChecks : WindowsSession {
    const string Post = "Expected\ntext";
    long time;
    int attempts;
    string scenario;
    internal override bool Active { get { return scenario != "blur" || time < 500; } }
    internal override bool OriginalClipboard { get { return scenario != "replaced" || time < 500; } }
    internal override string WindowTitle {
        get {
            if (scenario == "back") return WindowsPolicy.Title("(23) Start – (90)");
            if (scenario == "hidden") return "Telegram";
            if (scenario == "switched" && time >= 500) return "Another";
            return "Target";
        }
    }
    internal override bool Busy { get { return scenario == "keys"; } }
    internal override bool SameEditor { get { return scenario != "different" || time < 500; } }
    internal override long Milliseconds { get { return time; } }
    internal override void Pause(int ms) { time += ms; }
    internal override bool FindEditor() { return scenario != "timeout"; }
    internal override string Text(int limit) {
        if (attempts == 0) {
            if (scenario == "unreadable") return null;
            if (scenario == "existing" || (scenario == "late" && time >= 500)) return " ";
            return "";
        }
        if (scenario == "stale") return "Expected";
        if (scenario == "lost") throw new InvalidOperationException();
        return "Expected\r\ntext";
    }
    internal override int PasteOnce() {
        attempts++;
        return scenario == "blocked" ? 0 : (scenario == "partial" ? 2 : 4);
    }

    private static void Check(string name, Outcome expected, int count) {
        var test = new WindowsChecks { scenario = name };
        Outcome result = test.Pick("Start", Post);
        if (result != expected || test.attempts != count) throw new Exception(name + " failed");
    }

    public static void Main(string[] args) {
        Check("ok", Outcome.paste_verified, 1);
        Check("stale", Outcome.paste_unconfirmed, 1);
        Check("partial", Outcome.paste_unconfirmed, 1);
        Check("lost", Outcome.paste_unconfirmed, 1);
        Check("blocked", Outcome.input_blocked, 1);
        Check("keys", Outcome.input_blocked, 0);
        Check("back", Outcome.selection_unclear, 0);
        Check("switched", Outcome.selection_unclear, 0);
        Check("hidden", Outcome.selection_unclear, 0);
        Check("different", Outcome.selection_unclear, 0);
        Check("blur", Outcome.focus_lost, 0);
        Check("replaced", Outcome.clipboard_changed, 0);
        Check("existing", Outcome.editor_not_empty, 0);
        Check("late", Outcome.editor_not_empty, 0);
        Check("unreadable", Outcome.editor_unreadable, 0);
        Check("timeout", Outcome.selection_timeout, 0);
        if (!WindowsPolicy.Search("Поиск…") || !WindowsPolicy.Search("Search") ||
            !WindowsPolicy.Composer("Написать сообщение…") || !WindowsPolicy.Composer("Write a message...") ||
            WindowsPolicy.Composer("Search") || WindowsPolicy.Composer("Редактирование сообщения") ||
            WindowsPolicy.Title("Chat (1)") != WindowsPolicy.Title("(3) Chat – (2)")) throw new Exception("labels");
        if (args.Length != 1 || Directory.Exists(args[0])) throw new Exception("Use a fresh log folder");
        string file = Path.Combine(args[0], "send.jsonl");
        if (!WindowsPolicy.Record(args[0], Outcome.paste_verified)) throw new Exception("record");
        File.WriteAllBytes(file, new byte[WindowsPolicy.Limit]);
        foreach (Outcome code in Enum.GetValues(typeof(Outcome)))
            if (!WindowsPolicy.Record(args[0], code)) throw new Exception("record");
        if (!File.Exists(file + ".1") || WindowsPolicy.Record(args[0], (Outcome)999) ||
                WindowsPolicy.Record(file, Outcome.paste_verified)) throw new Exception("rotation");
        Console.WriteLine("16 simulated paste paths, labels, log rotation and write failure passed.");
    }
}

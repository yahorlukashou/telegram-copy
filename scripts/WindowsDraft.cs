using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Automation;

// A single foreground Telegram Desktop window, one observed search -> chat
// transition and at most one Ctrl+V. Never select a chat or press Return.
internal sealed class WindowsDraft : WindowsSession {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr window, int command);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out int pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr window, StringBuilder text, int length);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr window, StringBuilder text, int length);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern uint SendInput(uint count, Input[] input, int size);

    [StructLayout(LayoutKind.Sequential)] struct Keyboard {
        internal ushort key, scan;
        internal uint flags, time;
        internal UIntPtr extra;
    }
    [StructLayout(LayoutKind.Sequential)] struct Mouse {
        internal int x, y;
        internal uint data, flags, time;
        internal UIntPtr extra;
    }
    [StructLayout(LayoutKind.Explicit)] struct Payload {
        [FieldOffset(0)] internal Keyboard keyboard;
        [FieldOffset(0)] internal Mouse mouse;
    }
    [StructLayout(LayoutKind.Sequential)] struct Input {
        internal uint type;
        internal Payload payload;
        internal Input(ushort key, bool up) {
            type = 1;
            payload = new Payload();
            payload.keyboard.key = key;
            payload.keyboard.flags = up ? 2u : 0u;
        }
    }

    private static readonly Input[] Paste = {
        new Input(0x11, false), new Input(0x56, false), new Input(0x56, true), new Input(0x11, true)
    };

    private static bool KeysBusy() {
        foreach (int vk in new[] { 0x01, 0x0D, 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56 })
            if (GetAsyncKeyState(vk) < 0) return true;
        return false;
    }

    private static bool TelegramFile(string path) {
        if (!File.Exists(path) || !String.Equals(Path.GetFileName(path), "Telegram.exe",
                StringComparison.OrdinalIgnoreCase)) return false;
        string product = FileVersionInfo.GetVersionInfo(path).ProductName;
        return product == "Telegram Desktop" || product == "Telegram";
    }

    private static IntPtr OpenTelegram(out int pid) {
        pid = 0;
        bool attempted = false;
        Stopwatch timer = Stopwatch.StartNew();
        while (timer.ElapsedMilliseconds < 7000) {
            Process[] processes = Process.GetProcessesByName("Telegram");
            try {
                if (processes.Length > 1) return IntPtr.Zero;
                if (processes.Length == 0) {
                    if (!attempted) {
                        attempted = true;
                        string root = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
                        string path = Path.Combine(root, "Telegram Desktop", "Telegram.exe");
                        if (root.Length == 0 || !TelegramFile(path)) return IntPtr.Zero;
                        using (Process.Start(new ProcessStartInfo(path) { UseShellExecute = false })) { }
                    }
                } else {
                    Process client = processes[0];
                    if (!TelegramFile(client.MainModule.FileName)) return IntPtr.Zero;
                    IntPtr window = client.MainWindowHandle;
                    if (window != IntPtr.Zero) {
                        StringBuilder cls = new StringBuilder(128);
                        GetClassName(window, cls, cls.Capacity);
                        if (!cls.ToString().StartsWith("Qt", StringComparison.Ordinal)) return IntPtr.Zero;
                        pid = client.Id;
                        if (IsIconic(window)) ShowWindowAsync(window, 9);
                        SetForegroundWindow(window);
                        return window;
                    }
                }
            } finally { foreach (Process p in processes) p.Dispose(); }
            Thread.Sleep(125);
        }
        return IntPtr.Zero;
    }

    private static bool Foreground(IntPtr window, int pid) {
        int owner;
        return window == GetForegroundWindow() && GetWindowThreadProcessId(window, out owner) != 0 && owner == pid;
    }

    private static string Title(IntPtr window) {
        StringBuilder text = new StringBuilder(1024);
        int length = GetWindowText(window, text, text.Capacity);
        return length == text.Capacity - 1 ? "" : WindowsPolicy.Title(text.ToString());
    }

    private static bool Field(AutomationElement e, int pid) {
        if (e == null || e.Current.ProcessId != pid) return false;
        ControlType type = e.Current.ControlType;
        return (type == ControlType.Edit || type == ControlType.Document) &&
            !e.Current.IsPassword && !e.Current.IsOffscreen && e.Current.IsEnabled &&
            e.Current.IsKeyboardFocusable;
    }

    private static AutomationElement FindSearch(AutomationElement root, int pid) {
        var fields = root.FindAll(TreeScope.Descendants, new OrCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Document)));
        var area = root.Current.BoundingRectangle;
        AutomationElement match = null;
        foreach (AutomationElement e in fields) {
            if (!Field(e, pid) || !WindowsPolicy.Search(e.Current.Name)) continue;
            var bounds = e.Current.BoundingRectangle;
            if (bounds.IsEmpty || bounds.Top > area.Top + area.Height * 0.3) continue;
            if (match != null) return null;
            match = e;
        }
        return match;
    }

    private static bool Composer(AutomationElement e, AutomationElement root, int pid) {
        if (!Field(e, pid) || !e.Current.HasKeyboardFocus || !WindowsPolicy.Composer(e.Current.Name)) return false;
        var bounds = e.Current.BoundingRectangle;
        var area = root.Current.BoundingRectangle;
        if (bounds.IsEmpty || bounds.Bottom < area.Top + area.Height * 0.55) return false;
        for (int i = 0; i < 32 && e != null; ++i) {
            if (Automation.Compare(e, root)) return true;
            e = TreeWalker.RawViewWalker.GetParent(e);
        }
        return false;
    }

    // Before the paste, only check whether the editor contains anything.
    private static string Read(AutomationElement field, int limit) {
        object pattern;
        if (field.TryGetCurrentPattern(TextPattern.Pattern, out pattern))
            return ((TextPattern)pattern).DocumentRange.GetText(limit);
        if (field.TryGetCurrentPattern(ValuePattern.Pattern, out pattern)) {
            var value = ((ValuePattern)pattern).Current;
            if (!value.IsReadOnly && value.Value != null)
                return value.Value.Substring(0, Math.Min(value.Value.Length, limit));
        }
        return null;
    }

    private static bool Same(AutomationElement e) {
        var focused = AutomationElement.FocusedElement;
        return focused != null && Automation.Compare(e, focused);
    }

    internal static Outcome Run(uint sequence, string expected) {
        try {
            if (sequence == 0) return Outcome.clipboard_changed;
            int pid;
            IntPtr window = OpenTelegram(out pid);
            if (window == IntPtr.Zero) return Outcome.telegram_unavailable;
            for (int i = 0; i < 12 && !Foreground(window, pid); ++i) Thread.Sleep(80);
            if (!Foreground(window, pid)) return Outcome.focus_lost;
            AutomationElement root = AutomationElement.FromHandle(window);
            AutomationElement search = null;
            for (int i = 0; i < 8 && search == null; ++i) {
                Thread.Sleep(125);
                if (!Foreground(window, pid)) return Outcome.focus_lost;
                search = FindSearch(root, pid);
            }
            if (search == null) return Outcome.search_unavailable;
            string initial = Title(window);
            if (!Foreground(window, pid)) return Outcome.focus_lost;
            if (sequence != TelegramWindows.GetClipboardSequenceNumber()) return Outcome.clipboard_changed;
            search.SetFocus();
            for (int i = 0; i < 10 && !Same(search); ++i) Thread.Sleep(60);
            if (!Same(search) || initial.Length == 0 || initial != Title(window)) return Outcome.search_unavailable;

            return new WindowsDraft {
                handle = window, owner = pid, top = root, picker = search, original = sequence
            }.Pick(initial, expected);
        } catch (Exception) { return Outcome.automation_unavailable; }
    }

    private IntPtr handle;
    private int owner;
    private uint original;
    private AutomationElement top, picker, editor;
    private readonly Stopwatch clock = Stopwatch.StartNew();

    internal override bool Active { get { return Foreground(handle, owner); } }
    internal override bool OriginalClipboard { get { return original == TelegramWindows.GetClipboardSequenceNumber(); } }
    internal override string WindowTitle { get { return Title(handle); } }
    internal override bool Busy { get { return KeysBusy(); } }
    internal override bool SameEditor { get { return Same(editor) && Composer(editor, top, owner); } }
    internal override long Milliseconds { get { return clock.ElapsedMilliseconds; } }
    internal override void Pause(int ms) { Thread.Sleep(ms); }
    internal override string Text(int limit) { return Read(editor, limit); }

    internal override bool FindEditor() {
        editor = AutomationElement.FocusedElement;
        if (editor == null || Automation.Compare(editor, picker)) return false;
        if (Composer(editor, top, owner)) return true;
        if (Field(editor, owner)) throw new InvalidOperationException();
        return false;
    }

    internal override int PasteOnce() {
        uint count = SendInput((uint)Paste.Length, Paste, Marshal.SizeOf(typeof(Input)));
        if (count > 0 && count < Paste.Length) {
            // Complete key releases only if Windows accepted a partial sequence.
            Input[] up = { Paste[2], Paste[3] };
            SendInput(2, up, Marshal.SizeOf(typeof(Input)));
        }
        return (int)count;
    }
}

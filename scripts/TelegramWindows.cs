using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class TelegramWindows {
    [DllImport("user32.dll")] static extern bool OpenClipboard(IntPtr owner);
    [DllImport("user32.dll")] static extern bool CloseClipboard();
    [DllImport("user32.dll")] static extern bool EmptyClipboard();
    [DllImport("user32.dll")] internal static extern uint GetClipboardSequenceNumber();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern uint RegisterClipboardFormat(string name);
    [DllImport("user32.dll")] static extern IntPtr SetClipboardData(uint format, IntPtr data);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint flags, UIntPtr size);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr memory);
    [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr memory);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr memory);

    private static byte[] Resource(string name) {
        using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (MemoryStream data = new MemoryStream()) {
            stream.CopyTo(data);
            return data.ToArray();
        }
    }

    private static void Put(uint format, byte[] bytes) {
        if (format == 0) throw new InvalidOperationException();
        IntPtr memory = GlobalAlloc(0x42, (UIntPtr)bytes.Length); // movable and zero-initialized
        if (memory == IntPtr.Zero) throw new OutOfMemoryException();
        try {
            IntPtr target = GlobalLock(memory);
            if (target == IntPtr.Zero) throw new InvalidOperationException();
            try { Marshal.Copy(bytes, 0, target, bytes.Length); }
            finally { GlobalUnlock(memory); }
            if (SetClipboardData(format, memory) == IntPtr.Zero) throw new InvalidOperationException();
            memory = IntPtr.Zero; // Windows owns the handle.
        } finally {
            if (memory != IntPtr.Zero) GlobalFree(memory);
        }
    }

    private static uint Copy(byte[] utf8, string text) {
        byte[] tags = Resource("PostTags");
        byte[] html = Resource("PostHtml");
        Array.Resize(ref html, html.Length + 1);
        byte[] plain = Encoding.Unicode.GetBytes(text.Replace("\n", "\r\n") + "\0");
        NativeWindow owner = new NativeWindow();
        owner.CreateHandle(new CreateParams());
        try {
            for (int i = 0; !OpenClipboard(owner.Handle); ++i) {
                if (i >= 10) throw new InvalidOperationException();
                Thread.Sleep(35);
            }
            try {
                if (!EmptyClipboard()) throw new InvalidOperationException();
                Put(RegisterClipboardFormat("CanUploadToCloudClipboard"), new byte[4]);
                Put(RegisterClipboardFormat("CanIncludeInClipboardHistory"), new byte[4]);
                Put(13, plain); // CF_UNICODETEXT
                Put(RegisterClipboardFormat("HTML Format"), html);
                if (tags.Length > 0) {
                    Put(RegisterClipboardFormat("application/x-td-field-tags"), tags);
                    Put(RegisterClipboardFormat("application/x-td-field-text"), utf8);
                }
                return GetClipboardSequenceNumber();
            } finally { CloseClipboard(); }
        } finally { owner.DestroyHandle(); }
    }

    private static void Notice(string en, string ru) {
#if RUSSIAN
        string body = ru;
#else
        string body = en;
#endif
        MessageBox.Show(body, "Copy for Telegram", MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    private static int Run() {
        string text;
        uint sequence;
        try {
            byte[] data = Resource("PostText");
            text = new UTF8Encoding(false, true).GetString(data);
            sequence = Copy(data, text);
        } catch (Exception) {
#if SEND
            Log(Outcome.clipboard_failed);
#endif
            Notice("Could not copy. Check the clipboard before pasting.",
                   "Не удалось скопировать пост. Проверь буфер перед вставкой.");
            return 1;
        }
#if SEND
        Outcome result = WindowsDraft.Run(sequence, text);
        Log(result);
        if (result == Outcome.paste_verified) return 0;
        if (result == Outcome.paste_unconfirmed) {
            Notice("Check the draft before pasting again. The text could not be verified.",
                   "Проверь черновик перед повторной вставкой. Не удалось сверить текст.");
        } else if (result == Outcome.clipboard_changed || sequence != GetClipboardSequenceNumber()) {
            Notice("Clipboard changed. No automatic paste.", "Буфер изменился. Автовставка отменена.");
        } else if (result == Outcome.editor_not_empty) {
            Notice("The draft already has text. The post is on the clipboard.",
                   "В чате уже есть черновик. Пост остался в буфере.");
        } else if (result != Outcome.focus_lost && result != Outcome.selection_timeout) {
            Notice("The post is on the clipboard. Choose a chat in Telegram Desktop and press Ctrl+V.",
                   "Пост в буфере. Выбери чат в Telegram Desktop и нажми Ctrl+V.");
        }
#else
        if (sequence != GetClipboardSequenceNumber()) {
            Notice("Clipboard changed. Copy again.", "Буфер изменился. Скопируй ещё раз.");
            return 1;
        }
#endif
        return 0;
    }

#if SEND
    private static void Log(Outcome result) {
        string root = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if (root.Length > 0) WindowsPolicy.Record(Path.Combine(root, "Telegram Copy", "Logs"), result);
    }
#endif

    [MTAThread]
    public static int Main(string[] args) {
        if (args.Length != 0) return 2;
#if SEND
        using (Mutex mutex = new Mutex(false, @"Local\TelegramCopyDraft_v1")) {
            try {
                if (!mutex.WaitOne(0)) { Log(Outcome.already_active); return 1; }
            } catch (AbandonedMutexException) { }
            try { return Run(); }
            finally { mutex.ReleaseMutex(); }
        }
#else
        return Run();
#endif
    }
}

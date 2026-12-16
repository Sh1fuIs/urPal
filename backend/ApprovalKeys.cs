using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Ctrl+Alt+Enter approves the card that's waiting and Ctrl+Alt+Backspace cancels it, from any app. urPal never
// takes focus, so plain Enter would go to the app in front (and could approve a send while you type there):
// these two keys are borrowed from Windows only while a card waits, then given back. The page asks for them
// ("keys approval on", or "cancel-only" for a risky card that needs a click) and lets them go ("keys approval off").
// Ctrl+Alt+M (M for mic) turns Fast urPal's voice mode on and off; if another app owns it, Ctrl+Alt+U. It's held from
// the start and reaches the page as "voice"; the page asks which one works ("keys approval voice").
static class ApprovalKeys {
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window, int id);

    const int Approve = 0x7501, Cancel = 0x7502, Voice = 0x7503;
    const uint Alt = 0x1, Ctrl = 0x2, NoRepeat = 0x4000;
    const uint Enter = 0x0D, Backspace = 0x08, M = 0x4D, U = 0x55;
    static string voiceKey = "";   // the voice shortcut that's held, or "" if both are taken

    // A message-only window: it can't be seen or focused, it only receives the two keys.
    class Sink : NativeWindow {
        public Sink() { CreateHandle(new CreateParams { Parent = new IntPtr(-3) }); }
        protected override void WndProc(ref Message m) {
            if (m.Msg == 0x0312 && pressed != null) {
                int id = m.WParam.ToInt32();
                pressed(id == Voice ? "voice" : id == Approve ? "run" : "cancel");
            }
            base.WndProc(ref m);
        }
    }

    static Sink sink;
    static Action<string> pressed;
    // "run", "cancel" or "voice", on the window's thread. Set once the page is up: the voice key is taken then
    // (if another app already owns both shortcuts, voice mode is still there on the mic button).
    public static Action<string> Pressed {
        get { return pressed; }
        set {
            pressed = value;
            if (sink == null) sink = new Sink();
            UnregisterHotKey(sink.Handle, Voice);
            voiceKey = RegisterHotKey(sink.Handle, Voice, Ctrl | Alt | NoRepeat, M) ? "Ctrl+Alt+M"
                : RegisterHotKey(sink.Handle, Voice, Ctrl | Alt | NoRepeat, U) ? "Ctrl+Alt+U" : "";
        }
    }

    // Returns which keys work now: "run,cancel", "cancel" or "" (another app may already own a combination).
    public static string Message(string text) {
        if (text == "keys approval voice") return "voice:" + voiceKey;   // which voice shortcut works; nothing changes
        if (sink == null) sink = new Sink();
        UnregisterHotKey(sink.Handle, Approve);
        UnregisterHotKey(sink.Handle, Cancel);
        if (text.EndsWith(" off")) return "";
        bool cancel = RegisterHotKey(sink.Handle, Cancel, Ctrl | Alt | NoRepeat, Backspace);
        bool approve = text.EndsWith(" on") && RegisterHotKey(sink.Handle, Approve, Ctrl | Alt | NoRepeat, Enter);
        if (approve && cancel) return "run,cancel";
        return approve ? "run" : cancel ? "cancel" : "";
    }
}

using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Ctrl+Alt+Enter approves the card that's waiting and Ctrl+Alt+Backspace cancels it, from any app. urPal never
// takes focus, so plain Enter would go to the app in front (and could approve a send while you type there):
// these two keys are borrowed from Windows only while a card waits, then given back. The page asks for them
// ("keys approval on", or "cancel-only" for a risky card that needs a click) and lets them go ("keys approval off").
// Ctrl+Alt+M (M for mic) turns Fast urPal's voice mode on and off; if another app owns it, Ctrl+Alt+U. It's held from
// the start and reaches the page as "voice"; the page asks which one works ("keys approval voice"). Another one can be chosen in the
// main window ("keys approval voice 3.77": its Ctrl, Alt and Shift as Windows counts them, and the key's number; "... usual": back to the first).
static class ApprovalKeys {
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window, int id);

    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, IntPtr process);
    [DllImport("user32.dll")] static extern IntPtr GetKeyboardLayout(uint thread);
    [DllImport("user32.dll")] static extern int GetKeyboardLayoutList(int size, [Out] IntPtr[] layouts);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern short VkKeyScanEx(char letter, IntPtr layout);

    // On many keyboards (German, French, Spanish, Polish) the right Alt key is AltGr, which types letters and which Windows reports as Ctrl+Alt.
    // Whether it does in this layout, with this key or (0) with any.
    static bool Types(uint key, IntPtr layout) {
        for (int letter = 0x20; letter < 0x2100; letter++) {
            short typed = VkKeyScanEx((char)letter, layout);
            if ((typed >> 8 & 0xFF) == 6 && (key == 0 || (typed & 0xFF) == key)) return true;
        }
        return false;
    }

    // A "}" and then Enter with AltGr still down isn't an OK for the card that waits.
    static bool AltGr(uint key) {
        return (GetAsyncKeyState(0xA5) & 0x8000) != 0  // VK_RMENU
            && Types(key == voice ? key : 0, GetKeyboardLayout(GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero)));
    }

    const int Approve = 0x7501, Cancel = 0x7502, Voice = 0x7503;
    const uint Alt = 0x1, Ctrl = 0x2, Shift = 0x4, NoRepeat = 0x4000;
    const uint Enter = 0x0D, Backspace = 0x08, M = 0x4D, U = 0x55;
    static string voiceKey = "";   // the voice shortcut that's held, or "" if both are taken
    static uint voice, voiceWith;  // its key, and what's held with it

    // A message-only window: it can't be seen or focused, it only receives the two keys.
    class Sink : NativeWindow {
        public Sink() { CreateHandle(new CreateParams { Parent = new IntPtr(-3) }); }
        protected override void WndProc(ref Message m) {
            if (m.Msg == 0x0312 && pressed != null && !AltGr((uint)(m.LParam.ToInt64() >> 16 & 0xFFFF))) {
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
            Usual();
        }
    }

    static void Usual() {
        if (sink == null) sink = new Sink();
        UnregisterHotKey(sink.Handle, Voice);
        voiceKey = "";
        // Not the one that types a letter with AltGr on a keyboard of this PC ("\u00b5" is AltGr+M in German) while the other is free: held here, nobody could type it.
        foreach (bool any in new[] { false, true })
            foreach (uint key in new[] { M, U })
                if (voiceKey == "" && (any || !TypesHere(key))) Hold(Ctrl | Alt, key);
    }

    static bool TypesHere(uint key) {
        var layouts = new IntPtr[32];
        Array.Resize(ref layouts, GetKeyboardLayoutList(layouts.Length, layouts));
        return Array.Exists(layouts, layout => Types(key, layout));
    }

    static bool Hold(uint with, uint key) {
        if (!RegisterHotKey(sink.Handle, Voice, with | NoRepeat, key)) return false;
        voice = key;
        voiceWith = with;
        voiceKey = ((with & Ctrl) != 0 ? "Ctrl+" : "") + ((with & Alt) != 0 ? "Alt+" : "") + ((with & Shift) != 0 ? "Shift+" : "")
            + (key == 0x20 ? "Space" : key >= 0x70 && key <= 0x87 ? "F" + (key - 0x6F) : ((char)key).ToString());
        return true;
    }

    // Another shortcut for voice mode. One that can't be had leaves the one before as it was, and the answer says why: "voice:taken" (another program has it),
    // "voice:letter" (on a keyboard of this PC it types a letter), "voice:no" (it isn't one).
    static string Choose(string asked) {
        if (asked == "usual") { Usual(); return "voice:" + voiceKey; }
        uint with, key;
        string[] part = asked.Split('.');
        if (part.Length != 2 || !uint.TryParse(part[0], out with) || !uint.TryParse(part[1], out key) || with > 7 || (with & (Ctrl | Alt)) == 0
            || !(key == 0x20 || key >= 0x30 && key <= 0x39 || key >= 0x41 && key <= 0x5A || key >= 0x70 && key <= 0x87)) return "voice:no";
        if (voiceKey != "" && key == voice && with == voiceWith) return "voice:" + voiceKey;
        if (with == (Ctrl | Alt) && TypesHere(key)) return "voice:letter";
        if (sink == null) sink = new Sink();
        string before = voiceKey;
        uint beforeKey = voice, beforeWith = voiceWith;
        UnregisterHotKey(sink.Handle, Voice);
        voiceKey = "";
        if (Hold(with, key)) return "voice:" + voiceKey;
        if (before != "") Hold(beforeWith, beforeKey);
        return "voice:taken";
    }

    // Returns which keys work now: "run,cancel", "cancel" or "" (another app may already own a combination).
    public static string Message(string text) {
        if (text == "keys approval voice") return "voice:" + voiceKey;   // which voice shortcut works; nothing changes
        if (text.StartsWith("keys approval voice ")) return Choose(text.Substring(20));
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

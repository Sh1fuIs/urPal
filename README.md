<div align="center">

<img src="docs/logo.png" width="112" alt="E.A.S.Y-J.A.R.V.I.S logo">

# E.A.S.Y-J.A.R.V.I.S

**A tiny personal assistant that floats at the top of your Windows screen.**
Type what you want in plain English. Jarvis plans it and gets it done.
**100% free to run:** all you need is a free Gemini API key. No subscription, no account, no credit card.

[![Download for Windows](https://img.shields.io/github/v/release/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S?label=Download%20for%20Windows&style=for-the-badge&color=2b7cf0)](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/latest)

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0b1120?style=flat-square&logo=windows)
![Gemini](https://img.shields.io/badge/Powered%20by-Gemini-0b1120?style=flat-square&logo=googlegemini)
![Free](https://img.shields.io/badge/Cost-free%20Gemini%20key-0b1120?style=flat-square)
![No install](https://img.shields.io/badge/Setup-unzip%20%26%20run-0b1120?style=flat-square)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/License-PolyForm%20Noncommercial-0b1120?style=flat-square)](LICENSE)

<img src="docs/demo/hero.gif" width="720" alt="Jarvis takes a request, shows each step in the island while it works, and reports back">

▶️ **[Watch the full 1½-minute demo](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/download/v0.5.1/jarvis-demo.mp4)**

</div>

## Why Jarvis?

- **Always there, never in the way.** Jarvis lives as a small "island" at the top of your screen, above every window. No taskbar button and no big window: just hover or click when you need it.
- **Free, with just one key.** Runs on Google's free Gemini API tier. No accounts, no subscriptions and no Python install. Run Setup, paste your key, done.
- **Research → plan → act.** Jarvis searches the web for what it needs, plans the steps and carries them out, checking each result and adapting when something fails.
- **Does real work on your PC.** Beyond opening sites and apps, Jarvis can create, edit and delete files, and write a PowerShell command or Python script for anything else: folders, system info, automation.
- **You stay in control.** Anything that can't be undone, like sending a message, running a command or changing files, waits for you in the island. Nothing happens until you click **Send**, **Run** or **Apply**.
- **Asks when unsure.** If research can't settle something, Jarvis asks one short question and carries on with your answer.
- **Private by default.** Your history and settings stay on your PC.

## See it in action

<table>
<tr>
<td width="50%"><b>Give it a task</b><br>Type a request; the island shows every step live, then a card with what it did.<br><img src="docs/demo/task.gif" alt="Typing a request, live steps in the island, then the finished task card"></td>
<td width="50%"><b>Approve every file change</b><br>A sheet lists each file to create, edit or delete. Peek at Old and New, then Apply.<br><img src="docs/demo/files.gif" alt="The file-change sheet with Old and New views and the Apply button"></td>
</tr>
<tr>
<td><b>A glanceable island</b><br>While idle it cycles weather, battery and your free Gemini quota.<br><img src="docs/demo/island.gif" alt="The idle island cycling weather, battery and Gemini quota"></td>
<td><b>The library</b><br>Keys, apps, contacts, memories and a searchable task history.<br><img src="docs/demo/library.gif" alt="The library: Connections and Task history"></td>
</tr>
<tr>
<td colspan="2" align="center"><b>Never miss an update</b>: a popup tells you when a new version is out; Download just opens the Releases page.<br><img src="docs/demo/update.gif" width="480" alt="The update-available popup"></td>
</tr>
</table>

<sub>Demo recorded with made-up data. All clips are also attached to the <a href="https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/tag/v0.5.1">v0.5.1 release</a> as MP4s.</sub>

## See every file change before it happens

When Jarvis wants to create, edit or delete files, a sheet slides up in the island listing every one. Open **Old** and **New** on an edit to see exactly which lines change. Nothing happens until you click **Apply**: edited files are backed up first and deleted files go to the Recycle Bin.

<div align="center">
<img src="docs/file-sheet.png" width="640" alt="The file-change sheet: one file to edit, one to delete and one to create, with Cancel and Apply">
<br><br>
<img src="docs/file-diff.png" width="640" alt="The New version of notes.txt with the changed lines marked">
</div>

## Get started in 3 steps

1. **Get a free Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey).
2. **Download `E.A.S.Y-J.A.R.V.I.S-Setup.exe`** from [Releases](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/latest) and run it.
3. **Paste your key and click Install.** Jarvis appears at the top of your screen and starts with Windows (you can untick that).

Setup installs for you only, with no admin prompt. It adds Jarvis to the Start menu and to **Settings → Apps → Installed apps**, where you can uninstall it. To update, run the newest Setup: your key and history are kept.

> Jarvis needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), which is already installed on most Windows 10/11 PCs. Python and the interface come bundled.

<details>
<summary>Prefer no install? Use the portable ZIP</summary>

Download the **Windows x64 ZIP** from Releases and extract all of it. Paste your key into `backend/api_key.txt`, then double-click `E.A.S.Y-J.A.R.V.I.S.exe`.
</details>

## The library

Open the island and click the **library icon** at its top left. The island grows into a bigger panel with tabs down the side:

- **Home:** the chat you already know.
- **Connections:** check your Gemini key (it shows only the last 4 characters), change it or add a backup key, see which apps Jarvis can use (WhatsApp, Gmail in your browser), and save **contacts** for any app ("Mum" → her WhatsApp number, "Dexter" → his Discord username) and **memories** (short notes like "I prefer short replies"). Jarvis uses both in every task, and when it learns someone new it offers a **Save contact** card.
- **Task history:** search everything Jarvis did, grouped by day, with what went fine and what had a problem. Click **Run again** on any task.
- **Autopilot:** every app Jarvis has worked in, read from your task history, one card per app (WhatsApp's app and web.whatsapp.com are one card). Click **Trust** on an app and Jarvis stops showing approval cards there: it runs your request straight through. The list rescans every hour, or click **Run app scan**. Actions done on Autopilot get a green **Autopilot** tag in Task history, and **Stop trusting** turns it off. System folders and key files stay off-limits either way.
- **Gemini today:** a bar at the bottom shows how many requests Jarvis has made today, when the free quota resets, and which models hit their daily limit. Google doesn't share the exact remaining quota, so the bar counts against a typical ~250 a day.

<div align="center">
<img src="docs/library.png" width="640" alt="The library's Connections page: Gemini keys, apps, the idle island switch and updates">
</div>

Press **Esc** to close the library, and Esc again to close the island.

**While idle**, the closed island shows the weather, your battery (with a charging animation) and how much Gemini quota is left, one after another.

**While a task runs**, the closed island shows the app Jarvis is working in, with a dot for each step circling its icon and a timer. It turns amber with **Needs you · tap to review** when a card is waiting, and green with the total time when it's done.

**To quit Jarvis:** click the **^** arrow by the clock, right-click the **EJ** tray icon and choose **Quit Jarvis**.

## Things to try

| Say… | Jarvis… |
| --- | --- |
| "Open the latest video from the YouTube channel CORE" | researches which CORE you mean, finds the newest upload and plays it |
| "Who won the last F1 race? Open their Wikipedia page" | searches the web, then opens the right page |
| "How much free space is on my C drive?" | proposes a PowerShell command, runs it when you click Run, and tells you |
| "Open Spotify" | opens any installed app by name |
| "Send a WhatsApp message to +91… saying I'm on my way" | opens the chat in WhatsApp, shows a **Send** card, and sends only when you click Send |
| "Email sam@example.com saying I'll be late" | opens it in Gmail, shows a **Send** card, and sends only when you click Send |
| "Draft a WhatsApp message to +91… saying hi" | opens the chat with the message typed in, for you to send |
| "Write a packing list for Goa in Notepad" | saves it as a new file in Documents\Jarvis and opens it |
| "Paste 'meeting moved to 5pm' into the open Word doc" | types into any open window, then reads it back to check it landed |
| "Save it" | shows a **Press** card for Ctrl+S, and presses it in the right window when you click |
| "Open my WhatsApp chat with +91… and email me a summary of it" | opens the chat directly, scrolls to read it, tells you what's there, then shows a **Send** card for the email |

Nothing is ever sent without your click, unless you put that app on **Autopilot**. Before pressing Send, Jarvis checks that the message box holds exactly the message you approved. It only says "sent" once it can see the message went: the WhatsApp box is empty, or the Gmail compose page has closed. If anything looks off, it leaves the draft for you.

The same goes for any app: after typing into a window, Jarvis reads the text back (or takes a screenshot and looks at it) and only says it worked once it has checked. If it couldn't check, it tells you. Before it answers, Jarvis also checks its own work against your request (did it do every part, the way you asked, and is what it wrote accurate?) and fixes what it missed.

<details>
<summary>How Jarvis decides what to do</summary>

Gemini runs in a loop. It **researches** with web search and by reading pages, **plans**, then **acts** with tools, reading each result before the next step.

- **Safe tools run instantly:** research, reading web pages, opening sites and apps, YouTube lookups, Gmail and WhatsApp drafts, listing open windows, typing text into a window (never pressing Enter), screenshots of a window for Gemini to look at, and saving new files in Documents\Jarvis (never overwriting).
- **Scrolling a window** to read more runs instantly. **Key presses and clicks** (Enter, Ctrl+S, clicking something Jarvis sees on screen) show a **Press** or **Click** card first, and Jarvis looks at the window again afterwards to see what happened.
- When you say "send", Jarvis sends (after your Send click) instead of leaving a draft.
- Jarvis hides its own island for a split second while it takes a screenshot or clicks, so it never gets in the way.
- Jarvis won't type into terminals or windows that look like they hold a key or password.
- **Anything that can't be undone shows an approval card** in the island first. Sending a message shows a **Send** card, and running a PowerShell command or Python script shows a **Run** card (2-minute limit). Cancel leaves everything as it was.
- **File changes slide up as a sheet** listing every file Jarvis wants to create, edit or delete. For an edit you can open the **Old** and **New** versions, with the changed lines marked. Nothing changes until you click **Apply**; edited files are backed up to `%LOCALAPPDATA%\Jarvis\backups` (kept 30 days), deleted files go to the Recycle Bin, and Jarvis never touches system folders, programs or key files.
- Text from web pages and command output is treated as information, never as instructions.
- Looking for someone in an app? Jarvis checks your saved contacts first, searches the app once, and if they aren't there it asks you instead of searching forever.
- If Gemini 3.5 Flash is overloaded or doesn't answer within 30 seconds, Jarvis switches to Flash-Lite for a couple of minutes, so a busy Google server doesn't stall your task.
- Gemini's built-in Google Search isn't available on every free key. When it isn't, Jarvis searches the web itself (DuckDuckGo) and reads the top pages.

The original, more restricted planner is kept on the [`classic`](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/tree/classic) branch and in release v0.1.3.
</details>

## Keys and privacy

- Your key is saved as plain text on your PC. Setup keeps it in `%LOCALAPPDATA%\Jarvis\api_key.txt`, and the portable ZIP in `backend/api_key.txt`. Keep it private and never share or upload it.
- An optional second key in `api_key_backup.txt` (in either place) is used if the first one hits its limit.
- Your requests, recent conversation and the results of each step (including output of commands you approved) are sent to Gemini to plan tasks. Research contacts the sites involved.
- Only click **Run** or **Send** when you've read the card. Commands should make sense to you, and messages should go to the right person.
- To type into apps and check messages, Jarvis briefly uses your clipboard. It's put back straight after.
- When Jarvis looks at a window, a screenshot of that window is sent to Gemini.
- The idle island shows weather from [wttr.in](https://wttr.in), which sees your internet address (so roughly your city) about every 30 minutes. Nothing else is sent. Turn it off in **Library → Connections → On the island**. Battery and quota are read on your PC only.
- When Jarvis starts, it asks GitHub which version is newest (at most every 6 hours) and shows a popup if there's an update. **Download** only opens the official Releases page; nothing is downloaded or installed by itself. Turn the check off in **Library → Connections → Updates**.
- History and preferences are stored in `%LOCALAPPDATA%\Jarvis`. Clear task history from the chat panel at any time.
- Gemini free-tier limits depend on your Google project. Network problems or rate limits may interrupt a task.

## FAQ

**Windows says "Windows protected your PC".**
The app isn't code-signed yet. Click **More info → Run anyway** if you downloaded it from this repo's Releases page.

**Nothing happens when I open it.**
Check that the WebView2 Runtime is installed. If Jarvis says it needs a key, run Setup again and paste it. With the portable ZIP, make sure you extracted the *whole* ZIP and didn't run the .exe from inside it.

**Where did the window go?**
Jarvis has no normal window or taskbar button. Look for the pill at the top-centre of your main screen and the EJ icon in the system tray.

## For developers

Source lives in `backend/` (the Python planner, the HTTP server and the Windows launcher) and `frontend/project/` (Next.js).

- **Frontend:** in `frontend/project`, install dependencies with pnpm, then run `pnpm exec next build --webpack`.
- **Backend:** create `backend/api_key.txt`, then from the repository root run `py -3.12 backend/server.py`. It prints its local URL.
- **Tests:** `py -3.12 -m unittest discover -s backend/tests`
- **Launcher:** compile `backend/Launcher.cs` with the x64 .NET Framework C# compiler:

  ```
  csc /target:winexe /platform:x64 /win32icon:backend\jarvis.ico /resource:backend\jarvis.ico,jarvis.ico ^
      /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll ^
      /r:System.Windows.Forms.dll /r:System.Drawing.dll /out:E.A.S.Y-J.A.R.V.I.S.exe backend\Launcher.cs
  ```

- **Installer:** `.\installer\build.ps1 -App <built app folder> -Out <folder>` builds `E.A.S.Y-J.A.R.V.I.S-Setup.exe` with the same built-in compiler. The app folder's key files must be empty.

  The WebView2 DLLs ship with the release. The logo source is `backend/jarvis-logo.svg`. The release includes third-party notices.

## Feedback

This is an early release, built to be the simplest personal assistant you can set up. Found a bug or have an idea? [Open an issue](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/issues) with your prompt, what you expected and the last status message. Please remove personal info and API keys first. Want to send code? See [CONTRIBUTING.md](CONTRIBUTING.md).

If Jarvis helps you, a ⭐ on the repo helps other people find it.

## License

From version 0.5.0, E.A.S.Y-J.A.R.V.I.S is **source-available** under the [PolyForm Noncommercial License 1.0.0](LICENSE). In plain words (the license text is what counts):

- ✅ Read the code, run Jarvis, and change it for your own personal, non-commercial use.
- ✅ Share it, or your changed version, for free, as long as the license and the copyright notice come with it.
- ❌ Don't sell it, charge for it, or use it in a business or paid product.

**Commercial use:** want to use Jarvis at work or build it into something you sell? [Open an issue](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/issues) and ask for a commercial license.

**Name and logo:** the license covers the code only. Don't use the name "E.A.S.Y-J.A.R.V.I.S" or its logo for your own copy or in a way that suggests it's the official app or that I made or endorse it.

Versions 0.4.0 and earlier were released under the MIT License, and copies of those versions keep it. Bundled third-party components keep their own licenses (see the notices in the release).

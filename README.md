<div align="center">

<img src="docs/logo.png" width="112" alt="E.A.S.Y-J.A.R.V.I.S logo">

# E.A.S.Y-J.A.R.V.I.S

**A tiny personal assistant that floats at the top of your Windows screen.**
Type what you want in plain English. Jarvis plans it and gets it done.
All you need is a free Gemini API key.

[![Download for Windows](https://img.shields.io/github/v/release/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S?label=Download%20for%20Windows&style=for-the-badge&color=2b7cf0)](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/latest)

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0b1120?style=flat-square&logo=windows)
![Gemini](https://img.shields.io/badge/Powered%20by-Gemini-0b1120?style=flat-square&logo=googlegemini)
![No install](https://img.shields.io/badge/Setup-unzip%20%26%20run-0b1120?style=flat-square)

<img src="docs/island.png" width="520" alt="Jarvis island floating at the top of the screen">

</div>

## Why Jarvis?

- **Always there, never in the way.** Jarvis lives as a small "island" at the top of your screen, above every window. No taskbar button and no big window: just hover or click when you need it.
- **Just one key.** No accounts, no subscriptions and no Python install. Unzip, paste your Gemini key, double-click.
- **Plain language.** "Open the YouTube channel named CORE" or "Draft a WhatsApp message to Mom". Jarvis works out the steps.
- **Asks when unsure.** If something is missing, Jarvis asks a follow-up question and carries on with your answer.
- **Private by default.** Your history and settings stay on your PC.

<div align="center">
<img src="docs/island-open.png" width="520" alt="Jarvis panel open with a request typed in">
</div>

## Get started in 3 steps

1. **Download** the latest **Windows x64 ZIP** from [Releases](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/releases/latest) and extract the whole ZIP to a folder you can write to.
2. **Get a free Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey). Paste just the key into `backend/api_key.txt` and save it.
3. **Double-click `E.A.S.Y-J.A.R.V.I.S.exe`.** Jarvis appears at the top of your screen.

> Jarvis needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), which is already installed on most Windows 10/11 PCs. Python and the interface come bundled.

**To quit Jarvis:** click the **^** arrow by the clock, right-click the **EJ** tray icon and choose **Quit Jarvis**.

## Things to try

| Say… | Jarvis… |
| --- | --- |
| "Open YouTube" | opens the site |
| "Open the YouTube channel named CORE" | finds and opens the channel |
| "Find the latest upload from a creator" | asks which creator, then finds the video |
| "Draft a WhatsApp message" | prepares a draft for you to review and send |
| "Search Google for…" | runs the search |
| "Who invented the telephone?" | looks it up in a public encyclopedia |

It can also write Gmail drafts and send messages through a Discord bot you set up. Jarvis never sends a WhatsApp or Gmail message for you: you always review and send it yourself.

## Keys and privacy

- Your API key files are plain text on your PC. Keep them private and never share or upload them.
- An optional second key in `backend/api_key_backup.txt` is used if the first one hits its limit.
- Your requests, relevant task history and saved context are sent to Gemini to plan tasks. Lookups contact the sites involved.
- History and preferences are stored in `%LOCALAPPDATA%\Jarvis`. Clear task history from the chat panel at any time.
- Gemini free-tier limits depend on your Google project. Network problems or rate limits may interrupt a task.

## FAQ

**Windows says "Windows protected your PC".**
The app isn't code-signed yet. Click **More info → Run anyway** if you downloaded it from this repo's Releases page.

**Nothing happens when I open it.**
Check that `backend/api_key.txt` contains your key and that the WebView2 Runtime is installed. Make sure you extracted the *whole* ZIP and didn't run the .exe from inside it.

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

  The WebView2 DLLs ship with the release. The logo source is `backend/jarvis-logo.svg`. The release includes third-party notices.

## Feedback

This is an early release, built to be the simplest personal assistant you can set up. Found a bug or have an idea? [Open an issue](https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S/issues) with your prompt, what you expected and the last status message. Please remove personal info and API keys first.

If Jarvis helps you, a ⭐ on the repo helps other people find it.

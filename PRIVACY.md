# urPal privacy policy

_Last updated: 2 January 2027_

urPal is a free, open-source assistant for Windows. It runs on your PC with your own Google Gemini API key. **urPal has no servers and no accounts, and it collects no analytics or telemetry.** The maker of urPal never receives your data.

## What stays on your PC

These are kept in `%LOCALAPPDATA%\Jarvis` on your PC and are never uploaded by urPal:

- Your Gemini API key (and an optional backup key)
- Your task history: what you asked, the answer, what urPal did (without the words of messages, passwords and keys) and what its **Undo** would put back. Also your saved contacts, memories and settings
- The task log, a record of what you asked in words, every step, every choice you made on an approval card and the titles of the windows that were open. Your voice itself is never saved to a file. Text meant for password fields is never written to it.
- What your PC plays, like a video or music, while Fast urPal's voice mode is on. urPal gets it straight from Windows, only to take it out of what the microphone hears, so a video's words aren't taken for yours. It stays in memory for 16 seconds at most and is never saved or sent. A faint rest of it can be left in the pieces of sound with your voice.
- What your microphone hears while urPal waits for "Hey Pal". It's off until you turn it on, and your microphone then stays on. Cohere Transcribe writes down only how somebody begins to speak, on your PC, and it's forgotten within seconds: not saved, not logged and not sent. Once "Hey Pal" was heard, voice mode starts, and Gemini gets what you said with it.
- What you say, for the optional listener Cohere Transcribe: it writes your words down on your PC, and your voice isn't sent to Cohere. Gemini still hears you too, as the table below says.
- Backups of files urPal changed, kept for 30 days so you can undo the changes

Uninstalling urPal and deleting that folder removes everything.

## What is sent, and to whom

urPal only contacts outside services to do what you asked, or for the optional features below:

| Service | What is sent | When |
|---|---|---|
| **Google Gemini API** (with your own key) | Your request, the recent conversation with the steps that urPal did for your last requests (in which windows, with which files and what it typed there, but not the words of messages, and no passwords or keys), and the result of each step (what you type goes only when you press Enter; urPal just connects while you type), including the output of commands you approved. When urPal looks at a window, a screenshot of **that window** is sent, with the names of its buttons and boxes, what the boxes hold (never a password) and the words on its page. For a request you type, Fast urPal also tells Gemini which windows are open: title, app and place on the screen, for up to 14 of them, and the folder that a folder window shows. For a longer request, and for a game or board it plays, it also sends pictures and words of up to 5 windows in view, and the words of up to 10 windows behind them that share a title or have a word of your request in theirs. When the window you name, typed or spoken, has the same title as others, a small picture and the words of each are sent so that they can be told apart. The check at the end of such a request gets the pictures of the windows it worked in and of those in view. Windows with "password", "API key" or ".env" in their title are left out of all this. With **Share less with Gemini** turned on, only the windows your request is about are shared: not which others are open, and no pictures or words of those. Their names still go along when your request is about several windows, like closing all but one. In voice mode, the pieces of sound in which somebody speaks are sent too, sometimes to a second Gemini model that writes the words down. When Fast urPal has saved files in a task, it checks its work at the end: your request, the steps, a picture of the window or of a picture it saved or drew (also when that drawing is behind another window), the titles of the other windows it worked in, and the names and the start of the text of the files in the folder it saved to are sent. Right in Documents, on the desktop or in another folder of Windows' own, it's only the files the task made, changed or named. | Every task |
| **Websites you research or open** | Normal web requests, like any browser | When a task looks something up |
| **DuckDuckGo** | Search words only. Fast urPal tries to leave out names that are yours, like your app or channel | When Fast urPal can't find an answer on the pages it opened, or when your Gemini key can't search the web itself |
| **GitHub** | A check for the newest urPal version | When urPal starts, and at most every 6 hours |
| **Hugging Face and GitHub** | A normal download request for the optional listener, Cohere Transcribe. Nothing you say or do | Only when you press **Download** |
| **Discord** | The message and the person you chose | Only if you set up the optional Discord bot and approve each message |

Google handles what is sent to Gemini under [Google's terms for the Gemini API](https://ai.google.dev/gemini-api/terms) and [Google's privacy policy](https://policies.google.com/privacy). On the free tier, Google may use what is sent to improve its products.

## Your control

- Anything that sends a message, runs a command or changes a file is shown to you first and waits for your yes (a click, or in voice mode a spoken yes, which you can turn off; paying and deleting always need the click). Only what you trusted yourself, like a folder with **and trust this folder** on a card, runs without asking.
- **Share less with Gemini**, in urPal's window under Privacy, keeps your other open windows out of what is sent.
- **Forget everything**, in the same place, deletes your task history, the conversation, what urPal remembers and the task log. Saved contacts, trusted folders, settings and your key stay, and so do the backups of files until their 30 days are over.
- urPal never reads or types into key, password or sign-in files, or password fields.
- To type into apps, urPal briefly uses your clipboard and puts its contents back right after.

## Children

urPal is not directed at children under 13.

## Changes and contact

Changes to this policy are published in this file, and you can see its history on GitHub. Questions: open an issue at https://github.com/Sh1fuIs/urPal/issues. To report a security problem privately, see [SECURITY.md](SECURITY.md).

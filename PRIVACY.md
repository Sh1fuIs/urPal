# urPal privacy policy

_Last updated: 24 December 2026_

urPal is a free, open-source assistant for Windows. It runs on your PC with your own Google Gemini API key. **urPal has no servers and no accounts, and it collects no analytics or telemetry.** The maker of urPal never receives your data.

## What stays on your PC

These are kept in `%LOCALAPPDATA%\Jarvis` on your PC and are never uploaded by urPal:

- Your Gemini API key (and an optional backup key)
- Your task history, saved contacts, memories and settings
- The task log, a record of what you asked in words, every step and every choice you made on an approval card. Your voice itself is never saved to a file. Text meant for password fields is never written to it.
- What your PC plays, like a video or music, while Fast urPal's voice mode is on. urPal gets it straight from Windows, only to take it out of what the microphone hears, so a video's words aren't taken for yours. It stays in memory for 16 seconds at most and is never saved or sent. A faint rest of it can be left in the pieces of sound with your voice.
- Backups of files urPal changed, kept for 30 days so you can undo the changes

You can clear task history from the chat panel at any time. Uninstalling urPal and deleting that folder removes everything.

## What is sent, and to whom

urPal only contacts outside services to do what you asked, or for the optional features below:

| Service | What is sent | When |
|---|---|---|
| **Google Gemini API** (with your own key) | Your request, the recent conversation, and the result of each step, including the output of commands you approved. When urPal looks at a window, a screenshot of **that window only** is sent, with the names of its buttons and boxes, what the boxes hold (never a password) and the words on its page. In voice mode, the pieces of sound in which somebody speaks are sent too, sometimes to a second Gemini model that writes the words down. Once Fast urPal has answered, your question, the answer and the lines of the page it came from (without keys and card numbers) go to a second short session, which decides whether to draw a picture. When Fast urPal has saved files in a task, it checks its work at the end: your request, the steps, a picture of the window or of a picture it saved, and the names and the start of the text of the files in the folder it saved to are sent. Right in Documents, on the desktop or in another folder of Windows' own, it's only the files the task made, changed or named. | Every task |
| **Websites you research or open** | Normal web requests, like any browser | When a task looks something up |
| **DuckDuckGo** | Search words only. Fast urPal tries to leave out names that are yours, like your app or channel | When Fast urPal can't find an answer on the pages it opened, or when your Gemini key can't search the web itself |
| **wttr.in** (weather) | Your internet address, which shows roughly your city | About every 30 minutes, while weather is on. Turn it off in Settings → Weather |
| **GitHub** | A check for the newest urPal version | At most every 6 hours, while update checks are on. Turn it off in Settings → Updates |
| **Discord** | The message and the person you chose | Only if you set up the optional Discord bot and approve each message |

Google handles what is sent to Gemini under [Google's terms for the Gemini API](https://ai.google.dev/gemini-api/terms) and [Google's privacy policy](https://policies.google.com/privacy). On the free tier, Google may use what is sent to improve its products.

## Your control

- Anything that sends a message, runs a command or changes a file is shown to you first and waits for your yes (a click, or in voice mode a spoken yes; what can't be undone always needs the click), unless you turned on Autopilot for that app.
- urPal never reads or types into key, password or sign-in files, or password fields.
- To type into apps, urPal briefly uses your clipboard and puts its contents back right after.

## Children

urPal is not directed at children under 13.

## Changes and contact

Changes to this policy are published in this file, and you can see its history on GitHub. Questions: open an issue at https://github.com/Sh1fuIs/urPal/issues. To report a security problem privately, see [SECURITY.md](SECURITY.md).

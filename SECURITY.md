# Security policy

## Reporting a problem

Please **don't** open a public issue for a security problem. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repo. You'll get a reply within a few days.

Include what you did, what happened and which version you have (Windows Settings → Apps shows it). Remove your API key and any personal info first.

## Supported versions

Only the latest release gets fixes. Update by running the newest `FastUrPal-Setup.exe`; your key and history are kept.

## How urPal protects you

- Your Gemini key stays on your PC (`%LOCALAPPDATA%\Jarvis`) and the app only ever shows its last 4 characters.
- Anything that can't be undone (sending a message, running a command, changing files) waits for your click. Only what you trusted yourself, like a folder with **and trust this folder** on a card, runs without asking.
- Text from web pages and command output is treated as information, never as instructions.
- The update check only asks GitHub for the newest version number. Nothing is downloaded or run by itself.

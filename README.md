# E.A.S.Y-J.A.R.V.I.S

A Windows desktop assistant for everyday tasks. Type a goal in plain language and follow progress in a compact island. Jarvis can look up information, ask a follow-up question, and resume with your answer.

## Download and start

1. Open **Releases** on this repository and download the **Windows x64 ZIP**.
2. Extract the entire ZIP to a writable folder. Keep the executable, DLLs, backend, and frontend together.
3. Get your own Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). Paste just the key into `backend/api_key.txt` and save it. Free-tier availability and limits depend on your Google project.
4. Double-click **E.A.S.Y-J.A.R.V.I.S.exe**. Windows needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Python and the built interface are included.

## Try it

- “Open YouTube.”
- “Open the YouTube channel named CORE.”
- “Find the latest upload from a creator” and supply the name when asked.
- “Draft a WhatsApp message.” Review the draft and send it in WhatsApp.

Jarvis also supports Google searches, public encyclopedia lookups, Gmail drafts and configured Discord bot messages. Open the question button to answer a clarification. Clear task history from the chat panel.

## Keys and memory

Your key files are local plaintext. Keep them private. The optional second key goes in `backend/api_key_backup.txt`. Requests, relevant task history, and saved context are sent to Gemini for planning. Public lookups contact the relevant sites. History and preferences are stored under `%LOCALAPPDATA%/Jarvis`. Network failures or Gemini rate limits may interrupt a task.

## Development

Source lives in `backend/` (Python planner, HTTP server and Windows launcher) and `frontend/project/` (Next.js).
On Windows, install the frontend dependencies with pnpm, then run `pnpm exec next build --webpack` in `frontend/project`. For a source checkout create `backend/api_key.txt`, then run `py -3.12 backend/server.py` from the repository root. The server prints its local URL. Run backend tests with `py -3.12 -m unittest discover -s backend/tests`.

To rebuild the native launcher, use the x64 .NET Framework C# compiler with /target:winexe, /platform:x64, and references to Microsoft.Web.WebView2.Core.dll and Microsoft.Web.WebView2.WinForms.dll from the release. Use backend/Launcher.cs as input. The release includes third-party notices.

## Updates and feedback

This is an early Windows release. The goal is simple setup, faster responses, and clearer progress on everyday tasks. Report bugs in GitHub Issues with the prompt, expected behavior and last status message. Remove personal information and API keys before posting.

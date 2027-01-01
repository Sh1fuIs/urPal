# Building urPal

Source lives in `backend/` (the Python part: Gemini Live, clicks, typing, the local HTTP server; and the Windows launcher in C#), `frontend/project/` (the island, Next.js), `extension/` (urPal for Chrome, Manifest V3; it talks to `backend/chrome_bridge.py` on `127.0.0.1:47613`) and `installer/`.

- **Island:** in `frontend/project`, install with pnpm, then `pnpm exec next build --webpack`. The page is in `out/`.
- **Backend:** create `backend/api_key.txt`, then from the repo root run `py -3.12 backend/server.py`. It prints its local URL.
- **Echo filter:** `py -3.12 -m pip install numpy --target backend/lib`. Run from its source without it, urPal uses Windows' own echo filter, and the filter's tests are skipped. Reading a drawn board, finding the way through it, typing into drawn boxes and seeing which tab is chosen need numpy too, and are off without it.
- **Tests:** `py -3.12 -m unittest discover -s backend/tests`
- **Launcher:** compile it with the x64 .NET Framework C# compiler built into Windows:

  ```
  csc /target:winexe /platform:x64 /optimize+ /win32icon:backend\urpal.ico /resource:backend\urpal.ico,urpal.ico ^
      /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll ^
      /r:System.Windows.Forms.dll /r:System.Drawing.dll /out:"Fast urPal.exe" ^
      backend\Launcher.cs backend\MainWindow.cs backend\Buddy.cs backend\Shifter.cs backend\Tag.cs backend\Receipt.cs backend\ApprovalKeys.cs
  ```

- **Installer:** `.\installer\build.ps1 -App <built app folder> -Out <folder>` builds `FastUrPal-Setup.exe` with the same compiler. The app folder's key files must be empty, and `backend\version.txt` must say the same version as `installer\Installer.cs`.

The WebView2 DLLs ship with the release, which also includes third-party notices.

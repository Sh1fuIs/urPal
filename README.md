<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/urpal-kyoto.png">
    <img src="docs/media/urpal-kyoto.webp" width="100%" alt="Fast urPal — Pal watches a bullet train pass through the hills at sunset.">
  </picture>
</p>

<h1 align="center">Best alternative to OpenAI Skydive</h1>

<p align="center">
  Tell <strong>Fast urPal</strong> what you need. Watch it work across your Windows apps.<br>
  Open source. Powered by Gemini Live with your own <strong>free Gemini API key</strong>.
</p>

<p align="center">
  <a href="https://youtu.be/7kJHMbU-9XE"><img width="220" alt="Watch the 35-second demo, made of real recordings" src="docs/media/urpal-play.png"></a>&nbsp;&nbsp;
  <a href="https://github.com/Sh1fuIs/urPal/releases/latest"><img width="205" alt="Download Fast urPal for Windows" src="docs/media/urpal-download.png"></a>
</p>

<p align="center">
  ⭐ Like Fast urPal? <a href="https://github.com/Sh1fuIs/urPal"><strong>Give it a star</strong></a> — it helps more people discover it.
</p>

<p align="center">
  <sub><strong>Latest:</strong> <a href="https://github.com/Sh1fuIs/urPal/releases/latest">Fast urPal 0.6.0 for Windows</a></sub>
</p>

https://github.com/user-attachments/assets/3c60e1c8-48b6-4b57-92c8-3f373ab105af

<div align="center">


<sub><i>Real recordings of Fast urPal 0.4.1. Paint runs at 12× speed. Windows hides the pointer and the answer bubble from screen recordings, so they are drawn back in at the same spots with the app's own code. The chat is a demo page, the web pages are from Wikipedia (CC BY-SA 4.0).</i></sub>

</div>

<br>

| | |
|---|---|
| **$0** | Your own free Gemini key. No subscription, no account with us. |
| **Hands off** | Buttons are pressed for you, so your mouse stays yours. |
| **You decide** | Sending, posting, buying and deleting always wait for your click. |

## Two agents, one PC

Ask Fast urPal to compare the same headphones on Amazon India and Flipkart. Each agent gets a browser window and a cursor. **What if you change your mind halfway through?**

[![Say “Actually, check Croma instead of Flipkart.” Orange keeps checking Amazon India while Pink switches to Croma.](docs/two-agents/switch.png)](docs/two-agents/README.md)

In voice mode, say **“Check Croma instead of Flipkart.”** Pink switches. Orange keeps looking on Amazon. You get one answer and both pages stay open so you can check the result.

[**Try it with headphones, Kyoto tickets or GitHub releases →**](docs/two-agents/README.md) · [Download for Windows](https://github.com/Sh1fuIs/urPal/releases/latest)

<sub>Available for web tasks that can run side by side. Each agent uses one Gemini Live session and counts toward your quota.</sub>

## What it does

- ⚡ **Live, not turn-by-turn.** It watches the window it's working in and acts as it goes, instead of stopping to take a screenshot and think after every step.
- 🎯 **Clicks by name, not by guessing.** Windows tells it what each button is called, what type it is and exactly where it sits. [See how](#how-it-clicks-fast-and-hits-the-right-button).
- 👀 **Reads the screen when Windows can't help.** Some apps and games tell Windows nothing about their buttons. There urPal finds the words, buttons and icons on the screen itself.
- ✅ **Checks its own work.** After a longer task it looks again before it says "Done": every part of what you asked, against what's really there. What's wrong gets fixed first. [See how](#how-it-checks-its-work).
- 🖱 **Leaves your mouse alone.** You can keep working while it does the task.
- ✋ **You approve sends.** Sending, posting, buying or deleting stops on a card that shows the exact words. You decide, every time.
- 🎙 **Voice or keyboard.** Say a task or type it. Voice mode keeps listening, task after task, until you turn it off.
- ✏️ **It draws the answer.** When a picture says it better than words, a paper plane draws it under the island: steps, a comparison, a timeline, how something works. It decides by itself, and the answer never waits for it.
- 🔒 **Private by design.** Only the window it works in is shared, and only during a task. Your key, your PC.
- 🐟 **A tiny koi pond.** A small orb with Pal's eyes at the top of your screen. Talk to it and it opens into moving water, with your words and its steps on it. Four looks, behind the three dots.
- 🌊 **Never in the way.** When urPal has to click something under the pond, it dives away and comes up somewhere else.

## See it work

<table>
<tr>
<td width="50%"><img src="docs/media/fast-island.png" alt="The Fast urPal island: one line to type in, three dots, the mic, the four looks and Report, on koi water"><br><sub>The island: hover it and ask.</sub></td>
<td width="50%"><img src="docs/media/fast-voice.png" alt="Voice mode: koi swim round the request and the step urPal is on"><br><sub>Voice mode: just say the task.</sub></td>
</tr>
<tr>
<td><img src="docs/media/fast-maps.png" alt="Fast urPal adding stops on a map"><br><sub>Adding stops on a map.</sub></td>
<td><img src="docs/media/fast-send-waits.png" alt="A card asking before a message is sent"><br><sub>Sending waits for you: "You decide whether to send."</sub></td>
</tr>
</table>

<sub>The top two are the real island in 0.2.0. The bottom two are stills from the <a href="https://github.com/user-attachments/assets/e4834b9b-f71c-4d54-a213-03af6b39a838">concept animation</a>.</sub>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/fast-dive.png">
  <img src="docs/media/fast-dive.webp" width="100%" alt="The koi pond covers a search box, dives away with a splash and comes up at the side while the words are typed">
</picture>

<sub>In the way of a click? It dives. (The real animation, over a drawn page.)</sub>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/fast-draws.png">
  <img src="docs/media/fast-draws.webp" width="100%" alt="How does a letter get to my grandma? Under the island a paper plane draws a mailbox, a truck, an airplane and a postman, with arrows and words">
</picture>

<sub>"How does a letter get to my grandma?" The answer comes first, then the drawing. (The real card, with what Gemini picked in a test.)</sub>

## How it clicks fast and hits the right button

Many screen agents look at a picture, guess where a button is, and move your mouse there. **Fast urPal asks Windows first.** Windows already knows the buttons in most apps: their names, their types and their exact places. It's the same information screen readers use.

<table>
<tr>
<td width="25%" align="center" valign="top">🪟<br><strong>1. Ask Windows</strong><br><sub>It gets a list of what's on screen: names, types, exact places.</sub></td>
<td width="25%" align="center" valign="top">🧠<br><strong>2. Pick by name</strong><br><sub>Gemini says "Calls". It doesn't have to guess a spot in a picture.</sub></td>
<td width="25%" align="center" valign="top">👆<br><strong>3. Press it right</strong><br><sub>Each type of button gets its own kind of press, mostly without your mouse.</sub></td>
<td width="25%" align="center" valign="top">✅<br><strong>4. Check it worked</strong><br><sub>If nothing changed on screen, it looks again before it tries another way.</sub></td>
</tr>
</table>

**The right press for each thing**

| What Windows says it is | What Fast urPal does |
|---|---|
| Button or link | Presses it directly. Your mouse doesn't move. |
| On/off button, like WhatsApp's Calls and Chats | Uses the on/off press. A normal press does nothing there, even though Windows says it worked. |
| A row that's already highlighted | Uses a real click, because highlighting it again would do nothing. |
| Send, Pay or Delete | Asks you first, and never presses twice. |
| Nothing at all, like many games | urPal reads the words, buttons and icons off the screen itself, and clicks the middle of the one it means. |
| A drawing area, like Paint's canvas | Gemini finds the spot in the picture, and urPal clicks it. |

When a real click is needed, your mouse is borrowed for a moment and put back where it was.

**What that did for speed in 0.1.6**

| | 0.1.5 | 0.1.6 |
|---|---|---|
| A click in Chrome, with the wait after it | 2.3 s | **1.15 s** |
| Our 10-click test, start to finish with Gemini | 33.9 s | **24.1 s** |
| Targets hit in that test | 10 of 10 | 10 of 10 |

<sub>One run of each on our own PC and test page. Your times depend on your PC, your internet and how fast Gemini answers.</sub>

## How it listens

You talk, and one model does everything: **Gemini 3.8 Live** hears you, sees the window and decides what to press. urPal sits in between and looks after your words.

<table>
<tr>
<td width="25%" align="center" valign="top">🎙<br><strong>1. Only you</strong><br><sub>Your PC's own sound is taken out. Keys, coughs and fans are left out too: it listens for a voice, not for loudness.</sub></td>
<td width="25%" align="center" valign="top">🧠<br><strong>2. Straight to Gemini</strong><br><sub>What you said goes to 3.8 Live at once, and it starts working from the sound.</sub></td>
<td width="25%" align="center" valign="top">👂<br><strong>3. A second pair of ears</strong><br><sub>No words came back for something you clearly said? A second model gets the same few seconds and writes them down.</sub></td>
<td width="25%" align="center" valign="top">💬<br><strong>4. It asks when unsure</strong><br><sub>"Did you say this?" Just answer yes or no.</sub></td>
</tr>
</table>

| | Model | When it listens |
|---|---|---|
| Does the work | Gemini 3.8 Live | Always |
| Second pair of ears | Gemini 3.1 Flash-Lite and 3.5 Flash-Lite, 500 free requests a day each | Only when words are missing or make no sense, for your answer on a card, and while two agents work |
| Stand-ins | Two short Live sessions, 3.1 and 3.8 | When those free requests are used up. They only count when both heard the same |

When your words arrive normally, the second pair of ears isn't asked and adds no time. Your voice is never saved to a file: the last few seconds stay in memory while voice mode is on.

## How it draws

You ask *why it rains* or *where your salary goes*. urPal answers as fast as before. Then a second, short Gemini session looks at the answer and decides whether a picture would help. If it would, a paper plane draws it.

- **You don't have to say "show me".** It's decided from the answer, in any language.
- **Ten kinds:** steps, a loop, side by side, amounts, up or down, parts, a family tree, a timeline, what two things share, and a small scene.
- **342 little drawings,** most of them drawn by people playing Google's *Quick, Draw!*. If none really fits, you get a number or just the word: a wrong drawing is worse than none.
- **Nothing waits for it.** In our tests the drawing began about 2 s after the answer. If you ask the next thing, it's dropped at once.
- **It goes away when you speak,** when you close it, or after a minute and a half.

## How it checks its work

<img src="docs/media/fast-checks.png" width="100%" alt="The same drawing request in 0.3.0 and 0.4.0: first a blue outline and a black ellipse, now a filled red rectangle and a blue ellipse">

<sub>Two real pictures from Microsoft Paint, made from the same request.</sub>

Before urPal says "Done" after a longer task, a second Gemini session that thinks gets your request, the steps, the saved files and a picture. It goes through everything you asked, one part after another.

- **Something looks wrong?** Another look decides whether it really is, so good work isn't "fixed". Then urPal puts it right and checks again.
- **Drawings are measured:** which shape, which colour, filled or not, how big. The check gets the drawing itself, not a small picture of the whole window.
- **Your own tabs, windows and files from before** are not part of it.
- **It takes about 4 seconds** (3 to 7 in our runs), and only after 10 steps or more. No answer? Then urPal looks its work over by itself.

## Safety built in

- ✋ **Asks before it acts for real.** Send, post, buy, delete, install: a card shows what's about to happen, and nothing goes until you say yes. For what can't be undone, only a click counts as yes.
- 🚫 **Skips ads and your tabs.** It never clicks ads, and it stays in the tabs and windows it opened unless you ask otherwise.
- ⏹ **Stop any time.** One tap stops it. It also stops by itself when a step keeps failing, instead of guessing.

### How it stays fast and safe

Fast urPal keeps a live view of only the one window it's working in, so it can act the moment something changes instead of waiting and re-checking. Anything that can't be undone, like sending, buying or deleting, still waits for your OK, and the view stops the moment the task ends. Your key and your history never leave your PC except to talk to Google's Gemini. When urPal can't find an answer, it sends a few search words to DuckDuckGo, and tries to leave your own names out of them.

## Why Fast urPal

| | Fast urPal | Typical cloud agents |
|---|---|---|
| Price | Free, with your own Gemini key | Paid plan |
| Source code | Open (GPL-3.0) | Closed |
| Works in | Your real Windows apps and browser | Often a remote browser |
| Your mouse | Left alone for most clicks | Often taken over |
| Finding a button | Asks Windows for its name and exact place | Often guessed from a screenshot |
| Sending and buying | Always asks you first | Varies |

## Get started

1. **[Download `FastUrPal-Setup.exe`](https://github.com/Sh1fuIs/urPal/releases/latest)** and run it. It installs just for you, no admin needed.
2. The installer asks for your free Gemini key. **Get a free key** opens Google AI Studio, and **How?** shows the 3 steps.
3. Paste it in, hover the orb at the top of your screen, and ask:<br>
   *"Plan a weekend in Kyoto in Google Maps and write it in Notepad."*

**How to quit:** right-click Pal's eyes in the taskbar, by the clock, then choose **Quit Fast urPal**.

> Free Gemini keys let Google use what's sent to improve its products. Don't use Fast urPal on windows with things you wouldn't share.

Fast urPal isn't code-signed yet. If Windows shows "Windows protected your PC", click **More info → Run anyway**.

## What's new in 0.6.0

<img src="docs/media/fast-060.png" width="100%" alt="No button list? It reads the screen. A small demo game with a number on each word, button and icon that urPal found in it">

<sub>Our own small demo game. The numbers are what urPal's reader really found in it.</sub>

**It reads the screen itself**
- **It can use apps and games that hide their buttons.** They tell Windows nothing, so urPal had to guess a spot in the picture. Now it finds the words, buttons and icons itself and clicks the middle of the right one. That takes about 0.15 s on our PC, uses Windows' own text reader and needs no download.
- **It can use a game's keys.** It presses the keys the screen names, holds them ("walk forward for two seconds") and does several moves in one go. When you press Stop or another window comes up, it lets go.
- **"Done" needs proof there.** Something new has to be on the screen, or urPal tells you that it couldn't see whether it worked.
- **It stays in the app.** How something is done there is looked up in the background, with no web page on top of it.
- **Good to know:** urPal looks about once a second, which is too slow for fast games. And some games don't allow helpers, so check their rules first.

**"I can't" is no first answer any more**
- **Fixed: "Call Omar in WhatsApp" could get "I can't make calls", with nothing tried.** Since 0.5.0 that slipped through, and the next answers repeated it. Now such an answer is sent back so that urPal tries first, in any language, typed or spoken. ([#34](https://github.com/Sh1fuIs/urPal/issues/34))
- **"It's like that already" isn't enough either.** urPal does it anyway, or tells you that it tried nothing.
- **Give it a hint.** In voice mode, say where to look after an "I can't", and it goes on with what you asked for.
- **Fixed: an app that isn't on your PC could keep urPal busy for minutes,** 18 of them in our test, and Stop didn't help. Now it looks twice and tells you.

**Less waiting**
- **"Pause it" right after a video opens is done at once.** It used to be held for 2 to 4 s.
- **"Open YouTube" is over when it's open.** Nothing else gets clicked after that.
- **An app that opens behind a web page with its name** is found at once, not after 30 s.
- **Breathe in the middle of a sentence.** The second half goes straight on. It could take 1.7 s before.

**Safer**
- **A send button that nobody can judge gets its card,** also when the internet is slow.
- **An icon without words** isn't clicked before Gemini says what it does, so that delete, send and pay can ask you.
- **Words in other windows aren't your orders.** urPal is told so with every picture it gets.
- **Say what's on the button.** On a card that only sends something, its own word counts as your yes.

**Also**
- **"Update now" works on more PCs.** Where Windows didn't know GitHub's certificate yet, it ended with an error. It also goes on after a broken download now, and says why when something fails.
- **A page you had open comes back as it was,** with what you typed in it.
- **urPal keeps looking** when an answer only says "it isn't shown here".

## What's new in 0.5.1

**Voice mode lets you finish, and starts sooner**
- **Fixed: your sentence could be cut in half.** If you began loud and went on softer, 0.5.0 took that for the end. In 26 minutes of real recordings it stopped too early five times, and with this fix not once. Please update.
- **A site opens again after you closed its window.** Asked for YouTube again, urPal could say "already open" while the window was gone. That cost 14 s in a real session.
- **Sounds in the room don't stop a task any more.** Soft talk or a video next to you is checked on the side first, and only words meant for urPal get through. In a replay of a real session, tasks were interrupted 2 times instead of 10, both times by the user's own words.
- **A slow Gemini gets time to answer.** urPal asked "go on" too early, which cut off the answer it was waiting for.

## What's new in 0.5.0

<img src="docs/media/fast-050.png" width="100%" alt="The same task on the same PC: 56 seconds with Fast urPal 0.4.2, 33 seconds with 0.5.0. One run each.">

**It gets ready while you type**
- **A typed task starts about 0.7 s sooner.** urPal connects to Gemini from your first letter. Nothing you type goes anywhere before you press Enter.
- **Pages show at once.** The first page of a new window often stayed empty until urPal opened it again (2 to 3 s). Now it's there in under 0.1 s.
- **Slow sites aren't opened twice.** urPal sees that the browser is on its way, and waits for it.
- **Two agents start 1.5 to 2.3 s sooner,** because they connect while their windows open.
- **Less waiting around the edges:** 1.2 s less after every Save, and opening a folder by its name went from 3 s to under 1 s.
- **"Tell me the top three" ends when the answer is ready.** The check at the end knows the answer now, instead of looking for it on the screen.

**It asks first, in any language**
- **Every message needs its own OK.** By voice, an OK for one message could still count for the next one. Now it's only good for the one you saw. Please update.
- **"Senden", "Löschen", "Envoyer":** buttons that send or delete ask first in any language, also when Gemini doesn't notice.
- **The right Alt key can't say yes any more.** On German, French and Polish keyboards, typing "}" and then Enter could accept a waiting card.

**It understands more languages**
- **"abre youtube", "cierra Spotify":** opening and closing work in your own words, not only in English.
- **Search boxes don't ask "Send?" any more,** on any site.
- **Windows' own Save and Open windows** are known in every language.

**Voice in a noisy room**
- **With music playing, half of the requests now go out after 0.4 to 0.5 s.** Before it was 1.4 s.
- **A shout or a song before your first words** doesn't confuse it any more.

**Your things stay yours**
- **What you copied comes back whole** after urPal pastes something: pictures, files and tables too, not only text.
- **An update never leaves you without urPal.** The new version is unpacked next to the old one, and they swap in a moment.
- **urPal gets up again by itself.** If its engine stops, it's back in about 1.4 s.

**Paint and setup**
- **All your words show.** Several lines typed into a picture were cut off. Now the box is made big enough first, and urPal looks at the picture before it says "Done".
- **A short first card** with Cancel and OK, about 3 s sooner. The setup also checks right away whether your key works.

## What's new in 0.4.2

<img src="docs/media/fast-paint.png" width="100%" alt="Two drawings urPal made in Paint: a house with a red roof, a green tree and a yellow sun, and a blue car with two black wheels on a grey road">

<sub>Two real pictures from Microsoft Paint, each made from one typed sentence.</sub>

**Better at Paint**
- **Fixed: a house could come out without its red roof.** Asked to fill the roof, urPal pressed the Fill button again instead of clicking inside the roof. Now a spot in a drawing is always clicked with the mouse.
- **Several fills in a row work.** Filling the house, the roof and the tree isn't taken for the same click three times anymore.
- **The paint bucket doesn't spill.** Before the next colour, urPal clicked the empty canvas to put the last shape down. With the bucket in use, that coloured everything. Now it only does that while a shape is still held.
- **"Done" looks at the drawing itself,** not at a small picture of the whole window, also in voice mode. A roof with only a red outline isn't red yet, so it gets filled first.
- **No slower for it.** The same 14 drawing steps took 7.9 s, before 8.4 s. If something has to be put right at the end, that took about 10 s more.

## What's new in 0.4.1

**It always asks before it sends**
- **Fixed: Send could be pressed without its card.** Before 0.4.1 that could happen when something covered the button, when urPal picked it by eye, or when it pressed it with the space bar. Now send, post, pay and delete get their card on every way to them, and in every language. Please update.
- **An old draft doesn't go out by mistake.** urPal notices words that were in the box before, and the card shows what would really be sent.
- **"I sent it" isn't taken at its word** when nothing was approved: urPal checks first.

**Voice: short words count**
- **"Pause it", "Open YouTube", "Exit full screen"** count from the first sound. When no words come back for them, the second listener writes them down. In 24 minutes of our own recordings, 47 short bits were too short for that before. 45 of them were real words.
- **Say it while urPal is busy.** What you say in the middle of a task reaches it, also when only the second listener understood it.
- **No more silence.** When nobody could understand you, urPal says so and asks you to say it again.
- **"Louder", "quieter", "mute", "next song":** the volume and media keys work, also for music in the background.

**Faster**
- **Long voice chats stay quick.** Deciding on a step had grown from 0.75 s to 1.2 s. A fresh session now takes over sooner, between two requests.
- **A right name with a wrong number is clicked at once.** It used to cost another try, about 2 s.
- **"Open Chrome" opens Chrome,** and doesn't stop at "Who's using Chrome?".
- **The two agents go on as soon as a page has loaded,** instead of waiting 0.7 to 1.1 s after each link.
- **Fewer waits for nothing:** after a step that was refused, on small new pages, and when you start to speak.

**Also**
- **"Close all tabs" closes the tabs** and leaves your other apps open.
- **YouTube's comment box** and other boxes that a page builds itself are known as text boxes.
- **"How much memory does my PC have?"** is looked up in Windows Settings, instead of "I can't".
- **Switching to an app finds browser tabs too.**

## What's new in 0.4.0

**It checks its own work**
- **Longer tasks get a second look before "Done".** What's wrong gets fixed first. [See how](#how-it-checks-its-work).
- **Our 12 long test tasks:** 0.3.0 got 4 right, now it's 11. The last one stops and asks before it deletes files.

**Long tasks**
- **Forms are filled in one go.** 7:30 PM goes in as 19:30 on a 24-hour clock, and Enter in a box doesn't send a half-filled form.
- **Paint comes out right.** urPal knows the palette's real colours and measures what it drew.
- **Files and folders:** it goes straight to a folder, knows the file endings Windows hides, and waits for a slow Save window.
- **Lists that say something is picked when it isn't,** like the units in Calculator, work now.
- **Settings are read with their labels,** so the device's name isn't mixed up with its model.
- **After two agents, the answer tells what they found,** not only "I saved it".

**Typing**
- **Fixed: typing could replace text that was already there.** Some pages and boxes say they're empty when they aren't. In 0.2.0 to 0.3.0, typing there could wipe what was in them.
- **Never your last copy.** When another program blocked the clipboard, urPal could paste what you had copied last. Now it types nothing and says so.
- **German, French and other keyboards:** signs and digits come out right.
- **Notepad keeps your words as they are.** Its autocorrect is paused while urPal types.
- **What urPal types no longer fills up Win+V.**

**Connect Chrome**
- **An old urPal extension is noticed.** It counted as connected, so the card never came up. Now the card shows how to add the new one.
- **Connected before? You aren't asked again.**
- **No text typed twice** when a page in Chrome answers late, and the extension isn't told to reload every minute any more.

**Faster**
- **Searching in an app** takes 1.4 s instead of 4 s from the first letter to Enter, and 0.5 s in a new browser tab.
- **Typed tasks start up to 0.3 s sooner.**
- **Apps whose window has another name,** like Git Bash, are found in about 3 s instead of 30 s.
- **A few seconds without Wi-Fi no longer end the task,** and a busy Gemini gets more time.

**Privacy and languages**
- **Fixed: other files went along by mistake.** In 0.1.8 to 0.3.0, when a longer task saved a file right in Documents or on the desktop, the start of up to 40 other files there was sent to Gemini too. Now it's only what the task made, changed or named.
- **Apps are found on PCs that aren't in English.** On some of them, no app could be opened.

## What's new in 0.3.0

**It draws**
- **A paper plane draws the answer** when a picture helps: steps, comparisons, amounts, timelines, how something works. It decides by itself. [See how](#how-it-draws).
- **The answer still comes first.** The drawing is made in a session of its own, so no task gets slower.

**Voice: more precise, also over a video**
- **urPal filters your PC's sound itself.** It gets the sound straight from Windows and takes it out of what the microphone hears, so a video's words aren't taken for yours. It works on any PC, with nothing extra to install.
- **People in the room aren't taken for you** just because they said something first, and a noise is never typed as the word "urPal".
- **Short words over a fan are heard.** What urPal thinks about a voice never locks you out any more.
- **What you say is done, also when no words come back.** "Pause" said twice stays paused, and there's no long wait after a video is clicked.
- **"Done" goes away the moment you start to speak.**
- **A short introduction to voice mode,** right under the island the first time. Skip it for later if you like.

**Tasks**
- **Faster in long chats.** Old pictures of your screen no longer pile up.
- **It tries before it says "I can't",** and a page that opens empty is opened again.
- **"Minimize all windows" is one step,** and nothing brings them back up.
- **Full-screen videos are known by name,** so "pause it" works there too.

## What's new in 0.2.1

**Voice: it hears you, also over a video**
- **Say yes or no to any card,** in any language. A card that can't be undone, like deleting, still needs your click for yes. "No" always works by voice.
- **Clear words aren't lost any more.** With a video or a TV on, Gemini sometimes understood you and wrote no words down, and urPal threw the step away. Now simple steps, like clicking, scrolling or opening an app, are done anyway. Typing and closing still wait for your words.
- **"Did you say this?"** When what it heard makes no sense, urPal listens once more, knowing which apps are open. If it still isn't sure, it asks you.
- **Quiet microphones and soft voices are heard,** also next to a loud fan.
- **One loud laugh no longer makes you "the TV".** Your normal voice counts right after it.
- **Typing after you've spoken doesn't hold urPal up.** In our test it went from about 6 s to 0.7 s.
- **Words that come a bit late don't cost a second round.**
- **It keeps listening when a free limit is used up.** Two other models step in.

**Voice: any place, any connection**
- **Every language in your Windows is expected,** not only the first one, and every country gets the help with its accent that only India had.
- **A dropped connection doesn't lose what you just said:** it goes to the next session. A connection that died quietly is noticed.
- **A task that takes too long ends alone.** Voice mode used to turn off with it after five minutes.

**Agents and tasks**
- **You can say yes or no to the agents' cards too.**
- **Nothing read is lost.** When Gemini drops out in the middle of a task, the next session gets the pages that were read, not only the clicks.
- **It reads Word documents exactly:** the text that's in view goes along, without keys and card numbers.
- **A price is looked up on the shop in front of you first,** and on Google only when no shop is open.
- **"Done" waits for the last step.** If urPal wasn't sure about that step, it looks at the result first.

## What's new in 0.2.0

**A new look: the koi pond**
- **The island is a koi pond.** Press the mic and its button turns into a fish that swims into the water. What you say drops onto the pond letter by letter, and the water moves with your voice.
- **You see every step on the water:** what you asked, what urPal is doing now, and a big "Done" when it worked.
- **One line to type in.** Pal's eyes, your words, three dots and the mic. The dots hold your quota, the four looks and Report. Long messages make the box grow downwards, and the buttons stay where they are.
- **Every card is on the water too:** the OK cards, connecting Chrome, updates and the first start.
- **A new installer:** a small see-through pond, right on your desktop.
- **Light on your PC.** With the small orb only the eyes and a thin light move. The water runs when you point at it, talk or send something, and stays still if Windows' animations are off.

**Clicks that land**
- **The island is never in the way of a click.** When urPal needs a spot under it, the click goes straight through. Then the island dives away with a splash and comes up in a free place.
- **Your own mouse is safe.** It only swims away from urPal's clicks, so you can always reach the stop button.
- **Typing lands.** If something takes the cursor out of a box right after the click, urPal puts it back and types.
- **urPal sees your screen without its own island on it,** so it reads what's underneath. Screen recordings don't show the island while it works either. Want it in your video? Right-click Pal in the taskbar and choose **Show in screen recordings**.

**The microphone got a lot better**
- **Small sounds are no longer you talking.** Breaths, keys, coughs, a door or a fan used to stop urPal in the middle of a step. Now it listens for a voice, not for loudness.
- **A TV or people in the room get in the way far less.** Your voice goes first. Theirs waits, and urPal is told it most likely isn't you.
- **No words, no action.** A knock on the desk could make Gemini open something by itself. Now nothing is done unless urPal heard you say something.
- **It hears you in a noisy room.** It learns how loud your room is right away, so softer words in the middle of a sentence are no longer taken for its end.
- **Long voice chats stay quick.** Gemini gets far fewer pictures of your screen, and a fresh session takes over quietly between two requests.
- **It lets Gemini finish.** In a long chat Gemini answers slower, and your next words used to cut each answer off just before it came. Now urPal waits as long as Gemini really needs.
- **Lost words get a second listener.** If you clearly said something and no words come back, a second quick model writes them down, so your request isn't thrown away.
- **It asks when half is missing.** Say "can you open" and stop, and it asks "Open what?" after about a second. Go on talking, and it takes both parts together.
- **It keeps listening.** Voice mode used to turn off after about ten minutes. Now it reconnects by itself and carries on, also when a headset is unplugged.
- **The bubble steps aside when you talk,** and an update no longer wipes an answer you're still reading.
- **Two agents by voice, more often.** "Which is cheaper, Amazon or Flipkart?" now goes to both agents when you say it, like when you type it. "Stop" is understood sooner while they work.

**It finds the answer**
- **It finds out where to look.** When the answer isn't on the pages it opened, urPal searches in the background for a site that shows it, opens that site and reads the answer there. It starts by itself.
- **Your two agents can do it too,** both at the same time and each in its own window. An agent checking one shop's price stays on that shop.
- **Less guessing.** A number has to stand on a page it opened, next to words that say what it counts. If not, urPal looks again or tells you it isn't checked.
- **It reads the page, not only the buttons.** Prices, totals and dates now reach Gemini as text, not only as a small picture.
- **No more going in circles.** It remembers the pages it has read and stops scrolling up and down the same one.
- **"I couldn't find it" comes with where it looked,** and never as "it isn't public".

**It gets what you mean**
- **Ask the way you talk.** "Our app", loose wording and several wishes at once are understood.
- **Tell it something once.** "Our app is urPal" is kept, and nothing gets clicked. It never keeps a key or a card number.
- **Follow-ups work.** "Write that down" uses the whole last answer.
- **Lists come whole,** one item per line.
- **Short names count.** PS5 and PlayStation 5 are the same product.

**Quicker and livelier**
- **Normal steps run on Gemini 3.8 Live.** In our tests it chose right more often than 3.1 and decided about 0.15 s sooner.
- **The cursor follows every step,** also when urPal uses a shortcut, and floats softly while it thinks.
- **Pal speaks up when it matters,** like when the connection drops or gets slow.
- **Longer tasks fit:** up to 90 actions instead of 60.

**Fewer surprises**
- **Notes come out right.** Notepad no longer turns your text into repeated letters.
- **Long texts go in whole.** They were cut at 5,000 characters.
- **One bad step no longer ends the task,** and a dropped connection picks up where it was.
- **Half-typed searches aren't sent.** If the box doesn't show all of the text, Enter waits.
- **A promise isn't an answer.** If Gemini only says "Sure, opening YouTube", it's sent back to do it.
- **The Gemini limit is explained kindly:** it needs to cool down for a minute.
- **Your phone and Chrome's side panel use Fast mode too.**

**Updates by themselves**
- **Fast urPal finds its own new versions,** shows a card and updates when you click it. On 0.1.8 or older, or if no card shows up, download it by hand this one time.

## What's new in 0.1.9

**New: agents in Chrome**
- **Connect Chrome.** A card in the app shows how to add urPal's extension from its folder, in about a minute. Drag it out of the way if it covers something. Skip it and urPal works as before.
- **Each agent has its own Chrome window,** with a tab group and edge in its colour and its name on the page.
- **Your mouse and keyboard stay free.** With Chrome connected, clicks Windows can't press, typing and shortcuts happen inside the agent's page.
- **No fixed waits.** Chrome tells urPal the moment a page has loaded.
- **OK cards sit next to the button** in the agent's window.
- **Works with one agent too,** not only with two.
- **The extension has more to use:** a side panel, a right-click menu, notifications, a badge and Alt+Shift+S.

**New: find on page**
- urPal jumps straight to a word, price, date or rule on a page with ctrl+f, instead of scrolling and looking.

**Smarter agents**
- **Ask in any words.** "Set up 2 agents, one Discord and one WhatsApp" starts both.
- **Windows stay open** after the task, so you can check the answer yourself. They close when the agents next start, but never one you've used since. Say "close them" and only those windows close.
- **They stay on the site they were given** and don't make up addresses.
- **The right product.** The name an agent found is compared with the one you asked for, and it looks again when it's another model or another maker's copy.
- **Back really goes back,** also when a result opened in its own tab.
- **They know where the page ends.** No more giving up near the top or scrolling past the bottom.
- **"I didn't find it" is said as that,** never as "it's not available".
- **An earlier answer no longer mixes into the new one.**
- urPal's own cursor goes away while the two agents show theirs.
- The agents' bubbles grow smoothly, line by line, like the final answer.

**Typing you can watch**
- **Letter by letter.** Addresses, searches and short texts are typed in about a third of a second. Long texts, code and lists still go in at once.
- **No more doubled text.** Old text in a search box or a short draft is cleared first.
- **Longer drafts aren't added to by accident.** urPal deals with the whole message instead of sticking new text on the end.
- **Notes go on a new page** when the open document has your own text in it.
- **Notes are written straight away,** and a file's path no longer ends up in the text.

**Safer**
- **"Close everything except Claude" keeps Claude open.** If it isn't clear what stays, nothing is closed.
- **"Don't save" is only clicked when you ask for it.**
- **"Saved" means saved.** urPal looks for the file on your disk before it says so.
- **"Done" means done.** It's checked when urPal says it wrote something but nothing was typed.

**Voice and speed**
- **Voice mode understands Indian English** on PCs set up for India, also with Hindi mixed in.
- App names still help urPal hear you when Gemini turns down the language hints.
- **Apps open sooner.** urPal no longer waits about a second to read your list of apps first, and it notices the new window faster.

## What's new in 0.1.8

**Agent mode**
- **Talk to the agents while they work.** Say "skip Flipkart, check Bing instead" and the change goes to the agent it's for. Say "stop" and both stop.
- **One or two agents, your call.** Say it, type it, or click the pill, even while they're running.
- **Agents finish the job.** Before reporting, an agent opens every option that could still win, not just the first result.
- **Only the agents show live updates.** urPal itself gives you one clean final answer.

**A cleaner look**
- **The final answer sits in a plain white bubble** that opens smoothly. On a bright screen the answer turns black on white, so it's always readable.
- **The first-start card stands on its own,** and Cancel leaves you the orb.

**Hears you, not your PC**
- **Your PC's own sound is kept out of the microphone,** so a YouTube video isn't taken as you talking.
- **It knows your open apps by name,** so "Claude" isn't heard as "cloud".

**Faster and more reliable**
- **Known websites are typed straight into the address bar.** A drag in a drawing app is checked in 4 ms instead of 21, and shortcuts in Save windows are 1.5 s faster.
- **Files land where you said, in the format their name says.** A .png is really a PNG, in the folder you named, never made twice.
- **New means new.** If Paint or Notepad opens on an old file, urPal starts a fresh one first.
- **It checks its work before it says "done",** reading the real files on disk.
- **Old requests stay in the past.** urPal won't pick up an earlier task in the middle of a new one.
- **Nothing is sent without asking,** and apps are closed only when you ask.

## What's new in 0.1.7

**Agent mode**
- **Two agents, side by side.** When a request has two separate parts on websites, urPal splits the screen and gives each part to its own agent, with its own window and cursor. They can share what they find, and you get one answer. It's automatic. Prefer one window? Say or type "always use one agent", or click **Always use one** while they work; "use two agents" turns it back on.
- **The windows stay open** side by side when the work is done, so you can look at what they found.

**A new look**
- **Updates you can't miss.** What urPal is doing is typed into a bubble in your theme's colours, with Pal's face. It never holds the work up, goes away by itself, and clicks go through it.
- **Cursors match your theme.** With two agents, each has its own colour.
- **A clear approval card** under the island when urPal needs your OK.
- Pal's eyes stay in the island after a task.

**Faster and smarter**
- **Thinks first when a task needs it,** then works quickly.
- **Typing in web pages takes about 0.2 s instead of 1.4 s.**
- **A shorter wait after Enter:** about 0.4 s instead of 1.7 s when no page loads.
- **Keyboard shortcuts come first** when a button has one, and saving into a new folder is one step.
- **Forms aren't sent twice,** and Enter no longer asks for approval in apps that can't send anything.

<details>
<summary><strong>Every fix so far</strong></summary>

<br>

Each fix is made for every app, not just the one where the problem showed up.

**🎯 Clicking**
- Picks the press that fits the type of button.
- Uses a real click when an app or website ignores the normal press, and remembers which apps do.
- Presses Send, Post and Delete once only, so nothing is sent twice.
- Leaves small seats and tick boxes alone once they've changed, instead of undoing them.
- Clicks several things in one go: seats, filters, number pads.
- Reads the buttons of WhatsApp and apps built like it directly, at any window size.
- Goes by the name when Gemini's number and name don't match.
- Doesn't mix up a folder with the grey text that says where a file is kept.

**⌨️ Keyboard and files**
- Uses shortcuts first for copy, paste, rename, undo and save.
- Drags, so it can draw shapes in Paint.
- Reads a selected file's type, size and dimensions without opening it.
- Refuses made-up file names and shows Gemini the real files in the folder.
- Opens folders by clicking, and types full paths only in Open and Save windows.
- Clears old text in a search box before typing the new one.
- Checks that a file is really on the disk before it says "saved".

**🎙 Voice**
- Listens from your first word, even while it's still connecting.
- Starts opening apps and sites before you finish the sentence.
- Tells you when your microphone is muted in Windows.
- Takes a spoken yes or no on every card.
- Listens once more when words are missing or make no sense.

**⚡ Speed**
- Watches for a download and a new page at the same time, not one after the other.
- Waits only while something on screen is still changing.
- Doesn't wait for its cursor to arrive before it clicks.
- Waits for uploads and loading pages without mistaking them for a stall.

**🛡 Safety**
- Asks before deleting or replacing a file.
- Never closes your windows or presses Alt+F4.
- Clears a short draft before typing a new message, and doesn't just add to a longer one.
- Never clicks "Don't save" unless you ask for it.
- Keeps open what you leave out of "close everything".
- Stops when it keeps going round in circles.

</details>

**Still not perfect:** Gemini can choose badly, so check before you book or buy. A short, soft word over a loud video can still be missed. Closing an app by voice works best in English for now. If a video is moving on screen, a click that did nothing can go unnoticed. Double-clicks aren't checked yet.

Found a button it can't press? [Tell us](https://github.com/Sh1fuIs/urPal/issues), and we'll try to fix it for every app.

## Credits

The small drawings are from [The Quick, Draw! Dataset](https://github.com/googlecreativelab/quickdraw-dataset), made available by Google, Inc. under the [Creative Commons Attribution 4.0 International license](https://creativecommons.org/licenses/by/4.0/). We picked one drawing for each word and draw it with softer curves. A few drawings are our own.

## License

GPL-3.0. Made by [@Sh1fuIs](https://github.com/Sh1fuIs). Star it if Pal saved you a click ⭐

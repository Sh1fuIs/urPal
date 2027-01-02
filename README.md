# urPal's website

Plain HTML, CSS and JavaScript. There is nothing to install and nothing to build: whatever serves this folder serves the site. Open it through a server, for example `python3 -m http.server` in this folder, then http://localhost:8000.

## Where things are

- `index.html`: every word on the page
- `css/site.css`: the page; `css/app.css`: what is drawn from the app (cursor, receipt, yes card, window)
- `js/koi.js`, `cursor.js`, `receipt.js`, `window.js`: the koi island, the shape-changing cursor, the receipt and the main window, rebuilt from the code of 0.8.0
- `js/water.js`: the water, drawn on the graphics card: ripples, light on the bed, the headline and Pal lying in it
- `js/lake.js`: what lives in it (koi, lily pads, petals), and a plain drawing for computers without WebGL
- `js/hero.js`: the first screen, with the order in which everything arrives; `js/night.js`: the same water asleep, at the end of the page
- `js/pond.js`, `stage.js`, `pair.js`: voice mode, the birthday demo and the two agents
- `js/site.js`: the island at the top, Stop, the download count, the receipt of the visit

## The download count

The page asks GitHub's public API for the downloads of every file of every release and adds them up. It asks again after 10 minutes at the earliest. If GitHub doesn't answer, the saved number in `index.html` stays (`740`, January 2, 2027). To change the saved number, search for `740`.

## Putting it online with GitHub Pages

1. Put the contents of this folder on a branch of the repo, for example `website`, with an empty file named `.nojekyll`.
2. On GitHub: Settings, Pages, Deploy from a branch, choose that branch and `/ (root)`.
3. The address is then https://sh1fuis.github.io/urPal/. The picture that chats show beside a shared link uses that address too: with another address, change `og:image` and `og:url` in `index.html`.

Any other host for static files works the same way, such as Cloudflare Pages with a drag and drop of this folder.

## With a new version of urPal

Search `index.html` for `0.8.0` and `23 MB`. The download button always gives the newest release, as long as the installer keeps its file name.

## Fonts

LINE Seed JP and Cascadia Mono, both under the SIL Open Font License (`fonts/LICENSE.txt`).

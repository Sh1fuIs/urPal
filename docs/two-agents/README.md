# Two agents, one change of plan

Ask Fast urPal to find the same headphones on Amazon India and Flipkart. Orange takes one window. Pink takes the other.

![Two illustrated browser windows with orange and pink cursors show the same headphones on Amazon India and Flipkart.](split.png)

While both are searching, say **“Actually, check Croma instead of Flipkart.”** Pink changes shops. Orange keeps checking Amazon India. Both pages stay open when the answer arrives.

**Which deal wins?** Amazon lists the headphones at ₹3,090 plus ₹149 delivery. Croma lists them at ₹3,149 with free delivery. These are example prices.

<details>
<summary><b>Reveal the two totals</b></summary>

![With delivery included, Amazon India costs ₹3,239 and Croma costs ₹3,149. Croma is ₹90 cheaper in this fictional example.](compare.png)

Croma wins by ₹90. On a live page, a hidden delivery fee is still unknown.

</details>

<details>
<summary><b>What if I say “stop” or ask for another task?</b></summary>

| What you say mid-search | Orange, on Amazon India | Pink, on Flipkart |
|---|---|---|
| “Try Croma instead of Flipkart.” | Keeps looking | Switches to Croma |
| “After this, open Notepad.” | Keeps looking | Keeps looking |
| “Stop.” | Stops | Stops |

Opening Notepad waits until the searches finish. A spoken “stop” ends the current work. Voice mode stays on until you turn it off.

</details>

## Try it without a key

Open [**the interactive example**](demo.html). On GitHub, choose **Download raw file** and open `demo.html` in a browser. Change either search, compare the totals or stop both agents. This illustration runs offline with sample data. It uses no microphone, Gemini key or live shopping sites.

**Have your own comparison in mind?** Open **Build your own two-agent challenge** below the example. Start with headphones, Kyoto tickets or GitHub releases. You can change all three pages, choose which search to interrupt and copy the whole challenge to share with a friend.

## Try it on Windows

1. Get [Fast urPal for Windows](https://github.com/Sh1fuIs/urPal/releases/latest) and add [your Gemini API key](https://aistudio.google.com/apikey). The 0.1.8 installer is unsigned. Use public, non-sensitive pages because task details, window images and voice input can go to Google.
2. Open the island at the top of your screen and turn on **voice mode**. Say one of the requests below. When two windows appear, say the second line while both agents are working.
3. Look at the windows and the final answer. Did only the search you named change? Did the answer use the new pair of sources? Check the pages yourself before relying on it.

### Headphones

> Check the black Sony WH-CH520 on Amazon India and Flipkart. Compare the prices and any visible delivery fees. Just report them. Don't buy anything.

> Actually, check Croma instead of Flipkart.

Look for **Amazon India and Croma** in the answer. If a site hides a fee until you sign in, treat that fee as unknown.

### A day in Kyoto

> Find the adult admission prices for Kyoto Railway Museum and Kyoto Aquarium on their official websites. Don't book anything.

> Keep the railway museum. Replace the aquarium with Kyoto International Manga Museum.

The railway museum should stay in the plan. Check that both prices are for adults.

### Two release pages

> On GitHub, find the latest stable releases of microsoft/vscode and neovim/neovim. Give me each tag and release date. Don't download anything.

> Keep VS Code. Check helix-editor/helix instead of Neovim.

Compare the tags with the releases for [VS Code](https://github.com/microsoft/vscode/releases) and [Helix](https://github.com/helix-editor/helix/releases).

## If you see one cursor

- Two agents share **web work** when each has something it can start right away. A single app task, like drawing in Paint, stays with one agent.
- If you picked **Always use one**, say or type “Use two agents again” before your next request. The choice under the island applies from the next request.
- Each half needs about 560 pixels of usable width at 100% Windows scaling. A narrow display or a browser that can't open separate windows can leave you with one agent.
- Each agent uses a Gemini Live session. [Quota and availability vary](https://ai.google.dev/gemini-api/docs/rate-limits). If a session is refused, urPal can retry that part after the other finishes.

## Under the hood

![Two AI agents share one keyboard. A click that could move focus waits while the other agent types.](one-keyboard.png)

The cursors show where the agents are working. Windows still has one keyboard and mouse. Both agents can read and plan at once, and they take turns with input that needs focus. When one needs a fact from the other, they can exchange notes.

Two windows arrived in [0.1.7](https://github.com/Sh1fuIs/urPal/releases/tag/fast-v0.1.7). [0.1.8](https://github.com/Sh1fuIs/urPal/releases/tag/fast-v0.1.8) added spoken corrections during the search. See the [routing code](https://github.com/Sh1fuIs/urPal/blob/fast-v0.1.8/backend/agents.py#L769-L795) and [tests with simulated sessions](https://github.com/Sh1fuIs/urPal/blob/fast-v0.1.8/backend/tests/test_agents.py).

If a correction goes to the wrong window, [report the mismatch](https://github.com/Sh1fuIs/urPal/issues/new?template=bug.yml). Include the two public sites, the correction and what each window did. Leave out private details and keys.

[Back to Fast urPal](../../README.md)

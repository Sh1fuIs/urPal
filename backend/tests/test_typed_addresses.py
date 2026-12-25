"""Every address is typed into the address bar, quick but seen, and really gone to; and Back from a page that opened in a
tab of its own returns to the tab it came from."""
import json
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import chrome_agents
import chrome_bridge
import live_mode


def quiet(*_a, **_k):
    pass


class Typed(unittest.TestCase):
    def setUp(self):
        chrome_agents.own(5, 7, "Orange", "#ff8c00")
        self.addCleanup(chrome_agents.finish, close=False)
        self.addCleanup(chrome_agents._blank.clear)

    def type(self, url="https://www.amazon.in/", fresh=True, goes=True, letters=True, focus=True):
        """(the result, what was typed, the seconds the letters take, the keys, the addresses Chrome was told to open)"""
        typed, keys, told = [], [], []

        def tap(*combo):
            keys.append(combo)
            if combo == ("enter",) and goes:
                chrome_agents._page({"window": 7, "status": "loading", "url": url})

        with patch.object(live_mode.desktop_apps, "bring_to_front", return_value=True), patch.object(agent, "log_line"), \
             patch.object(live_mode.desktop_apps, "press", side_effect=lambda h, c: keys.append(c[0]) or {"ok": True}), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=focus), patch.object(live_mode, "point_at_focus"), \
             patch.object(live_mode.ui_tree, "document_url", return_value="" if fresh else "https://old.example"), \
             patch.object(live_mode, "type_letters", side_effect=lambda t, h, gap=None: typed.append((t, gap)) or letters), \
             patch.object(live_mode.desktop_apps.keys, "tap", side_effect=tap), patch.object(chrome_bridge, "connected", return_value=True), \
             patch.object(chrome_agents, "go", side_effect=lambda h, u: told.append(u) or True), patch.object(live_mode, "VISIT_WAIT", 0.05), \
             patch.object(live_mode, "FRESH_FOCUS", 0.03):
            result = live_mode.type_address(5, url, quiet, fresh=fresh)
        return result, [t for t, _ in typed], sum(len(t) * gap for t, gap in typed), keys, told

    def test_a_new_tab_gets_its_address_typed_and_enter(self):
        result, typed, _took, keys, told = self.type()
        self.assertTrue(result["ok"])
        self.assertEqual((typed, keys, told), (["amazon.in"], [("delete",), ("enter",)], []))  # no ctrl+l: the cursor is there

    def test_a_known_page_is_typed_in_an_agents_window_too(self):
        _result, typed, _took, keys, told = self.type("https://github.com/python/cpython/actions", fresh=False)
        self.assertEqual((typed, keys[0], told), (["github.com/python/cpython/actions"], ("ctrl", "l"), []))

    def test_it_is_quick_but_seen_however_long(self):
        for url in ("https://amazon.in", "https://github.com/python/cpython/actions", "https://a.example/" + "x" * 50):
            self.assertTrue(0.2 <= self.type(url)[2] <= 0.45, url)

    def test_the_site_opens_even_when_typing_did_not_get_there(self):
        for wrong in ({"goes": False}, {"letters": False}, {"focus": False}):
            result, *_, told = self.type(**wrong)
            self.assertEqual((result["ok"], told), (True, ["https://www.amazon.in/"]), wrong)

    def test_a_slow_site_is_not_loaded_a_second_time(self):
        # Chrome's extension tells of a page only once the site has answered; the Reload button says at once that one is on its way.
        with patch.object(live_mode.page_events, "button", return_value=True):
            result, *_, told = self.type(goes=False)
        self.assertEqual((result, told), ({"ok": True}, []))

    def test_the_next_address_is_typed_while_this_ones_site_answers(self):
        # GitHub took 0.65 s to answer, and the other agent's address was typed only then.
        later = []
        with patch.object(live_mode.desktop_apps, "bring_to_front", return_value=True), patch.object(agent, "log_line"), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True), patch.object(live_mode, "point_at_focus"), \
             patch.object(live_mode, "type_letters", return_value=True), patch.object(live_mode.desktop_apps.keys, "tap"), \
             patch.object(chrome_agents, "visited", return_value=True) as looked, patch.object(chrome_agents, "take_blank", return_value=True):
            live_mode.visit(5, "https://a.example", quiet, later=later)
            self.assertEqual((looked.call_count, len(later)), (0, 1))
            self.assertEqual(later[0](), {"ok": True})
        self.assertEqual(looked.call_count, 1)

    def test_only_a_window_opened_empty_is_typed_in(self):
        answers = [{"ok": True, "blank": True}, {"ok": True}]  # the second: an older extension, which opened the page itself
        with patch.object(chrome_bridge, "quick", side_effect=answers), patch.object(live_mode, "type_address") as typed:
            for _ in range(2):
                self.assertTrue(chrome_agents.new_tab(5, "https://a.example"))
                live_mode.visit(5, "https://a.example", quiet)
        self.assertEqual(typed.call_count, 1)

    def test_the_empty_tab_itself_is_no_visit(self):
        chrome_agents._page({"window": 7, "status": "loading", "url": "chrome://newtab/"})
        with patch.object(chrome_bridge, "connected", return_value=True):
            self.assertIs(chrome_agents.visited(5, time.time() - 1, "", 0.03), False)
        self.assertIsNone(chrome_agents.visited(99, 0, "", 0.03))  # not Chrome's to tell

    def test_back_says_where_it_is(self):
        task = live_mode.Task("p", quiet)
        task.hwnd = 5
        for where, ok, words in (("opener", True, "opened from"), ("nowhere", False, "no page before")):
            with patch.object(chrome_bridge, "quick", return_value={"ok": True, "where": where}), patch.object(agent, "log_line"), \
                 patch.object(live_mode.desktop_apps, "press") as press, patch.object(task, "title", return_value="Page"):
                result = task.act("press_keys", {"keys": "alt+left"})
            self.assertEqual(bool(result["ok"]), ok, result)
            self.assertIn(words, str(result))
            press.assert_not_called()


HARNESS = r"""
const fs = require('fs'), vm = require('vm')
const heard = {}, any = () => new Proxy(function () {}, { get: (t, k) => k === 'then' ? undefined : any(), apply: () => Promise.resolve() })
const event = name => ({ addListener: f => { heard[name] = f } })
const tabs = {}; let last = 10, made = []
const add = (url, more = {}) => { const id = ++last; for (const t of Object.values(tabs)) t.active = false
  tabs[id] = { id, windowId: 1, active: true, pages: [url], at: 0, ...more }; return tabs[id] }
const seen = t => ({ id: t.id, windowId: 1, active: t.active, url: t.pages[t.at], openerTabId: t.openerTabId })
const chrome = new Proxy({
  storage: { session: { get: async () => ({}), set: async () => {} } },
  tabs: { query: async () => Object.values(tabs).filter(t => t.active).map(seen), group: async () => 5,
    get: async id => { if (!tabs[id]) throw new Error('No tab'); return seen(tabs[id]) },
    create: async o => { made.push(o); return seen(add(o.url || 'chrome://newtab/')) },
    update: async (id, o) => { if (o.active) for (const t of Object.values(tabs)) t.active = t.id === id },
    goBack: async id => { if (!tabs[id].at) throw new Error('no page before'); tabs[id].at-- }, goForward: async id => { tabs[id].at++ },
    onUpdated: event('updated'), onActivated: event('activated'), onCreated: event('created'), onAttached: event('attached') },
  windows: { create: async o => { made.push(o); return { id: 1, tabs: [seen(add(o.url || 'chrome://newtab/'))] } }, onRemoved: event('removed') },
  runtime: { onMessage: event('message'), getURL: p => p },
}, { get: (t, k) => t[k] || any() })
const world = vm.createContext({ chrome, console, setTimeout, clearTimeout, URL, tell: () => {}, Date })
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8') + '\nglobalThis.COMMANDS = AGENT_COMMANDS', world)
const go = (t, url) => { t.pages = t.pages.slice(0, t.at + 1).concat(url); t.at++ }
const front = () => Object.values(tabs).find(t => t.active)
;(async () => {
  const back = async () => { const got = await world.COMMANDS.page_key({ window: 1, key: 'back' }); return [got.where || 'page', front().pages[front().at]] }
  await world.COMMANDS.agent_open({ url: 'https://shop.example', name: 'Orange', blank: true })
  const shop = front(); go(shop, 'https://shop.example')
  const out = { empty: !('url' in made[0]), first: await back() }
  go(shop, 'https://shop.example/results'); out.page = await back(); shop.at++
  const product = add('https://shop.example/product'); await heard.created({ id: product.id, windowId: 1, openerTabId: shop.id })
  out.product = await back()
  await world.COMMANDS.new_tab({ window: 1, url: 'https://b.example', blank: true }); go(front(), 'https://b.example')
  out.typed = await back()
  await world.COMMANDS.new_tab({ window: 1, url: 'https://c.example' }); out.direct = made[2].url
  delete tabs[shop.id]; out.gone = await back()
  console.log(JSON.stringify(out))
})()
"""


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class TheExtension(unittest.TestCase):
    def test_empty_tabs_and_back(self):
        script = Path(__file__).resolve().parents[2] / "extension" / "agents.js"
        done = subprocess.run(["node", "-", str(script)], input=HARNESS, capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertTrue(got["empty"])
        self.assertEqual(got["first"], ["nowhere", "https://shop.example"])  # never back to the empty tab
        self.assertEqual(got["page"], ["page", "https://shop.example"])
        self.assertEqual(got["product"], ["opener", "https://shop.example/results"])
        self.assertEqual(got["typed"], ["opener", "https://shop.example/results"])
        self.assertEqual(got["direct"], "https://c.example")
        self.assertEqual(got["gone"], ["nowhere", "https://c.example"])


if __name__ == "__main__":
    unittest.main()

"""The agents' windows stay open side by side after their request, for the user to check the answer on. They close when the
agents next start, but never one the user has used since, and never the one the new request starts from."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: E402,F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agents  # noqa: E402
import chrome_agents  # noqa: E402
import chrome_bridge  # noqa: E402

AREAS = [(0, 0, 960, 1040), (960, 0, 960, 1040)]


class TheCrewsEnd(unittest.TestCase):
    def setUp(self):
        chrome_agents._windows.clear()
        chrome_agents._left.clear()

    tearDown = setUp

    def run_crew(self, opened=True, keep=False, front=None, after="", fails=False):
        """One request of two agents: Orange's window (20) opened by Chrome, Pink's (30) without it, and the user's own (10)."""
        sent = []

        def open_windows(crew):
            chrome_agents.own(20, 101, "Orange", "#ff8c00")
            crew.in_chrome.add(20)
            crew.members[0].windows, crew.members[1].windows = [20], [30, 10]
            crew.members[1].borrowed = {10: None}
            return opened

        def together(crew, began):
            if fails:
                raise agents.agent.Stopped()
            return "A is cheaper.", "reports"
        with patch.object(agents, "areas", return_value=AREAS), patch.object(agents, "take_turns"), \
             patch.object(agents.cursors, "Cursors"), patch.object(agents.Crew, "open_windows", open_windows), \
             patch.object(agents.Crew, "together", together), patch.object(agents.Crew, "tidy") as tidy, \
             patch.object(agents.agent, "log_line"), patch.object(chrome_agents, "too_old", return_value=False), \
             patch.object(chrome_bridge, "send", side_effect=lambda cmd, **a: sent.append((cmd, a)) or True):
            crew = agents.Crew("p", lambda kind, **f: None, [{"open": "a.example", "task": "a"}, {"open": "b.example", "task": "b"}], front, after)
            crew.keep = keep
            try:
                crew.run()
            except agents.agent.Stopped:
                self.assertTrue(fails)
        self.assertEqual(tidy.call_args.kwargs, {"split": opened})
        return sent

    def test_the_windows_stay_open_and_lose_their_colours(self):
        for more in ({}, {"after": "write it in Notepad"}, {"fails": True}):
            self.setUp()
            self.assertEqual(self.run_crew(**more), [("agent_done", {"windows": [101], "close": False, "leave": True})])
            self.assertFalse(chrome_agents.owns(20))
            self.assertEqual(chrome_agents.left_open(), {20, 30})  # "close them" means these, never the user's own (10)

    def test_the_next_request_closes_them_first(self):
        self.run_crew()
        self.assertEqual(self.run_crew()[0], ("close_left", {"spare": []}))

    def test_the_window_the_next_request_starts_from_is_spared(self):
        self.run_crew()
        self.assertEqual(self.run_crew(front=20)[0], ("close_left", {"spare": [101]}))

    def test_pages_set_up_for_the_user_are_never_closed_by_the_next_request(self):
        self.assertFalse(self.run_crew(keep=True)[0][1]["leave"])

    def test_not_split_after_all_leaves_nothing_to_close_later(self):
        self.assertFalse(self.run_crew(opened=False)[0][1]["leave"])
        self.assertEqual(chrome_agents.left_open(), set())

    def test_nothing_is_asked_of_chrome_when_nothing_was_left_there(self):
        with patch.object(chrome_bridge, "send") as send:
            chrome_agents.close_left()
            chrome_agents.leave([30])  # opened without the extension: Chrome can't tell whether the user used it
            chrome_agents.close_left()
        send.assert_not_called()
        self.assertEqual(chrome_agents.left_open(), set())


# The extension's own code, run by node with a make-believe Chrome.
HARNESS = r"""
const fs = require('fs'), vm = require('vm')
const heard = {}, open = new Map([[1, [{ id: 11 }]], [2, [{ id: 21 }]], [3, [{ id: 31 }]]]), removed = []
const event = name => ({ addListener: f => { heard[name] = f } })
const any = () => new Proxy(function () {}, { get: (t, k) => k === 'then' ? undefined : any(), apply: () => Promise.resolve() })
const store = {}
let refuse = 0
const chrome = new Proxy({
  storage: { session: { get: async () => ({ agents: { 1: { name: 'Orange' }, 2: { name: 'Pink' }, 3: { name: 'Pink' } } }), set: async v => Object.assign(store, JSON.parse(JSON.stringify(v))) } },
  tabs: { query: async ({ windowId }) => open.get(windowId) || [], ungroup: async () => {}, get: async id => ({ id }),
    onUpdated: event('updated'), onActivated: event('activated'), onCreated: event('created'), onAttached: event('attached') },
  windows: { remove: async id => { removed.push(id) }, onRemoved: event('removed'), create: async () => {} },
  scripting: { executeScript: async ({ target }) => { if (target.allFrames && target.tabId === refuse) throw new Error('not here'); return [{}] } },
  runtime: { onMessage: event('message'), getURL: p => 'chrome-extension://x/' + p, sendMessage: () => {} },
}, { get: (t, k) => t[k] || any() })
const world = vm.createContext({ chrome, console, setTimeout, clearTimeout, URL, tell: () => {}, Date })
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8') + '\nglobalThis.COMMANDS = AGENT_COMMANDS', world)
const settle = () => new Promise(r => setTimeout(r, 5))
const USES = {
  none: () => {},
  click: () => heard.message({ urpal: 'used' }, { tab: { id: 11, windowId: 1 } }),
  address: () => heard.updated(11, { url: 'https://b.example' }, { id: 11, windowId: 1 }),
  loaded: () => heard.updated(11, { status: 'complete' }, { id: 11, windowId: 1 }),
  new_tab: () => heard.created({ id: 12, windowId: 1 }),
  other_tab: () => heard.activated({ tabId: 11, windowId: 1 }),
  dragged_in: () => heard.attached(99, { newWindowId: 1 }),
  closed: () => heard.removed(1),
  unwatched: () => {},
}
;(async () => {
  const [use, spare, leave] = [process.argv[3], JSON.parse(process.argv[4]), process.argv[5] === 'true']
  if (use === 'unwatched') refuse = 11
  await world.COMMANDS.agent_done({ windows: [1, 2], close: false, leave })
  const atTheEnd = removed.length
  await USES[use](); await settle()
  await world.COMMANDS.close_left({ spare })
  const first = [...removed]
  await world.COMMANDS.close_left({ spare: [] })
  console.log(JSON.stringify({ atTheEnd, first, again: removed.length - first.length, left: store.left }))
})()
"""


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class TheExtension(unittest.TestCase):
    def ask(self, use="none", spare=(), leave=True):
        script = Path(__file__).resolve().parents[2] / "extension" / "agents.js"
        done = subprocess.run(["node", "-", str(script), use, json.dumps(list(spare)), json.dumps(leave)], input=HARNESS,
                              capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["atTheEnd"], got["again"], got["left"]), (0, 0, {}))  # open at the end; each closed only once
        return got["first"]

    def test_untouched_windows_close_when_the_agents_next_start(self):
        self.assertEqual(self.ask(), [1, 2])
        self.assertEqual(self.ask("loaded"), [1, 2])  # a page that only finished loading wasn't used by anyone

    def test_a_window_the_user_used_stays(self):
        for use in ("click", "address", "new_tab", "other_tab", "dragged_in"):
            self.assertEqual(self.ask(use), [2], use)

    def test_one_that_cant_be_watched_stays(self):
        self.assertEqual(self.ask("unwatched"), [2])

    def test_one_the_user_closed_is_forgotten(self):
        self.assertEqual(self.ask("closed"), [2])

    def test_the_spared_one_and_those_not_left_by_the_agents_stay(self):
        self.assertEqual(self.ask(spare=[2]), [1])
        self.assertEqual(self.ask(leave=False), [])


if __name__ == "__main__":
    unittest.main()

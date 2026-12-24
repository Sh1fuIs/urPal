"""Chrome's page is busy for longer than urPal waits (1.5 s): urPal types the text itself, and the page must not type it too.
The real extension runs in Node against the real bridge; only Chrome itself is faked."""
import json
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import chrome_agents  # noqa: E402
import chrome_bridge  # noqa: E402

PORT = 47697
CHROME = r"""
const fs = require('fs'), vm = require('vm'), [,, root, port, busy, version] = process.argv, nothing = () => {}
const any = () => new Proxy(function () {}, { get: (t, k) => k === 'then' ? undefined : k === 'addListener' ? nothing : any(), apply: () => Promise.resolve([]) })
const some = own => new Proxy(own, { get: (t, k) => t[k] ?? any() })
const box = { tagName: 'TEXTAREA', value: '', selectionStart: 0, selectionEnd: 0, select() {}, dispatchEvent() {} }
const document = { activeElement: box, body: {}, execCommand: (_c, _u, words) => { box.value += words; return true } }
const tab = { id: 7, windowId: 3, groupId: 1, url: 'https://example.com', active: true }, store = { get: async () => ({}), set: async () => {} }
const chrome = some({
  runtime: some({ getPlatformInfo: async () => ({}), getManifest: () => ({ version }) }),
  tabs: some({ query: async () => [tab], get: async () => tab }), storage: { session: store, local: store },
  scripting: { executeScript: async ({ func, args }) => { await new Promise(r => setTimeout(r, +busy)); return [{ result: await func(...args) }] } },
})
const world = { chrome, document, setTimeout, clearTimeout, setInterval, clearInterval, console, URL, Date, performance, requestAnimationFrame: f => setTimeout(f, 1),
  getSelection: () => ({ toString: () => '' }), getComputedStyle: () => ({}), innerWidth: 1000, innerHeight: 800, location: { href: tab.url },
  HTMLTextAreaElement: class {}, HTMLInputElement: class {}, Event: class {}, InputEvent: class {}, KeyboardEvent: class {},
  fetch: (url, how) => fetch(String(url).replace(':47613', ':' + port), how) }
world.self = world.globalThis = world
world.importScripts = name => vm.runInContext(fs.readFileSync(root + '/extension/' + name, 'utf8'), world)
vm.createContext(world)
vm.runInContext(fs.readFileSync(root + '/extension/background.js', 'utf8') + '\npoll()', world)
process.stdin.on('data', () => { console.log(JSON.stringify(box.value)); process.exit(0) })
"""


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class APageThatIsBusy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for patcher in (patch.object(chrome_bridge, "PORT", PORT), patch.object(chrome_agents, "window_of", return_value=3)):
            patcher.start()
            cls.addClassCleanup(patcher.stop)
        chrome_bridge._server.clear()
        assert chrome_bridge.start()

    @classmethod
    def tearDownClass(cls):
        chrome_bridge._server[0].shutdown()
        chrome_bridge._server.clear()
        chrome_bridge._sick[0] = chrome_bridge._last_poll[0] = 0.0  # other tests must not think Chrome is connected

    def typed_by_the_page(self, busy):
        chrome_bridge._sick[0] = chrome_bridge._last_poll[0] = 0
        chrome = subprocess.Popen(["node", "-e", CHROME, "x", str(ROOT), str(PORT), str(busy), chrome_bridge.folder_version()],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(chrome.kill)
        until = time.time() + 15
        while not chrome_bridge.ready() and time.time() < until:
            time.sleep(0.02)
        got = chrome_agents.type_in(5, "Hello Maya")
        time.sleep(max(0.3, busy / 1000 - 0.9))  # the page wakes up again
        return got, json.loads(chrome.communicate("read\n", timeout=10)[0])

    def test_it_types_only_if_urpal_still_waits_for_it(self):
        got, page = self.typed_by_the_page(10)
        self.assertTrue(got and got["ok"], got)
        self.assertEqual(page, "Hello Maya")

    def test_a_page_that_wakes_up_too_late_types_nothing(self):
        got, page = self.typed_by_the_page(2000)
        self.assertIsNone(got)  # urPal pastes it now
        self.assertEqual(page, "")  # it was "Hello Maya": the text stood there twice


if __name__ == "__main__":
    unittest.main()

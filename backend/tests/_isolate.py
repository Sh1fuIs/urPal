"""Imported first by every test file: urPal's data folder (%LOCALAPPDATA%\\Jarvis: the key, task history, settings
and the task log) points at a fresh temporary folder, so running the tests never reads or changes the real ones."""
import os
import tempfile

if not os.environ.get("URPAL_TEST_DATA"):
    os.environ["URPAL_TEST_DATA"] = tempfile.mkdtemp(prefix="urpal-tests-")
os.environ["LOCALAPPDATA"] = os.environ["URPAL_TEST_DATA"]

# Tests never look at what has the keyboard on the real screen: one found a real message in an open Notepad window and
# closed it. A test that needs a focus patches this itself.
import ui_tree  # noqa: E402

ui_tree.focus_info = lambda: None

# Nor whether the real microphone is muted.
import mic  # noqa: E402

mic.real_muted = mic.muted
mic.muted = lambda: False

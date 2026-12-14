"""Imported first by every test file: urPal's data folder (%LOCALAPPDATA%\\Jarvis: the key, task history, settings
and the task log) points at a fresh temporary folder, so running the tests never reads or changes the real ones."""
import os
import tempfile

if not os.environ.get("URPAL_TEST_DATA"):
    os.environ["URPAL_TEST_DATA"] = tempfile.mkdtemp(prefix="urpal-tests-")
os.environ["LOCALAPPDATA"] = os.environ["URPAL_TEST_DATA"]

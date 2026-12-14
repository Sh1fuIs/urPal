"""Regression checks for selecting a watch link rather than opening the search page."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import youtube_video


class VideoPlayback(unittest.TestCase):
    def test_search_data_and_failure_reporting(self):
        video = {"videoId": "AbcDe12_f-G", "title": {"runs": [{"text": "Live result"}]}}
        group = {"itemSectionRenderer": {"contents": [{"adSlotRenderer": {}}, {"videoRenderer": video}]}}
        main = {"primaryContents": {"sectionListRenderer": {"contents": [group]}}}
        page = "var ytInitialData = " + json.dumps({"contents": {"twoColumnSearchResultsRenderer": main}}) + ";"
        self.assertEqual(youtube_video.select_video(page)[0], "Live result")
        with self.assertRaises(youtube_video.LookupFailed):
            youtube_video.select_video("<html>Consent</html>")


if __name__ == "__main__":
    unittest.main()

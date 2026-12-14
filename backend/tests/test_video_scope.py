import base64
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
import youtube_video as video


class VideoScope(unittest.TestCase):
    def test_explicit_scope_mismatch_requires_planner_revision(self):
        for phrase, window in [("most viewd video of all time", "any"),
                               ("which upload has the most views today", "today"),
                               ("the most watched clip this week", "week")]:
            options = {"sort": "views", "upload_window": window, "query": ""}
            video.check_scope(options, phrase)
            with self.assertRaises(video.LookupFailed):
                video.check_scope(dict(options, upload_window="month"), phrase)

    def test_unsupported_metric_range_and_invented_query(self):
        for request in ("the most viewed video yesterday", "most viewed video in 2021",
                        "the video that gained the most views this week", "most viewed video of all time and today"):
            with self.subTest(request=request), self.assertRaises(video.LookupFailed):
                video.check_scope({"sort": "views", "upload_window": "today", "query": ""}, request)
        with self.assertRaises(video.LookupFailed):
            video.check_scope({"sort": "views", "upload_window": "any", "query": "astronomy today"},
                              "Find the most viewed astronomy upload of all time")

    def test_chart_requires_number_one_and_all_time_scope(self):
        page = ('<title>Top 100 Most Viewed YouTube Videos of All Time</title>'
                '<tr data-video-id="1234567890a"><td class="position">1</td>'
                '<td class="title">A &amp; B</td><td class="views">9,999</td></tr>')
        self.assertEqual(video.chart_leader(page), ("A & B", "9,999 views on the chart", video.watch_link("1234567890a")))
        for invalid in (page.replace(">1<", ">2<"), page.replace("All Time", "Today"), "<html>unavailable</html>"):
            with self.assertRaises(video.LookupFailed):
                video.chart_leader(invalid)
        with patch.object(video, "urlopen", side_effect=OSError("offline")) as request:
            with self.assertRaisesRegex(video.LookupFailed, "all-time chart"):
                video.lookup({"sort": "views", "upload_window": "any", "query": ""})
        self.assertEqual([call.args[0].full_url for call in request.call_args_list], [video.CHART_URL])

    def test_wire_filters_preserve_ranking_and_upload_window(self):
        for window, code in [("any", None), ("today", 2), ("week", 3), ("month", 4), ("year", 5)]:
            options = {"sort": "views", "upload_window": window, "query": "space flight"}
            params = parse_qs(urlsplit(video.search_url(options)).query)
            self.assertEqual(params["search_query"], ["space flight"])
            filters = bytes([8, code, 16, 1]) if code else bytes([16, 1])
            self.assertEqual(base64.b64decode(params["sp"][0]), bytes([8, 3, 18, len(filters)]) + filters)

    def test_provider_must_confirm_filters_and_return_comparable_counts(self):
        def group(name, label):
            return {"searchFilterGroupRenderer": {"title": {"simpleText": name}, "filters": [
                {"searchFilterRenderer": {"label": {"simpleText": label}, "status": "FILTER_STATUS_SELECTED"}}]}}
        groups = [group("Upload date", "This week"), group("Type", "Videos"), group("Prioritize", "Popularity")]
        dialog = {"searchFilterOptionsDialogRenderer": {"groups": groups}}
        button = {"command": {"openPopupAction": {"popup": dialog}}}
        rows = [{"videoRenderer": {"videoId": ident, "title": {"simpleText": name}, "viewCountText": {"simpleText": views}}}
                for ident, name, views in [("abcdefghijk", "First", "41 views"), ("01234567890", "Second", "5,001 views")]]
        primary = {"sectionListRenderer": {"contents": [{"itemSectionRenderer": {"contents": rows}}]}}
        page = "var ytInitialData = " + json.dumps({
            "header": {"searchHeaderRenderer": {"searchFilterButton": {"buttonRenderer": button}}},
            "contents": {"twoColumnSearchResultsRenderer": {"primaryContents": primary}}})
        options = {"query": "jazz", "sort": "views", "upload_window": "week"}
        self.assertEqual(video.select_video(page, options)[0], "Second")
        alternate = page.replace("var ytInitialData =", "window['ytInitialData'] =")
        with patch.object(video, "urlopen", side_effect=[io.BytesIO(b"<html></html>"),
                                                        io.BytesIO(alternate.encode())]) as request:
            self.assertEqual(video.lookup(options)[0], "Second")
        self.assertEqual([call.args[0].full_url for call in request.call_args_list], [video.search_url(options)] * 2)
        with self.assertRaises(video.LookupFailed):
            video.select_video(page.replace("This week", "Today"), options)
        with self.assertRaises(video.LookupFailed):
            video.select_video(page.replace("41 views", "Live").replace("5,001 views", "Live"), options)
        lockup = {"lockupViewModel": {"contentType": "LOCKUP_CONTENT_TYPE_VIDEO", "contentId": "z9876543210",
                  "metadata": {"lockupMetadataViewModel": {"title": {"content": "New card"}, "metadata": {
                      "contentMetadataViewModel": {"metadataRows": [{"metadataParts": [
                          {"text": {"content": "1.5M"}, "accessibilityLabel": "1.5 million views"}]}]}}}}}}
        mixed = page.replace(json.dumps(rows[0]), json.dumps(lockup))
        self.assertEqual(video.select_video(mixed, options)[:2], ("New card", "1.5 million views"))


if __name__ == "__main__":
    unittest.main()

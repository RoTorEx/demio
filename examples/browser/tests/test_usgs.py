"""Offline boundary checks. These fixtures carry no claim about a live run."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from usgs import (
    BEFORE, CATALOG, CSV_HEADER, Demo, EVENT, EVENT_ROOT, FILTERS, ORIGIN,
    RouteChanged, is_shaking_map, matching_query, read_export,
)


class BoundaryTests(unittest.TestCase):
    def test_start_registers_callbacks_with_playwright_wrapper(self):
        try:
            from playwright._impl._impl_to_api_mapping import ImplToApiMapping
        except ImportError:
            self.skipTest("Run with the pinned Playwright virtual environment.")

        demo = Demo()
        demo.check = Mock()
        demo.input.track_focus = Mock()
        demo.record = Mock()
        mapping = ImplToApiMapping()
        page = Mock(url="about:blank")
        context = Mock(pages=[page])
        cdp = context.new_cdp_session.return_value
        cdp.send.return_value = {"windowId": 42}
        wrapped = {}

        def on(event, handler):
            wrapped[event] = mapping.wrap_handler(handler)

        page.on.side_effect = cdp.on.side_effect = on
        with tempfile.TemporaryDirectory() as directory, patch("usgs.native_input") as native, patch(
            "playwright.sync_api.sync_playwright"
        ) as playwright:
            chromium = playwright.return_value.start.return_value.chromium
            chromium.launch_persistent_context.return_value = context
            demo.prepare(directory)
        native.assert_called_once_with("desktop")
        self.assertEqual(set(wrapped), {
            "download", "response", "Browser.downloadWillBegin", "Browser.downloadProgress"
        })
        receipt = object()
        wrapped["download"](receipt)
        self.assertEqual(demo.downloads, [receipt])

    def test_catalog_opens_link_after_selecting_the_result(self):
        demo = Demo()
        page = Mock(url=ORIGIN + "/earthquakes/map/")
        row, link = Mock(), Mock()
        demo.result_row = Mock(return_value=row)
        demo.event_link = Mock(side_effect=[None, link])
        demo.click = Mock()
        demo.wait = Mock(side_effect=lambda page, probe, message: probe())
        demo.open_product_tab = Mock()

        demo.open_result(page)
        demo.click.assert_called_once_with("catalog", page, row)
        demo.open_product_tab.assert_called_once_with("catalog", page, link, "event")

    def test_interactive_map_requires_event_product_and_rendered_overlay(self):
        demo = Demo()
        page = Mock()
        preview = ORIGIN + EVENT_ROOT + "/shakemap/intensity"
        linked = ORIGIN + EVENT_ROOT + f"/map?shakemap-code={EVENT}&shakemap-source=atlas"
        self.assertTrue(demo.trusted_view("shakemap", preview))
        self.assertTrue(demo.trusted_view("shakemap", linked))
        self.assertFalse(is_shaking_map(preview))
        self.assertFalse(is_shaking_map(linked.replace("earthquake.usgs.gov", "example.org")))
        self.assertFalse(is_shaking_map(linked.replace(EVENT_ROOT, "/earthquakes/eventpage/wrong")))
        self.assertFalse(is_shaking_map(linked.replace("shakemap-source=atlas", "shakemap-source=us")))
        self.assertFalse(is_shaking_map(linked.replace(f"shakemap-code={EVENT}", "shakemap-code=wrong")))
        self.assertFalse(is_shaking_map(linked + "&shakemap-code=wrong"))

        demo.map_state = Mock(return_value=None)
        self.assertFalse(demo.is_view(page, "interactive", linked))
        demo.map_state.return_value = {"shaking_overlays": ["overlay.png"]}
        self.assertTrue(demo.is_view(page, "interactive", linked))
        self.assertFalse(demo.is_view(page, "interactive", preview))

    def test_manifest_uses_all_steps_once_and_only_one_gate(self):
        manifest = json.loads((ROOT / "scenarios/usgs-tohoku.json").read_text())
        steps = manifest["steps"]
        self.assertEqual(len(steps), 26)
        self.assertEqual([step["id"] for step in steps], list(BEFORE))
        self.assertEqual([index for index, step in enumerate(steps, 1) if step.get("confirm")], [24])

    def test_csv_receipt_validates_origin_query_and_duplicate_parameters(self):
        query = "starttime=2011-03-11T00%3A00%3A00&endtime=2011-03-12%2000%3A00%3A00&minmagnitude=8&format=csv"
        endpoint = "https://earthquake.usgs.gov/fdsnws/event/1/query?"
        self.assertTrue(matching_query(endpoint + query, "csv"))
        self.assertFalse(matching_query(endpoint + query, "geojson"))
        self.assertFalse(matching_query(endpoint + query + "&minmagnitude=9", "csv"))
        self.assertFalse(matching_query(endpoint + query + "&minmagnitude=", "csv"))
        self.assertFalse(matching_query((endpoint + query).replace("minmagnitude=8", "minmagnitude=7"), "csv"))
        self.assertFalse(matching_query((endpoint + query).replace("earthquake.usgs.gov", "example.org"), "csv"))

    def test_csv_content_requires_full_header_exact_event_and_single_row(self):
        sample = dict.fromkeys(CSV_HEADER, "")
        sample.update(id=EVENT, mag="9.1", time="2011-03-11T05:46:24.120Z",
                      latitude="38.297", longitude="142.373", place="Test fixture")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "query.csv"

            def write(rows, keys=CSV_HEADER):
                with path.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, keys, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)

            write([sample])
            self.assertEqual(read_export(path)["id"], EVENT)
            write([sample, sample])
            with self.assertRaisesRegex(ValueError, "exactly one"):
                read_export(path)
            write([sample], CSV_HEADER[:-1])
            with self.assertRaisesRegex(ValueError, "header"):
                read_export(path)
            write([{**sample, "id": "other"}])
            with self.assertRaisesRegex(ValueError, "did not match"):
                read_export(path)

    def test_wrong_tab_blocks_and_changed_filters_fail_after_return(self):
        demo = Demo()
        demo.input.verify_focus = Mock()
        page = Mock()
        page.is_closed.return_value = False
        cdp = Mock()
        cdp.send.return_value = {"windowId": 42}
        demo.tabs["catalog"] = page
        demo.context = Mock(pages=[page])
        demo.sessions["catalog"] = cdp
        demo.window = 42
        demo.is_view = Mock(return_value=True)
        demo.is_csv = Mock(return_value=True)
        demo.values = Mock(return_value={**FILTERS, "minmagnitude": "7"})

        page.evaluate.return_value = CATALOG
        demo.input.active_tab = Mock(return_value=Mock())
        with self.assertRaisesRegex(RouteChanged, "Return to the USGS search form"):
            demo.verify("export-csv")
        demo.input.active_tab.return_value = page
        with self.assertRaisesRegex(RouteChanged, "Restore both original UTC dates"):
            demo.verify("export-csv")
        demo.values.return_value = FILTERS
        demo.verify("export-csv")

        page.evaluate.return_value = "https://example.org/"
        with self.assertRaises(RouteChanged):
            demo.verify("export-csv")

    def test_export_retry_observes_original_receipt_without_clicking(self):
        demo = Demo()
        page = Mock()
        demo.tabs["catalog"] = page
        demo.verify = Mock()
        demo.active = Mock(return_value=page)
        demo.click = Mock()
        demo.status = Mock()
        demo.record = Mock()
        demo.search_control = Mock(return_value=Mock())
        demo.wait = Mock(side_effect=RuntimeError("No receipt yet"))

        def dispatch(*args, before_click):
            before_click()

        demo.click.side_effect = dispatch
        demo.check_query = Mock()
        demo.is_csv = Mock(return_value=True)
        demo.values = Mock(return_value=FILTERS)
        with tempfile.TemporaryDirectory() as directory:
            demo.download_dir = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "No receipt yet"):
                demo.run("export-csv")
            demo.wait.side_effect = None
            demo.wait.return_value = {"name": "query.csv"}
            demo.run("export-csv")

        demo.click.assert_called_once()


if __name__ == "__main__":
    unittest.main()

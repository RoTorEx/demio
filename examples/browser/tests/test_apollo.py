"""Offline checks of the route model and adapter protocol boundaries.

Run from the demo folder:  python3 -B -m unittest discover -s tests -v
No browser, network or native input is used: pages are fakes, and the native
tab helper is replaced so that any attempted input is recorded and asserted.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

DEMO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEMO))
SCENARIO = json.loads((DEMO / "scenarios/apollo-provenance.json").read_text())

import apollo  # noqa: E402
import browser_input  # noqa: E402
from apollo_route import EXPECTED, SHOWN_TAB, STEPS, Route  # noqa: E402

R = Route(SCENARIO["parameters"])
SECTION = R.article + "#" + R.section_anchor
FILE = R.file
NASA = "https://images.nasa.gov/details/as11-40-5948"


class FakePage:
    def __init__(self, url, visible=False, focused=False):
        self.url, self.visible, self.focused, self.closed = url, visible, focused, False
        self.inputs = []

    def is_closed(self):
        return self.closed

    def title(self):
        return self.url.rsplit("/", 1)[-1]

    def evaluate(self, script, *args):
        if script == "!document.hidden":
            return self.visible
        if script == apollo.STATES_JS:
            return [self.url, self.visible, self.focused]
        if "innerText" in script:
            return "AS11-40-5948 as11-40-5948 EASEP"
        raise AssertionError("unexpected page script in a read-only check")

    def wait_for_function(self, script, *, timeout):
        assert self.visible and '!document.hidden' in script

    def __getattr__(self, name):  # any input API on a page is a test failure
        raise AssertionError(f"page.{name} used during a read-only operation")


class FakeContext:
    def __init__(self, pages):
        self.pages = pages


def adapter_with(urls, active, session):
    with patch.dict(os.environ, DEMIO_PARAMETERS=json.dumps(SCENARIO["parameters"])):
        walkthrough = apollo.Apollo()
    pages = [FakePage(url, index == active, index == active) for index, url in enumerate(urls)]
    walkthrough.context = FakeContext(list(pages))
    walkthrough.tabs = list(pages)
    walkthrough.input.focus_required = False
    walkthrough.evidence.open(session)
    return walkthrough, pages


def call(walkthrough, request):
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
        apollo.handle(walkthrough, request)
    return [json.loads(line) for line in output.getvalue().splitlines()]


class RouteModel(unittest.TestCase):
    def test_scenario_steps_match_adapter(self):
        ids = [step["id"] for step in SCENARIO["steps"]]
        self.assertEqual(ids, STEPS)
        self.assertEqual(len(ids), 24)
        self.assertEqual(len(set(ids)), 24)
        self.assertRegex(SCENARIO["id"], r"^[A-Za-z0-9]{6}$")
        source = (DEMO / "apollo.py").read_text()
        for step in STEPS:
            self.assertIn(step, EXPECTED)
            self.assertIn(step, SHOWN_TAB)
            self.assertIn(f'step == "{step}"', source, step)
        gated = [step["id"] for step in SCENARIO["steps"] if step.get("confirm")]
        self.assertEqual(gated, ["return-commons"])

    def test_urls(self):
        self.assertEqual(R.article, "https://en.wikipedia.org/wiki/Apollo_11")
        self.assertEqual(R.item, "https://www.wikidata.org/wiki/Q43653")
        self.assertEqual(R.gallery, "https://commons.wikimedia.org/wiki/Apollo_11")
        self.assertEqual(R.file_path, "/wiki/File:Aldrin_Looks_Back_at_Tranquility_Base_-_GPN-2000-001102.jpg")
        self.assertTrue(R.matches("nasa", NASA))
        self.assertTrue(R.matches("nasa", "https://images.nasa.gov/details/AS11-40-5948/"))
        self.assertFalse(R.matches("nasa", "https://images.nasa.gov/details/as11-40-5949"))
        self.assertTrue(R.matches("gallery", R.gallery + "#/media/File:x.jpg"))
        self.assertFalse(R.matches("section", R.article + "#Lunar_ascent"))

    def test_wrong_tab_detour_after_wikidata(self):
        tabs = [(SECTION, True), (R.item, False)]
        message = R.problem("show-start-time", tabs)
        self.assertTrue(message.startswith("Route changed:"))
        self.assertIn("second tab (Wikidata)", message)
        self.assertIsNone(R.problem("show-start-time", [(SECTION, False), (R.item, True)]))

    def test_wrong_tab_detour_after_nasa(self):
        views = [SECTION, R.item, FILE, NASA]
        message = R.problem("nasa-record", [(u, i == 2) for i, u in enumerate(views)])
        self.assertIn("fourth tab (NASA)", message)
        self.assertIsNone(R.problem("nasa-record", [(u, i == 3) for i, u in enumerate(views)]))
        # Return-to-Wikipedia requires the Commons tab that the confirmed step left active.
        self.assertIn("third tab", R.problem("return-wikipedia", [(u, i == 3) for i, u in enumerate(views)]))

    def test_original_views_are_protected(self):
        moved = [(R.article + "#Background", False), (R.item, True)]
        self.assertIn("first tab (Wikipedia)", R.problem("show-item", moved))
        self.assertIn("extra", R.problem("show-item", [(SECTION, False), (R.item, True), ("x", False)]))
        self.assertIn("closed", R.problem("show-item", [(R.item, True)]))
        self.assertIn("extra", R.problem("show-item", None))


class Protocol(unittest.TestCase):
    def setUp(self):
        session = tempfile.TemporaryDirectory()
        self.addCleanup(session.cleanup)
        self.session = session.name
        self.posted = []
        self.original = browser_input.native_input
        browser_input.native_input = lambda *args: self.posted.append(args)

    def tearDown(self):
        browser_input.native_input = self.original

    def test_detour_locks_then_check_route_recovers(self):
        walkthrough, pages = adapter_with([SECTION, R.item], active=0, session=self.session)
        reply = call(walkthrough, {"id": 7, "op": "verify", "step": "show-start-time"})[-1]
        self.assertEqual(reply["id"], 7)
        self.assertFalse(reply["ok"])
        self.assertTrue(reply["route_changed"])
        self.assertIn("Route changed", reply["error"])
        # Forward is also refused: run verifies before any input.
        reply = call(walkthrough, {"id": 8, "op": "run", "step": "show-start-time"})[-1]
        self.assertTrue(reply["route_changed"])
        pages[0].visible = pages[0].focused = False
        pages[1].visible = pages[1].focused = True
        reply = call(walkthrough, {"id": 9, "op": "restore", "step": "show-start-time"})[-1]
        self.assertEqual(reply, {"id": 9, "event": "done", "ok": True})
        self.assertEqual(self.posted, [])
        log = (Path(self.session) / "checkpoints.jsonl").read_text().splitlines()
        self.assertTrue(any('"route_changed"' in line or "Route changed" in line for line in log))

    def test_confirm_step_sends_pending_status_before_done(self):
        urls = [SECTION, R.item, FILE, NASA]
        walkthrough, pages = adapter_with(urls, active=3, session=self.session)
        walkthrough.input.chrome_pid = 4242

        def fake_switch(operation, pid, number):
            self.assertEqual(operation, 'select-tab')
            self.posted.append((pid, number))
            for index, page in enumerate(pages):
                page.visible = page.focused = index == number - 1
        browser_input.native_input = fake_switch
        walkthrough.id_row = lambda page: ("row", {"id_label": "Alternative identifier"})
        walkthrough.hover = lambda page, target, view: None
        events = call(walkthrough, {"id": 21, "op": "run", "step": "return-commons", "session_dir": self.session})
        self.assertEqual(self.posted, [(4242, 3)])
        self.assertEqual(events[-1], {"id": 21, "event": "done", "ok": True})
        pending = [e for e in events[:-1] if e.get("waiting")]
        self.assertTrue(pending and "Confirm" in pending[-1]["detail"])
        self.assertTrue(all(e["id"] == 21 for e in events))

    def test_check_route_resumes_the_already_open_wikidata_tab(self):
        walkthrough, pages = adapter_with([SECTION, R.item], active=0, session=self.session)
        walkthrough.input.chrome_pid = 4242
        walkthrough.input.native_controls = True
        selected = 1
        for page in pages:
            page.visible = page.focused = True

        def select_tab(operation, pid, number):
            nonlocal selected
            if operation == "selected-tab":
                self.assertEqual(number, len(pages))
                return json.dumps([selected, [pages[selected - 1].title()]])
            self.posted.append((operation, pid, number))
            selected = number

        browser_input.native_input = select_tab
        pages[1].wait_for_url = lambda matches, **options: self.assertTrue(matches(R.item))
        walkthrough.verify_item = lambda page: (None, {"item_heading": "Apollo 11 (Q43653)"})
        request = {"id": 42, "op": "verify", "step": "open-wikidata"}
        self.assertTrue(call(walkthrough, request)[-1]["route_changed"])
        self.assertTrue(call(walkthrough, {**request, "op": "restore"})[-1]["ok"])
        self.assertTrue(call(walkthrough, {**request, "op": "run"})[-1]["ok"])
        self.assertEqual(self.posted, [("select-tab", 4242, 2)])
        self.assertEqual(walkthrough.tabs, pages)

    def test_back_preview_is_read_only(self):
        walkthrough, pages = adapter_with([SECTION, R.item, FILE], active=2, session=self.session)
        for step in ("open-section", "show-item", "show-summary"):
            events = call(walkthrough, {"id": 30, "op": "preview", "step": step})
            self.assertTrue(events[-1]["ok"])
        self.assertEqual(self.posted, [])
        self.assertEqual([p.url for p in pages], [SECTION, R.item, FILE])

    def test_native_tab_helper_rejects_unowned_targets(self):
        walkthrough, pages = adapter_with([SECTION, R.item], active=0, session=self.session)
        with self.assertRaises(apollo.RouteChanged):
            walkthrough.input.select_tab(walkthrough.context, pages, FakePage(NASA))
        self.assertEqual(self.posted, [])

    def test_adapter_process_speaks_json_lines_only(self):
        import subprocess

        requests = [{"id": 1, "op": "preview", "step": "show-item"},
                    {"id": 2, "op": "verify", "step": "show-item"},
                    {"id": 3, "op": "cleanup", "step": None}]
        result = subprocess.run(
            [sys.executable, "-B", "-u", str(DEMO / "apollo.py")],
            input="".join(json.dumps(r) + "\n" for r in requests), capture_output=True, text=True,
            timeout=30, cwd=str(DEMO), env={**os.environ, "DEMIO_SESSION_DIR": self.session,
                                        "DEMIO_PARAMETERS": json.dumps(SCENARIO["parameters"])},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        done = [r for r in replies if r["event"] == "done"]
        self.assertEqual([r["id"] for r in done], [1, 2, 3])
        self.assertTrue(done[0]["ok"])
        self.assertTrue(done[1]["route_changed"])  # no browser yet: a clear route message, not a crash

    def test_nasa_gate_waits_for_decoded_id_image_after_caption(self):
        walkthrough, pages = adapter_with([SECTION, R.item, FILE, NASA], active=3, session=self.session)
        medium = "https://images-assets.nasa.gov/image/as11-40-5948/as11-40-5948~medium.jpg"
        caption = {"title": True, "heading": None, "id_shown": True}
        states = iter([
            {**caption, "image": None},  # caption rendered, medium image not decoded yet
            {**caption, "image": {"src": "https://images.nasa.gov/logo.png", "id_in_src": False}},
            {**caption, "image": {"src": medium, "w": 640, "h": 640, "id_in_src": True, "decoded": True}},
        ])
        polls = []
        walkthrough.nasa_state = lambda page: polls.append(1) or next(states)
        walkthrough.hover = lambda page, target, view: None

        class Title:
            first = property(lambda self: self)
            filter = lambda self, **kw: self
            count = lambda self: 1

        class NasaPage:
            get_by_text = lambda self, text: Title()
            wait_for_timeout = lambda self, ms: None

        walkthrough.request = {"id": 40}
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            facts = walkthrough.nasa_ready(NasaPage())
        self.assertEqual(len(polls), 3)
        self.assertEqual(facts["image"]["src"], medium)
        waits = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertTrue(waits and all(w.get("waiting") for w in waits))

    def test_narration_is_short(self):
        for step in SCENARIO["steps"]:
            spoken = re.sub(r"<[^>]*>", "", step["say"]).strip()
            self.assertLessEqual(len(spoken.split()), 16, step["id"])


if __name__ == "__main__":
    unittest.main()

"""Live USGS route. Playwright inspects the owned browser and supplies starter input."""
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, unquote, urlsplit

from browser_input import BLANK_TABS, CHROME, BrowserInput, RouteChanged, native_input


ORIGIN = "https://earthquake.usgs.gov"
CATALOG = ORIGIN + "/earthquakes/search/"
EVENT = "official20110311054624120_30"
EVENT_ROOT = "/earthquakes/eventpage/" + EVENT
SHAKEMAP_SOURCE = "atlas"
DOWNLOADS = "chrome://downloads/"
FDSN_PATH = "/fdsnws/event/1/query"
FILTERS = {"starttime": "2011-03-11 00:00:00", "endtime": "2011-03-12 00:00:00", "minmagnitude": "8"}
CSV_NAME = "query.csv"
CSV_HEADER = "time latitude longitude depth mag magType nst gap dmin rms net id updated place type horizontalError depthError magError magNst status locationSource magSource".split()
EVENT_LABEL = re.compile(r"\bTohoku\b", re.I)
MAGNITUDE = re.compile(r"(?<![\d.])9\.1(?![\d.])")
ORIGIN_VALUES = {
    "time": re.compile(r"2011-03-11[ T]05:46:24(?:\.120)?(?:\s*(?:Z|UTC))?(?![\d.])"),
    "latitude": re.compile(r"(?<![\d.-])38\.297(?:0+)?(?!\d)(?!\s*°?\s*S\b)"),
    "longitude": re.compile(r"(?<![\d.-])142\.373(?:0+)?(?!\d)(?!\s*°?\s*W\b)"),
}
FORM = "#fdsn-search-form"
ZOOM_IN = (
    ".leaflet-control-zoom-in, .maplibregl-ctrl-zoom-in, .mapboxgl-ctrl-zoom-in, "
    'button[title="Zoom in" i], button[aria-label="Zoom in" i]'
)

# The expected active context immediately before each action.
BEFORE = {
    "open-catalog": ("catalog", "blank"),
    "enter-start": ("catalog", "form"), "enter-end": ("catalog", "form"),
    "enter-magnitude": ("catalog", "form"), "show-map-output": ("catalog", "form"),
    "search-map": ("catalog", "form"),
    "open-event": ("catalog", "results"),
    "verify-event": ("event", "executive"), "open-origin": ("event", "executive"),
    "verify-origin": ("event", "origin"), "open-shakemap": ("event", "origin"),
    "load-interactive": ("shakemap", "shakemap"),
    "zoom-map": ("shakemap", "interactive"), "show-legend": ("shakemap", "interactive"),
    "select-catalog": ("shakemap", "legend"),
    "return-form": ("catalog", "results"), "check-query": ("catalog", "form"),
    "show-csv-output": ("catalog", "form"), "select-csv": ("catalog", "form"),
    "export-csv": ("catalog", "form"), "await-csv": ("catalog", "form"),
    "open-downloads": ("catalog", "form"),
    "verify-csv": ("downloads", "downloads"), "confirm-match": ("downloads", "downloads"),
    "show-preserved-query": ("event", "origin"),
    "close-owned-tabs": ("catalog", "form"),
}
QUERY_STEPS = {
    "show-map-output", "search-map", "show-csv-output", "select-csv",
    "export-csv", "await-csv", "open-downloads", "close-owned-tabs",
}
CSV_STEPS = {"export-csv", "await-csv", "open-downloads"}
VIEW_NAMES = {
    "blank": "the blank catalog tab", "form": "the USGS search form in tab one",
    "results": "the USGS Map and List results in tab one",
    "executive": "the Tohoku event overview in tab two", "origin": "Tohoku Origin in tab two",
    "shakemap": "Tohoku ShakeMap in tab three", "interactive": "the interactive ShakeMap in tab three",
    "legend": "the Tohoku ShakeMap legend in tab three",
    "downloads": "the completed export in Chrome Downloads",
}


def usgs_path(url):
    parts = urlsplit(url)
    return parts.path.rstrip("/") if (parts.scheme, parts.netloc) == ("https", "earthquake.usgs.gov") else ""


def is_shaking_map(url):
    if usgs_path(url) != EVENT_ROOT + "/map":
        return False
    params = parse_qs(urlsplit(url).query, keep_blank_values=True)
    return params.get("shakemap-code") == [EVENT] and params.get("shakemap-source") == [SHAKEMAP_SOURCE]


def utc(value):
    value = datetime.fromisoformat(value.removesuffix("Z"))
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def matching_query(url, output):
    path = usgs_path(url)
    if path not in (FDSN_PATH, f"{FDSN_PATH}.{output}"):
        return False
    params = parse_qs(urlsplit(url).query, keep_blank_values=True)
    default_format = output if path.endswith("." + output) else "geojson"
    try:
        return (
            params.get("format", [default_format]) == [output]
            and all(len(params[key]) == 1 and utc(params[key][0]) == utc(FILTERS[key])
                    for key in ("starttime", "endtime"))
            and len(params["minmagnitude"]) == 1
            and float(params["minmagnitude"][0]) == 8
        )
    except (KeyError, ValueError):
        return False


def map_search_signature(url):
    if usgs_path(url) != "/earthquakes/map":
        return None
    values = parse_qs(urlsplit(url).query)
    if values.get("range") != ["search"] or values.get("currentFeatureId", [EVENT]) != [EVENT]:
        return None
    try:
        params = json.loads(values["search"][0])["params"]
        if not isinstance(params, dict):
            return None
        if (utc(params["starttime"]) != utc(FILTERS["starttime"])
                or utc(params["endtime"]) != utc(FILTERS["endtime"])
                or float(params["minmagnitude"]) != 8):
            return None
        return params
    except (KeyError, ValueError, TypeError, IndexError):
        return None


def read_export(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != CSV_HEADER:
            raise ValueError("The export did not have the official USGS event CSV header.")
        row = next(rows, None)
        if not row or None in row or None in row.values() or next(rows, None) is not None:
            raise ValueError("Expected exactly one complete USGS CSV row.")
    if (row["id"], row["mag"], row["time"], row["latitude"], row["longitude"]) != (
        EVENT, "9.1", "2011-03-11T05:46:24.120Z", "38.297", "142.373"
    ):
        raise ValueError("The CSV row did not match the selected Tohoku event.")
    return {key: row[key] for key in ("id", "mag", "time", "latitude", "longitude", "place")}


def emit(request, event, **fields):
    print(json.dumps({"id": request["id"], "event": event, **fields}), flush=True)


class GuardedInput(BrowserInput):
    """Use the starter pacing and recheck the bound tab during each input sequence."""

    def __init__(self):
        super().__init__(headless=False, focus_required=True)
        self.guard = None

    def verify_focus(self):
        super().verify_focus()
        if self.guard:
            self.guard()


class Demo:
    def __init__(self):
        self.input = GuardedInput()
        self.playwright = self.context = None
        self.tabs = {}
        self.sessions = {}
        self.window = None
        self.session = None
        self.progress = {}
        self.export_started = False
        self.downloads = []
        self.download_events = {}
        self.map_query = None
        self.map_response = None
        self.shaking_coverage = None
        self.results_url = None
        self.advanced = None
        self.initial_values = None
        self.reopened_values = None
        self.event_caption = None
        self.closed_tabs = []
        self.file_hash = None
        self.row = None
        self.request = None
        self.last_active = None
        self.closing = False

    def status(self, detail, waiting=False):
        emit(self.request, "status", detail=detail, waiting=waiting)

    def check(self):
        if sys.platform != "darwin" or not CHROME.is_file():
            raise RuntimeError("This route requires macOS and Google Chrome in /Applications.")
        try:
            import playwright.sync_api
        except ImportError as error:
            raise RuntimeError("Install the pinned Playwright dependency from requirements.txt (see README).") from error
        native_helper = os.environ.get("DEMIO_NATIVE_INPUT")
        if not native_helper or not Path(native_helper).is_file():
            raise RuntimeError("Use the Demio presenter bundle with its demio-overlay native input helper.")
        native_input("check")

    def prepare(self, session):
        if os.environ.get("DEMIO_TERMINAL_CONTROLS") == "1" or os.environ.get("DEMIO_INTERACTIVE_TERMINAL") == "1":
            raise RuntimeError("Launch this visible route with the Demio presenter window.")
        native_input("desktop")
        self.check()
        from playwright.sync_api import sync_playwright

        self.session = Path(session).resolve(strict=True)
        self.download_dir = self.session / "exports"
        self.download_dir.mkdir(mode=0o700)
        self.csv = self.download_dir / CSV_NAME
        self.input.stop_path = self.session / "stopping"
        self.playwright = sync_playwright().start()
        self.context = self.playwright.chromium.launch_persistent_context(
            str(self.session / "chrome-profile"), channel="chrome", headless=False,
            viewport={"width": 1280, "height": 800}, locale="en-US", color_scheme="light",
            downloads_path=str(self.download_dir),
            args=["--lang=en-US", "--window-size=1280,900", "--disable-sync", "--no-first-run"],
        )
        self.context.set_default_timeout(5000)
        self.input.track_focus(self.session, native_controls=True)
        if len(self.context.pages) != 1 or self.context.pages[0].url not in BLANK_TABS:
            raise RuntimeError("Start expected one empty tab in the isolated Chrome profile.")
        catalog = self.context.pages[0]
        cdp = self.adopt("catalog", catalog)
        # Keep Chrome's real filename in its Downloads UI and in the owned export directory.
        cdp.on("Browser.downloadWillBegin", self.download_begin)
        cdp.on("Browser.downloadProgress", self.download_progress)
        cdp.send("Browser.setDownloadBehavior", {
            "behavior": "allow", "downloadPath": str(self.download_dir), "eventsEnabled": True
        })
        catalog.on("download", self.observe_download)
        catalog.on("response", self.observe_map_response)
        self.record("prepare", {"start": "one blank tab"})

    def adopt(self, name, page):
        cdp = self.context.new_cdp_session(page)
        window = cdp.send("Browser.getWindowForTarget")["windowId"]
        if self.window is None:
            self.window = window
        if window != self.window:
            raise RouteChanged("Return to the original owned Chrome window.")
        self.tabs[name] = page
        self.sessions[name] = cdp
        return cdp

    def download_begin(self, event):
        self.download_events[event["guid"]] = {"url": event["url"], "name": event["suggestedFilename"]}

    def download_progress(self, event):
        self.download_events.setdefault(event["guid"], {}).update(state=event["state"])

    def observe_download(self, download):
        self.downloads.append(download)

    def observe_map_response(self, response):
        if response.ok and self.request and self.request.get("step") == "search-map":
            if matching_query(response.url, "geojson"):
                self.map_query = response.url
                self.map_response = response

    def live_tabs(self):
        known = {page for page in self.tabs.values() if not page.is_closed()}
        if set(self.context.pages) != known:
            raise RouteChanged("Close the extra tab or window in the isolated Chrome profile, then choose Check route.")
        if not self.closing and len(known) != len(self.tabs):
            raise RouteChanged("An owned tab was closed. Stop and start a new run.")
        return known

    def active(self, name, view=None):
        self.input.verify_focus()
        page = self.tabs.get(name)
        if page is None or page.is_closed():
            raise RouteChanged("An owned Chrome tab is missing. Stop and start a new run.")
        try:
            url = page.evaluate("location.href")
            window = self.sessions[name].send("Browser.getWindowForTarget")["windowId"]
            self.live_tabs()
            selected = self.input.active_tab(self.context, self.tabs.values())
        except RouteChanged:
            raise
        except Exception as error:
            raise RouteChanged("Wait for the owned Chrome view to settle, then choose Check route.") from error
        if (selected is not page or window != self.window or not self.trusted_view(name, url)
                or (view and not self.is_view(page, view, url))):
            target = VIEW_NAMES.get(view, "the " + name + " tab")
            raise RouteChanged(f"Return to {target}, then choose Check route.")
        self.last_active = name
        return page

    def trusted_view(self, name, url):
        path = usgs_path(url)
        if name == "catalog":
            return url in BLANK_TABS or path in ("/earthquakes/search", "/earthquakes/map")
        if name == "downloads":
            return url == DOWNLOADS
        if name == "event":
            return path in (EVENT_ROOT, EVENT_ROOT + "/executive", EVENT_ROOT + "/origin") or path.startswith(
                EVENT_ROOT + "/origin/"
            )
        prefix = EVENT_ROOT + "/shakemap"
        return name == "shakemap" and (path == prefix or path.startswith(prefix + "/") or is_shaking_map(url))

    def is_view(self, page, view, url=None):
        url = url or page.url
        path = usgs_path(url)
        if view == "blank":
            return url in BLANK_TABS
        if view == "form":
            return path == "/earthquakes/search" and page.locator(FORM + " #starttime").is_visible()
        if view == "results":
            return (
                bool(self.map_query) and map_search_signature(url) is not None
                and (self.results_url is None
                     or map_search_signature(url) == map_search_signature(self.results_url))
                and page.locator(".leaflet-container").filter(visible=True).count() > 0
                and (self.result_row(page) is not None or
                     (self.results_url is not None and self.event_link(page) is not None))
            )
        if view == "downloads":
            return url == DOWNLOADS and page.locator("downloads-manager").is_visible()
        if view == "executive":
            return path in (EVENT_ROOT, EVENT_ROOT + "/executive") and self.event_label(page) is not None
        if view == "origin":
            return (path == EVENT_ROOT + "/origin" or path.startswith(EVENT_ROOT + "/origin/")) and (
                self.event_label(page) is not None or page.get_by_text("Origin", exact=True).first.is_visible()
            )
        if view in ("shakemap", "interactive", "legend"):
            if view == "shakemap" and (path == EVENT_ROOT + "/shakemap" or path.startswith(EVENT_ROOT + "/shakemap/")):
                return self.interactive_control(page) is not None
            if not is_shaking_map(url) or self.map_state(page) is None:
                return False
            if view == "legend":
                return self.legend(page) is not None
            return True
        return False

    @contextmanager
    def input_on(self, name, page):
        url = page.url

        def guard():
            try:
                present, visible = page.evaluate("() => [location.href, !document.hidden]")
                signature = map_search_signature(url) if name == "catalog" else None
                same_view = visible and (present == url or
                                        (signature is not None and signature == map_search_signature(present)))
            except Exception as error:
                raise RouteChanged(f"Return to the {name} tab, then choose Check route.") from error
            if not same_view:
                raise RouteChanged(f"Return to the {name} tab, then choose Check route.")

        self.input.guard = guard
        try:
            yield
        finally:
            self.input.guard = None

    def click(self, name, page, control, *, before_click=None, **options):
        self.active(name)

        def check():
            self.active(name)
            if before_click:
                before_click()

        with self.input_on(name, page):
            self.input.click(page, control, before_click=check, **options)

    def wait(self, page, probe, message, timeout=32):
        deadline = time.monotonic() + timeout
        while True:
            if self.input.stop_path.exists():
                raise RuntimeError("Scenario stopped.")
            if page.is_closed():
                raise RouteChanged("An owned tab was closed. Stop and start a new run.")
            try:
                result = probe()
                if result:
                    return result
            except RouteChanged:
                raise
            except Exception as error:
                if "Execution context was destroyed" not in str(error):
                    raise
            if time.monotonic() >= deadline:
                raise RuntimeError(message)
            page.wait_for_timeout(180)

    def select_tab(self, source, target):
        self.active(source)
        target_page = self.tabs[target]
        if target_page.is_closed():
            raise RouteChanged("The destination tab was closed. Stop and start a new run.")
        if not self.trusted_view(target, target_page.url):
            raise RouteChanged(f"Restore the {target} tab to its original view.")
        if self.sessions[target].send("Browser.getWindowForTarget")["windowId"] != self.window:
            raise RouteChanged("Put the destination tab back in the owned Chrome window.")
        self.input.select_tab(self.context, self.tabs.values(), target_page)
        return self.active(target)

    def values(self, page):
        return {key: page.locator(f"{FORM} #{key}").input_value(timeout=1000) for key in FILTERS}

    def other_filters(self, page):
        return page.locator(FORM).evaluate(
            """(form, chosen) => {
                const csv = form.querySelector('#output-format-csv');
                return Array.from(form.elements).filter(e =>
                    !e.disabled && !chosen.includes(e.id) &&
                    !['submit','reset','button','fieldset'].includes(e.type) &&
                    !(e.type === 'radio' && csv &&
                      (e.id.startsWith('output-format-') || (csv.name && e.name === csv.name)))
                ).map(e => [e.id, e.name, e.type, e.value,
                            e.type === 'checkbox' || e.type === 'radio' ? e.checked : null]);
            }""", list(FILTERS)
        )

    def check_query(self, page, advanced=False):
        values = self.values(page)
        if values != FILTERS:
            raise RouteChanged("Restore both original UTC dates and minimum magnitude 8, then choose Check route.")
        if advanced and self.advanced != self.other_filters(page):
            raise RouteChanged("Restore the original advanced filters, then choose Check route.")
        return values

    def enter(self, page, key):
        field = page.locator(f"{FORM} #{key}")
        self.active("catalog", "form")
        with self.input_on("catalog", page):
            self.input.click(page, field)
            self.input.verify_focus()
            page.keyboard.press("Meta+A")
            self.input.verify_focus()
            page.keyboard.press("Backspace")
            self.input.type_text(field, FILTERS[key])
        if field.input_value() != FILTERS[key]:
            raise RuntimeError(f"Chrome did not retain the expected {key} value.")

    def show_elements(self, name, page, elements):
        def boxes(controls):
            return [control.bounding_box(timeout=1000) for control in controls]

        def scroll_to(controls):
            height = page.viewport_size["height"]
            for _ in range(14):
                rects = boxes(controls)
                if any(rect is None for rect in rects):
                    raise RuntimeError("The expected live evidence lost its visible position.")
                top = min(rect["y"] for rect in rects)
                bottom = max(rect["y"] + rect["height"] for rect in rects)
                if 0 <= top and bottom <= height:
                    return
                delta = round((top + bottom - height) / 2)
                if abs(delta) < 60:
                    delta = -60 if top < 0 else 60
                self.active(name)
                with self.input_on(name, page):
                    self.input.wheel(page, max(-540, min(540, delta)))
            raise RuntimeError("The expected live evidence did not scroll into view.")

        rects = boxes(elements)
        if all(rects) and max(r["y"] + r["height"] for r in rects) - min(
            r["y"] for r in rects
        ) < page.viewport_size["height"] - 60:
            scroll_to(elements)
        else:
            for element in elements:
                scroll_to([element])
                page.wait_for_timeout(400)

    def show_query(self, page):
        self.show_elements("catalog", page, [page.locator(f"{FORM} #{key}") for key in FILTERS])
        return self.check_query(page, advanced=True)

    def csv_label(self, page):
        return page.locator(f'{FORM} label[for="output-format-csv"]')

    def output(self, page):
        control = page.get_by_text("Output Options", exact=True).filter(visible=True).first
        if self.csv_label(page).is_visible():
            self.click("catalog", page, control)
            self.csv_label(page).wait_for(state="hidden")
        self.click("catalog", page, control)
        self.csv_label(page).wait_for(state="visible")

    def is_csv(self, page):
        return page.locator(f"{FORM} #output-format-csv").is_checked(timeout=1000)

    def map_output(self, page):
        label = page.locator(f'{FORM} label[for="output-format-maplist"]')
        if not label.is_visible() or not label.evaluate("(e) => Boolean(e.control && e.control.checked)"):
            raise RouteChanged("Open Output Options and select Map and List, then choose Check route.")

    def search_control(self, page):
        form = page.locator(FORM)
        submit = form.locator('button[type="submit"], input[type="submit"], button:not([type])').filter(
            visible=True
        ).and_(form.get_by_role("button", name="Search", exact=True)).last
        action, method, target = submit.evaluate("""button => [
            button.hasAttribute('formaction') ? button.formAction : button.form.action,
            button.hasAttribute('formmethod') ? button.formMethod : button.form.method,
            button.hasAttribute('formtarget') ? button.formTarget : button.form.target
        ]""")
        if (action, method, target) != (ORIGIN + FDSN_PATH, "get", ""):
            raise RouteChanged("Return to the original USGS search form.")
        return submit

    def guard_map_search(self, page):
        self.search_control(page)
        self.check_query(page, advanced=True)
        self.map_output(page)

    def return_to_form(self, page):
        search = map_search_signature(self.results_url or "")
        if search is None or map_search_signature(page.url) != search:
            raise RouteChanged("Return to the original USGS Map and List results.")
        link = page.get_by_role("link", name="Modify current search", exact=True)
        if not link.is_visible():
            settings = page.get_by_role("button", name=re.compile(r"\bSettings$", re.I))
            self.click("catalog", page, settings)
            link.wait_for(state="visible", timeout=6500)

        def guard_modify_link():
            url, target = link.evaluate("a => [a.href, a.target]")
            try:
                params = json.loads(unquote(urlsplit(url).fragment))["search"]["params"]
            except (KeyError, TypeError, ValueError):
                params = None
            if target not in ("", "_self") or usgs_path(url) != "/earthquakes/search" or params != search:
                raise RouteChanged("Show Modify current search for the original USGS query.")

        self.click("catalog", page, link, before_click=guard_modify_link,
                   scroll_region=page.locator("usgs-settings > section"))
        self.wait(page, lambda: self.is_view(page, "form"),
                  "Modify current search did not show the original USGS search form.")
        self.active("catalog", "form")

    def event_link(self, page):
        links = page.locator("a[href]").filter(visible=True)
        hrefs = links.evaluate_all(
            """(links, key) => links.filter(a => a.pathname.split('/').includes(key))
                                  .map(a => [a.getAttribute('href'), a.href])""", EVENT
        )
        for raw, url in hrefs:
            if usgs_path(url) in (EVENT_ROOT, EVENT_ROOT + "/executive"):
                return page.locator(f"a[href={json.dumps(raw)}]:visible").first
        return None

    def result_row(self, page):
        rows = page.locator("div.event-item").filter(has_text=EVENT_LABEL, visible=True)
        for row in rows.all():
            box = row.bounding_box(timeout=1000)
            if box and 0 <= box["y"] < page.viewport_size["height"]:
                return row
        return None

    def open_result(self, page):
        link = self.event_link(page)
        if link is None:
            row = self.result_row(page)
            if row is None:
                raise RouteChanged("Show the Tohoku entry in the live catalog list.")
            self.click("catalog", page, row)
            link = self.wait(page, lambda: self.event_link(page),
                             "The selected catalog entry did not show its official event link.")
            self.results_url = page.url
        return self.open_product_tab("catalog", page, link, "event")

    def event_label(self, page):
        for candidate in page.get_by_role("heading").filter(has_text=EVENT_LABEL).filter(visible=True).all():
            if MAGNITUDE.search(candidate.inner_text(timeout=1000)):
                return candidate
        title = page.get_by_text(re.compile(r"(?:M\s*)?9\.1\s*[-–—]\s*.*Tohoku", re.I)).filter(visible=True)
        return title.first if title.count() else None

    def show_event(self, page):
        label = self.event_label(page)
        path = usgs_path(page.url)
        if label is None or not (path == EVENT_ROOT or path.startswith(EVENT_ROOT + "/")):
            raise RouteChanged("Show the official Tohoku M9.1 event in tab two.")
        text = " ".join(label.inner_text(timeout=1000).split())
        if not (EVENT_LABEL.search(text) and MAGNITUDE.search(text)):
            raise RuntimeError("The event label did not identify the M9.1 Tohoku earthquake.")
        return text

    def product_link(self, page, product):
        links = page.get_by_role("link", name=product, exact=True).filter(visible=True)
        for link in links.all():
            path = usgs_path(link.evaluate("(a) => a.href"))
            prefix = EVENT_ROOT + "/" + product.lower()
            if path == prefix or path.startswith(prefix + "/"):
                return link
        return None

    def open_owned_tab(self, name, href):
        count = len(self.tabs) + 1
        with self.context.expect_page(timeout=12000) as opened:
            native_input("new-tab", self.input.chrome_pid)
            selected, _ = json.loads(native_input("selected-tab", self.input.chrome_pid, count))
            address = native_input("tab-address", self.input.chrome_pid)
            if selected != count or (address and address not in BLANK_TABS):
                raise RouteChanged(f"Select the new blank tab for {name}, then choose Check route.")
            native_input("address", self.input.chrome_pid, href)
        target = opened.value
        self.adopt(name, target)
        return target

    def open_product_tab(self, source, page, link, name):
        if link is None:
            raise RuntimeError(f"The visible link for {name} was not found.")
        href = link.evaluate("(a) => a.href")
        if not self.trusted_view(name, href):
            raise RouteChanged(f"Show the official USGS link for {name}.")
        self.show_elements(source, page, [link])
        if name not in self.tabs:
            self.active(source)
            target = self.open_owned_tab(name, href)
        else:
            target = self.tabs[name]
            self.input.select_tab(self.context, self.tabs.values(), target)
            if target.url in BLANK_TABS:
                native_input("address", self.input.chrome_pid, href)
            elif not self.trusted_view(name, target.url):
                raise RouteChanged(f"Return to the original USGS tab for {name}, then choose Check route.")
        def ready():
            if not self.trusted_view(name, target.url):
                return None
            try:
                return self.active(name)
            except RouteChanged:
                # Chrome's accessible title can lag the navigation on a new tab.
                self.input.verify_focus()
                self.live_tabs()
                return None

        self.status(f"Waiting for the official {name} view.", waiting=True)
        return self.wait(target, ready, f"The {name} tab did not show its expected USGS view.")

    def observe_origin(self, page):
        rows = page.locator("body").inner_text(timeout=3000)
        values = {}
        elements = []
        for key, pattern in ORIGIN_VALUES.items():
            match = pattern.search(rows)
            if not match:
                raise RuntimeError(f"The live Origin view did not show the expected {key}.")
            values[key] = match.group()
            candidates = page.get_by_text(pattern).filter(visible=True)
            if candidates.count():
                elements.append(candidates.first)
        if not elements:
            raise RuntimeError("The expected Origin fields were not visible.")
        self.show_elements("event", page, elements)
        return values

    def interactive_control(self, page):
        # The linked preview carries the product parameters even when the site-wide map link does not.
        links = page.locator('a[href*="shakemap-code="]').filter(visible=True)
        for link in links.all():
            href, target = link.evaluate("(a) => [a.href, a.target]")
            if is_shaking_map(href) and target in ("", "_self"):
                return link
        return None

    def zoom_control(self, page):
        return page.locator(ZOOM_IN).filter(visible=True).first

    def observe_shaking_coverage(self, response):
        path = usgs_path(response.url)
        source = f"/product/shakemap/{EVENT}/{SHAKEMAP_SOURCE}/"
        if response.ok and path.startswith(source) and re.search(r"/coverage_mmi_[^/]+\.covjson$", path):
            self.shaking_coverage = response.url

    def map_state(self, page):
        if not is_shaking_map(page.url):
            return None
        zoom = self.zoom_control(page)
        if not zoom.is_visible():
            return None
        return zoom.evaluate(
            """(zoom, [product, coverage]) => {
                const map = zoom.closest('.leaflet-container,.maplibregl-map,.mapboxgl-map,.ol-viewport');
                if (!map) return null;
                const rect = map.getBoundingClientRect();
                if (rect.width < 180 || rect.height < 180 || rect.bottom <= 0 ||
                    rect.top >= innerHeight || rect.right <= 0 || rect.left >= innerWidth) return null;
                const overlays = Array.from(map.querySelectorAll(
                    'img.leaflet-image-layer,.leaflet-overlay-pane img,.leaflet-tile-pane img'
                )).filter(img => {
                    if (!img.complete || !img.naturalWidth || getComputedStyle(img).visibility !== 'visible' ||
                        Number(getComputedStyle(img).opacity) <= 0 || !img.getClientRects().length) return false;
                    const bounds = img.getBoundingClientRect();
                    if (Math.min(rect.right, bounds.right, innerWidth) <= Math.max(0, rect.left, bounds.left) ||
                        Math.min(rect.bottom, bounds.bottom, innerHeight) <= Math.max(0, rect.top, bounds.top)) return false;
                    const url = new URL(img.currentSrc || img.src);
                    return url.origin === location.origin && url.pathname.includes(product) &&
                        /(?:overlay|intensity|mmi)/i.test(url.pathname.slice(url.pathname.indexOf(product) + product.length));
                }).map(img => new URL(img.currentSrc || img.src).pathname);
                const tiles = Array.from(map.querySelectorAll('img.leaflet-tile-loaded'))
                    .filter(img => img.complete && img.naturalWidth > 0);
                const vector = map.querySelector('.leaflet-overlay-pane svg path,[data-layer] canvas');
                const canvas = map.querySelector('canvas.maplibregl-canvas,canvas.mapboxgl-canvas');
                const stations = map.querySelectorAll('.station-overlay-station-layer-icon').length;
                const coverageRendered = coverage && canvas && canvas.width && canvas.height &&
                    canvas.getClientRects().length && stations > 0;
                if (!overlays.length && !coverageRendered) return null;
                if (!tiles.length && !vector && !(canvas && canvas.width && canvas.height)) return null;
                const panes = Array.from(map.querySelectorAll('.leaflet-map-pane,.leaflet-tile-container'))
                    .map(pane => getComputedStyle(pane).transform);
                return {
                    width: Math.round(rect.width), height: Math.round(rect.height),
                    tiles: tiles.slice(0, 8).map(img => new URL(img.currentSrc || img.src).pathname),
                    shaking_overlays: overlays.slice(0, 8),
                    shaking_coverage: coverageRendered ? coverage : null, stations,
                    scale: [...map.querySelectorAll('.leaflet-scale-line')].map(e => e.innerText),
                    transform: panes, vector: vector?.getAttribute('d')?.slice(0, 120) ?? null,
                    canvas: Boolean(canvas), zoom: map.dataset.zoom ?? zoom.getAttribute('aria-valuenow')
                };
            }""", [f"/product/shakemap/{EVENT}/{SHAKEMAP_SOURCE}/", self.shaking_coverage]
        )

    def load_interactive(self, page):
        page.on("response", self.observe_shaking_coverage)
        if not is_shaking_map(page.url):
            control = self.interactive_control(page)
            if control is None:
                raise RouteChanged("Show the interactive map preview for this USGS ShakeMap.")

            def verify_link():
                if not is_shaking_map(control.evaluate("(a) => a.href")):
                    raise RouteChanged("The Interactive Map link changed to a different product.")

            self.click("shakemap", page, control, before_click=verify_link)
        self.status("Waiting for the live Tohoku ShakeMap to render.", waiting=True)
        self.wait(page, lambda: self.is_view(page, "interactive"), "The interactive ShakeMap did not render.")
        self.active("shakemap", "interactive")
        return self.map_state(page)

    def zoom_map(self, page):
        before = self.map_state(page)
        self.click("shakemap", page, self.zoom_control(page))

        def changed():
            after = self.map_state(page)
            if after and any(after[key] != before[key] for key in ("tiles", "transform", "vector", "zoom", "scale")):
                return after
            return None

        self.wait(page, changed, "The map did not show a changed zoom view after the click.")
        page.wait_for_timeout(650)
        after = changed()
        if not after:
            raise RuntimeError("The changed zoom view did not persist.")
        return {"before": before, "after": after}

    def viewport_text(self, element):
        return element.evaluate(
            """e => {
                const r = e.getBoundingClientRect();
                const visible = r.width > 0 && r.height > 0 && r.right > 0 && r.left < innerWidth
                    && r.bottom > 0 && r.top < innerHeight;
                return visible ? (e.innerText || e.getAttribute('alt') || e.getAttribute('aria-label') || '').trim()
                    : null;
            }"""
        )

    def legend(self, page):
        item = page.locator('.leaflet-control-legend .legend-container li[data-overlay-legend-id="shakemap-intensity"]').first
        if not item.is_visible():
            return None
        image = item.locator('img[alt*="Intensity Scale Legend" i]').first
        if not image.is_visible():
            return None
        return image.evaluate("""img => {
            const rect=img.getBoundingClientRect();
            const url = new URL(img.currentSrc || img.src);
            if (!img.complete || !img.naturalWidth || rect.top >= innerHeight || rect.bottom <= 0 ||
                rect.width < 1 || url.origin !== location.origin) return null;
            return {text: img.alt, image: url.pathname};
        }""")

    def show_legend(self, page):
        if not self.legend(page):
            control = page.locator(".leaflet-control-legend-show").filter(visible=True).first
            href = control.evaluate("(e) => e.getAttribute('href')")
            if href != "#" or not is_shaking_map(page.url):
                raise RouteChanged("Show the verified ShakeMap legend control.")
            self.click("shakemap", page, control)
        result = self.wait(page, lambda: self.legend(page),
                           "The shaking intensity legend was not visible on the interactive map.")
        if not is_shaking_map(page.url):
            raise RouteChanged("Return to the interactive Tohoku ShakeMap and its legend.")
        return result

    def arm_export(self, page):
        self.active("catalog", "form")
        self.search_control(page)
        self.check_query(page, advanced=True)
        if not self.is_csv(page):
            raise RouteChanged("Select CSV on the original USGS form, then choose Check route.")
        if self.export_started or self.downloads or self.download_events or any(self.download_dir.iterdir()):
            raise RouteChanged("The export was already attempted. The adapter will not click Search again.")
        self.export_started = True
        self.record("export-dispatch", {"filters": self.values(page), "format": "csv"})

    def download_receipt(self):
        if len(self.downloads) > 1 or len(self.download_events) > 1:
            raise RuntimeError("Chrome observed more than one download in this isolated run.")
        if self.downloads:
            download = self.downloads[0]
            if download.suggested_filename != CSV_NAME or not matching_query(download.url, "csv"):
                raise RuntimeError("Chrome started a download for a different file or query.")
            return {"name": download.suggested_filename, "url": download.url}
        for entry in self.download_events.values():
            if "url" in entry:
                if entry["name"] != CSV_NAME or not matching_query(entry["url"], "csv"):
                    raise RuntimeError("Chrome started a download for a different file or query.")
                return {"name": entry["name"], "url": entry["url"]}
        return None

    def completed_file(self):
        receipt = self.download_receipt()
        if not receipt:
            return None
        states = {entry.get("state") for entry in self.download_events.values()}
        if "canceled" in states:
            raise RuntimeError("Chrome reported that the CSV download was canceled.")
        if self.csv.is_symlink() or not self.csv.is_file() or self.csv.stat().st_size == 0:
            return None
        if set(self.download_dir.iterdir()) != {self.csv}:
            return None  # Chrome is still using a temporary file.
        if "completed" not in states:
            if not self.downloads:
                return None
            # Playwright's completion comes from Chrome even when CDP names the file normally.
            if self.downloads[0].failure() is not None:
                raise RuntimeError("Chrome reported a failed CSV download.")
        stat = self.csv.stat()
        return {**receipt, "bytes": stat.st_size, "file": str(self.csv.relative_to(self.session))}

    def downloads_entry(self, page):
        root = page.locator("downloads-manager")
        entries = root.locator("downloads-item").filter(visible=True)
        if entries.count() != 1:
            return None
        link = entries.first.locator("#fileLink, #file-link").filter(visible=True)
        if link.count() != 1 or link.inner_text(timeout=1000).strip() != CSV_NAME:
            return None
        return self.viewport_text(link)

    def verify(self, step):
        name, view = BEFORE[step]
        if step in self.progress:
            name, view = self.progress[step]
        if step == "close-owned-tabs" and self.closing:
            if self.live_tabs():
                self.current_owned()
            return
        page = self.active(name, view)
        if step in QUERY_STEPS:
            self.check_query(page, advanced=self.advanced is not None)
        if step == "search-map":
            self.map_output(page)
        if step == "select-csv" and not self.csv_label(page).is_visible():
            raise RouteChanged("Open Output Options on the USGS form, then choose Check route.")
        if step in CSV_STEPS and not self.is_csv(page):
            raise RouteChanged("Select CSV for the original query, then choose Check route.")
        if step == "check-query":
            values = self.values(page)
            for key, value in values.items():
                is_default = value == self.reopened_values[key] == self.initial_values[key]
                if value and value != FILTERS[key] and not is_default:
                    raise RouteChanged("Restore the original UTC dates and magnitude, then choose Check route.")
        if name == "downloads" and not self.downloads_entry(page):
            raise RouteChanged("Show the completed query.csv in Chrome Downloads, then choose Check route.")
        if step == "show-preserved-query" and name == "event":
            self.show_event(page)

    def current_owned(self):
        selected = self.input.active_tab(self.context, self.tabs.values())
        for name, page in self.tabs.items():
            if page is selected:
                return name, self.active(name)
        raise RouteChanged("Return to the owned Chrome window, then choose Check route.")

    def close_tabs(self):
        self.closing = True
        while self.live_tabs():
            name, page = self.current_owned()
            valid = {
                "catalog": "form", "event": "origin",
                "shakemap": "interactive", "downloads": "downloads"
            }
            # A displayed legend may cover map controls, so verify the ShakeMap product view instead.
            if name == "shakemap":
                if not is_shaking_map(page.url):
                    raise RouteChanged("Restore the Tohoku ShakeMap tab before closing the demo.")
            else:
                self.active(name, valid[name])
            title = page.title()
            if not title.strip():
                raise RouteChanged("Wait for the owned Chrome tab title before closing.")
            before = self.live_tabs()
            self.input.verify_focus()
            with page.expect_event("close", timeout=10000):
                native_input("close-tab", self.input.chrome_pid, title)
            after = self.live_tabs()
            if before - after != {page}:
                raise RouteChanged("Chrome did not report the selected owned tab closing.")
            closed = [key for key, tab in self.tabs.items() if tab in before - after]
            self.closed_tabs.extend(closed)
            self.record("native-tab-close", {"closed": closed, "remaining_tabs": len(after)})
        deadline = time.monotonic() + 3
        while True:
            try:
                native_input("chrome-closed", self.input.chrome_pid)
                break
            except RouteChanged:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.15)
        return {"closed": self.closed_tabs, "remaining_tabs": 0, "owned_window_closed": True}

    def catalog_checkpoint(self, step):
        catalog = self.tabs.get("catalog")
        if catalog is None or catalog.is_closed() or not self.results_url:
            return None
        if self.is_view(catalog, "results"):
            return {"query": self.map_query, "original_filters": FILTERS}
        if self.is_view(catalog, "form"):
            if step == "check-query":
                return self.values(catalog)  # run will restore values missing from the form
            return self.check_query(catalog, advanced=True)
        raise RouteChanged("Restore the first tab to its original USGS query or its Map and List result.")

    def record(self, operation, details):
        views = {name: page.url for name, page in self.tabs.items() if not page.is_closed()}
        entry = {
            "at": datetime.now(timezone.utc).isoformat(), "operation": operation,
            "tabs": views, "chrome_pid": self.input.chrome_pid,
            "last_verified_active": self.last_active if self.last_active in views else None,
            "observed": details,
        }
        with (self.session / "checkpoints.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(json.dumps(entry, ensure_ascii=False), file=sys.stderr, flush=True)

    def run(self, step):
        self.verify(step)
        name = self.progress.get(step, BEFORE[step])[0]
        page = self.tabs[name]
        details = {}
        if step == "open-catalog":
            native_input("address", self.input.chrome_pid, CATALOG)
            self.wait(page, lambda: self.is_view(page, "form"), "The USGS form did not load.")
            self.active("catalog", "form")
            self.initial_values = self.values(page)
        elif step in ("enter-start", "enter-end", "enter-magnitude"):
            key = {"enter-start": "starttime", "enter-end": "endtime", "enter-magnitude": "minmagnitude"}[step]
            self.enter(page, key)
            details["filters"] = self.values(page)
        elif step == "show-map-output":
            self.output(page)
            self.map_output(page)
            details["output"] = "Map and List"
        elif step == "search-map":
            self.advanced = self.other_filters(page)
            self.status("Waiting for the real Map and List result for the original query.", waiting=True)
            self.click(name, page, self.search_control(page), before_click=lambda: self.guard_map_search(page))
            self.wait(page, lambda: self.is_view(page, "results"), "The original query and Tohoku Map and List result did not both appear.")
            self.active(name, "results")
            self.results_url = page.url
            features = self.map_response.json()["features"]
            if len(features) != 1 or features[0]["id"] != EVENT or features[0]["properties"]["mag"] != 9.1:
                raise RuntimeError("The live catalog response did not contain exactly the selected M9.1 event.")
            details = {"query": self.map_query, "event": EVENT, "number_of_results": len(features)}
        elif step == "open-event":
            page = self.open_result(page)
            self.wait(page, lambda: self.is_view(page, "executive"), "The Tohoku event overview did not load.")
            details["label"] = self.show_event(page)
        elif step == "verify-event":
            self.event_caption = self.show_event(page)
            self.show_elements(name, page, [self.event_label(page)])
            details = {"label": self.event_caption, "event": EVENT, "magnitude": "9.1"}
            self.status(f"M9.1 · {EVENT}")
        elif step == "open-origin":
            link = self.product_link(page, "Origin")
            if link is None:
                raise RuntimeError("The event's visible Origin link was not found.")
            self.click(name, page, link)
            self.wait(page, lambda: self.is_view(page, "origin"), "The live Origin view did not appear.")
            self.active(name, "origin")
        elif step == "verify-origin":
            details = self.observe_origin(page)
            self.status("Origin verified · 2011-03-11 05:46:24 UTC · 38.297°N, 142.373°E")
        elif step == "open-shakemap":
            page = self.open_product_tab(name, page, self.product_link(page, "ShakeMap"), "shakemap")
            self.wait(page, lambda: self.is_view(page, "shakemap"), "The Tohoku ShakeMap did not appear.")
        elif step == "load-interactive":
            details = self.load_interactive(page)
        elif step == "zoom-map":
            details = self.zoom_map(page)
        elif step == "show-legend":
            details = self.show_legend(page)
        elif step == "select-catalog":
            self.select_tab(name, "catalog")
            self.active("catalog", "results")
        elif step == "return-form":
            self.return_to_form(page)
            self.reopened_values = details["restored_filters"] = self.values(page)
        elif step == "check-query":
            values = self.values(page)
            for key, value in values.items():
                if value != FILTERS[key]:
                    self.enter(page, key)
            details["filters"] = self.show_query(page)
            self.status("Original query verified · March 11–12, 2011 UTC · minimum magnitude 8")
        elif step == "show-csv-output":
            self.output(page)
            details["visible_output"] = self.csv_label(page).inner_text()
        elif step == "select-csv":
            self.click(name, page, self.csv_label(page))
            if not self.is_csv(page):
                raise RuntimeError("The CSV radio control did not become selected.")
            details["output"] = "CSV"
        elif step == "export-csv":
            self.status("Waiting for Chrome to accept the one CSV export.", waiting=True)
            if not self.export_started:
                self.click(name, page, self.search_control(page), before_click=lambda: self.arm_export(page))
            details = self.wait(page, self.download_receipt, "Chrome did not report the CSV export. Search was already dispatched and will not be repeated.")
            self.active(name, "form")
        elif step == "await-csv":
            self.status("Waiting for Chrome to finish writing query.csv.", waiting=True)
            details = self.wait(page, self.completed_file, "Chrome did not finish delivering query.csv.")
            self.status("Chrome completed query.csv.")
        elif step == "open-downloads":
            if "downloads" not in self.tabs:
                self.open_owned_tab("downloads", DOWNLOADS)
                self.progress[step] = ("downloads", "downloads")
            page = self.tabs["downloads"]
            self.wait(page, lambda: self.downloads_entry(page), "Chrome Downloads did not show the completed query.csv.")
            self.active("downloads", "downloads")
            details["visible_download"] = CSV_NAME
        elif step == "verify-csv":
            receipt = self.completed_file()
            if not receipt:
                raise RuntimeError("The completed Chrome download is missing.")
            self.row = read_export(self.csv)
            self.file_hash = hashlib.sha256(self.csv.read_bytes()).hexdigest()
            details = {**receipt, "row": self.row, "sha256": self.file_hash, "header": CSV_HEADER}
            self.status(f"query.csv verified · one row · {EVENT} · M9.1")
        elif step == "confirm-match":
            if name != "event":
                page = self.select_tab(name, "event")
                self.progress[step] = ("event", "origin")
            self.active("event", "origin")
            label = self.show_event(page)
            if label != self.event_caption:
                raise RuntimeError("The live event label differed from the verified Tohoku overview.")
            self.show_elements("event", page, [self.event_label(page)])
            if self.row is None or hashlib.sha256(self.csv.read_bytes()).hexdigest() != self.file_hash:
                raise RuntimeError("The previously verified export no longer matches its receipt.")
            details = {"label": label, "row": self.row, "gate": "awaiting presenter confirmation"}
            self.status(f"Confirm the match · {EVENT} · M9.1 in the event and query.csv")
        elif step == "show-preserved-query":
            page = self.select_tab(name, "catalog")
            self.progress[step] = ("catalog", "form")
            self.active("catalog", "form")
            details["filters"] = self.show_query(page)
        elif step == "close-owned-tabs":
            details = self.close_tabs()
        else:
            raise RuntimeError(f"Unsupported step: {step}")
        self.record(step, details)

    def cleanup(self):
        try:
            if self.context:
                self.context.close()
        finally:
            if self.playwright:
                self.playwright.stop()


def main():
    demo = Demo()
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        step = request.get("step")
        demo.request = request
        response = {}
        try:
            if operation == "check":
                demo.check()
            elif operation == "prepare":
                demo.prepare(request["session_dir"])
                response = {"verify_route": True, "restore_route": True}
            elif operation in ("verify", "restore"):
                demo.verify(step)
                if operation == "restore":
                    query = demo.catalog_checkpoint(step)
                    demo.record("check-route", {"next_step": step, "result": "verified", "catalog": query})
            elif operation == "run":
                demo.run(step)
            elif operation in ("preview", "rehearse"):
                pass  # Narration only. The live checkpoint stays exactly where Forward left it.
            elif operation == "cleanup":
                demo.cleanup()
                if demo.session:
                    demo.record("cleanup", {"owned_resources_closed": True})
            else:
                raise RuntimeError(f"Unknown adapter operation: {operation}")
            emit(request, "done", ok=True, **response)
        except RouteChanged as error:
            if demo.session and operation != "verify":
                demo.record("route-blocked", {"next_step": step, "reason": str(error)})
            emit(request, "done", ok=False, route_changed=True, error=str(error))
        except Exception as error:
            detail = str(error).splitlines()[0] if str(error) else type(error).__name__
            if demo.session:
                demo.record("adapter-error", {"operation": operation, "step": step, "reason": detail})
            # Each automatic step requires its actual observation before Forward can advance.
            if operation == "run":
                emit(request, "done", ok=False, route_changed=True, error=detail)
            else:
                emit(request, "done", ok=False, error=detail)
        if operation == "cleanup":
            break


if __name__ == "__main__":
    main()

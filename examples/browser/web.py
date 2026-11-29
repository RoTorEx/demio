"""Run the public rehearsals with deliberate input in an owned Chrome window."""
import json
import os
from pathlib import Path
import sys
import tarfile
import time
from urllib.parse import quote

from browser_input import BLANK_TABS, CHROME, BrowserInput, RouteChanged, native_input


WIKIPEDIA = "https://www.wikipedia.org/"
WIKI_ARTICLES = "https://en.wikipedia.org/wiki/"
DEFAULT_QUERY = "Ada Lovelace"
WIKIDATA = "https://www.wikidata.org/wiki/Q7259"
WIKIDATA_LINKS = {WIKIDATA, "https://www.wikidata.org/wiki/Special:EntityPage/Q7259"}
TIME_ZONES = "https://www.iana.org/time-zones"
RELEASES = "https://www.iana.org/time-zones/releases"
ARCHIVES = "https://data.iana.org/time-zones/releases"


def article_url(title):
    return WIKI_ARTICLES + quote(title.replace(" ", "_"), safe="")


class Walkthrough:
    def __init__(self):
        self.parameters = json.loads(os.environ.get("DEMIO_PARAMETERS", "{}"))
        self.route = self.parameters["route"]
        self.visible_chrome = self.parameters.get("visible_chrome", False)
        # The section and Wikidata routes follow Ada Lovelace's original pages.
        self.query = self.parameters.get("query", DEFAULT_QUERY) if self.route == "article" else DEFAULT_QUERY
        self.article = article_url(self.query)
        self.link_title = self.parameters.get("link_title")
        self.link_url = article_url(self.link_title) if self.link_title else None
        self.section_fragment = "#" + quote(self.parameters["section"], safe="_") if "section" in self.parameters else ""
        self.view_names = {
            "about:blank": "the blank Chrome tab",
            WIKIPEDIA: "Wikipedia search",
            self.article: f"the {self.query} article",
            self.article + "#Biography": "Biography in Wikipedia",
            self.article + "#Work": "Work in Wikipedia",
            WIKIDATA: "the Ada Lovelace entry in Wikidata",
            TIME_ZONES: "IANA Time Zones",
            RELEASES: "IANA Release History",
        }
        if self.link_url:
            self.view_names[self.link_url] = f"the {self.link_title} article"
        if self.section_fragment:
            self.view_names[self.article + self.section_fragment] = f"the section in {self.query}'s article"
        self.headless = os.environ.get("DEMIO_HEADLESS") == "1"
        self.native_chrome = self.visible_chrome and not self.headless
        self.focus_required = not self.headless and os.environ.get("DEMIO_TERMINAL_CONTROLS") != "1"
        self.input = BrowserInput(self.headless, self.focus_required)
        self.playwright = self.context = self.page = self.data_tab = None

    def check(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise RuntimeError("Install the pinned Playwright dependency from requirements.txt (see README).") from error

        if self.headless:
            with sync_playwright() as probe:
                if not Path(probe.chromium.executable_path).is_file():
                    raise RuntimeError("Install pinned Chromium with Playwright before running.")
        elif not CHROME.is_file():
            raise RuntimeError("Install Google Chrome in /Applications before running.")
        if self.native_chrome:
            native_input("check")

    def verify_page(self, page, url, heading):
        from playwright.sync_api import expect

        page.wait_for_url(url, wait_until="domcontentloaded", timeout=25000)
        expect(page.locator("h1")).to_contain_text(heading, timeout=10000)

    def prepare(self, session):
        if self.native_chrome:
            if os.environ.get("DEMIO_INTERACTIVE_TERMINAL") == "1":
                raise RuntimeError("Open this visible Chrome rehearsal with the presenter window.")
            native_input("desktop")
        self.check()
        from playwright.sync_api import sync_playwright

        self.playwright = sync_playwright().start()
        self.context = self.playwright.chromium.launch_persistent_context(
            str(Path(session) / "browser"),
            channel=None if self.headless else "chrome",
            headless=self.headless,
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            color_scheme="light",
            args=["--lang=en-US", "--window-size=1280,900", "--disable-sync", "--no-first-run"]
            if self.native_chrome else None,
        )
        self.context.set_default_timeout(10000)
        self.input.track_focus(session, self.native_chrome)
        if self.visible_chrome and (len(self.context.pages) != 1 or self.context.pages[0].url not in BLANK_TABS):
            raise RouteChanged("Start expected one empty tab in the isolated Chrome profile.")
        self.page = self.context.pages[0]
        if not self.visible_chrome:
            self.open_site()
        self.page.bring_to_front()

    def open_site(self, show_input=False):
        landing = TIME_ZONES if self.route == "download" else WIKIPEDIA
        if show_input and self.native_chrome:
            native_input("address", self.input.chrome_pid, landing)
            self.page.wait_for_url(landing, wait_until="domcontentloaded", timeout=25000)
        else:
            response = self.page.goto(landing, wait_until="domcontentloaded", timeout=25000)
            if not response or not response.ok:
                raise RuntimeError(f"The public landing page did not load: {landing}")
        if self.route == "download":
            self.verify_page(self.page, TIME_ZONES, "Time Zones")
        else:
            self.page.locator("#searchInput").wait_for(state="visible")

    def inspect_route(self, step):
        self.input.verify_focus()
        url = {
            "search": WIKIPEDIA, "open-article": WIKIPEDIA,
            "article": self.article, "biography": self.article, "read-article": self.article,
            "follow-article": self.article, "read-section": self.article,
            "data": self.article + "#Work", "return": WIKIDATA,
            "await-work": self.article + "#Biography", "check-work": self.article + "#Biography",
            "read-work": self.article + "#Work",
        }.get(step)
        page = self.page
        tabs = [self.page]
        if step == "open-site":
            url = "about:blank"
        elif self.route == "download":
            release = RELEASES + "/" + self.parameters["release"]
            url = {
                "release-history": TIME_ZONES, "release": RELEASES,
                "timer": release, "download": release, "return": release, "close": RELEASES,
            }.get(step)
        elif self.route == "navigation":
            if step == "close" and self.page.is_closed():
                # The first click may already have closed Wikipedia in this step.
                page, tabs, url = self.data_tab, [self.data_tab], WIKIDATA
            elif step == "return" or (step == "data" and self.data_tab is not None):
                page = self.data_tab
                tabs.append(page)
                url = WIKIDATA
            elif step == "close":
                tabs.append(self.data_tab)
                url = self.article + "#Biography"
        if step == "close":
            url = self.close_view(page)
        if url is None:
            raise RuntimeError(f"No route defined for {step}.")
        if not self.context or not page or page.is_closed():
            raise RouteChanged("The rehearsal tab was closed. Stop and start a fresh run.")
        try:
            current, focused, visible, query, result = page.evaluate(
                """([search, article]) => {
                    const input = search && document.getElementById('searchInput');
                    const link = search && document.querySelector('a[href="' + article + '"]');
                    return [location.href, document.hasFocus(), document.visibilityState === 'visible',
                            input ? input.value : null,
                            Boolean(link && link.getClientRects().length)];
                }""",
                [step in ("search", "open-article"), self.article],
            )
        except Exception as error:
            raise RouteChanged("Wait for the rehearsal tab to load, then check the route.") from error
        # The browser round trip above delivers queued tab changes to Playwright.
        if any(not tab or tab.is_closed() for tab in tabs):
            raise RouteChanged("A rehearsal tab was closed. Stop and start a fresh run.")
        self.input.owned_tabs(self.context, tabs)
        if self.native_chrome and len(tabs) > 1:
            visible = self.input.active_tab(self.context, tabs) is page
        if self.route == "navigation" and page is self.data_tab and len(tabs) == 2:
            if self.page.url != self.article + "#Work":
                raise RouteChanged(f"Return the first tab to Work in {self.query}'s article, then select Wikidata.")
        if self.route == "navigation" and step == "close" and len(tabs) == 2 and self.data_tab.url != WIKIDATA:
            raise RouteChanged("Restore the Ada Lovelace item in the second tab, then choose Check route.")
        if current != url and not (step == "open-site" and current in BLANK_TABS):
            name = self.view_names.get(url, f"IANA release {self.parameters.get('release')}")
            raise RouteChanged(f"Return to {name} in the rehearsal tab.")
        if not visible:
            raise RouteChanged("Return to the rehearsal tab in Chrome.")
        if step in ("search", "open-article") and query is None:
            raise RouteChanged("Reload the Wikipedia search page.")
        return focused, query, result

    def verify_route(self, step):
        focused, query, result = self.inspect_route(step)
        if step != "open-site" and self.focus_required and not focused:
            raise RouteChanged("Click inside the rehearsal page in Chrome.")
        if step == "search" and query != "":
            raise RouteChanged("Clear the Wikipedia search field.")
        if step == "open-article":
            if query not in ("", self.query):
                raise RouteChanged("Clear the Wikipedia search field.")
            if query != self.query or not result:
                raise RouteChanged("Select Check route to repeat the Wikipedia search.")

    def restore_route(self, step):
        if step == "data" and self.data_tab is not None and not self.data_tab.is_closed():
            self.verify_page(self.data_tab, WIKIDATA, self.query)
            self.focus_page(self.data_tab)
        if step != "open-article":
            self.verify_route(step)
            return
        focused, query, result = self.inspect_route(step)
        if query not in ("", self.query):
            raise RouteChanged("Clear the Wikipedia search field.")
        if query == "" or not result:
            self.search(replace=bool(query))
        elif self.focus_required and not focused:
            self.input.click(self.page, self.page.locator("#searchInput"))
        else:
            return
        self.verify_route(step)

    def result_link(self):
        return self.page.locator(f'a[href="{self.article}"]:visible').first

    def search(self, replace=False, *, report=None):
        from playwright.sync_api import expect

        units = len(self.query) + 2
        if report:
            report(0)
        field = self.page.locator("#searchInput")
        self.input.click(self.page, field)
        if replace:
            field.press("Meta+A" if sys.platform == "darwin" else "Control+A")
            field.press("Backspace")
        if report:
            report(100 // units)
        on_char = (lambda count: report((count + 1) * 100 // units)) if report else None
        self.input.type_text(field, self.query, on_char=on_char)
        expect(field).to_have_value(self.query)
        self.result_link().wait_for(state="visible")
        self.page.wait_for_timeout(650)
        if report:
            report(100)

    def open_article(self):
        self.click_link(self.result_link(), {self.article})
        self.verify_page(self.page, self.article, self.query)

    def click_link(self, link, allowed, *, modifier=None):
        def check_link():
            tabs = self.input.owned_tabs(self.context, self.owned_tabs())
            if self.native_chrome and len(tabs) > 1 and self.input.active_tab(self.context, tabs) is not self.page:
                raise RouteChanged("Return to the expected Chrome tab, then choose Check route.")
            if link.evaluate("a => a.href") not in allowed:
                raise RouteChanged("The expected link leads to a different page. Restore the reference view.")
        self.input.click(self.page, link, modifier=modifier, before_click=check_link)

    def follow_article(self, request):
        if not self.link_url:
            raise RuntimeError("Choose the title of a linked article.")
        article_path = self.link_url.removeprefix("https://en.wikipedia.org")
        relative_path = "." + article_path.removeprefix("/wiki")
        selectors = [f'a[href="{path}"]:visible' for path in (article_path, relative_path, self.link_url)]
        link = self.page.locator(", ".join(selectors)).first
        self.click_link(link, {self.link_url})
        respond(request, "status", waiting=True, detail=f"Waiting for {self.link_title} to open.")
        self.verify_page(self.page, self.link_url, self.link_title)

    def close_tabs(self):
        if self.native_chrome:
            while self.context.pages:
                page = self.input.active_tab(self.context, self.owned_tabs())
                if page.url != self.close_view(page):
                    raise RouteChanged("Restore the expected page in the selected tab before closing it.")
                title = page.title()
                if not title.strip():
                    raise RouteChanged("Wait for the selected tab's title, then choose Check route.")
                with page.expect_event("close", timeout=10000):
                    native_input("close-tab", self.input.chrome_pid, title)
        else:
            self.context.close()
            self.context = None

    def close_view(self, page):
        if page is not None and page is self.data_tab:
            return WIKIDATA
        if self.route == "download":
            return RELEASES
        if self.route == "navigation":
            return self.article + "#Biography"
        if self.route == "article":
            return self.link_url or self.article + self.section_fragment
        return self.article + "#Work"

    def owned_tabs(self):
        return [page for page in (self.page, self.data_tab) if page is not None]

    def focus_page(self, page):
        if self.native_chrome:
            self.input.select_tab(self.context, self.owned_tabs(), page)
        else:
            page.bring_to_front()

    def section(self, fragment):
        self.focus_page(self.page)
        if self.page.evaluate("location.href.split('#')[0]") != self.article:
            raise RuntimeError("Return to the expected Wikipedia article before selecting its section.")
        self.click_link(self.page.locator(f'a[href="{fragment}"]:visible').first, {self.article + fragment})
        self.page.locator(fragment).wait_for(state="visible", timeout=10000)
        self.page.wait_for_url(self.article + fragment, timeout=10000)

    def navigation(self, request):
        step = request["step"]
        if step == "article":
            self.section("#Work")
            self.input.wheel(self.page, 800)
        elif step == "data":
            if self.data_tab is None:
                link = self.page.locator("#t-wikibase a").first
                if not link.is_visible():
                    tools = self.page.locator("#vector-page-tools-dropdown-checkbox")
                    if not tools.count() or not tools.bounding_box():
                        tools = self.page.locator("#vector-page-tools-dropdown-label")
                    self.input.click(self.page, tools)
                    link.wait_for(state="visible")
                with self.context.expect_page() as opened:
                    self.click_link(link, WIKIDATA_LINKS, modifier="Meta" if sys.platform == "darwin" else "Control")
                self.data_tab = opened.value
            respond(request, "status", waiting=True, detail="Waiting for the verified Ada Lovelace item in Wikidata.")
            self.verify_page(self.data_tab, WIKIDATA, self.query)
            self.focus_page(self.data_tab)
            self.verify_route(step)
        elif step == "return":
            self.section("#Biography")
            self.verify_route("close")
        else:
            raise RuntimeError(f"Unknown navigation step: {step}")

    def download(self, request):
        from playwright.sync_api import expect

        release = self.parameters["release"]
        step = request["step"]
        if step == "release-history":
            self.click_link(self.page.get_by_role("link", name="Release History", exact=False), {RELEASES})
            self.verify_page(self.page, RELEASES, "Time Zone Database Releases")
        elif step == "release":
            self.click_link(self.page.get_by_role("link", name=release, exact=True), {f"{RELEASES}/{release}"})
            self.page.wait_for_url(f"{RELEASES}/{release}", wait_until="domcontentloaded", timeout=25000)
            expect(self.page.locator("h1")).to_contain_text(f"Time Zone Database Release {release}")
        elif step == "timer":
            deadline = time.monotonic() + 3
            for seconds in (3, 2, 1):
                self.input.verify_focus()
                respond(request, "status", waiting=True, detail=f"Reading time: {seconds} s left.")
                time.sleep(max(0, deadline - time.monotonic() - seconds + 1))
        elif step == "download":
            name = f"tzdata{release}.tar.gz"
            path = Path(request["session_dir"]) / name
            expected_url = f"{ARCHIVES}/{name}"
            if not path.exists():
                respond(request, "status", waiting=True, detail=f"Waiting for the official {name} download.")
                with self.page.expect_download(timeout=25000) as completed:
                    self.click_link(self.page.get_by_role("link", name=name, exact=True), {expected_url})
                download = completed.value
                if download.suggested_filename != name or download.url != expected_url:
                    raise RuntimeError("The browser downloaded a different file or source.")
                download.save_as(path)
            with tarfile.open(path, "r:gz") as archive:
                version = archive.extractfile("version")
                if version is None or version.read(32).decode().strip() != release:
                    raise RuntimeError("The download does not contain the selected release.")
                if not archive.getmember("europe").isfile():
                    raise RuntimeError("The archive is missing the expected time zone data.")
        elif step == "return":
            breadcrumb = self.page.locator('a[href="/time-zones/releases"]').filter(
                has_text="Time Zone Database Releases"
            )
            self.click_link(breadcrumb, {RELEASES})
            self.verify_page(self.page, RELEASES, "Time Zone Database Releases")
        else:
            raise RuntimeError(f"Unknown download step: {step}")

    def check_work(self):
        if self.page.evaluate("location.href") != self.article + "#Work":
            raise RuntimeError("Work is not open. Select Work in the article contents and verify the heading.")
        self.page.get_by_role("heading", name="Work", exact=True).wait_for(state="visible")

    def article_event(self, request):
        step = request["step"]
        if step == "biography":
            self.section("#Biography")
        elif step == "await-work":
            respond(request, "status", waiting=True, detail="Waiting for the article’s Work link.")
            self.page.wait_for_url(self.article + "#Work", wait_until="commit", timeout=30000)
            self.check_work()
        elif step == "check-work":
            self.check_work()
        elif step == "read-work":
            self.check_work()
            self.input.wheel(self.page, 800)
        elif step == "read-article":
            self.verify_page(self.page, self.article, self.query)
            self.input.wheel(self.page, 800)
        else:
            raise RuntimeError(f"Unknown article step: {step}")

    def run(self, request):
        step = request["step"]
        self.verify_route(step)
        if step == "open-site":
            self.open_site(show_input=True)
        elif step == "search":
            self.search(report=lambda percent: respond(
                request, "status", detail="Typing and checking the Wikipedia search.",
                progress_percent=percent,
            ))
        elif step == "open-article":
            self.open_article()
        elif step == "close":
            self.close_tabs()
        elif step == "follow-article":
            self.follow_article(request)
        elif step == "read-section":
            self.section(self.section_fragment)
        elif self.route == "navigation":
            self.navigation(request)
        elif self.route == "download":
            self.download(request)
        else:
            self.article_event(request)

    def cleanup(self):
        try:
            if self.context:
                self.context.close()
        finally:
            if self.playwright:
                self.playwright.stop()


def respond(request, event, **fields):
    print(json.dumps({"id": request["id"], "event": event, **fields}), flush=True)


def main():
    walkthrough = Walkthrough()
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        try:
            capabilities = {}
            if operation == "check":
                walkthrough.check()
            elif operation == "prepare" or (operation == "rehearse" and request["step"] is None):
                walkthrough.prepare(request["session_dir"])
                if operation == "prepare":
                    capabilities = {"verify_route": True, "restore_route": True}
            elif operation == "verify":
                walkthrough.verify_route(request["step"])
            elif operation == "restore":
                walkthrough.restore_route(request["step"])
            elif operation == "run":
                walkthrough.run(request)
            elif operation == "preview":
                pass  # Keep the live checkpoint while Back reviews narration.
            elif operation == "rehearse":
                walkthrough.page.bring_to_front()
            elif operation == "cleanup":
                walkthrough.cleanup()
            else:
                raise RuntimeError(f"Unsupported operation: {operation}")
            respond(request, "done", ok=True, **capabilities)
        except RouteChanged as error:
            respond(request, "done", ok=False, route_changed=True, error=str(error))
        except Exception as error:
            respond(request, "done", ok=False, error=str(error).splitlines()[0])
        if operation == "cleanup":
            break


if __name__ == "__main__":
    main()

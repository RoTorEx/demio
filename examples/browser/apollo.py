"""Apollo 11 photograph provenance: Wikipedia -> Wikidata -> Commons -> NASA.

Persistent Demio adapter (schema 1). Visible input only: native address entry
and tab close from the Demio helper, eased pointer/wheel and paced typing from
browser_input.py, real link clicks that open new tabs, and Chrome's native tab
strip to switch tabs. Playwright
is used to launch the isolated profile, read rendered state and wait.
"""
import json
import os
from pathlib import Path
import re
import sys
import time

from browser_input import CHROME, BrowserInput, RouteChanged, ease, native_input
from apollo_route import EXPECTED, SHOWN_TAB, STEPS, TAB_LABELS, Route, origin

HOVER_PAUSE_MS = 450
STATES_JS = "() => [location.href, document.visibilityState === 'visible', document.hasFocus()]"
AFTER_OPEN = {
    "open-wikidata": "show-item",
    "open-gallery": "find-entry",
    "open-nasa": "nasa-ready",
}


def respond(request, event, **fields):
    print(json.dumps({"id": request["id"], "event": event, **fields}), flush=True)


class Evidence:
    """Checkpoint log kept in the run session (never in the demo source)."""

    def __init__(self):
        self.path = self.shots = None
        self.last_verify = None

    def open(self, session):
        self.path = Path(session) / "checkpoints.jsonl"
        self.shots = Path(session) / "checkpoints"
        self.shots.mkdir(parents=True, exist_ok=True)

    def record(self, **entry):
        entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **entry}
        line = json.dumps(entry, ensure_ascii=False)
        print("checkpoint " + line, file=sys.stderr, flush=True)
        if self.path:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")


class Apollo:
    def __init__(self):
        self.parameters = json.loads(os.environ.get("DEMIO_PARAMETERS") or "{}")
        try:
            self.route = Route(self.parameters)
        except KeyError as missing:
            raise SystemExit(f"Missing scenario parameter {missing}.")
        self.p = self.parameters
        self.input = BrowserInput(False, True)
        self.playwright = self.context = None
        self.tabs = []
        self.request = None
        self.facts = {}
        self.evidence = Evidence()

    # ----- protocol helpers -------------------------------------------------
    def status(self, detail, waiting=False, *, percent=None):
        if self.request:
            fields = {"detail": detail}
            if waiting:
                fields["waiting"] = True
            if percent is not None and self.request["op"] == "run":
                fields["progress_percent"] = percent
            respond(self.request, "status", **fields)
        print("status " + detail, file=sys.stderr, flush=True)

    def snapshot(self):
        return {
            "tabs": [None if page.is_closed() else page.url for page in self.tabs],
            "chrome_pid": self.input.chrome_pid,
        }

    # ----- environment ------------------------------------------------------
    def check(self):
        if os.environ.get("DEMIO_HEADLESS") == "1":
            raise RuntimeError("This route needs visible Google Chrome; run it without DEMIO_HEADLESS.")
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            raise RuntimeError("Install the pinned Playwright dependency from requirements.txt (see README).")
        if not CHROME.is_file():
            raise RuntimeError("Install Google Chrome in /Applications before running.")
        native_input("check")

    def launch(self, session):
        from playwright.sync_api import sync_playwright

        self.evidence.open(session)
        self.playwright = sync_playwright().start()
        self.context = self.playwright.chromium.launch_persistent_context(
            str(Path(session) / "browser"),
            channel="chrome",
            headless=False,
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            color_scheme="light",
            accept_downloads=False,
            args=["--lang=en-US"],
        )
        self.context.set_default_timeout(10000)
        self.input.track_focus(session, True)
        page = self.context.pages[0]
        if page.url not in ("about:blank",) and not page.url.startswith("chrome://new"):
            raise RuntimeError(f"The new profile opened {page.url} instead of a blank tab.")
        self.tabs = [page]
        # Start only: raise the new owned window. No site navigation happens here.
        page.bring_to_front()

    def prepare(self, session):
        if os.environ.get("DEMIO_INTERACTIVE_TERMINAL") == "1" or os.environ.get("DEMIO_TERMINAL_CONTROLS") == "1":
            raise RuntimeError("Open this route with the Demio presenter window; it uses native Chrome input.")
        native_input("desktop")
        self.check()
        self.launch(session)

    # ----- route verification ------------------------------------------------
    def tab_states(self):
        if not self.context:
            raise RouteChanged("Route changed: the demo browser is closed. Stop and start a fresh run.")
        pages = [page for page in self.tabs if not page.is_closed()]
        states = []
        for page in pages:
            try:
                states.append(tuple(page.evaluate(STATES_JS)))
            except Exception as error:
                raise RouteChanged(
                    "Route changed: wait for the demo tab to finish loading, then choose Check route."
                ) from error
        # The round trips above deliver queued tab events to Playwright.
        if any(page not in self.tabs for page in self.context.pages):
            return None
        if self.input.native_controls and pages:
            active = self.input.active_tab(self.context, self.tabs)
            states = [(url, page is active, focused) for page, (url, _, focused) in zip(pages, states)]
        return states

    def active_index(self):
        states = self.tab_states() or []
        visible = [index for index, state in enumerate(states) if state[1]]
        return visible[0] if len(visible) == 1 else None

    def inspect(self, step):
        if not self.context:
            raise RouteChanged("Route changed: the demo browser is closed. Stop and start a fresh run.")
        self.input.verify_focus()
        states = self.tab_states()
        problem = self.route.problem(step, None if states is None else [(s[0], s[1]) for s in states])
        if problem:
            raise RouteChanged(problem)
        active = EXPECTED[step][1]
        if step != "open-wikipedia" and not states[active][2]:
            raise RouteChanged("Route changed: click inside the active demo page in Chrome, then choose Check route.")
        return self.tabs[active]

    def search_state(self, page):
        return page.evaluate(
            """(article) => {
                const input = document.getElementById('searchInput');
                const link = document.querySelector('a[href="' + article + '"]');
                return [input ? input.value : null, Boolean(link && link.getClientRects().length)];
            }""",
            self.route.article,
        )

    def pending_open(self, step):
        following = AFTER_OPEN.get(step)
        if following and len(self.tabs) == len(EXPECTED[following][0]):
            return following
        return None

    def verify_route(self, step):
        following = self.pending_open(step)
        if following:
            self.inspect(following)
            return self.tabs[EXPECTED[step][1]]
        page = self.inspect(step)
        if step == "search-apollo":
            query, _ = self.search_state(page)
            if query is None:
                raise RouteChanged("Route changed: reload the Wikipedia portal, then choose Check route.")
            if query != "":
                raise RouteChanged("Route changed: clear the Wikipedia search field, then choose Check route.")
        elif step == "open-article":
            query, shown = self.search_state(page)
            if query not in ("", self.route.query):
                raise RouteChanged("Route changed: clear the Wikipedia search field, then choose Check route.")
            if query != self.route.query or not shown:
                raise RouteChanged("Route changed: choose Check route to repeat the Wikipedia search.")
        elif step == "open-wikidata" and not self.wikidata_link(page).is_visible():
            raise RouteChanged("Route changed: choose Check route to reopen Tools and its Wikidata item link.")
        return page

    def restore_route(self, step):
        """Check route: rebuild only disposable UI (search suggestions, Tools menu)."""
        following = self.pending_open(step)
        if following:
            views, index = EXPECTED[following]
            tab = self.tabs[index]
            if not tab.is_closed() and self.route.matches(views[index], tab.url):
                self.switch_tab(index)
            return self.verify_route(step)
        if step == "open-article":
            page = self.inspect(step)
            query, shown = self.search_state(page)
            if query not in ("", self.route.query):
                raise RouteChanged("Route changed: clear the Wikipedia search field, then choose Check route.")
            if query == "" or not shown:
                self.search(page, replace=bool(query))
        elif step == "open-wikidata":
            page = self.inspect(step)
            if not self.wikidata_link(page).is_visible():
                self.show_wikidata_link(page)
        return self.verify_route(step)

    # ----- visible input -------------------------------------------------------
    def guard(self, page, view):
        """Before any input: owned, active, focused-app tab on the expected origin."""
        self.input.verify_focus()
        if page.is_closed() or page not in self.context.pages:
            raise RouteChanged("Route changed: a demo tab was closed. Stop and start a fresh run.")
        url, visible, _ = page.evaluate(STATES_JS)
        if self.input.native_controls:
            visible = self.input.active_tab(self.context, self.tabs) is page
        if not visible:
            label = TAB_LABELS[self.tabs.index(page)]
            raise RouteChanged(f"Route changed: select the {label}, then choose Check route.")
        expected = self.route.origins[view]
        if expected and origin(url) != expected:
            raise RouteChanged(f"Route changed: return this tab to {self.route.names[view]}, then choose Check route.")

    def click(self, page, target, view, modifiers=()):
        self.guard(page, view)
        extra = [key for key in modifiers if key != "Meta"]
        for key in extra:
            page.keyboard.down(key)
        try:
            self.input.click(page, target, modifier="Meta" if "Meta" in modifiers else None,
                             before_click=lambda: self.guard(page, view))
        finally:
            for key in reversed(extra):
                page.keyboard.up(key)

    def into_view(self, page, target):
        """Bring a target near the reading line with real, eased wheel input."""
        target.wait_for(state="attached")
        height = page.viewport_size["height"]
        for _ in range(24):
            box = target.bounding_box()
            if not box:
                raise RuntimeError("The expected element is not rendered on the page.")
            y = box["y"] + min(box["height"] / 2, height * .3)
            if height * .12 <= y <= height * .85:
                return box, y
            scroll, limit = page.evaluate(
                "() => [scrollY, document.documentElement.scrollHeight - innerHeight]"
            )
            delta = max(-scroll, min(limit - scroll, y - height * .4))
            if abs(delta) < 8:
                break
            self.input.wheel(page, int(max(-2400, min(2400, delta))))
            page.wait_for_timeout(220)
        box = target.bounding_box()
        if not box or not (0 <= box["y"] + min(box["height"] / 2, height * .3) <= height):
            raise RuntimeError("The expected element did not scroll into view.")
        return box, box["y"] + min(box["height"] / 2, height * .3)

    def hover(self, page, target, view):
        self.guard(page, view)
        box, y = self.into_view(page, target)
        width = page.viewport_size["width"]
        x = max(8, min(width - 8, box["x"] + min(box["width"] / 2, 220)))
        self.input.move(page, x, y)
        page.wait_for_timeout(HOVER_PAUSE_MS)

    def wheel_container(self, page, target):
        """Scroll a sticky sidebar (the contents) with the wheel over it."""
        for _ in range(12):
            info = target.evaluate(
                """el => {
                    let s = el.parentElement;
                    while (s && s !== document.body && s !== document.documentElement) {
                        const style = getComputedStyle(s);
                        if (/(auto|scroll)/.test(style.overflowY) && s.scrollHeight > s.clientHeight) break;
                        s = s.parentElement;
                    }
                    if (!s || s === document.body || s === document.documentElement) return null;
                    const r = s.getBoundingClientRect(), e = el.getBoundingClientRect();
                    return [r.left, r.top, r.right, r.bottom, e.top + e.height / 2, s.scrollTop];
                }"""
            )
            if not info:
                return
            left, top, right, bottom, y, before = info
            if top + 12 <= y <= bottom - 12:
                return
            delta = y - (top + bottom) / 2
            self.input.move(page, (left + right) / 2, (top + bottom) / 2)
            sent, frames = 0, 18
            for frame in range(1, frames + 1):
                if frame % 6 == 0:
                    self.input.verify_focus()
                traveled = round(delta * ease(frame / frames))
                if traveled != sent:
                    page.mouse.wheel(0, traveled - sent)
                    sent = traveled
                page.wait_for_timeout(self.input.scroll_frame_ms)
            page.wait_for_timeout(200)
            after = target.evaluate(
                """el => { let s = el.parentElement;
                    while (s && !(/(auto|scroll)/.test(getComputedStyle(s).overflowY) && s.scrollHeight > s.clientHeight))
                        s = s.parentElement;
                    return s ? s.scrollTop : 0; }"""
            )
            if after == before:
                return  # The contents cannot scroll further; the click check reports any overlap.

    def switch_tab(self, index):
        self.input.select_tab(self.context, self.tabs, self.tabs[index])

    def open_in_new_tab(self, page, find_link, view, index, wanted, name):
        """Follow the link once and select the captured tab if it opened in the background."""
        self.status(f"Opening the linked {name} tab.", percent=0)
        if index == len(self.tabs):
            link = find_link()
            with self.context.expect_page(timeout=20000) as opened:
                self.click(page, link, view, modifiers=("Meta", "Shift"))
            self.tabs.append(opened.value)
        tab = self.tabs[index]
        self.status(f"Waiting for {name} to load in the {TAB_LABELS[index]}.", waiting=True, percent=33)
        tab.wait_for_url(lambda url: self.route.matches(wanted, url), wait_until="domcontentloaded", timeout=45000)
        self.status(f"Checking the selected {name} tab.", percent=66)
        self.switch_tab(index)
        return tab

    # ----- Wikipedia ------------------------------------------------------------
    def search(self, page, replace=False, *, report=None):
        from playwright.sync_api import expect

        units = len(self.route.query) + 2
        if report:
            report(0)
        field = page.locator("#searchInput")
        self.click(page, field, "portal")
        if replace:
            field.press("Meta+A" if sys.platform == "darwin" else "Control+A")
            field.press("Backspace")
        if report:
            report(100 // units)
        on_char = (lambda count: report((count + 1) * 100 // units)) if report else None
        self.input.type_text(field, self.route.query, on_char=on_char)
        expect(field).to_have_value(self.route.query)
        page.locator(f'a[href="{self.route.article}"]:visible').first.wait_for(state="visible")
        page.wait_for_timeout(650)
        if report:
            report(100)

    def section_link(self, page):
        # Destination-based: the contents link to the section anchor.
        return page.locator(f'#vector-toc a[href="#{self.route.section_anchor}"]').first

    def section_heading(self, page):
        return page.locator(f'[id="{self.route.section_anchor}"]').first

    def open_section(self, page):
        link = self.section_link(page)
        if not link.is_visible():
            titlebar = page.locator("#vector-page-titlebar-toc-label, #vector-page-titlebar-toc-checkbox").filter(visible=True).first
            if titlebar.is_visible():
                self.click(page, titlebar, "article")
        if not link.is_visible():
            parent = link.locator(
                "xpath=ancestor::li[contains(concat(' ', normalize-space(@class), ' '), ' vector-toc-level-1 ')][1]"
            )
            toggle = parent.locator(":scope > button.vector-toc-toggle")
            if toggle.count():
                self.click(page, toggle.first, "article")
            link.wait_for(state="visible", timeout=5000)
        self.wheel_container(page, link)
        label = " ".join(link.inner_text().split())
        self.click(page, link, "article")
        page.wait_for_url(lambda url: self.route.matches("section", url), timeout=10000)
        heading = self.section_heading(page)
        heading.wait_for(state="visible")
        deadline = time.monotonic() + 4
        top = None
        while time.monotonic() < deadline:
            top = heading.evaluate("h => h.getBoundingClientRect().top")
            if -8 <= top <= page.viewport_size["height"] * .45:
                break
            page.wait_for_timeout(150)
        else:
            raise RuntimeError(f"{self.route.section_label} did not come into view.")
        text = " ".join(heading.inner_text().split())
        return {"contents_label": label, "heading": text, "heading_top": round(top),
                "heading_matches": self.route.section_label in text}

    def section_geometry(self, page):
        return page.evaluate(
            """(id) => {
                const h = document.getElementById(id);
                if (!h) return null;
                const box = h.closest('.mw-heading') || h;
                const levelOf = el => {
                    const m = String(el.className || '').match(/mw-heading(\\d)/);
                    if (m) return +m[1];
                    return /^H[1-6]$/.test(el.tagName) ? +el.tagName[1] : 0;
                };
                const level = levelOf(box) || levelOf(h);
                let end;
                const parent = box.parentElement;
                if (parent && parent.tagName === 'SECTION' && parent.firstElementChild === box) {
                    end = parent.getBoundingClientRect().bottom;
                } else {
                    let n = box.nextElementSibling;
                    while (n) { const l = levelOf(n); if (l && l <= level) break; n = n.nextElementSibling; }
                    end = n ? n.getBoundingClientRect().top
                            : document.documentElement.scrollHeight - scrollY;
                }
                return [h.getBoundingClientRect().top, end, innerHeight];
            }""",
            self.route.section_anchor,
        )

    def verify_article(self, page):
        from playwright.sync_api import expect

        expect(page.locator("h1").first).to_contain_text(self.route.query, timeout=10000)

    def read_section(self, page):
        self.verify_article(page)
        geometry = self.section_geometry(page)
        if not geometry:
            raise RuntimeError(f"The article has no {self.route.section_label} heading.")
        top, end, height = geometry
        distance = min(700, end - height * .45)
        if distance >= 60:
            self.guard(page, "section")
            self.input.wheel(page, int(distance))
            page.wait_for_timeout(300)
        top, end, height = self.section_geometry(page)
        line = height * .35
        if not (top <= line < end):
            raise RuntimeError(f"The view left {self.route.section_label} while scrolling.")
        if not self.route.matches("section", page.url):
            raise RuntimeError("The article address no longer names the section.")
        active = page.locator(
            f'#vector-toc .vector-toc-list-item-active > a[href="#{self.route.section_anchor}"]'
        ).count()
        return {"reading_line_in_section": True, "section_top": round(top), "section_end": round(end),
                "contents_marks_active": bool(active)}

    def wikidata_link(self, page):
        return page.locator("#t-wikibase a").first

    def show_wikidata_link(self, page):
        self.status("Locating the Wikipedia tools.", percent=0)
        link = self.wikidata_link(page)
        if link.is_visible():
            mode = "pinned"
            header = page.locator("#vector-page-tools-pinned-container .vector-pinnable-header-label").first
            if header.is_visible():
                self.hover(page, header, "section")
            self.status("The Wikipedia tools are visible.", percent=33)
        else:
            mode = "dropdown"
            tools = page.locator("#vector-page-tools-dropdown-checkbox")
            if not tools.count() or not tools.bounding_box():
                tools = page.locator("#vector-page-tools-dropdown-label")
            self.guard(page, "section")
            self.into_view(page, tools)
            self.status("Opening the Wikipedia tools.", percent=33)
            self.click(page, tools, "section")
            link.wait_for(state="visible", timeout=5000)
        href = link.evaluate("a => a.href")
        if href not in self.route.item_links:
            raise RuntimeError(f"The Wikidata item link points to {href}, not {self.route.item_id}.")
        self.status("Highlighting the verified Wikidata item link.", percent=66)
        self.hover(page, link, "section")
        return {"tools": mode, "wikidata_link": href, "link_text": " ".join(link.inner_text().split())}

    # ----- Wikidata -------------------------------------------------------------
    def verify_item(self, page):
        if not self.route.matches("item", page.url):
            raise RuntimeError(f"The second tab is not {self.route.item_id}.")
        heading = page.locator("h1").first
        heading.wait_for(state="visible")
        text = " ".join(heading.inner_text().split())
        label = page.locator("h1 .wikibase-title-label").first
        exact = " ".join(label.inner_text().split()) if label.count() else None
        if self.route.item_id not in text or (exact or text).find(self.route.query) < 0:
            raise RuntimeError(f"Wikidata shows '{text}', not {self.route.query} ({self.route.item_id}).")
        if exact is not None and exact != self.route.query:
            raise RuntimeError(f"Wikidata labels this item '{exact}', not {self.route.query}.")
        return heading, {"item_heading": text, "item_label": exact}

    def show_statement(self, page, prop, label, wanted):
        group = page.locator(f'[id="{prop}"].wikibase-statementgroupview')
        name = group.locator(".wikibase-statementgroupview-property-label").first
        value = group.locator(".wikibase-statementview-mainsnak .wikibase-snakview-value").filter(
            has_text=wanted).first
        value.wait_for(state="visible", timeout=10000)
        scrolled_from = page.evaluate("scrollY")
        self.hover(page, name, "item")
        self.hover(page, value, "item")
        top = value.evaluate("el => el.getBoundingClientRect().top")
        text = " ".join(value.inner_text().split())
        shown_label = " ".join(name.inner_text().split())
        if wanted not in text or shown_label != label:
            raise RuntimeError(f"Wikidata shows '{shown_label}: {text}', not {label} {wanted}.")
        return {"property": prop, "label": shown_label, "value": text, "source": f"statement group {prop}",
                "scroll": {"from": scrolled_from, "to": page.evaluate("scrollY"), "value_top": round(top),
                           "viewport_height": page.viewport_size["height"]}}

    def gallery_link(self, page):
        return page.locator(f'a[href={json.dumps(self.route.gallery)}]').first

    # ----- Commons --------------------------------------------------------------
    def gallery_entry(self, page):
        anchors = page.locator(f'a[href="{self.route.file_path}"]')
        with_image = anchors.filter(has=page.locator("img"))
        return with_image.first if with_image.count() else anchors.first

    def find_entry(self, page):
        from playwright.sync_api import expect

        expect(page.locator("h1").first).to_contain_text(self.route.query)
        entry = self.gallery_entry(page)
        entry.wait_for(state="attached", timeout=15000)
        self.hover(page, entry, "gallery")
        thumb = entry.locator("img").first
        result = {"entry_href": entry.get_attribute("href")}
        if thumb.count():
            decoded = thumb.evaluate(
                """async img => {
                    const timer = new Promise(r => setTimeout(() => r('timeout'), 15000));
                    const outcome = await Promise.race([img.decode().then(() => 'decoded', e => 'error'), timer]);
                    return [outcome, img.complete, img.naturalWidth, img.currentSrc];
                }"""
            )
            if decoded[0] != "decoded" or not decoded[2]:
                raise RuntimeError("The gallery thumbnail did not finish decoding.")
            result.update(thumbnail=decoded[3], thumbnail_width=decoded[2])
        caption = entry.locator("xpath=ancestor::li[contains(@class, 'gallerybox')][1]//div[contains(@class, 'gallerytext')]")
        if caption.count():
            result["caption"] = " ".join(caption.first.inner_text().split())[:160]
        return result

    def open_file(self, page):
        entry = self.gallery_entry(page)
        self.click(page, entry, "gallery")
        viewer_link = page.locator(".mw-mmv-wrapper a.mw-mmv-description-page-button:visible").first
        deadline = time.monotonic() + 25
        via = "gallery link"
        while time.monotonic() < deadline and not self.route.matches("file", page.url):
            if viewer_link.count() and viewer_link.is_visible():
                if not self.route.matches("file", viewer_link.evaluate("a => a.href")):
                    raise RouteChanged("MediaViewer is not showing the expected Aldrin file.")
                via = "MediaViewer file description link"
                self.status("Commons opened MediaViewer; following its file description link.")
                self.click(page, viewer_link, "gallery")
                break
            page.wait_for_timeout(250)
        page.wait_for_url(lambda url: self.route.matches("file", url), wait_until="domcontentloaded", timeout=30000)
        title = "File:" + self.route.file_title.replace("_", " ")
        from playwright.sync_api import expect

        expect(page.locator("h1").first).to_contain_text(title, timeout=15000)
        return {"file_url": page.url, "via": via}

    def image_ready(self, page):
        image = page.locator("#file img").first
        self.status("Waiting for the Commons image to load and decode.", waiting=True)
        image.wait_for(state="visible", timeout=45000)
        result = image.evaluate(
            """async img => {
                const timer = new Promise(r => setTimeout(() => r('timeout'), 40000));
                const outcome = await Promise.race([img.decode().then(() => 'decoded', e => 'error'), timer]);
                const r = img.getBoundingClientRect();
                return {outcome, complete: img.complete, width: img.naturalWidth, height: img.naturalHeight,
                        src: img.currentSrc, top: r.top, bottom: r.bottom, shown: r.width * r.height};
            }"""
        )
        height = page.viewport_size["height"]
        if result["outcome"] != "decoded" or not result["complete"] or not result["width"]:
            raise RuntimeError("The Commons image did not decode successfully.")
        if "aldrin_looks_back" not in result["src"].lower():
            raise RuntimeError("The Commons file page shows a different image.")
        if not (result["top"] < height and result["bottom"] > 0 and result["shown"] > 10000):
            self.into_view(page, image)
        self.hover(page, image, "file")
        return {"image": result["src"], "natural_size": [result["width"], result["height"]]}

    def info_cell(self, page, field):
        return page.locator(f"#fileinfotpl_{field} + td").first

    def show_summary(self, page):
        heading = page.locator('[id="Summary"]').first
        if not heading.count():
            heading = page.get_by_role("heading", name="Summary").first
        self.hover(page, heading, "file")
        description = self.info_cell(page, "desc")
        text = " ".join(description.inner_text().split())
        if self.p["subject"] not in text:
            raise RuntimeError(f"The Summary description does not mention {self.p['subject']}.")
        self.hover(page, description, "file")
        return {"description": text[:240]}

    def id_row(self, page):
        expected = re.compile(rf"^\s*{re.escape(self.route.photo_id)}\s*$")
        alternate = page.locator("#mw-content-text").get_by_text(expected).filter(visible=True).first
        alternate.wait_for(state="visible", timeout=10000)
        return alternate, {"alternate_id": alternate.inner_text().strip()}

    def show_attribution(self, page):
        author = self.info_cell(page, "aut")
        text = " ".join(author.inner_text().split())
        wanted = self.p["author"]
        if wanted not in text and wanted.split()[-1] not in text:
            raise RuntimeError(f"The Commons author is '{text}', not {wanted}.")
        self.hover(page, author, "file")
        row, facts = self.id_row(page)
        self.hover(page, row, "file")
        return {"author": text[:160], **facts}

    def source_link(self, page):
        wanted = self.route.photo_id.lower()
        cell = self.info_cell(page, "src")
        scope = cell if cell.count() else page.locator("#mw-content-text")
        links = scope.locator('a[href*="images.nasa.gov"]')
        for index in range(links.count()):
            href = links.nth(index).evaluate("a => a.href")
            if wanted in href.lower() and self.route.matches("nasa", href):
                return links.nth(index), href
        raise RuntimeError(f"Commons has no Source link to NASA's {self.route.photo_id} record.")

    def show_source_link(self, page):
        label = page.locator("#fileinfotpl_src").first
        if label.count():
            self.hover(page, label, "file")
        link, href = self.source_link(page)
        self.hover(page, link, "file")
        return {"source_link": href}

    # ----- NASA -----------------------------------------------------------------
    def nasa_state(self, page):
        return page.evaluate(
            """async ([id, title]) => {
                const text = document.body ? document.body.innerText : '';
                const visible = el => { const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
                const heads = [...document.querySelectorAll('h1, h2, h3, [role="heading"]')]
                    .filter(visible).map(h => h.innerText.trim());
                const want = id.toLowerCase();
                let image = null;
                for (const img of document.images) {
                    const r = img.getBoundingClientRect();
                    if (!img.complete || !img.naturalWidth || r.width < 120 || r.height < 120) continue;
                    if (r.bottom <= 0 || r.top >= innerHeight) continue;
                    const src = (img.currentSrc || img.src).toLowerCase();
                    let decoded = false;
                    try { await img.decode(); decoded = true; } catch (e) { decoded = false; }
                    if (!decoded) continue;
                    const candidate = {src: img.currentSrc || img.src, w: img.naturalWidth, h: img.naturalHeight,
                                       id_in_src: src.includes(want), decoded};
                    if (!image || (candidate.id_in_src && !image.id_in_src)) image = candidate;
                }
                return {title: text.includes(title),
                        heading: heads.find(h => /aldrin/i.test(h) && /easep/i.test(h)) || null,
                        id_shown: text.toLowerCase().includes(want), image};
            }""",
            [self.route.photo_id, self.p["nasa_title"]],
        )

    def nasa_ready(self, page):
        deadline = time.monotonic() + 75
        state = None
        while time.monotonic() < deadline:
            state = self.nasa_state(page)
            # The caption can render before the medium image decodes: gate on the decoded photo itself.
            image = state["image"]
            if (state["title"] or state["heading"]) and state["id_shown"] and image and image["id_in_src"]:
                break
            waiting_for = "image" if state["title"] or state["heading"] else "image and title"
            self.status(f"Waiting for NASA's page to render the {waiting_for}.", waiting=True)
            page.wait_for_timeout(500)
        else:
            raise RuntimeError(f"NASA's page did not render the image and title in time: {state}")
        title = page.get_by_text(self.p["nasa_title"]).filter(visible=True).first
        if not title.count():
            title = page.get_by_role("heading").filter(has_text=re.compile("EASEP", re.I)).filter(visible=True).first
        self.hover(page, title, "nasa")
        return {"title_exact": state["title"], "heading": state["heading"], "image": state["image"]}

    def nasa_record(self, page):
        term = re.compile(r"EASEP|Early Apollo Scientific Experiments? Package", re.I)
        candidates = page.get_by_text(term)
        caption, caption_text = None, ""
        for index in range(min(candidates.count(), 12)):
            item = candidates.nth(index)
            if not item.is_visible():
                continue
            text = " ".join(item.inner_text().split())
            if len(text) > len(self.p["nasa_title"]) + 15 and len(text) > len(caption_text):
                caption, caption_text = item, text
        if caption is None:
            raise RuntimeError("NASA's page shows no EASEP caption beyond the title.")
        record = page.get_by_text(re.compile(rf"^\s*{re.escape(self.route.photo_id)}\s*$", re.I)).first
        self.hover(page, caption, "nasa")
        facts = {"caption": caption_text[:300]}
        if record.count() and record.is_visible():
            self.hover(page, record, "nasa")
            facts["nasa_id"] = record.inner_text().strip()
        elif not self.nasa_state(page)["id_shown"]:
            raise RuntimeError(f"NASA's page does not show {self.route.photo_id}.")
        return facts

    # ----- confirmation and return ------------------------------------------------
    def return_commons(self):
        self.status("Clicking the Commons tab in Chrome.")
        self.switch_tab(2)
        page = self.tabs[2]
        if not self.route.matches("file", page.url):
            raise RuntimeError("The third tab no longer shows the Commons file.")
        commons_has = self.route.photo_id in page.evaluate("document.body.innerText")
        nasa_text = self.tabs[3].evaluate("document.body.innerText")
        nasa_has = self.route.photo_id.lower() in nasa_text.lower() and "EASEP" in nasa_text
        if not (commons_has and nasa_has):
            raise RuntimeError("Commons and NASA no longer show the same photo ID.")
        row, facts = self.id_row(page)
        self.hover(page, row, "file")
        self.status(f"Pending: compare {self.route.photo_id} on Commons with NASA's EASEP record, then choose Confirm.",
                    waiting=True)
        return {"commons_shows_id": commons_has, "nasa_shows_id_and_easep": nasa_has, **facts}

    def return_wikipedia(self):
        self.status("Clicking the Wikipedia tab in Chrome.")
        self.switch_tab(0)
        page = self.tabs[0]
        if not self.route.matches("section", page.url):
            raise RuntimeError(f"The first tab no longer shows {self.route.section_label}.")
        self.verify_article(page)
        return self.open_section(page)

    def close_tabs(self):
        views, _ = EXPECTED["close-tabs"]
        closed = []
        while self.context.pages:
            self.input.verify_focus()
            live = [(page, view) for page, view in zip(self.tabs, views) if not page.is_closed()]
            if {page for page, _ in live} != set(self.context.pages):
                raise RouteChanged("Route changed: a demo tab moved out of this browser. Stop the run.")
            active = self.active_index()
            if active is None or active >= len(live):
                raise RouteChanged("Route changed: select an owned tab in Chrome.")
            page, view = live[active]
            self.guard(page, view)
            if not self.route.matches(view, page.url):
                raise RouteChanged(f"Route changed: restore {self.route.names[view]} before closing.")
            title = page.title()
            if not title.strip():
                raise RouteChanged("Route changed: wait for the selected tab's title before closing.")
            with page.expect_event("close", timeout=10000):
                native_input("close-tab", self.input.chrome_pid, title)
            closed.append(title)
        return {"closed": closed, "remaining_tabs": 0}

    # ----- steps --------------------------------------------------------------------
    def run(self, step):
        page = self.verify_route(step)
        if step == "open-wikipedia":
            self.input.verify_focus()
            native_input("address", self.input.chrome_pid, self.route.portal)
            page.wait_for_url(self.route.portal, wait_until="domcontentloaded", timeout=25000)
            page.locator("#searchInput").wait_for(state="visible")
            return {"url": page.url}
        if step == "search-apollo":
            self.search(page, report=lambda percent: self.status(
                "Typing and checking the Wikipedia search.", percent=percent,
            ))
            return {"query": self.route.query}
        if step == "open-article":
            self.click(page, page.locator(f'a[href="{self.route.article}"]:visible').first, "portal")
            page.wait_for_url(self.route.article, wait_until="domcontentloaded", timeout=25000)
            self.verify_article(page)
            return {"article": page.url}
        if step == "open-section":
            return self.open_section(page)
        if step == "read-section":
            return self.read_section(page)
        if step == "show-wikidata-link":
            return self.show_wikidata_link(page)
        if step == "open-wikidata":
            tab = self.open_in_new_tab(page, lambda: self.wikidata_link(page), "section", 1, "item",
                                       f"Wikidata item {self.route.item_id}")
            _, facts = self.verify_item(tab)
            return {"url": tab.url, **facts}
        if step == "show-item":
            heading, facts = self.verify_item(page)
            self.hover(page, heading, "item")
            return facts
        if step == "show-start-time":
            return self.show_statement(page, "P619", "UTC date of spacecraft launch", self.p["start_time"])
        if step == "show-end-time":
            facts = self.show_statement(page, "P620", "UTC date of spacecraft landing", self.p["end_time"])
            _, item = self.verify_item(page)
            return {**facts, **item}
        if step == "show-gallery-link":
            link = self.gallery_link(page)
            href = link.evaluate("a => a.href")
            if href.split("#")[0] != self.route.gallery:
                raise RuntimeError(f"The Commons gallery link points to {href}.")
            self.hover(page, link, "item")
            return {"gallery_link": href}
        if step == "open-gallery":
            tab = self.open_in_new_tab(page, lambda: self.gallery_link(page), "item", 2, "gallery", "the Commons gallery")
            from playwright.sync_api import expect

            expect(tab.locator("h1").first).to_contain_text(self.route.query)
            return {"url": tab.url}
        if step == "find-entry":
            return self.find_entry(page)
        if step == "open-file":
            return self.open_file(page)
        if step == "image-ready":
            return self.image_ready(page)
        if step == "show-summary":
            return self.show_summary(page)
        if step == "show-attribution":
            return self.show_attribution(page)
        if step == "show-source-link":
            return self.show_source_link(page)
        if step == "open-nasa":
            tab = self.open_in_new_tab(page, lambda: self.source_link(page)[0], "file", 3, "nasa",
                                       f"NASA's {self.route.photo_id} record")
            return {"url": tab.url}
        if step == "nasa-ready":
            return self.nasa_ready(page)
        if step == "nasa-record":
            return self.nasa_record(page)
        if step == "return-commons":
            return self.return_commons()
        if step == "return-wikipedia":
            return self.return_wikipedia()
        if step == "close-tabs":
            return self.close_tabs()
        raise RuntimeError(f"Unknown step: {step}")

    def capture(self, step):
        """Keep a screenshot of the verified active tab in the run session."""
        if not self.p.get("screenshots", True) or not self.evidence.shots:
            return None
        try:
            index = self.active_index()
            if index is None:
                return None
            path = self.evidence.shots / f"{STEPS.index(step) + 1:02d}-{step}.png"
            self.tabs[index].screenshot(path=str(path), caret="initial", timeout=5000)
            return str(path)
        except Exception as error:  # evidence only; never fails the step
            print(f"screenshot skipped for {step}: {error}", file=sys.stderr, flush=True)
            return None

    def preview(self, step):
        """Back: read-only. Report where the step's view lives; never switch, click or navigate."""
        tab = SHOWN_TAB.get(step)
        if not self.context or not any(not page.is_closed() for page in self.tabs) or tab is None:
            return "Cue only: the demo tabs are closed or this step has no live view."
        if tab >= len(self.tabs) or self.tabs[tab].is_closed():
            return "Cue only: that tab is no longer open."
        try:
            active = self.active_index()
        except RouteChanged:
            active = None
        if active == tab:
            return f"The {TAB_LABELS[tab]} still shows this view."
        return f"Cue only: this view is in the {TAB_LABELS[tab]}. Forward continues from the current tab."

    def cleanup(self):
        try:
            if self.context:
                self.context.close()
        finally:
            self.context = None
            if self.playwright:
                self.playwright.stop()
                self.playwright = None


def handle(walkthrough, request):
    operation = request["op"]
    step = request.get("step")
    walkthrough.request = request
    capabilities, facts = {}, {}
    try:
        if operation == "check":
            walkthrough.check()
        elif operation == "prepare":
            walkthrough.prepare(request["session_dir"])
            capabilities = {"verify_route": True, "restore_route": True}
        elif operation == "rehearse":
            if step is None:
                walkthrough.launch(request["session_dir"])
        elif operation == "verify":
            walkthrough.verify_route(step)
        elif operation == "restore":
            walkthrough.restore_route(step)
        elif operation == "run":
            facts = walkthrough.run(step) or {}
            shot = walkthrough.capture(step) if step != "close-tabs" else None
            if shot:
                facts["screenshot"] = shot
        elif operation == "preview":
            detail = walkthrough.preview(step)
            walkthrough.status(detail)
            facts = {"preview": detail}
        elif operation == "cleanup":
            walkthrough.cleanup()
        else:
            raise RuntimeError(f"Unsupported operation: {operation}")
        reply = {"ok": True, **capabilities}
    except RouteChanged as error:
        reply = {"ok": False, "route_changed": True, "error": str(error)}
    except Exception as error:
        reply = {"ok": False, "error": (str(error).strip().splitlines() or [type(error).__name__])[0]}
    entry = {"op": operation, "step": step, "ok": reply["ok"]}
    if not reply["ok"]:
        entry["error"] = reply["error"]
    if operation == "verify":
        # The presenter polls every half second; keep only changes.
        key = (step, reply.get("error"))
        if key != walkthrough.evidence.last_verify:
            walkthrough.evidence.last_verify = key
            walkthrough.evidence.record(**entry)
    elif operation != "check":
        try:
            entry.update(walkthrough.snapshot())
        except Exception:
            pass
        walkthrough.evidence.record(**entry, evidence=facts)
    respond(request, "done", **reply)


def main():
    walkthrough = Apollo()
    for line in sys.stdin:
        request = json.loads(line)
        handle(walkthrough, request)
        if request["op"] == "cleanup":
            break


if __name__ == "__main__":
    main()

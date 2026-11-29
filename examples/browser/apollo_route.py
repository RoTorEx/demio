"""Pure route model for the Apollo 11 provenance walkthrough.

No browser imports: the adapter feeds rendered tab state in, and the unit tests
exercise the same expectations and Route changed messages offline.
"""
from urllib.parse import quote, unquote, urlsplit

BLANK_TABS = {"about:blank", "chrome://newtab/", "chrome://new-tab-page/"}

STEPS = [
    "open-wikipedia", "search-apollo", "open-article", "open-section", "read-section",
    "show-wikidata-link", "open-wikidata", "show-item", "show-start-time", "show-end-time",
    "show-gallery-link", "open-gallery", "find-entry", "open-file", "image-ready",
    "show-summary", "show-attribution", "show-source-link", "open-nasa", "nasa-ready",
    "nasa-record", "return-commons", "return-wikipedia", "close-tabs",
]

TAB_LABELS = ["first tab (Wikipedia)", "second tab (Wikidata)", "third tab (Commons)", "fourth tab (NASA)"]

# Owned tab views required *before* each pending step runs, and the tab that must be active.
_W, _D, _C, _N = "section", "item", "file", "nasa"
EXPECTED = {
    "open-wikipedia": (["blank"], 0),
    "search-apollo": (["portal"], 0),
    "open-article": (["portal"], 0),
    "open-section": (["article"], 0),
    "read-section": ([_W], 0),
    "show-wikidata-link": ([_W], 0),
    "open-wikidata": ([_W], 0),
    "show-item": ([_W, _D], 1),
    "show-start-time": ([_W, _D], 1),
    "show-end-time": ([_W, _D], 1),
    "show-gallery-link": ([_W, _D], 1),
    "open-gallery": ([_W, _D], 1),
    "find-entry": ([_W, _D, "gallery"], 2),
    "open-file": ([_W, _D, "gallery"], 2),
    "image-ready": ([_W, _D, _C], 2),
    "show-summary": ([_W, _D, _C], 2),
    "show-attribution": ([_W, _D, _C], 2),
    "show-source-link": ([_W, _D, _C], 2),
    "open-nasa": ([_W, _D, _C], 2),
    "nasa-ready": ([_W, _D, _C, _N], 3),
    "nasa-record": ([_W, _D, _C, _N], 3),
    "return-commons": ([_W, _D, _C, _N], 3),
    "return-wikipedia": ([_W, _D, _C, _N], 2),
    "close-tabs": ([_W, _D, _C, _N], 0),
}

# The view each completed step leaves on screen (used by Back previews).
SHOWN_TAB = {
    step: (0 if index < 6 else 1 if index < 11 else 2 if index < 18 else 3)
    for index, step in enumerate(STEPS)
}
SHOWN_TAB.update({"open-wikidata": 1, "open-gallery": 2, "open-nasa": 3,
                  "return-commons": 2, "return-wikipedia": 0, "close-tabs": None})


def strip_fragment(url):
    return url.split("#", 1)[0]


def fragment(url):
    return unquote(url.split("#", 1)[1]) if "#" in url else ""


def origin(url):
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def wiki_url(origin_url, title):
    return origin_url + "/wiki/" + quote(title.replace(" ", "_"), safe="_-.:,()'")


class Route:
    def __init__(self, parameters):
        p = parameters
        self.query = p["query"]
        self.portal = p["portal"]
        self.article = wiki_url("https://en.wikipedia.org", p["article"])
        self.section_anchor = p["section_anchor"]
        self.section_label = p["section_label"]
        self.item_id = p["wikidata_item"]
        self.item = "https://www.wikidata.org/wiki/" + self.item_id
        self.item_links = {self.item, "https://www.wikidata.org/wiki/Special:EntityPage/" + self.item_id}
        self.gallery = wiki_url("https://commons.wikimedia.org", p["gallery"])
        self.file_title = p["file"]
        self.file = wiki_url("https://commons.wikimedia.org", "File:" + p["file"])
        self.file_path = urlsplit(self.file).path
        self.photo_id = p["photo_id"]
        self.nasa = "https://images.nasa.gov/details/" + self.photo_id.lower()
        self.origins = {
            "blank": None, "portal": origin(self.portal), "article": "https://en.wikipedia.org",
            "section": "https://en.wikipedia.org", "item": "https://www.wikidata.org",
            "gallery": "https://commons.wikimedia.org", "file": "https://commons.wikimedia.org",
            "nasa": "https://images.nasa.gov",
        }
        self.names = {
            "blank": "the blank Chrome tab",
            "portal": "the Wikipedia portal search",
            "article": f"the {self.query} article",
            "section": f"{self.section_label} in the {self.query} article",
            "item": f"the {self.query} item {self.item_id} in Wikidata",
            "gallery": f"the {self.query} gallery in Commons",
            "file": "the Aldrin Looks Back at Tranquility Base file in Commons",
            "nasa": f"NASA's {self.photo_id} record",
        }

    def matches(self, view, url):
        if view == "blank":
            return url in BLANK_TABS
        if view == "portal":
            return strip_fragment(url) == self.portal
        if view == "article":
            return strip_fragment(url) == self.article
        if view == "section":
            return strip_fragment(url) == self.article and fragment(url) == self.section_anchor
        if view == "item":
            return strip_fragment(url) == self.item
        if view == "gallery":
            # Commons MediaViewer keeps the gallery address and adds #/media/...
            return strip_fragment(url) == self.gallery
        if view == "file":
            return strip_fragment(url) == self.file
        if view == "nasa":
            # Current form /details/<id>; NASA also served the legacy /details-<id>.html form.
            address = strip_fragment(url).split("?", 1)[0].rstrip("/").lower()
            legacy = "https://images.nasa.gov/details-" + self.photo_id.lower()
            return address in (self.nasa, legacy, legacy + ".html")
        raise ValueError(view)

    def problem(self, step, states):
        """Return a Route changed message, or None when the owned view is ready.

        states: one (url, visible) pair per owned tab, in opening order, or
        None when Playwright saw an extra tab that the demo does not own.
        """
        views, active = EXPECTED[step]
        if states is None:
            return "Route changed: close the extra Chrome tab or window, then choose Check route."
        if len(states) < len(views):
            return "Route changed: a demo tab was closed. Stop and start a fresh run."
        if len(states) > len(views):
            return "Route changed: close the extra Chrome tab, then choose Check route."
        for index, (view, (url, _)) in enumerate(zip(views, states)):
            if not self.matches(view, url):
                where = TAB_LABELS[index] if len(views) > 1 else "demo tab"
                return f"Route changed: return the {where} to {self.names[view]}, then choose Check route."
        visible = [index for index, (_, shown) in enumerate(states) if shown]
        if not visible:
            return "Route changed: bring the demo Chrome window forward, then choose Check route."
        if len(visible) > 1:
            return "Route changed: keep the demo tabs together in one Chrome window."
        if visible[0] != active:
            return (f"Route changed: select the {TAB_LABELS[active]}, showing "
                    f"{self.names[views[active]]}, then choose Check route.")
        return None

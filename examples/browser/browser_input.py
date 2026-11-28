"""Paced input and native Chrome controls for Demio browser adapters."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlsplit


CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
BLANK_TABS = {"about:blank", "chrome://newtab/", "chrome://new-tab-page/"}
MOVE_FRAME_MS = 26
TYPE_DELAY_MS = 90


class RouteChanged(RuntimeError):
    pass


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def ease(progress):
    return progress * progress * (3 - 2 * progress)


def matches_address(address, url):
    if not address:
        return False
    shown = urlsplit(address if "://" in address else "//" + address)
    expected = urlsplit(url)

    def visible(parts):
        return (parts.netloc.lower().removeprefix("www."), unquote(parts.path) or "/",
                unquote(parts.query), unquote(parts.fragment))

    return (not shown.scheme or shown.scheme == expected.scheme) and visible(shown) == visible(expected)


def native_input(*arguments):
    helper = os.environ.get("DEMIO_NATIVE_INPUT")
    if not helper:
        raise RuntimeError("Run this rehearsal with the Demio native bundle.")
    timeout = 25 + 0.36 * len(arguments[2]) if arguments[0] == "address" else 25
    result = subprocess.run(
        [helper, "--native-input", *map(str, arguments)], capture_output=True, text=True, timeout=timeout
    )
    if result.returncode == 3:
        raise RouteChanged(result.stderr.strip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "The Chrome control could not be used.")
    return result.stdout.strip()


class BrowserInput:
    def __init__(self, headless, focus_required):
        self.position = None
        self.focus_required = focus_required
        self.focus_path = None
        session_dir = os.environ.get("DEMIO_SESSION_DIR")
        self.stop_path = Path(session_dir) / "stopping" if session_dir else None
        speeds = json.loads(os.environ.get("DEMIO_INPUT", "{}"))
        self.move_frame_ms = MOVE_FRAME_MS / speeds.get("pointer_speed", 1)
        self.type_delay_ms = TYPE_DELAY_MS / speeds.get("typing_speed", 1)
        self.scroll_frame_ms = 29 / speeds.get("scroll_speed", 1)
        self.chrome_pid = None
        self.native_controls = False
        self.warp = None
        if not headless and sys.platform == "darwin":
            graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            self.warp = graphics.CGWarpMouseCursorPosition
            self.warp.argtypes = [Point]
            self.warp.restype = ctypes.c_int32
            self.event = graphics.CGEventCreate
            self.event.argtypes = [ctypes.c_void_p]
            self.event.restype = ctypes.c_void_p
            self.location = graphics.CGEventGetLocation
            self.location.argtypes = [ctypes.c_void_p]
            self.location.restype = Point
            foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            self.release = foundation.CFRelease
            self.release.argtypes = [ctypes.c_void_p]
            self.release.restype = None

    def track_focus(self, session, native_controls):
        self.native_controls = native_controls
        if not self.focus_required and not native_controls:
            return
        self.focus_path = Path(session) / "foreground-pid"
        children = {}
        processes = subprocess.check_output(["/bin/ps", "-axo", "pid=,ppid=,comm="], text=True)
        for process in processes.splitlines():
            pid, parent, executable = process.split(maxsplit=2)
            children.setdefault(int(parent), []).append((int(pid), Path(executable).name))
        owned = children.get(os.getpid(), []).copy()
        while owned:
            pid, command = owned.pop()
            if command == CHROME.name:
                self.chrome_pid = pid
                return
            owned.extend(children.get(pid, ()))
        raise RuntimeError("Could not identify the owned Chrome process.")

    def verify_focus(self):
        if self.stop_path and self.stop_path.exists():
            raise RuntimeError("Scenario stopped.")
        if self.focus_required:
            try:
                focused_pid = int(self.focus_path.read_text())
            except (OSError, ValueError):
                focused_pid = None
            if focused_pid != self.chrome_pid:
                raise RouteChanged("Return to the owned Chrome window, then choose Check route.")

    def require_tab(self, page):
        self.verify_focus()
        if page.is_closed() or not page.evaluate("!document.hidden"):
            raise RouteChanged("Return to the expected Chrome tab, then choose Check route.")

    def owned_tabs(self, context, owned):
        tabs = [page for page in owned if not page.is_closed()]
        if set(tabs) != set(context.pages):
            raise RouteChanged("Keep only the owned Chrome tabs in the rehearsal window.")
        return tabs

    def active_tab(self, context, owned):
        self.verify_focus()
        tabs = self.owned_tabs(context, owned)
        if self.native_controls and tabs:
            number, labels = json.loads(native_input("selected-tab", self.chrome_pid, len(tabs)))
            index = number - 1
            if not 0 <= index < len(tabs):
                raise RouteChanged("Select an owned Chrome tab.")
            selected = tabs[index]
            if len(tabs) > 1:
                title = selected.title()
                if not title or not any(
                    label == title or label.startswith((title + " - ", title + ", "))
                    for label in labels
                ):
                    address = native_input("tab-address", self.chrome_pid)
                    blank = selected.url in BLANK_TABS and (not address or address in BLANK_TABS)
                    if not blank and not matches_address(address, selected.url):
                        raise RouteChanged("Restore the original Chrome tab order and choose Check route.")
            return selected
        visible = [page for page in tabs if page.evaluate("!document.hidden")]
        if len(visible) != 1:
            raise RouteChanged("Select the rehearsal tab in the owned Chrome window.")
        return visible[0]

    def select_tab(self, context, owned, target):
        """Select the target in a single owned Chrome window and confirm its activation."""
        tabs = self.owned_tabs(context, owned)
        if target not in tabs or len(tabs) > 8:
            raise RouteChanged("Select one of the first eight owned Chrome tabs.")
        if self.active_tab(context, owned) == target:
            return
        native_input("select-tab", self.chrome_pid, tabs.index(target) + 1)
        if self.native_controls:
            # Playwright emulates focus and visibility for background pages.
            for _ in range(12):
                if self.active_tab(context, owned) == target:
                    return
                target.wait_for_timeout(100)
            raise RouteChanged("Restore the original Chrome tab order and choose Check route.")
        try:
            target.wait_for_function("() => !document.hidden", timeout=4000)
        except Exception as error:
            raise RouteChanged("Restore the original Chrome tab order and choose Check route.") from error
        self.require_tab(target)
        self.owned_tabs(context, owned)

    def move(self, page, x, y):
        self.verify_focus()
        size = page.viewport_size
        start_x, start_y = self.position or (size["width"] * .26, size["height"] * .65)
        origin = None
        if self.warp:
            left, top, frame_width, toolbar, visible = page.evaluate(
                """() => [screenX, screenY, outerWidth - innerWidth,
                          outerHeight - innerHeight, !document.hidden]"""
            )
            if not visible and self.focus_required:
                raise RouteChanged("Return to the rehearsal tab in Chrome.")
            if visible and 0 <= frame_width <= 12 and 0 < toolbar < 250:
                origin = (left + frame_width / 2, top + toolbar - 1)
                event = self.event(None)
                if event:
                    cursor = self.location(event)
                    self.release(event)
                    start_x, start_y = cursor.x - origin[0], cursor.y - origin[1]
        for step in range(19):
            if step in (6, 12, 18):
                self.require_tab(page)
            eased = ease(step / 18)
            px = start_x + (x - start_x) * eased
            py = start_y + (y - start_y) * eased
            if origin:
                self.warp(Point(origin[0] + px, origin[1] + py))
            if 0 <= px < size["width"] and 0 <= py < size["height"]:
                page.mouse.move(px, py)
            page.wait_for_timeout(self.move_frame_ms)
        self.position = (x, y)

    def click(self, page, target, modifier=None, *, before_click=None, scroll_region=None):
        target.wait_for(state="visible")
        for _ in range(16):
            left, top, right, bottom = self.scroll_bounds(page, scroll_region)
            box = target.bounding_box()
            if not box:
                raise RuntimeError("The expected control lost its visible position.")
            x = box["x"] + box["width"] / 2
            y = box["y"] + box["height"] / 2
            if not left < x < right:
                raise RuntimeError("The expected control is outside the browser's width.")
            if top < y < bottom:
                break
            delta = y - (top + bottom) / 2
            self.wheel(page, max(-560, min(560, round(delta))), region=scroll_region)
        else:
            raise RuntimeError("The expected control did not scroll into view.")
        for attempt in range(2):
            self.move(page, x, y)
            visible, hit, new_center = target.evaluate(
                """(element, [x, y]) => {
                    const hits = (a, b) => element.contains(document.elementFromPoint(a, b));
                    const rect = element.getBoundingClientRect();
                    const next = [rect.x + rect.width / 2, rect.y + rect.height / 2];
                    return [!document.hidden, hits(x, y), hits(...next) ? next : null];
                }""",
                [x, y],
            )
            if not visible:
                raise RouteChanged("Return to the rehearsal tab in Chrome.")
            if hit:
                break
            if attempt or new_center is None or new_center == [x, y]:
                raise RuntimeError("Another element covers the expected control.")
            # Fonts or layout may finish loading during the pointer movement.
            x, y = new_center
        self.require_tab(page)
        if modifier:
            page.keyboard.down(modifier)
        try:
            if not target.evaluate(
                "(el, [x, y]) => el.contains(document.elementFromPoint(x, y))", [x, y]
            ):
                raise RouteChanged("Uncover the expected Chrome control, then choose Check route.")
            if before_click:
                before_click()
            page.mouse.click(x, y, delay=100)
        finally:
            if modifier:
                page.keyboard.up(modifier)
        page.wait_for_timeout(280)

    def type_text(self, field, text, *, on_char=None):
        for count, letter in enumerate(text, 1):
            self.verify_focus()
            if not field.evaluate("(el) => !document.hidden && document.activeElement === el"):
                raise RouteChanged("Focus the expected input in Chrome, then choose Check route.")
            field.press_sequentially(letter, delay=self.type_delay_ms)
            if on_char:
                on_char(count)

    def scroll_bounds(self, page, region):
        size = page.viewport_size
        if region is None:
            return 0, 0, size["width"], size["height"]
        box = region.bounding_box()
        if not box:
            raise RuntimeError("The expected scroll region is hidden.")
        left, top = max(0, box["x"]), max(0, box["y"])
        right = min(size["width"], box["x"] + box["width"])
        bottom = min(size["height"], box["y"] + box["height"])
        if left >= right or top >= bottom:
            raise RuntimeError("The expected scroll region is outside the browser view.")
        return left, top, right, bottom

    def wheel(self, page, distance, *, region=None):
        left, top, right, bottom = self.scroll_bounds(page, region)
        self.move(page, left + (right - left) * .58, top + (bottom - top) * .68)

        def position():
            return page.evaluate("scrollY") if region is None else region.evaluate("el => el.scrollTop")

        before = position()
        sent = 0
        frames = max(16, min(48, abs(distance) // 20))
        for frame in range(1, frames + 1):
            if frame % 6 == 0:
                self.require_tab(page)
            traveled = round(distance * ease(frame / frames))
            if traveled != sent:
                page.mouse.wheel(0, traveled - sent)
                sent = traveled
            page.wait_for_timeout(self.scroll_frame_ms)
        page.wait_for_timeout(80)
        if position() == before:
            raise RuntimeError("The expected browser region did not scroll.")

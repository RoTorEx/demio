"""Paced input and native Chrome controls for Demio browser adapters."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys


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


def native_input(*arguments):
    helper = os.environ.get("DEMIO_NATIVE_INPUT")
    if not helper:
        raise RuntimeError("Run this rehearsal with the Demio native bundle.")
    result = subprocess.run(
        [helper, "--native-input", *map(str, arguments)], capture_output=True, text=True, timeout=25
    )
    if result.returncode == 3:
        raise RouteChanged(result.stderr.strip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "The Chrome control could not be used.")


class BrowserInput:
    def __init__(self, headless, focus_required):
        self.position = None
        self.focus_required = focus_required
        self.focus_path = None
        session_dir = os.environ.get("DEMIO_SESSION_DIR")
        self.stop_path = Path(session_dir) / "stopping" if session_dir else None
        self.chrome_pid = None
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
                raise RouteChanged("Return to the rehearsal window in Chrome.")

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
                self.verify_focus()
            eased = ease(step / 18)
            px = start_x + (x - start_x) * eased
            py = start_y + (y - start_y) * eased
            if origin:
                self.warp(Point(origin[0] + px, origin[1] + py))
            if 0 <= px < size["width"] and 0 <= py < size["height"]:
                page.mouse.move(px, py)
            page.wait_for_timeout(MOVE_FRAME_MS)
        self.position = (x, y)

    def click(self, page, target, modifier=None):
        target.wait_for(state="visible")
        size = page.viewport_size
        for _ in range(16):
            box = target.bounding_box()
            if not box:
                raise RuntimeError("The expected control lost its visible position.")
            x = box["x"] + box["width"] / 2
            y = box["y"] + box["height"] / 2
            if not 0 < x < size["width"]:
                raise RuntimeError("The expected control is outside the browser's width.")
            if 0 < y < size["height"]:
                break
            # Bring the target into view with real wheel input.
            delta = y - size["height"] / 2
            self.wheel(page, max(-560, min(560, round(delta))))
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
        self.verify_focus()
        if modifier:
            page.keyboard.down(modifier)
        try:
            page.mouse.click(x, y, delay=100)
        finally:
            if modifier:
                page.keyboard.up(modifier)
        page.wait_for_timeout(280)

    def type_text(self, field, text):
        for letter in text:
            self.verify_focus()
            field.press_sequentially(letter, delay=TYPE_DELAY_MS)

    def wheel(self, page, distance):
        size = page.viewport_size
        self.move(page, size["width"] * .58, size["height"] * .68)
        before = page.evaluate("scrollY")
        sent = 0
        frames = max(16, min(48, abs(distance) // 20))
        for frame in range(1, frames + 1):
            if frame % 6 == 0:
                self.verify_focus()
            traveled = round(distance * ease(frame / frames))
            if traveled != sent:
                page.mouse.wheel(0, traveled - sent)
                sent = traveled
            page.wait_for_timeout(29)
        page.wait_for_timeout(80)
        if page.evaluate("scrollY") == before:
            raise RuntimeError("The browser view did not scroll.")

"""Reusable input and screen checks for one owned macOS Terminal window."""
from dataclasses import dataclass
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import time


class RouteChanged(RuntimeError):
    pass


def terminal(script, *arguments, timeout=8):
    result = subprocess.run(
        ["/usr/bin/osascript", "-", *map(str, arguments)],
        input=f'on run argv\ntell application "Terminal"\n{script}\nend tell\nend run\n',
        text=True, capture_output=True, timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Terminal automation failed.")
    return result.stdout.rstrip("\n")


def native_input(*arguments, text_length=0):
    helper = os.environ.get("DEMIO_NATIVE_INPUT")
    if not helper:
        raise RuntimeError("Run this rehearsal with the Demio native bundle.")
    result = subprocess.run(
        [helper, "--native-input", *arguments], capture_output=True, text=True,
        timeout=15 + 0.36 * text_length,
    )
    if result.returncode == 3:
        raise RouteChanged(result.stderr.strip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not send input to the rehearsal Terminal.")


@dataclass(frozen=True)
class Screen:
    bounds: str
    busy: bool
    text: str


class TerminalWindow:
    def __init__(self):
        session = os.environ.get("DEMIO_SESSION_DIR")
        self.stop_path = Path(session) / "stopping" if session else None
        self.window = self.tty = None
        self.title = "Demio rehearsal " + secrets.token_hex(4)

    def open(self, directory=None):
        """Prepare an idle shell. The optional folder is setup, before any demo action."""
        if os.environ.get("DEMIO_INTERACTIVE_TERMINAL") == "1":
            raise RuntimeError("Open the Terminal rehearsal with the presenter window.")
        native_input("desktop")
        bootstrap = f"cd {shlex.quote(str(directory))} && /usr/bin/clear" if directory is not None else ""
        window, tty = terminal(
            'set previousIDs to id of every window\n'
            'set demoTab to do script (item 1 of argv)\n'
            'set demoWindow to front window\n'
            'set demoID to id of demoWindow\n'
            'if demoID is in previousIDs then error "Terminal did not create a separate window."\n'
            'if tty of demoTab is not (tty of selected tab of demoWindow) then error "The new tab could not be identified."\n'
            'set custom title of demoTab to (item 2 of argv)\n'
            'set title displays custom title of demoTab to true\n'
            'activate\n'
            'repeat 50 times\n'
            'set demoTTY to tty of demoTab\n'
            'if demoTTY is not missing value and demoTTY is not "" and not (busy of demoTab) then exit repeat\n'
            'delay 0.1\nend repeat\n'
            'return (demoID as text) & linefeed & (demoTTY as text)',
            bootstrap, self.title, timeout=15,
        ).splitlines()
        self.window, self.tty = int(window), tty
        if not tty.startswith("/dev/tty"):
            raise RuntimeError("Terminal did not assign a TTY to the rehearsal.")
        self.require(idle=True)

    def screen(self, *, focused=True):
        """Read the selected owned tab and its visible text without issuing input."""
        if self.window is None:
            raise RouteChanged("Start a new rehearsal Terminal window.")
        result = terminal(
            'if application "Terminal" is not running then return "Closed"\n'
            'set demoID to (item 1 of argv) as integer\n'
            'if not (exists window id demoID) then return "Closed"\n'
            'if (item 3 of argv) is "focused" then\n'
            'if not frontmost or id of front window is not demoID then return "Away"\n'
            'end if\n'
            'set demoWindow to window id demoID\n'
            'set demoTab to selected tab of demoWindow\n'
            'if tty of demoTab is not (item 2 of argv) then return "Away"\n'
            'set AppleScript\'s text item delimiters to ","\n'
            'return ((bounds of demoWindow) as text) & linefeed & ((busy of demoTab) as text) & linefeed & (contents of demoTab)',
            self.window, self.tty, "focused" if focused else "owned",
        )
        if result == "Closed":
            raise RouteChanged("The rehearsal Terminal window was closed. Stop and start a fresh run.")
        if result == "Away":
            raise RouteChanged("Return to the named rehearsal tab in Terminal, then choose Check route.")
        bounds, busy, text = result.split("\n", 2)
        return Screen(bounds, busy == "true", text)

    def require(self, expected=None, *, idle=False, label="the expected Terminal screen"):
        if self.stop_path and self.stop_path.exists():
            raise RuntimeError("Scenario stopped.")
        view = self.screen()
        if idle and view.busy:
            raise RouteChanged("Return to the idle rehearsal Terminal prompt.")
        if expected is not None and not expected(view):
            raise RouteChanged(f"Return to {label}, then choose Check route.")
        return view

    def wait_for(self, expected, label, *, seconds=5):
        deadline = time.monotonic() + seconds
        while True:
            view = self.require()
            if expected(view):
                return view
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Terminal did not show {label}.")
            time.sleep(0.12)

    def command(self, text, *, click=False):
        view = self.require(idle=True)
        native_input("terminal", "click" if click else "type", text, view.bounds, self.title,
                     text_length=len(text))

    def type_text(self, text):
        view = self.require()
        native_input("terminal-text", text, view.bounds, self.title, text_length=len(text))

    def press(self, key):
        view = self.require()
        native_input("terminal-key", key, view.bounds, self.title)

    def scroll(self, pixels):
        view = self.require()
        native_input("terminal-scroll", str(pixels), view.bounds, self.title)

    def focus(self):
        self.screen(focused=False)
        terminal("set index of window id ((item 1 of argv) as integer) to 1\nactivate", self.window)

    def close(self):
        """Close only the owned idle tab after its program has finished or handled Stop."""
        if self.window is None:
            return
        outcome = terminal(
            'if application "Terminal" is not running then return "closed"\n'
            'set demoID to (item 1 of argv) as integer\n'
            'if not (exists window id demoID) then return "closed"\n'
            'set demoWindow to window id demoID\n'
            'repeat with demoTab in tabs of demoWindow\n'
            'if tty of demoTab is (item 2 of argv) then\n'
            'repeat 8 times\n'
            'if not (busy of demoTab) then exit repeat\n'
            'delay 0.1\nend repeat\n'
            'if busy of demoTab then return "busy"\n'
            'if (count tabs of demoWindow) is 1 then\nclose demoWindow\n'
            'else\nclose demoTab\nend if\nreturn "closed"\n'
            'end if\nend repeat\nreturn "closed"',
            self.window, self.tty, timeout=2,
        )
        if outcome != "closed":
            raise RuntimeError("The rehearsal Terminal is busy. Stop its foreground program to close the tab.")
        self.window = self.tty = None

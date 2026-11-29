"""Compose Terminal actions with a check for each expected view."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

from terminal_input import RouteChanged, TerminalWindow, native_input


PROMPT = "the idle shell prompt"
MENU = "Demio rehearsal menu"
SELECTION = "> Release notes"
DETAILS = "Details: Release notes"
FILTER = "the single filtered release note"
CLEARED = "the full menu"

STEPS = {
    "launch": (PROMPT, "./demio-menu", MENU),
    "select": (MENU, "j", SELECTION),
    "open": (SELECTION, "o", DETAILS),
    "back": (DETAILS, "b", SELECTION),
    "filter": (SELECTION, "/notes", FILTER),
    "clear": (FILTER, "/", CLEARED),
    "quit": (CLEARED, "q", PROMPT),
}


def shows(view, expected):
    if expected == PROMPT:
        return not view.busy
    if not view.busy:
        return False
    if expected == FILTER:
        return all(text in view.text for text in ("Filter: notes", "Results: 1", SELECTION))
    if expected == CLEARED:
        return all(text in view.text for text in (MENU, "Build log", "Review queue")) and "Filter:" not in view.text
    if expected == MENU:
        return MENU in view.text and "> Build log" in view.text and "Filter:" not in view.text
    if expected == SELECTION:
        return MENU in view.text and SELECTION in view.text and "Filter:" not in view.text
    return expected in view.text


class Demo:
    def __init__(self):
        self.window = TerminalWindow()

    def check(self):
        if sys.platform != "darwin":
            raise RuntimeError("The menu walkthrough requires macOS Terminal.")
        native_input("check")

    def prepare(self, session):
        self.check()
        folder = Path(session)
        launcher = folder / "demio-menu"
        shutil.copyfile(Path(__file__).with_name("terminal_menu.py"), launcher)
        launcher.chmod(0o700)
        self.window.open(folder)

    def verify(self, step):
        expected = STEPS[step][0]
        self.window.require(lambda view: shows(view, expected), label=expected)

    def run(self, step):
        before, value, after = STEPS[step]

        def expected(view):
            return shows(view, before)

        if step == "launch":
            self.window.command(value, click=True, expected=expected, label=before)
        else:
            self.window.type_text(value, expected=expected, label=before)
        self.window.wait_for(lambda view: shows(view, after), after)


def main():
    demo = Demo()
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        reply = {"id": request["id"], "event": "done", "ok": True}
        try:
            if operation == "check":
                demo.check()
            elif operation == "prepare":
                demo.prepare(request["session_dir"])
                reply.update(verify_route=True, monitor_route=False)
            elif operation == "verify":
                demo.verify(request["step"])
            elif operation == "run":
                demo.run(request["step"])
            elif operation == "cleanup":
                demo.window.close()
            elif operation not in ("preview", "rehearse"):
                raise RuntimeError(f"Unsupported Terminal operation: {operation}")
        except RouteChanged as error:
            reply.update(ok=False, route_changed=True, error=str(error))
        except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            reply.update(ok=False, error=str(error))
        print(json.dumps(reply), flush=True)
        if operation == "cleanup":
            return


if __name__ == "__main__":
    main()

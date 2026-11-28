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

    def prepare(self, session):
        folder = Path(session)
        launcher = folder / "demio-menu"
        shutil.copyfile(Path(__file__).with_name("terminal_menu.py"), launcher)
        launcher.chmod(0o700)
        self.window.open(folder)

    def verify(self, step):
        expected = STEPS[step][0]
        self.window.require(lambda view: shows(view, expected), label=expected)

    def run(self, step):
        self.verify(step)
        _, value, expected = STEPS[step]
        if step == "launch":
            self.window.command(value, click=True)
        else:
            self.window.type_text(value)
        self.window.wait_for(lambda view: shows(view, expected), expected)


def main():
    demo = Demo()
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        reply = {"id": request["id"], "event": "done", "ok": True}
        try:
            if operation == "check":
                native_input("check")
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

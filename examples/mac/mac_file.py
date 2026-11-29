"""Drive one owned Terminal window and produce a uniquely named sample file."""
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import time

from terminal_input import RouteChanged, TerminalWindow, native_input


FIRST = "Demio file walkthrough\n"
SECOND = "Checked in Terminal.\n"
GREETING = "Hello Demio :D\n"
COMMAND_PAUSE_SECONDS = 1
REQUIRED_CONTENTS = {"empty": "", "write": "", "read": GREETING, "append": FIRST, "open": FIRST + SECOND}


def identity(path):
    info = path.lstat()
    return info.st_dev, info.st_ino


class Walkthrough:
    def __init__(self):
        parameters = json.loads(os.environ.get("DEMIO_PARAMETERS", "{}"))
        self.directory = Path(parameters.get("directory", "~/Desktop")).expanduser().resolve()
        desktop = (Path.home() / "Desktop").resolve()
        self.folder_argument = "~/Desktop" if self.directory == desktop else shlex.quote(str(self.directory))
        self.terminal = TerminalWindow()
        self.path = None
        self.owned = None

    def check(self):
        if sys.platform != "darwin":
            raise RuntimeError("The file walkthrough requires macOS Terminal.")
        if not self.directory.is_dir() or not os.access(self.directory, os.W_OK):
            raise RuntimeError(f"Choose an existing writable folder: {self.directory}")
        native_input("check")

    def prepare(self):
        self.check()
        self.path = self.directory / f"demio-{secrets.token_hex(3)}.txt"
        if self.path.exists() or self.path.is_symlink():
            raise RuntimeError("The sample file already exists.")
        self.terminal.open()

    def verify(self, step):
        self.terminal.require(idle=True)
        if step in ("create", "touch") and (self.path.exists() or self.path.is_symlink()):
            raise RouteChanged("The sample path is occupied. Stop and start a fresh run.")
        if step in REQUIRED_CONTENTS and not self.matches_sample(REQUIRED_CONTENTS[step]):
            raise RouteChanged("The owned sample file changed. Restore its expected contents, or start a fresh run.")

    def matches_sample(self, text):
        if not self.path.is_file() or self.path.is_symlink():
            return False
        try:
            if identity(self.path) != self.owned:
                return False
            with self.path.open(encoding="utf-8") as sample:
                return sample.read(len(text) + 1) == text
        except (OSError, UnicodeError):
            return False

    def command(self, text, click=False):
        self.terminal.command(text, click=click)
        time.sleep(COMMAND_PAUSE_SECONDS)

    def change_directory(self):
        self.command(f"cd {self.folder_argument} && pwd -P", click=True)
        self.verify_output(str(self.directory))

    def file_argument(self):
        return f"{self.folder_argument}/{self.path.name}"

    def create_file(self):
        if self.path.exists() or self.path.is_symlink():
            raise RuntimeError("The sample file already exists.")
        self.command(f"touch {self.file_argument()}")
        self.read_expected("")

    def append(self, line, previous=""):
        self.read_expected(previous)
        value = shlex.quote(line.rstrip("\n"))
        self.command(f"echo {value} >> {self.file_argument()}")
        self.read_expected(previous + line)

    def show_file(self, expected):
        self.read_expected(expected)
        self.command(f"cat {self.file_argument()}")
        self.read_expected(expected)
        if expected:
            self.verify_output(expected.rstrip("\n"))

    def verify_output(self, expected):
        lines = "\n".join(self.terminal.screen().text.splitlines())
        if f"\n{expected}\n" not in f"\n{lines}\n":
            raise RuntimeError(f"The expected output did not appear in Terminal: {expected}")

    def read_expected(self, text):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if self.path.is_file() and not self.path.is_symlink():
                current = identity(self.path)
                if self.owned is not None and current != self.owned:
                    raise RuntimeError("The sample file was replaced.")
                if self.path.read_text() == text:
                    self.owned = current
                    return
            time.sleep(0.1)
        raise RuntimeError("Terminal did not produce the expected sample file contents.")

    def run(self, step):
        self.verify(step)
        if step == "cd":
            self.change_directory()
        elif step == "touch":
            self.create_file()
        elif step == "empty":
            self.show_file("")
        elif step == "write":
            self.append(GREETING)
        elif step == "read":
            self.show_file(GREETING)
        elif step == "create":
            self.change_directory()
            self.create_file()
            self.append(FIRST)
            self.show_file(FIRST)
        elif step == "append":
            self.append(SECOND, FIRST)
            self.show_file(FIRST + SECOND)
        elif step == "open":
            self.read_expected(FIRST + SECOND)
            self.open_document()
        else:
            raise RuntimeError(f"Unknown Mac step: {step}")

    def open_document(self):
        subprocess.run(["/usr/bin/open", "-a", "TextEdit", str(self.path)], check=True, timeout=10)

    def cleanup(self):
        self.terminal.close()


def main():
    walkthrough = Walkthrough()
    for line in sys.stdin:
        request = json.loads(line)
        operation = request["op"]
        reply = {"id": request["id"], "event": "done", "ok": True}
        try:
            if operation == "check":
                walkthrough.check()
            elif operation == "prepare":
                walkthrough.prepare()
                reply.update(verify_route=True, monitor_route=False)
            elif operation == "verify":
                walkthrough.verify(request["step"])
            elif operation == "run":
                walkthrough.run(request["step"])
            elif operation == "preview":
                pass  # Reviewing a cue leaves the shell and sample file in place.
            elif operation == "cleanup":
                walkthrough.cleanup()
            else:
                raise RuntimeError(f"Unsupported operation: {operation}")
        except RouteChanged as error:
            reply.update(ok=False, route_changed=True, error=str(error))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            reply.update(ok=False, error=str(error))
        print(json.dumps(reply), flush=True)
        if operation == "cleanup":
            break


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""A small real Terminal app used by the Demio rehearsal."""
import curses
from pathlib import Path


ITEMS = {
    "Build log": "The reference build completed successfully.",
    "Release notes": "Visible input and route checks are enabled.",
    "Review queue": "The sample queue contains two items.",
    "Help": "Use j and k to move and o to open a record.",
}


def menu(window, stop_path):
    window.keypad(True)
    window.timeout(100)
    curses.set_escdelay(50)
    selected, details, query = 0, None, None
    redraw = True
    while not stop_path.exists():
        matches = [name for name in ITEMS if query is None or query.casefold() in name.casefold()]
        if redraw:
            draw(window, matches, selected, details, query)
            redraw = False
        try:
            key = window.get_wch()
        except curses.error:
            continue
        redraw = True
        if key == "\x1b" or (details and key == "b") or (query is not None and key == "/"):
            if details:
                details = None
            elif query is not None:
                query, selected = None, 0
        elif details:
            continue
        elif (key == curses.KEY_DOWN or (query is None and key == "j")) and selected + 1 < len(matches):
            selected += 1
        elif (key == curses.KEY_UP or (query is None and key == "k")) and selected > 0:
            selected -= 1
        elif (key in ("\n", "\r", curses.KEY_ENTER) or (query is None and key == "o")) and matches:
            details = matches[selected]
        elif query is not None:
            if key in ("\x7f", "\b", curses.KEY_BACKSPACE):
                query = query[:-1]
            elif isinstance(key, str) and key.isprintable():
                query += key
            selected = 0
        elif key == "/":
            query, selected = "", 0
        elif key == "q":
            return


def draw(window, matches, selected, details, query):
    height, width = window.getmaxyx()
    window.erase()
    if details:
        lines = [("Details: " + details, curses.A_BOLD), (ITEMS[details], 0), ("b/Esc  Back", 0)]
    else:
        lines = [("Demio rehearsal menu", curses.A_BOLD | curses.A_UNDERLINE), ("", 0)]
        if query is not None:
            lines.extend([(f"Filter: {query}", 0), (f"Results: {len(matches)}", 0)])
        for index, name in enumerate(matches):
            active = index == selected
            lines.append((("> " if active else "  ") + name, curses.A_REVERSE if active else 0))
        lines.extend([("", 0), ("j/k  Select   o  Open   /  Filter or clear   q  Quit", 0)])
    for row, (text, style) in enumerate(lines[:height]):
        if width > 1:
            window.addnstr(row, 0, text, width - 1, style)
    window.refresh()


if __name__ == "__main__":
    curses.wrapper(menu, Path(__file__).with_name("stopping"))

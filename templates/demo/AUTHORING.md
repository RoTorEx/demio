# Author a Demio scenario

Start with a rehearsal that matches the action you want to show.

| Need | Reference in this demo |
| --- | --- |
| A blank Chrome tab, paced typing, a click, scrolling and tab close | `scenarios/grace-hopper/scenario.json` and `shared/web.py` |
| Wait for a verified destination after a click | `scenarios/katherine-johnson/scenario.json` |
| Detect a detour and recover the expected view | `shared/web.py` and the Grace Hopper rehearsal |
| Navigate by the contents of an article | `scenarios/alan-turing/scenario.json` |
| Keep track of two rehearsal tabs and close them | `scenarios/navigation/scenario.json` |
| Wait for a timer, verify a download and request confirmation | `scenarios/waiting/scenario.json` |
| Follow a reference through four tabs and verify a cross-site identifier | `scenarios/apollo-provenance/scenario.json` and `shared/apollo.py` |
| Preserve form state, wait for a map, and verify an export receipt and contents | `scenarios/usgs-tohoku/scenario.json` and `shared/usgs.py` |
| Type into an owned Mac window and verify the output | `scenarios/mac-file/scenario.json` and `shared/mac_file.py` |
| Compose Terminal commands, navigation keys and screen checks | `scenarios/terminal-menu/scenario.json` and `shared/terminal_input.py` |

## Group and scenario template

`demo.json` defines the selector group, shared workspace, adapter and listed
scenarios. A scenario describes one route with a visible result. Use unique
six-character alphanumeric IDs for new demos and scenarios. Preserve registered
IDs and original creation times when editing existing files. Registration
sets `created_at` when a new scenario omits it. `demio init` assigns fresh IDs
to the bundled examples for each new demo folder.

For a new group, create `demo.json` and implement the route in `shared/site.py`.
Add the scenario path to the existing list when extending a group.

```json
{
  "schema_version": 1,
  "id": "DEM001",
  "name": "Product walkthroughs",
  "project": "Example product",
  "workspace": ".",
  "adapter": [".venv/bin/python", "-B", "-u", "shared/site.py"],
  "input": {"typing_speed": 1, "pointer_speed": 1, "scroll_speed": 1},
  "scenarios": ["scenarios/article/scenario.json"]
}
```

Save the scenario as `scenarios/article/scenario.json`.

```json
{
  "schema_version": 1,
  "demo": "../../demo.json",
  "id": "WEB001",
  "name": "Find and read an article",
  "type": "browser",
  "description": "Open the publication and find a readable article.",
  "intro": "Welcome. We will show where to find articles on this site.",
  "input": {"scroll_speed": 0.8},
  "steps": [
    {
      "id": "open-site",
      "title": "Open the publication",
      "role": "Presenter",
      "say": "I type the publication's address in the blank Chrome tab."
    }
  ]
}
```

Implement every step ID in the adapter. Use `type: system` for a native app.
Keep configurable routes and inputs in `parameters`. Have the README state
dependencies, setup, exact launch commands, test data and expected outcomes.
Use `input` for the pace of typing, pointer movement and scrolling. The demo
defines defaults and the scenario can change any rate independently. Values
from 0.25 to 4 scale the pace around the standard 1×.
Record `development_tokens` when authoring usage is available. Use `input`
including `cached_input`, `output`, and `basis` of `measured` or `allocated`.

## Visible actions and checks

- Keep step zero a separate welcome. Start prepares owned state, such as a
  blank browser tab or fresh terminal window. Forward performs the first
  visible action. The audience sees the typing, clicks and scrolling in the
  live application window. Fixtures can supply data to that application.
  Label fixture data and recorded playback in the manifest and README.
- Put a short action title and spoken `say` in each step. Use blank lines
  between topics and `<angle brackets>` for private presenter cues. In `wait`,
  tell the presenter what they are waiting for. The adapter keeps the step
  pending until it verifies that condition and can send a `status` event with
  `waiting: true` along the way. A step with `confirm: true` also requires a
  human confirmation before Forward continues.
- Implement new site selectors and URL or heading checks in the route adapter.
  The bundled `shared/web.py` implements the Wikipedia, Wikidata and IANA
  routes. Its `visible_chrome` parameter enables the visible address entry and
  tab close used by the references. Put the new adapter beside
  `shared/browser_input.py`. The shared module provides owned Chrome focus
  checks, eased `move`, `click` and `wheel`, paced `type_text`, native tab
  selection, and address and tab-close calls. Pass the actual scrollable
  locator as `region` to `wheel` or `scroll_region` to `click`. Start with an
  isolated profile and a fixed viewport. Call
  `track_focus(session_dir, native_controls=True)` after launching headed Chrome.
  Resolve links and check the expected origin and path before clicking. Verify
  the result after each click. On a feed, use the story title link and verify the
  article body when the outcome is to read the story. Pick a stable target or
  state how a live selection changes.
- Compose Terminal actions with `TerminalWindow.open`, `command`, `type_text`,
  `press` and `scroll`. Read the owned tab with `screen`, check its state with
  `require` before input, and wait for the next visible state with `wait_for`.
  Use `close` on cleanup once the foreground program exits. Have a demo-owned
  program handle the session's `stopping` marker to support Stop while busy.
  See `shared/terminal_demo.py` for the ordered action and screen checks.
- Use `check` for read-only prerequisites, `prepare` for setup, `run` for a
  step and `cleanup` for owned resources. `preview` keeps the live checkpoint
  while Back reviews a completed cue. An adapter can return `verify_route: true`
  from `prepare` to check the expected view before Forward. Return a clear
  correction when the user leaves that view. Also return `restore_route: true`
  and implement `restore` when Check route needs to rebuild disposable state
  before rechecking it. Route checks and recovery work on the owned view and
  leave business data alone.

Use the shared input helpers in `shared/site.py`. Run Python with `-B` so
read-only checks leave the demo source folder untouched by bytecode caches.

```python
from browser_input import BrowserInput, RouteChanged, native_input
```

Handle `RouteChanged` as a `done` event with the request ID, `ok: false`,
`route_changed: true`, and a short instruction in `error`. This keeps Forward
locked and gives the presenter Check route. Treat consent as an optional route
branch. Check the exact allowed HTTPS origin and one owned tab before clicking
its control, then verify the intended page appeared.

## Verify the result

Run these commands from the demo folder. The type of demo determines the app
dependencies and macOS permissions.

```sh
demio validate demo.json
demio register demo.json
demio doctor WEB001
demio run WEB001
```

Replace `WEB001` with the actual scenario ID. Rehearse Start and the first
visible Forward in Presenter before implementing the whole route. Check the
risky transitions against the live application while the scenario is still small.
Then exercise the visible
actions through the expected result, a detour, Back and Stop. Verify the
app's state before advancing and check that the demo cleans up its own
resources. Verify the live input in the target app's window. Report headless
checks and rendered frames as their own evidence. Verify a moved copy with
an isolated registry if the demo is meant to transfer to another machine.

[Full manifest and adapter protocol](https://github.com/RoTorEx/demio/blob/main/docs/contracts/adapter.md) · [Portable demo delivery](https://github.com/RoTorEx/demio/blob/main/docs/portability.md)

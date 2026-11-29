# Editing scenarios

A **demo** owns an entire folder and its reusable components. A **scenario** is
one route through that demo. A **step** is one ordered action/view within a
scenario. Registering the demo stores its scenario paths; it does not copy files.

```text
identity-graph/
  AGENTS.md
  README.md
  demo.json
  shared/
    adapter.py
    assets/
  scenarios/
    investigation/scenario.json
    role-change/scenario.json
    onboarding/scenario.json
```

The demo owns the project identity, environment, shared adapter and default
parameters. Scenarios own their names, descriptions, timestamps, step order,
narration and parameter overrides. Existing demos can keep shared modules in an
established root location; shared/ is the new scaffold convention.

## Format for demos and scenarios

- Use a named demo folder for each group in the selector. Name the group in
  `demo.json` and list its scenarios there. Use the `project` field for the
  product name. A scenario has a readable name and a separate six-character
  alphanumeric ID. Keep the original ID and creation time when editing legacy or
  registered scenarios.
- Put each route in `scenarios/<variant>/scenario.json`, with `type`,
  `description`, a distinct `intro` and ordered `steps`. The introduction is
  step zero. Start prepares the target and Forward runs the first action. Give
  each route a clear outcome and a distinct reason to exist.
- Give each step a short action title, an adapter step ID, a presenter role,
  and text in `say` suitable for speaking. Put fixed cues in `wait` and let the
  adapter report changing status. In transcripts, use paragraphs for separate topics
  and angle brackets for cues the presenter keeps private.
- Show meaningful input visibly. Start browser rehearsals from a blank tab.
  Use the real site's controls and explicit checks of the resulting page or UI.
  Native routes begin with an owned window and use relative paths, a selectable
  destination, or a documented prerequisite. Share input timing and actions
  within each demo. Keep local accounts and paths out of public examples.
- Use readiness checks for real dependencies and a timer for a deliberate pause.
  Use Confirm when an actual outcome requires human verification. Make each
  gate state what it is waiting for and keep Forward blocked until it clears.
  Check the expected page or screen before input and the actual result after it.
  Track tabs by their creation event and verify native selection before input.
  Check route identifies the required view and can reuse an already opened owned
  tab. Back reviews the cue at the current checkpoint. Stop releases owned
  temporary resources and preserves declared outputs.
- Include setup, exact verification commands, and expected results in the demo
  README. Record development token usage where counters are available. Rehearse
  the full route and the applicable recovery, wait, and Stop states before
  using it as a reference.

Press e in the selector to open the owning demo root and selected JSON in VS
Code. Press f to reveal that JSON in Finder. A missing file's surviving demo
folder remains openable in Finder. These actions never execute the adapter.

## Creating a demo with an agent

`demio init ~/.toolbelt/demio/demos/my-demo` creates the whole structure, with
five short and two extended browser rehearsals, a Mac file walkthrough, a
Terminal menu walkthrough, and their shared adapters.
Give the agent the demo folder with its AGENTS.md and README.md. The generated
[AUTHORING.md](../templates/demo/AUTHORING.md) maps example files to the actions
they demonstrate and includes a copyable manifest template and live checks.
Reuse `shared/browser_input.py` for paced browser input when writing a new
site adapter and `shared/terminal_input.py` to compose Terminal actions.
The route adapter owns selectors, site data and result checks.
AGENTS.md requires it to explain terminology and controls, discuss the
audience, intended result, variants, environment, data, allowed writes/budgets,
language and recording needs, then propose a concrete brief and agree unresolved
choices before implementing behavior. The README retains the agreed brief.
Existing decisions stay in effect; routine implementation choices do not need
repeated approval. See [the authoring instructions](../templates/demo/AGENTS.md).

## Recommended rehearsals

Use the bundled rehearsals as templates for new demos, groups and scenarios.
Each browser route starts with a blank Chrome tab, types the site's address and
finishes with a click on the tab's close button. The browser examples use
public sites.
When following a link into a new tab, keep the tab from its creation event.
Use the shared browser input helper to check Chrome's selected tab, select the
new tab if needed, and verify the expected page before advancing.

| Scenario | Reference behavior |
| --- | --- |
| [Wikipedia · Grace Hopper](../examples/browser/scenarios/grace-hopper.json) | Type a query, click the matching suggestion and scroll the article smoothly. |
| [Katherine Johnson · Follow Hidden Figures](../examples/browser/scenarios/katherine-johnson.json) | Follow a link and wait for the expected article URL and heading. |
| [Alan Turing · Jump with the contents](../examples/browser/channel.json) | Use the article's table of contents to reach Career and research. |
| [Ada Lovelace · Wikipedia and Wikidata](../examples/browser/scenarios/navigation.json) | Open a second tab from a real link, return to Wikipedia and close both tabs. |
| [IANA download, timer and confirmation](../examples/browser/scenarios/waiting.json) | Open release history, wait through a reading timer, verify the official archive and confirm before continuing. |
| [Apollo 11 · Aldrin photo to NASA record](../examples/browser/scenarios/apollo-provenance.json) | Verify a photo's identifier across Wikipedia, Wikidata, Commons and NASA with four owned tabs and a presenter confirmation. |
| [Tohoku earthquake · catalog, ShakeMap and CSV](../examples/browser/scenarios/usgs-tohoku.json) | Run a real USGS catalog query, inspect the ShakeMap and confirm the CSV after checking the exact event and file contents. |
| [Mac file walkthrough](../examples/mac/scenario.json) | Type `cd`, `touch`, `cat`, `echo` and `cat` in a fresh Terminal window. Leave the sample file containing `Hello Demio :D`. |
| [Terminal menu walkthrough](../examples/mac/terminal-scenario.json) | Launch a Terminal app, select and open a record with j and o, type a filter, and return to the shell. |

[Set up and register the examples](../README.md#rehearsals). Generated IDs are
local to each scaffold. Use `demio list` to find their IDs, then select the
scenario or run `demio run ID`. The Alan Turing source also works as a standalone
scenario with the stable ID `browser-demo`.

For longer scenarios, follow the [Apollo and USGS rehearsal checks](../examples/browser/README.md#extended-rehearsals)
to exercise a detour, read-only Back, confirmation and cleanup on a logged-in Mac.

`make smoke-terminal` exercises the generated Terminal menu on a logged-in
Mac. Terminal needs Accessibility and Automation permissions for live input
and screen reads.

## Demo defaults and scenario differences

A minimal demo.json:

```json
{
  "schema_version": 1,
  "id": "ABC123",
  "name": "Identity Graph",
  "project": "Example",
  "description": "Investigate access using reusable browser actions.",
  "workspace": ".",
  "adapter": [".venv/bin/python", "-u", "shared/adapter.py"],
  "input": {"typing_speed": 1, "pointer_speed": 1, "scroll_speed": 1},
  "parameters": {"route": "/graph", "query": "Default question"},
  "scenarios": ["scenarios/investigation/scenario.json"]
}
```

A scenario references its owner and changes only the necessary defaults:

```json
{
  "schema_version": 1,
  "demo": "../../demo.json",
  "id": "XYZ789",
  "name": "Role change",
  "type": "browser",
  "description": "Inspect retained access after a role change.",
  "intro": "We will inspect how a role change affects access.",
  "input": {"scroll_speed": 0.8},
  "parameters": {"query": "Find retained access"},
  "steps": [
    {"id": "show", "title": "Inspect access", "role": "Operator", "say": "I inspect the retained access."}
  ]
}
```

The adapter must implement show and use the route/query parameters. Effective
parameters are JSON in DEMIO_PARAMETERS, and DEMIO_SCENARIO is the selected source
path. Merging is by top-level key; nested values replace rather than deep-merge.
Demo workspace defaults resolve at the demo root. Explicit scenario workspace
overrides resolve beside that scenario file. Commands execute in that workspace.

## What can be edited

| Field | Purpose and editing guidance |
| --- | --- |
| `name`, `project` | Readable scenario and project names. Editing these does not change its stable identity. |
| `type` | Optional display metadata. Use `browser` or `system`; existing manifests without it display Unspecified. |
| `development_tokens` | Optional development usage with `input`, `cached_input`, `output`, and `basis` (`measured` or `allocated`). |
| `description` | Explain the visible flow and expected result shown in the detail pane. |
| `intro` | Optional step-zero narration before Start prepares the demo. Use a cue distinct from the first action. |
| `steps[].title` | The step's human-readable heading. |
| `steps[].role` | The role displayed to the presenter; it does not switch application accounts itself. |
| `steps[].say` | Text the presenter reads aloud. It does not execute actions or synthesize speech. |
| `steps[].wait` | Optional. What to wait for before advancing, such as a slow reply the next step depends on. Shown as a yellow cue. The adapter completes the actual wait. |
| `steps[].confirm` | Optional boolean. When true, a successful run waits for presenter confirmation before Next becomes available. |
| `steps[].timeout_seconds` | Optional per-operation timeout: 1–3,600 seconds, default 120. |
| `session_seconds` | Session time limit: 1–86,400 seconds, default 7,200. |
| `workspace` | Optional override relative to this scenario; otherwise inherit the demo workspace. |
| `adapter` | Optional scenario override of the shared command and arguments; executable paths resolve in the effective workspace. |
| `demo` | Relative reference to the owning demo.json. Keep it correct when moving files. |
| `parameters` | Scenario-only route/input differences; override demo parameter keys. |
| `input` | Optional `typing_speed`, `pointer_speed` and `scroll_speed`, each from 0.25 to 4. A scenario can override one setting and inherit the others from its demo. The default rate is 1×. |
| `steps` | Ordered sequence. New step IDs need matching adapter behavior; changes can affect dependencies between steps. |
| `id` | Stable registry/run identity. Preserve it for an existing scenario. For an independent copy, choose a unique ID and register it. |
| `steps[].id` | Unique action identifier understood by the adapter. Preserve it unless also updating the adapter. |
| `created_at` | Original creation timestamp; preserve it when editing. `init` sets it and registration fills it when absent. |
| `schema_version` | Keep `1`; unknown JSON fields are rejected. JSON does not support comments. |

In `intro` and `steps[].say`, separate topics or subactions with a blank line
(`\n\n` in JSON). Put short presenter-only cues inside angle brackets, such as
`<Pause for the result>`. The native transcript styles those cues in muted
italic type. Read the surrounding text to the audience.

Development tokens describe the recorded authoring work. The total is input
plus output. Cached input is included in input and displayed separately.
`measured` identifies usage recorded for a single scenario. `allocated`
identifies an estimate from shared work. The public examples use the actual
counters from 43 recorded source-edit and browser verification requests.
Requests shared by several scenarios are divided evenly among the applicable
scenarios. The counts describe that sample of development work. The Development
tokens section shows Unrecorded when usage is missing.

A step object can look like this:

```json
{
  "id": "approve",
  "title": "Review and approve",
  "role": "Approver",
  "say": "I review the request and approve it. The status changes to Approved.",
  "timeout_seconds": 120
}
```

Changing narration, role labels, and display metadata only requires JSON edits.
Changing clicks, URLs, selectors, browser timing, role switching, or verification
requires adapter edits. Adding a JSON step alone does not implement its action.
Removing or reordering a step can break the state needed by later steps.

## Adapter responsibilities

The adapter is a long-lived process. Demio sends JSON-line requests for `check`,
`prepare`, `run`, `preview`, `rehearse`, and `cleanup`. The adapter can opt
into `verify` and `restore` for route recovery. It owns application actions,
account switching, dependency checks, and visible-result verification. The
`step` value matches `steps[].id`. Only a successful `done` response completes a
step. Keep stdout for protocol JSON; send diagnostics to stderr.

`preview` must remain read-only: Back previews a completed step without undoing
or repeating its writes. `rehearse` serves dry runs: it may open or focus the
windows a step uses, and nothing else. Timeouts never trigger automatic retries. A fresh run
starts a fresh environment; setup and cleanup belong to the adapter.

See [the adapter contract](contracts/adapter.md) for request and reply examples.

## Check and use changes

```sh
demio validate /path/to/demo/demo.json
demio doctor your-scenario-id
demio run your-scenario-id
```

`validate` checks the manifest and workspace without executing adapter code.
`doctor` invokes the adapter's read-only dependency/environment check. A manual
rehearsal checks actual application behavior. `demio run ID --dry-run` walks the
narration first without executing anything. Avoid `--auto` unless running all
steps and their effects is intended.

Changes to the same manifest are loaded on the next run; registration need not
be repeated. Quit and reopen the selector to refresh its metadata and details.
Use `demio register FILE` for a new scenario or after moving the manifest; use
`--replace` explicitly if an existing ID moves to a different path.

## Storage ownership

Keep personal demos under ~/.toolbelt/demio/demos/<demo-name>. Global settings
are in ~/.toolbelt/demio/config.toml; demo settings stay in demo.json inside the
demo folder. Product upgrades replace bin only. Keep application checkout paths
in demo parameters rather than deriving them from this folder's parent count,
so moving a demo preserves its target. Do not put private demo data in the public
product repository. External project runtime data remains owned by that project.

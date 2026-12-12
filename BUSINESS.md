# Demio product truth

## Product components

Demio is a product under personal/projects/dev-tools/demio, comprising demio-cli and
demio-overlay. demio-cli owns the terminal entry point (`demio`), TUI, registry,
adapter protocol, sequencing and process cleanup. demio-overlay owns the native
macOS presenter window and global controls. Its native input command sends
visible clicks and keystrokes to the rehearsal windows selected by the adapters.
The components are built from one Cargo workspace/product root, versioned and
packaged together, and installed side by side. The Rust package is demio-cli;
the stable public executable remains demio. Component README files explain
these boundaries.

## Installed home and storage

The source repository owns product code, templates and public examples. The
public product home defaults to ~/.demio. Marked custom homes and the existing
~/.toolbelt/demio installation resolve from the executing binary. DEMIO_HOME
overrides the detected home for runtime commands and update.
Its bin directory contains exactly one current CLI/overlay bundle; verified
updates replace it and preserve data. Old same-root version bundles are removed
only after successful replacement. A verified default-home installation also
retires recognizable executable bundles from the old ~/.x-cli-demio home, while
preserving user state there. Stop active runs before updating.
One top-level config.toml owns global settings, registry and [overlay] presenter
preferences. There is no separate speaker preferences file. Each demo lives
under demos/<name> with its own demo.json, scenarios, shared components and local
instructions. External registered demo paths remain supported without copying.
The installer imports missing legacy settings without overwriting new settings
or moving project source. Registrations are references and metadata snapshots,
not another demo configuration. Moving a demo requires explicit re-registration.

Session transport and owned browser files are temporary and deleted on exit;
there is no persistent resume state, sessions directory or routine backup store.
logs/demio.jsonl retains only timestamps, process/scenario identity, position and
status, excluding adapter payloads, parameters and narration. Rotation at 1 MiB
keeps one prior file to bound disk usage during repeated rehearsals. The separate
private `logs/errors.jsonl` records the failure detail together with its scenario,
step and run identity so a presenter can recover the error after closing the
panel. It uses the same rotation. Installer
checks cover repeat replacement, migration from version symlinks, rejection of
corrupt archives and invalid settings, and preservation of the previous bundle
and config/demo/log files on rejection. CLI checks exercise
isolated home paths and diagnostic records. Project adapters own their separate
application runtime state; this storage policy does not delete that source data.

## Purpose and actors

A presenter needs to narrate a repeatable demo while automation performs visible
application steps. A project agent prepares the environment, manifest, and
adapter. The presenter registers the demo, selects a scenario ID, speaks, and presses
Next. Viewers see the application; the presenter reads notes in the same window
as the controls.

## Concepts and invariants

A demo is one user-owned folder containing demo.json, AGENTS.md, README.md,
shared components and one or more scenarios. Demo metadata owns its name,
description, project, workspace, adapter defaults, shared parameters and an
explicit list of scenario paths. A scenario references its demo and owns a stable
run ID, readable name, description, optional type, creation time, ordered steps,
narration and parameter overrides. A step belongs to a scenario and invokes
adapter behavior by its step ID. The scenario type is browser or system metadata.
A legacy manifest without a type displays Unspecified.
Optional development token metadata records input, cached input, output and
the accounting basis. The cached count is part of input. The selector's
Development tokens section displays the total of input and output, the
allocation basis and the cache breakdown with compact units.

Demo-relative workspace defaults resolve at demo.json. An explicit scenario
workspace override resolves beside its scenario JSON. Adapter commands execute
in the effective workspace. Scenario fields override demo defaults; parameters
merge by top-level key. Effective parameters and the selected source path reach
the adapter as DEMIO_PARAMETERS (JSON) and DEMIO_SCENARIO. The adapter owns routes
and product behavior; Demio does not interpret parameter values.

Registering demo.json validates all declared scenarios and ID conflicts before
writing timestamps or saving the registry. Scenario files must be inside the
demo folder and refer back to it. Existing IDs and timestamps survive moving a
manifest with explicit --replace. Standalone legacy manifests remain readable.
Their metadata snapshots and demo membership remain visible when files become
unavailable. One missing sibling does not invalidate a runnable scenario.

The scaffold creates seven browser rehearsals and two native Terminal rehearsals
with local authoring instructions. These are the [recommended examples and format](docs/scenarios.md#format-for-demos-and-scenarios)
for demos, selector groups and scenarios. Browser rehearsals use public pages in
an isolated Google Chrome profile. Start presents a blank tab and the first
action types the site's address. Short routes teach search, scrolling, section
navigation, two-tab navigation and verifying an IANA archive. The two longer
routes verify an Apollo 11 photograph across Wikimedia and NASA and a Tohoku
earthquake record across USGS catalog results, ShakeMap and a downloaded CSV.
An opened tab belongs to the session once Chrome reports its creation. The
adapter checks the selected owned tab and its expected page before progressing.
Closing a rehearsal clicks the close buttons of its tabs. Back reviews cues
at the current live checkpoint, including after Close.
The generated `AUTHORING.md` maps demo actions to the reference files. The
shared browser input module owns motion, typing and Chrome focus checks.
Site adapters own route state, selectors and visible-result verification.

The demonstrations ease the pointer over frames spaced 26 ms apart and type
characters at 90 ms intervals. These timings give the audience time to follow
the input. The default scroll frame interval is 29 ms. The demo's input
speeds default to 1×, and a scenario may override each speed independently
between 0.25× and 4×. The selector shows those speeds when configured.
The file rehearsal opens a fresh Terminal window and waits one second after each
visible command. It changes to the selected folder, creates a
unique empty file, checks it with cat, appends `Hello Demio :D`, and reads the
result. The folder defaults to the Desktop and the file stays there.
The menu rehearsal starts in an idle shell and uses the same Terminal module
to type the launch command, navigate, search, and check visible results.
Both Terminal and Chrome helpers check desktop availability before native
preparation and protect the active rehearsal window.
Live manual Chrome and Terminal rehearsals use the presenter window so the
target app can keep focus during visible input.
Generated demo/scenario IDs use six
alphanumeric characters. The authoring agent must explain terminology and
controls, discuss audience/outcome/environment/allowed effects, propose a brief
and agree unresolved product choices with the user before implementing behavior.
Accepted decisions are retained in the demo README and reused without repeating
approval questions. Templates own this guidance, not historical chat messages.

`init` records creation time at scenario creation in RFC3339. `register` fills a
missing timestamp in manually authored manifests and preserves existing values.
Re-registering edits does not reset the date. Manifests retain source offsets;
all human-readable timestamps use Europe/Warsaw with date-specific CET/CEST and
UTC offset. Plain lists sort by actual instant, newest first, then ID
for ties; the TUI groups by owning demo, with newest scenarios first within
each group and groups ordered by their newest scenario; unknown dates come last. Legacy manifests derive a missing project from
the workspace directory and may have empty descriptions. Their unrecorded dates
fall back to filesystem creation time, which is an approximation for copied or
checked-out files. Unavailable manifests use the last registered metadata snapshot.
Metadata tests cover date order, edits, missing manifests, and summer/winter time.

The selector shows a tree of demos and scenarios on the left and details on the
right. Group labels start at the left and wrap at the pane edge. Each scenario
shows ID, Warsaw creation date as DD.MM.YY, and name in evenly spaced columns.
The ID column shows six characters and an ellipsis for longer IDs. The full
stable ID appears in Metadata and remains the CLI identity. Scenario names
end in an ellipsis when they exceed the available space.
Metadata starts with scenario identity and creation time. Description and
Steps follow, with Introduction as step zero. Development tokens, the maximum
run time after setup and the source paths have separate sections below.
The mouse wheel scrolls the pane under the pointer and keeps the
selected scenario. PageUp/PageDown scroll details. Unavailable scenarios show
the error in Metadata and refuse to open. An empty registry shows registration
guidance.
Theme roles distinguish the two panes, headings, dates and the current selection.
Calm uses dark text on its blue selection.
Selection previews the manifest. Enter opens its presenter at step zero.
Non-terminal output stays scriptable.
The selector opens the selected manifest and owning demo root in VS Code with
e, or reveals the file in Finder with f. These inspection actions never invoke
adapters. Invalid manifests remain openable; Finder can open a surviving parent
folder if the manifest is missing. Opening failures stay visible in the selector.

Ordering the channel list never changes identity. Manifests remain owned by their projects. Registry replacement
requires an explicit flag when it changes the source file. Removing registration
preserves source data.

A scenario's introduction is the step-zero cue. Selecting it exposes that cue
and the controls. Start scenario invokes the adapter and prepares the
environment. Successful preparation shows the first executable step with its
own narration. Next runs that step. A step contains its ID, title, role,
narration text, operation timeout, and optional confirmation requirement.
The panel header shows the scenario name and a muted ID, followed by **Step:**
and **Status:** lines. Ready is green, work in progress is blue, and failures
or detours are red. **Info** and **Transcript** share the header's left edge.
Both use bold section headings and regular-weight body
text. Transcript paragraphs separate topics. Muted italic text in angle
brackets is a private cue for the presenter. The movable, resizable presenter
separates notes from navigation with a horizontal rule. Back, Start
and Forward stay on the first row, with a fixed-size state control next to Stop
on the second row. All controls stay visible. The gear sits at the right of
the scenario title beside the circled information button. The gear opens
settings by click and the information button opens the F7/F9 shortcuts on hover.
The panel initially sits at the lower-right so the left-side contents in the
browser rehearsals stay reachable. A−/A+ changes the spoken text size by two
points per click within 9–48 points. Left, center, and
right alignment apply to the transcript. The header, progress and wait
instructions are left-aligned. Wait tips and confirmation use yellow. Two
horizontal rules mark the scrolling text area. The initial 360 × 288 point content area gives
more room to the 12-point text and the gap between Info and Transcript.
Presenters can resize the panel or adjust the transcript font, and longer text
wraps and scrolls. Font size
and alignment persist in the shared config.toml [overlay] table (font_size and
alignment). The CLI owns TOML parsing,
atomic writes and legacy JSON migration; the native window calls its sibling CLI
through an internal settings interface, without interpreting TOML itself. Reads
and writes honor DEMIO_CONFIG and DEMIO_HOME. Preference writes preserve other
config values and comments. Normal theme/registry saves preserve the overlay table.
Valid legacy speaker-notes.json is imported once when [overlay] is absent, then
removed after saving; an existing [overlay] takes precedence. Malformed legacy
JSON is retained with a warning rather than discarded. Broken TOML blocks writes
and preserves source files. Missing/invalid individual preferences use defaults;
out-of-range sizes clamp to the range. Native smoke checks exercise both popovers,
button placement and availability, text styles, alignment, resizing, and preference reload.
Changing the range affects readability and control bounds.
Global F7/F9 are available while the helper is alive; there is no hide toggle.

Next executes the next uncompleted step once. Back and forward navigation
through completed steps invoke read-only preview. The panel shows the elapsed
time of the current step while Working and includes a percentage when the
adapter reports measured progress. The clock starts with each operation and
updates in whole seconds. A successful measured operation shows 100% for
about 400 ms so the final value is readable before the status changes.
Stop remains available during that pause. Next is blocked while the adapter is
working or waiting and while the panel shows 100%. Confirm completion accepts
an explicitly gated step, or a reported
failure after the presenter has verified completion manually. The presenter then
advances with a separate Next. Timeout, lost transport and invalid replies lock
the session with unknown outcome for inspection and stopping. Each new run
creates a fresh environment. Adapters must make preparation safe for fresh runs.

An adapter can opt into read-only verification of the upcoming execution step.
The presenter checks before making Forward available, while ready, and before
dispatching the step. The 500 ms idle interval detects detours without
redrawing or writing a new panel frame on unchanged results. The public Chrome
adapter checks the expected tab, page and search prerequisites. The native
presenter publishes macOS foreground changes so the adapter can distinguish its
Chrome instance when another application has focus. A detected
detour highlights the status in red and hides the current transcript. Back
shows the previous cue while the adapter stays paused. Check route can repair
the view when the adapter supports restoring disposable state. When the
presenter returns to Wikipedia search, the browser adapter can
repeat the search and verify its suggestion. A successful check makes Forward
available for the separate pending step.

Native tab selection requires one owned browser window and checks the window
under the pointer before clicking. Chrome can report a separate untitled
accessibility surface alongside the focused browser window. That surface can
remain open while the pointer clicks a tab in the focused browser window.
During a tab transition, the helper gives Chrome's accessibility tree up to
600 ms to report the expected tab count and exactly one selected tab. It
rechecks the focused window before each retry.

A dry run lets the presenter learn the narration before a real run. After Start,
Demio asks the adapter to `rehearse` once (30 seconds, long enough for a browser to open) and
then per step; an adapter that refuses or times out leaves the dry run as
narration only. F9 and F7 move through cues. A printed rehearsal opens no adapter.
`--auto` deliberately starts the live adapter immediately and requires a scenario
without manual confirmation steps.

## Limits and ownership

The first minor supports macOS 14+ Apple Silicon, matching the owner's machine;
changing targets requires native build and install verification. The Rust core
uses a Swift/AppKit helper for native controls. Adapter languages are unrestricted.
No API keys, account defaults, or paid budgets are provided by the remote.
The bundled rehearsals incur no model spend. Browser demos read live public
pages and verify the downloaded IANA archive inside the session directory.

Defaults: 7,200 seconds per interactive session (two-hour rehearsal), 120 seconds
per operation (normal browser operations plus load margin). Manifest limits are
1–86,400 session seconds and 1–3,600 operation seconds, permitting long rehearsals
while rejecting zero/unbounded waits. Session time begins after preparation.
Session expiry locks navigation and terminates an in-flight adapter in both
interactive and scripted runs. Preparation uses the first step's timeout.
Stopping allows up to two seconds for the adapter's cleanup reply before Demio
terminates its process group. These are local operational
limits, never an authorization or money limit. Changing them affects interruption
and recovery; CLI timeout/failure tests protect the blocking boundary.

IDs accept 1–64 ASCII letters, digits, hyphens, underscores, starting alphanumeric,
so they remain predictable CLI arguments. Step IDs must be unique. JSON schema
version 1 rejects unknown manifest fields to catch agent mistakes. Validation and
registry tests protect these contracts.

## Boundaries

Adapters are trusted local executable code, not a sandbox. Their check, preview and
rehearse operations must be read-only. Preparation, browser scrolling/highlighting, writes,
verification, credentials, budget enforcement, and cleanup belong to the project
adapter. It must keep owned children in its process group and must not daemonize.
Demio terminates that group and deletes its per-session runtime directory at exit.
A parent crash cannot guarantee cleanup of arbitrary external side effects.

Presenter notes and controls should remain visible to the presenter and absent
from the demo recording. The native panel and both popovers request legacy
capture exclusion (`NSWindow.sharingType = .none`). The native smoke check verifies
this setting. Modern macOS ScreenCaptureKit recorders may ignore it.
Verify a short saved output with the actual recorder and macOS version. Where the
flag is ignored, exclude Demio in the recorder or keep the panel outside the
selected recording region. Screen recording itself, speech synthesis, a phone
endpoint, and generic AI-driven application control remain outside this first minor.

## Source map

- `demio-cli/src/demo.rs`: demo manifests, ownership, inheritance and parameters.
- `templates/demo`: generated user/agent guidance and brief.
- `demio-cli/src/registry.rs`: manifests, stable identity, configuration.
- `demio-cli/src/selector.rs`: two-pane terminal demo browser and details.
- `demio-cli/src/run.rs`: navigation, journaling, terminal and native integration.
- `demio-cli/src/protocol.rs`: persistent adapter, timeouts, process lifecycle.
- `demio-overlay/Overlay.swift`: controls, movable/resizable speaker notes.
- `docs/scenarios.md`: scenario structure and manual editing workflow.
- `docs/contracts/adapter.md`: project-agent integration and protocol.
- `examples/browser`: live Wikimedia, IANA, NASA and USGS rehearsals.
- `examples/mac`: Terminal file rehearsal.
- `scripts`, `.github/workflows`: packaging, installation, releases.

## Local product usage evidence

Record meaningful workflow outcomes locally, with bounded storage and no source
content. [Usage logging](docs/usage-logging.md) owns the event and retention
contract. Successful API calls, prepared artifacts and user-reported outcomes
must not be presented as broader business success.

## Portable demo delivery

When sharing a demo, the usable result includes declared dependencies, supported destination setup, non-secret fixture/runtime requirements, interactive account access and verification after relocation. Source-machine doctor success is not portability evidence. The [delivery contract](docs/portability.md) defines the boundary; project-specific data/bootstrap remain owned by the adapter/application, not inferred by the sequencing engine.

## Local agent access

The stdio server exposes a bounded registry listing and validation by registered
ID. Listing uses registry metadata. Validation uses the same resolution as a
run, stopping before adapter launch. Metadata is untrusted display text.
Keep paths, parameters, adapter commands and narration out of responses and
errors. Discovery must leave configuration, usage history and windows untouched.

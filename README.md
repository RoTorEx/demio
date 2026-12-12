# Demio

Demio lets you present a live software demo at your own pace. Advance through
a scenario with keyboard controls while a native macOS window shows your
speaker notes. A project adapter performs each action when you advance.

## Try a scenario

On Apple Silicon with macOS 14+, stable Rust and Xcode command line tools,
build the CLI and presenter, then validate the bundled scenario.

```sh
git clone https://github.com/RoTorEx/demio.git
cd demio
make build
"${CARGO_TARGET_DIR:-$HOME/construction_side/demio/target}/release/demio" validate examples/mac/scenario.json
```

Validation checks the scenario without running its adapter. For a packaged
build, see [Install](#install). See [Rehearsals](#rehearsals) to practise
with the presenter and [Development](#development) to run the test suite.

## Read-only agent tools

Use the installed executable as a local stdio server with the single argument
`mcp`. Register it only for clients allowed to see the registered scenario
names and IDs. A client can forward responses to its model provider.

- `demio_list` returns up to 25 registered IDs and short names per page.
  Pass the returned `next_offset` as `offset` to continue.
- `demio_validate` takes one registered `id`. It checks the current manifest,
  ID and workspace and returns the step count. Use `demio validate FILE`
  locally for unregistered files or detailed diagnostics.

Both tools reload the registry on demand. They never start an adapter, change
the registry, open a window or run a rehearsal. A valid manifest alone cannot
confirm that an adapter is ready for a live demo.

## Install

The first release supports **macOS 14+ on Apple Silicon**. Python 3 is needed by
the installer to verify the archive; adapters choose their own dependencies.

```sh
curl -fsSL https://github.com/RoTorEx/demio/releases/latest/download/install.sh -o /tmp/demio-install.sh
sh /tmp/demio-install.sh
rm /tmp/demio-install.sh
demio --version
```

The installer selects `--dir PATH`, then `DEMIO_INSTALL_DIR`, then `~/.demio`.
On a Mac using Toolbelt, pass `--dir "$HOME/.toolbelt/demio"` to keep the existing
installation. The installer adds the selected `bin` to `.zshrc` once unless
`--no-path-update` is set. Open a new terminal after a PATH change.

`demio update` uses the resolved runtime home. It verifies the archive checksum,
both native versions and the existing settings before replacing the bundle.
Updates preserve configuration, demos and logs. Stop active demos before
updating. For an explicit prerelease install, pass `--version X.Y.Z-rc.N`
or its alpha or beta equivalent.

```text
~/.demio/
  config.toml           # Global theme and scenario registry
  bin/                  # Current demio + demio-overlay bundle only
  demos/
    identity-graph/
      demo.json         # This demo's configuration stays with its components
      AGENTS.md
      README.md
      shared/
      scenarios/
  logs/                 # Bounded diagnostics, no session resume data
```

The source repository contains product code, public examples and templates.
Personal/customer demos belong in the product home's demos directory. Registering
an existing external demo remains supported. The installer imports old settings
from `~/.config/demio` once when no new settings exist, preserving the originals.
It also replaces the old Demio PATH entry. Move existing demos explicitly, then
register their demo.json with --replace; the installer never moves project files.

## Demos and scenarios

A **demo** is one folder with a shared environment, adapters and assets. A
**scenario** is one route through that demo: its own steps, narration and input
parameters. Several scenarios reuse the same components.

```text
identity-graph/
  AGENTS.md
  README.md
  demo.json
  shared/
    adapter.py
  scenarios/
    investigation/scenario.json
    role-change/scenario.json
    onboarding/scenario.json
```

```sh
demio init ~/.toolbelt/demio/demos/my-demo
demio validate ~/.toolbelt/demio/demos/my-demo/demo.json
demio register ~/.toolbelt/demio/demos/my-demo/demo.json
demio list
demio
```

Init scaffolds browser and native Mac rehearsals, shared components, an
`AUTHORING.md` guide and local agent instructions. Read the generated guide
for the manifest template, example paths and live checks. Agree the real demo brief
before adapting it. Registration accepts demo.json (all declared scenarios) or a
single scenario JSON. Run and doctor use a stable **scenario ID** printed by list.
Legacy standalone manifests remain supported.

The left pane shows a demo tree with ID, short creation date (DD.MM.YY) and
scenario name. Legacy IDs show their first six characters and an ellipsis.
The right pane starts with identity metadata, then Description and Steps.
Introduction is step zero. Development tokens, run time and source paths
appear below the steps. The wheel scrolls the pane under
the pointer. ↑/↓ or j/k changes selection. Enter opens the presenter at step zero,
and d opens a dry rehearsal. PgUp/PgDn scrolls the right pane. Press e to open the
demo root and scenario in VS Code, f to reveal
the scenario in Finder, or q/Esc to quit. Non-terminal output remains a plain
list. `demio list --json` includes stable IDs and source paths.

`demo.json` owns shared defaults. Scenario overrides are resolved on launch.
`parameters` merge by key and reach the adapter as JSON in `DEMIO_PARAMETERS`;
`DEMIO_SCENARIO` identifies the selected JSON. New scenarios should reuse shared
actions and vary parameters/narration rather than copy adapters. The scaffold's
AGENTS.md explains boundaries, controls, user agreement and meaningful checks.

Registration stores source paths rather than copying files. Reopen the selector
to refresh metadata after editing. Preserve IDs and creation timestamps; new
scenarios get timestamps on init/registration. Warsaw dates use the event's
CET/CEST offset. Use --replace explicitly when moving an existing ID to another
manifest. Unregister removes only the registration.

See [Editing demos and scenarios](docs/scenarios.md) and the
[adapter contract](docs/contracts/adapter.md) for full examples and path rules.

## Controls and speaker notes

Pressing Enter on a scenario opens one movable presenter window on step **0**, the
introduction. **Start scenario** opens the adapter and prepares its windows and
data. Once preparation succeeds the presenter shows the distinct first step.
**Forward** starts that step. **Back**, **Start** and **Forward** stay on the
first row. The fixed-size state button stays beside **Stop** on the second row.
The scenario name and a muted ID appear above **Step: Introduction (0 of 6)**
and the separate **Status:** line. The panel shows elapsed time as
**Working (5 s)**. When the adapter reports progress, the panel shows
**Working (40% · 5 s)** and briefly reaches **100%** after a successful reply.
**Info** and **Transcript** wrap and scroll between two horizontal rules as
the window resizes. Wait tips and confirmation use yellow.
The panel opens with a 360 × 288 pt content area and 12 pt body text by
default. Use the gear to change the transcript size or alignment. Hover over
**ⓘ** for keyboard shortcuts. Split transcript topics with a blank line and
put short cues for the presenter in angle brackets, such as `<Pause here>`.
The shared config.toml stores presenter preferences under `[overlay]`.

```toml
[overlay]
font_size = 12.0
alignment = "left" # left, center, right
```

The native window uses the CLI's config reader/writer, so theme, registry and
other fields survive preference changes. Existing speaker-notes.json settings
migrate automatically on install or the next CLI/window launch. A pre-existing
[overlay] section wins; the old JSON is removed only after a successful migration.
Malformed legacy JSON is preserved with a warning for manual recovery.

F9 advances and F7 previews the previous completed step. Depending on your
keyboard settings, use Fn+F9 / Fn+F7. In the terminal, s starts preparation,
c confirms completion when offered, and q / Ctrl+C stops the session.
**Stop** on the panel also ends the session. `--no-overlay` provides terminal
controls for adapters that can run while the terminal has focus. Stop restores
the shell and writes a one-line run summary.

Back and forward through completed steps show read-only previews. During
preparation and waits, **Stop** is the available scenario action. **Confirm
completion** accepts a verified manual step, including a step the adapter explicitly reported as
failed. A timeout or invalid reply leaves the outcome unknown and locks the
session for inspection and stopping. The panel displays the adapter's progress
and error detail.

The bundled Chrome rehearsals verify the expected view before each action.
On a detour, **Off route** turns red and **Info** shows where to return.
**Back** lets you review the previous cue, including the introduction.
Select **Check route** after restoring the expected view. Back in Wikipedia
search, the check repeats the search if its result is missing. A successful
check returns to the pending step and enables **Forward**.
The terminal shortcut is r. Run the bundled live rehearsals with their
presenter window, so Chrome or Terminal can retain keyboard focus. Move the
window away from the app controls the audience needs to see.
The Terminal rehearsal checks its window and tab at step boundaries and
before acting. If it asks for the rehearsal window or tab, return there and
choose **Check route**.

### Dry run

`demio run ID --dry-run` (or d in the selector) starts from the same introduction.
After **Start scenario**, F9/F7 move through the cues. A supporting adapter
may open or focus read-only rehearsal views. Outside a terminal the command
prints the introduction and script. `--auto` executes a live run directly and
requires a scenario without manual confirmation steps.
At exit Demio reports the actual mode (Presenter, Terminal, Auto, or Dry run),
the number of executed steps, and the outcome. Dry runs report zero executed
steps because they show cues.

The presenter and both popovers request legacy capture exclusion
(`NSWindow.sharingType = .none`).
For a recording with the presenter visible, select the demo application window
or use a display recorder that explicitly excludes Demio. With region capture,
place the panel outside the selected area. Check a short saved recording on the
recording Mac before the demo. Full-display recorders can include the panel even
with the legacy flag set. [ScreenCaptureKit capture filters](https://developer.apple.com/documentation/screencapturekit/capturing-screen-content-in-macos)

## Rehearsals

Use `demio init` in a fresh directory to generate the nine recommended
rehearsals and their adapters. Use them as models for new demos and groups.
Use `shared/terminal_input.py` for Terminal actions and `shared/browser_input.py`
for Chrome actions. Set `input.typing_speed`, `input.pointer_speed` and
`input.scroll_speed` in a demo or scenario manifest. Each rate defaults to
1× and can range from 0.25× to 4×. Details shows the configured rates.
Install Python 3.10 or later and Google Chrome in `/Applications`. Give the
app that launches Demio Accessibility access in System Settings for clicks
and keystrokes in the Chrome toolbar and Terminal. Browser rehearsals use
their own Chrome profile, a fixed viewport, an English locale and light appearance.
Start opens a blank tab. Forward types the site address as the first action.
The final action clicks the tab's close button.

Start with **Wikipedia · Grace Hopper** for search, reading and scrolling.
**Katherine Johnson · Follow Hidden Figures** follows a real link and waits
for the destination to load. **Ada Lovelace · Wikipedia and Wikidata**
demonstrates a second tab. **Alan Turing · Jump with the contents** uses
Wikipedia's table of contents to reach Career and research.
**IANA download, timer and confirmation** waits for and verifies a published
archive.

Two longer examples use the same setup and presenter controls. **Apollo 11 ·
Aldrin photo to NASA record** traces the photo through four tabs and asks you to
compare its identifier across Commons and NASA. **Tohoku earthquake · catalog,
ShakeMap and CSV** follows the USGS event across four tabs and asks you to
confirm the verified CSV. Both use live public pages without an account. See the
[step-by-step checks for both long routes](examples/browser/README.md#extended-rehearsals).

```sh
demio init ~/.toolbelt/demio/demos/my-demo
cd ~/.toolbelt/demio/demos/my-demo
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
demio validate demo.json
demio register demo.json
demio list
demio
```

Use `demio doctor ID` for each scenario ID printed by `demio list`. Press
Enter in the selector to open a scenario, then **Start** and **Forward** in
the presenter window. See the [recommended examples and authoring format](docs/scenarios.md#format-for-demos-and-scenarios).

The Mac example opens a fresh Terminal window and types one command at a time.
It changes to the Desktop, checks the working directory, creates a unique file with touch, reads the empty
file with cat, appends `Hello Demio :D`, and reads it again. It pauses one
second after each command and leaves the file in its folder. macOS may ask
for Automation access to Terminal. To choose a different destination, set `parameters.directory` in
`scenarios/mac-file/scenario.json` to an existing writable folder.
Existing generated demos keep their own files. To use the current examples on
another Mac, scaffold and register a fresh folder after installing this bundle.

An agent can use the [adapter contract](docs/contracts/adapter.md) to prepare a
workflow for any project. Preparation is project-specific: Demio does not infer
credentials, permission to mutate external services, or a paid model budget.

## Configuration and interface

Like the neighboring personal CLIs, Demio provides `help`, `version`, `update`,
`setup-config`, `config`, `themes`, and `theme NAME`. Themes: calm, classic,
forest, sunset, ocean, midnight. Themes affect the terminal; the native window
keeps the neutral glass appearance.

The runtime uses a nonempty `DEMIO_HOME` override, then the running executable's
marked install root or legacy Toolbelt root, then `~/.demio`. The resolved
home owns `config.toml`, unless `DEMIO_CONFIG` selects a different path for
the CLI and native presenter. The registry and theme live at the top level.
Each demo owns its own demo.json.

`logs/demio.jsonl` records timestamps, process/scenario IDs, completed step count,
view and status. It excludes narration, parameters and adapter payloads. At 1 MiB
it rotates to one previous log. `logs/errors.jsonl` retains the error shown by
the presenter with its scenario ID, failing step and status.
Session files/browser profiles use the OS temporary directory and are removed on
normal exit; DEMIO_RUNTIME_DIR can override the temporary base. No permanent
state, sessions or backup directories are created. A crash may leave temporary
files; project adapters still own external effects and project runtime data.

## Development

Requires Rust 1.85+ and the macOS Command Line Tools. CLI, configuration, protocol,
and step sequencing are Rust. A small Swift/AppKit helper supplies the native
macOS windows and global F7/F9 keys. Its native input command sends clicks
and keystrokes to the rehearsal window selected by the adapter.

```sh
make install
make build
make check
make smoke-install
make install-local
```

Builds, packages, and checks use `~/construction_side/demio/`; override
`CARGO_TARGET_DIR` if needed. `make check` checks Rust formatting, clippy, tests,
native compilation, actual CLI behavior, and script syntax without rewriting
source. `make fmt` formats Rust explicitly.

Prepare a release from clean, synchronized main with `make release VERSION=0.3.0`
or enter the version at the `make release` prompt. Use `X.Y.Z`, `X.Y.Z-alpha.N`,
`X.Y.Z-beta.N` or `X.Y.Z-rc.N`. Review the release commit and annotated tag
before running `make release-push`. The GitHub workflow publishes and verifies
the Apple Silicon bundle and preserves the stable channel for prereleases.

MIT licensed.

## Local usage logs

See [usage logging](docs/usage-logging.md) for product events, privacy, paths,
rotation and interpretation limits.

## Sharing a demo

Use the [portable delivery contract](docs/portability.md) before handing a demo to another machine. Copying manifests/adapters and passing doctor on the sender does not establish a reproducible destination setup.

## License

[MIT](LICENSE)

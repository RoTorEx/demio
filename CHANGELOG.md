# Changelog

## [Unreleased]

## [0.2.4] - 2026-12-05

### Changed

- Use `--help` for root and command help and `-v` / `--verbose` for installation diagnostics on stderr.

### Fixed

- Publish only the approved release refs and verify the resulting GitHub release channel and bundle.
- Prepare stable or prerelease metadata before running the release checks.
- Keep the working CLI and overlay installed when a new bundle rejects existing settings.
- Resolve configuration and updates from the same marked installation home.

## [0.2.3] - 2026-11-29

- Allow tab selection when Chrome reports an auxiliary accessibility surface
  and check that the pointer still hits the owned browser window.
- Let Chrome publish its updated tab selection after a tab opens or closes.
- Bundle the extended Apollo 11 and USGS Tohoku rehearsals with `demio init`.
- Apply the same owned-tab, verified-result and cue-review behavior to the short
  browser and Terminal rehearsals.
- Show elapsed step time beside Working in the presenter. When measured
  progress is available, hold 100% briefly after a successful adapter reply.
- Restore a clean terminal summary after Stop and keep raw adapter output out
  of the interactive screen.
- Record presenter errors with scenario and step identity in a private local
  journal.
- Rehearse Terminal menu navigation with the app's printable shortcuts.
- Bind Terminal rehearsals to the new window and TTY. Read its visible screen
  through the explicit Apple Events property.
- Use Chrome's native tab selection to verify multi-tab browser routes.
- Preserve presenter commands and scenario failure categories in local logs.
- Include a local authoring guide in `demio init` with a manifest template,
  reference paths and acceptance checks for visible actions.
- Include a reusable Chrome input module for new browser routes.
- Add a Terminal menu rehearsal and shared blocks for owned Terminal windows,
  visible commands, typing, navigation keys, scrolling, and screen checks.
- Let a demo or scenario set typing, pointer, and scroll speed independently.
  Show the effective speeds in Details.
- Check desktop readiness before native preparation. Print the execution mode,
  completed steps, and outcome when the run exits.
- Share owned Chrome tab selection, region scrolling, and pre-click checks
  across browser routes.

## [0.2.2] - 2026-11-26

- Restore the original selector palette with dark text on the Calm selection.
  Show ID, short date and ellipsized name. Scroll each pane independently and
  show scenario metadata before description and cues.
- Give Back, Start, Forward, Confirm and Stop distinct controls and symbols.
  Put Info before Transcript and show shortcuts in a separate popover.
- Rebuild the public browser rehearsals around visible input in an isolated
  Chrome window, including search, real link clicks, smooth scrolling and close.
- Show recorded development token usage and its accounting basis in Details.
- Render the selector only when its content changes. Reduce registry reads
  and bound adapter response memory without changing completion and Stop behavior.
- Lay out scenarios under their demo headings, abbreviate legacy IDs and token
  counts, and show step zero under Steps.
- Keep presenter controls visible with a fixed state button beside Stop, hover
  help, and clear separation from notes. Check the Chrome route before Forward.
- Check the native foreground application and refresh the presenter on session
  updates. Wait for the browser's navigation event in the Wikipedia rehearsal.
- Give the presenter a taller window, a muted scenario ID, a labeled step
  and color-coded status, with aligned Info and Transcript sections.
- Highlight detours and let Check route replay Wikipedia search after the
  presenter returns to the expected page.
- Let Back review earlier cues while the route is paused. Give the public
  Wikipedia examples different articles and simple, continuous paths.
- Open a blank Chrome tab and type the site's address. Give the examples
  distinct navigation and waiting actions, and click the tab's close button.
- Type the Terminal file walkthrough one command at a time and leave the file
  on disk. Slow pointer movement and typing across the visible input.
- Mark the edges of the scrolling notes area and use yellow for wait cues and
  confirmation.
- Generate all six recommended rehearsals in `demio init` and document their
  shared demo, group and scenario format.
- Recover an expected Wikidata tab after a manually completed step. Verify
  Terminal's working directory and stop native input promptly when stopping a
  run. Show a preparation error if a live interactive rehearsal needs the
  presenter window.
- Recheck browser link positions before clicking when page layout changes
  during pointer movement.

## [0.2.1] - 2026-11-26

- Reverse the terminal's default colors for the selected row. Give scenario
  names more room and show creation dates in Details.
- Move presenter font size and alignment into a gear popover. Separate spoken
  notes and system information with icons and typography.

## [0.2.0] - 2026-11-26

- Show the scenario introduction before Start launches the adapter. Preparation
  displays progress and errors and reveals the first action when ready.
- Add explicit presenter confirmation and Stop. Block advance during waits and
  after timeouts or invalid replies. Discard stale panel commands.
- Generate live Wikipedia, Wikidata and IANA rehearsals for tabs, timers,
  downloads, confirmation and recovery, plus a Mac file walkthrough.
- Show introductions, ordered steps and confirmation cues in the two-pane
  scenario chooser. Enter opens the presenter before preparation.
- Wait for the cleanup reply when stopping and terminate an active adapter
  when the session expires.
- Open the presenter panel with 11-point notes and a 360 × 240 point content
  area. The font controls support 9–48 points and use the presenter’s saved size
  when available.

## [0.1.16] - 2026-11-18

- Default the presenter notes to 14 points, so a step's narration and wait tip fit
  without scrolling. A saved font size is kept.

## [0.1.15] - 2026-11-18

- Add an optional step `wait`: what to wait for before pressing F9, and why. It shows
  in red in the presenter window and the terminal, and in a printed dry run.

- Only F9/F7 and the presenter window's buttons move through a run; Enter no longer
  advances. A failed step stays on screen with its error, and F9 or Next skips it
  without running it again once the presenter has done it by hand.

## [0.1.14] - 2026-11-18

- Stop the presenter window's buttons from taking keyboard focus. With macOS keyboard
  navigation on, Back held focus and Space sent the presenter back a step mid-demo.
  Each Next/Back is now logged with its source (window or terminal) for diagnosis.

## [0.1.13] - 2026-11-18

- Enable the presenter window's Back and Next buttons during a dry run; they stayed
  disabled, leaving only F9/F7 and the terminal.

## [0.1.12] - 2026-11-18

- Add dry runs (`demio run ID --dry-run`, or d in the selector): walk every step's
  narration with F9/F7 before a real run without preparing or executing anything.
  Adapters may answer the new read-only `rehearse` operation to open the step's
  windows; outside a terminal a dry run prints the script.

## [0.1.11] - 2026-11-05

- Define portable demo delivery, destination setup and fixture/runtime verification; distinguish source-only bundles from runnable transfers.

## [0.1.10] - 2026-10-31

- Add bounded, metadata-only local product usage evidence; preserve business and recovery state.

- Preserve the active executable bundle when retired home paths are symlink aliases of the current Toolbelt installation.

## [0.1.9] - 2026-10-28

- Toolbelt migration: use `~/.toolbelt/<name>` for custom installations and update project-path references where applicable.

## [0.1.8] - 2026-10-23

- Retire old default-home executable bundles after a verified installation, preserve user state and keep one prepared local archive.

## [0.1.7] - 2026-10-20

- Move presenter font size and alignment into the shared config.toml [overlay]
  section. Preserve existing preferences through automatic legacy JSON migration,
  remove the migrated file, and retain other configuration during native edits.

## [0.1.6] - 2026-10-20

- Use ~/.x-product-demio for the installed product: top-level configuration,
  user demo folders, logs and one current CLI/overlay bundle. Verified upgrades
  replace binaries and preserve data, including migration of same-root legacy
  version installations and import of missing old preferences.
- Replace persistent last-session state with bounded diagnostic logs and use
  OS temporary storage for session files; document storage ownership and migration.

## [0.1.5] - 2026-10-20

- Organize Demio as a product under personal/products/demio, with separate
  demio-cli and demio-overlay components in one build/release workspace. Keep
  the public demio command stable and update editor project registrations.

- Separate demo containers from scenarios: shared defaults and parameterized
  adapters, per-scenario paths/narration, grouped TUI, batch registration, and
  source opening at the owning demo root.
- Scaffold two scenarios with shared components and local AGENTS.md/README.md
  instructions for terminology, ownership, controls, agreement and verification.

- Open selected scenarios in VS Code (e) or Finder (f), with visible launch
  errors and no adapter execution. Document scenario structure and manual edits.

- Add GTD-style color roles, a clear date/name column gap, and ` | ` name
  separators. Group details by scope and owner, with separate creation date/time
  fields and spacing around project-owned paths.

- Combine navigation buttons and speaker notes in one movable, resizable native
  presenter window, preserving font, alignment, hotkeys, and capture exclusion.
- Replace the selector with a GTD-style two-pane TUI: scrollable date/name
  list and full scenario details, including workspace and steps. Support empty
  registries, unavailable demos, detail scrolling, and narrow terminals. Keep
  panes side by side at all widths, move IDs to details, and show the description
  before technical metadata.

## [0.1.4] - 2026-10-19

- Restore the original presenter remote's capture-exclusion flag on both native
  windows, including speaker notes. Add a native smoke guard for both flags;
  modern ScreenCaptureKit recorders may still capture these windows.

## [0.1.3] - 2026-10-14

- Show project-prefixed scenario names, descriptions and Warsaw creation times
  in lists and the selector, ordered newest first while preserving run IDs.
- Record creation timestamps automatically during init/registration, preserve
  them across edits, and retain metadata for unavailable scenario files.
- Extend the agent contract with natural-language naming and outcome descriptions.

## [0.1.2] - 2026-10-14

- Add speaker-notes font size controls and left, center, or right alignment,
  preserved across steps and sessions without adding controls to the remote.

## [0.1.1] - 2026-10-14

- Resolve the latest release through the public release redirect, avoiding
  unauthenticated GitHub API rate limits during installation and self-update.

## [0.1.0] - 2026-10-14

- Add a Rust CLI with stable channel IDs and names, exact-ID execution, and an
  interactive selector following the personal CLI configuration/theme interface.
- Add persistent project adapters with verified step completion, operation and
  session limits, read-only previous views, and owned process cleanup.
- Add independent macOS glass windows: a two-button remote and movable,
  resizable speaker notes for a presenter who speaks themselves.
- Include a local browser walkthrough with paced typing, scrolling, highlights,
  role changes, and approval status verification.
- Distribute a macOS Apple Silicon archive, checksum-verified installer, and
  self-update; include the Vibecoding Kernel and agent integration contract.

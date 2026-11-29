# Live browser rehearsals

Use the [generated rehearsals](../../README.md#rehearsals) to browse
Grace Hopper's article, follow Katherine Johnson into Hidden Figures or Ada
Lovelace into Wikidata, jump to a section in Alan Turing's article, and wait for
an IANA download. Each scenario JSON owns its cue and ordered steps. `web.py`
owns the short routes. The extended routes use `apollo.py` with
`apollo_route.py` and `usgs.py`. `browser_input.py` owns the shared Chrome
focus checks, paced typing and mouse actions.

`demio init` includes the Alan Turing route. The same route is available in
standalone `channel.json`, which uses the stable ID `browser-demo`. It starts
in an empty Chrome tab, enters Wikipedia's address, searches Alan Turing,
opens his article and jumps to Career and research using the table of
contents. It clicks the tab's close button at the end. Install Python 3.10
or later and Google Chrome in `/Applications`. Allow Accessibility for the
app launching Demio. Run the following commands here.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
demio validate channel.json
demio register channel.json
demio doctor browser-demo
demio run browser-demo
```

Step zero is the introduction. Press **Start** to prepare Chrome and
**Forward** to perform the current action. **Stop** ends the session.

The `article` route uses `parameters.query` as the search text and the
English Wikipedia article title.

## Extended rehearsals

Use a current build from this repository on a logged-in Apple Silicon Mac
with Chrome, Python 3.10 or later and Accessibility for the app that starts
Demio. Both routes use live public websites in a disposable Chrome profile.
They open an empty tab on **Start** and wait for **Forward** to type the first
address. Keep Chrome's tab strip clear of the presenter window.

```sh
demio init ~/.toolbelt/demio/demos/reference-rehearsals
cd ~/.toolbelt/demio/demos/reference-rehearsals
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
demio validate demo.json
demio register demo.json
demio list
```

`demio init` assigns each generated scenario a fresh six-character ID. Use
the IDs next to the two names in `demio list` with `demio doctor ID` and
`demio run ID`, or select the names in `demio`. Both routes require the
presenter window for native tab input and confirmation.

| Reference | What to verify |
| --- | --- |
| [Apollo 11 · Aldrin photo to NASA record](scenarios/apollo-provenance.json) | Before step 9, select Wikipedia. Forward stays blocked until you return to the Wikidata tab and choose **Check route**. At step 22, compare `AS11-40-5948` on Commons and NASA and confirm. The last step closes all four owned tabs. |
| [Tohoku earthquake · catalog, ShakeMap and CSV](scenarios/usgs-tohoku.json) | Before step 20, switch to the event tab. Return to the catalog and choose **Check route**. After step 23, review a prior cue with Back and Forward and verify that Chrome still shows one `query.csv`. Confirm the CSV for the M9.1 Tohoku event at step 24. The last step closes all four owned tabs. |

Start a fresh run and choose **Stop** before the last step to check that the
owned Chrome window, profile and temporary downloads are cleaned up. Set
individual rates under `input` in demo.json or a scenario manifest. Apollo's
optional `parameters.screenshots` collects inspected tab images inside the
temporary session directory when enabled.

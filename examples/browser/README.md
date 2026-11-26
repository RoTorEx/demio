# Live browser rehearsals

Use the [generated rehearsals](../../README.md#rehearsals) to browse
Grace Hopper's article, follow Katherine Johnson into Hidden Figures or Ada
Lovelace into Wikidata, jump to a section in Alan Turing's article, and wait for
an IANA download. Each scenario JSON owns its cue and ordered steps. `web.py`
owns each site's route and result checks. `browser_input.py` owns the shared
Chrome focus checks, paced typing and mouse actions. Keep both files beside
the standalone scenario's adapter.

`demio init` includes the Alan Turing route. The same route is available in
standalone `channel.json`, which uses the stable ID `browser-demo`. It starts
in an empty Chrome tab, enters Wikipedia's address, searches Alan Turing,
opens his article and jumps to Career and research using the table of
contents. It clicks the tab's close button at the end. Install Python 3.10
or later and Google Chrome in `/Applications`. Allow Accessibility for the
app launching Demio. Run the following commands here.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install playwright==1.63.0
demio validate channel.json
demio register channel.json
demio doctor browser-demo
demio run browser-demo
```

Step zero is the introduction. Press **Start** to prepare Chrome and
**Forward** to perform the current action. **Stop** ends the session.

The `article` route uses `parameters.query` as the search text and the
English Wikipedia article title.

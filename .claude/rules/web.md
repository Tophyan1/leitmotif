---
paths:
  - "src/leitmotif/web/**"
  - "tests/web/**"
  - "tests/browser/**"
  - "tests/test_library.py"
  - "docs/website.md"
---

# The website (`src/leitmotif/web/`)

`web/` (ADRs 0011, 0013): `uv run leitmotif`, on 127.0.0.1:8750. Changes playlists on Spotify only from a confirmed button.

- `library.py`: `Library(history)`: loaded once; `plays(period)` (from `music`: songs merged over the whole history),
  `once(key, calculate)` keeps the results of one page; those of several have names (`song_plays`, `warmed_up`, `sessions`, `skipped`, `songs(period)`,
  `top_cover(period)`), `regular_plays` (without the stray ones before regular listening), `calendar()` rereads changed era files.
- `pictures.py`: `Pictures` (`library.pictures`): the addresses of covers and artists' pictures, which are downloaded when first shown.
- `Library(demo=True)` is an invented history (`demo.py`): every page says so, links to Spotify are hidden, and checking, updating and making
  playlists raise `OnlyADemo` instead of using the saved login.
- `cards.py`: `song` and `artist` build every song and artist a page shows, `text` words a missing name ("Unknown"); use them on every page. A song's `credits` are all its artists, with whether each has a page; show them with `By` or `byText` (`songs.js`), not `artist`.
- `models.py`: what pages receive (pydantic); `overview.py` (also a year's months and defining songs), `day.py` (a single day, and the calendar on All time), `film.py` and `guess.py` (the film and the game), `week.py` (this week in other years, on All time; `today()` is the only place that asks the date), `eras.py` (cards, an era's story and defining songs) and `timeline.py`
  (obsessions), `music.py` (lists, song and artist pages, search; from `lookup.py`) and `habits.py`
  (from `patterns.py`, `skips.py`, `sessions.py`) and `taste.py` (from `genres.py`, `variety.py`, `discovery.py`) build it;
  `trends.py` has the shares per quarter that the last two use, `shared.py` what else several pages show (numbers, bars, hours of the week, covers, `first_of_each`: one song per cover and the like).
  `playlists.py` (the registered playlists, the songs each should have now, and those it could make) shows what `playlists/changing.py` says (`library.playlists`);
  that has the rules for checking, updating and making them, and only those three ask Spotify.
  `compare.py` (periods of different length: averages per 30 days) and `records.py` use the modules of the same subject. No statistics in `web/`: they go in the modules above.
- `app.py`: routes, `PAGES`, security headers (strict CSP: no inline scripts or styles), the host check, and the origin check for anything but GET.
- `run.py`: `update` (fetch missing details), `prepare`, and `open_site(history)`, which runs the site from a notebook.
- `static/`: Preact + htm from `vendor/` (as published, no build step; no line over 200 characters, which a test checks); `js/lib.js` (`useServer`, `useAddress`, `go`, `Link`, formats), `charts.js` (`Plot`,
  `steps`: every chart's scale, and the mark for the chosen period),
  `periods.js` (strip and menu), `songs.js` (covers and lists), `shared.js` (`PlainHead`: the top of a page without a cover, facts, listening over time, a mosaic of covers), `year.js` (a year's months and eras on one axis, on the Overview page), `day.js` and `calendar.js` (a single day, and every day as a square), `soundtrack.js` (a cover per month, on All time), `week.js` (above it), `layers.js`, `reigns.js` and `comebacks.js` (on Taste), `alike.js` (on Eras), `fading.js` (on Timeline), `film.js` and `guess.js` (pages linked from the soundtrack, not in the menu), `places.js` (All time and years; countries are off by default: hidden and not even loaded until asked for), `checks.js` (checking, updating and making playlists, which goes on while you change pages), one file per page (`app.js` lists them; a page returns its `head` and `body`). Colour comes from the top cover (`colour.js`, `--tone`).

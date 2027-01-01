---
paths:
  - "src/leitmotif/playlists/**"
  - "src/leitmotif/web/playlists.py"
  - "tests/test_changing.py"
  - "tests/test_checking.py"
  - "tests/test_cleanup.py"
  - "tests/test_decided_settings.py"
  - "tests/test_evergreens.py"
  - "tests/test_found_in.py"
  - "tests/test_got_away.py"
  - "tests/test_life_in_songs.py"
  - "tests/test_long_obsessions.py"
  - "tests/test_rediscover.py"
  - "tests/test_registry.py"
  - "tests/test_releases.py"
  - "tests/test_seasonal.py"
  - "tests/test_writing.py"
  - "notebooks/**/*playlist*.ipynb"
---

# Playlists (`src/leitmotif/playlists/`)

`playlists/`: a new playlist kind goes here: its ranking in a module of its own, and a line in `kinds.KINDS`.

- `kinds.py`: `KINDS`: per kind its ranking, description, and whether it is made from an eras file; the only list of kinds, also for the website.
  `sources_in` for those offered by what is in the history (years), `section` for a heading of their own, `pool` for a random hand that the registry keeps.
- `writing.py`: `create_playlist`, `create_era_playlists`
  (`dry_run=True` by default; computes weights when ranking by score). Spotify's API ignores `public=False` (on
  create and on change), so private playlists raise unless `require_private=False`; then make them private in the app.
  `update_playlist` (dry run by default) replaces a playlist's tracks in place and returns a `PlaylistDiff`.
- `reading.py`: `own_playlists`, `playlist_items`, `playlist_track_uris`: what is on Spotify now.
- `checking.py`: `check_playlist` → `PlaylistCheck`: what an update would change (added, removed, replaced by another release,
  reordered); `save_check` / `load_checks` keep the last one per playlist in `data/playlist-checks.json`. It is outdated once the
  playlist should have other songs (`expected`).
- `changing.py`: `ProjectPlaylists`: the playlists made and those that could be (`possible`, IDs from `new:`), what each should have now
  (`built`), and `check`, `update` and `make` by the rules of ADR 0013. No dry run: `update` needs the last check's time and `make` the
  version that was shown. `deal` gives a playlist with a `pool` its next songs; it only changes the registry. `find_playable` asks Spotify about the songs of an `only_playable` one before it is made, which `make` insists on (`must_ask`). The website only shows it; it has one as `library.playlists`.
- `releases.py`: `playable_releases(sp, uris, history)` swaps tracks unavailable in your country for another release of the
  same song before a playlist is written; songs without one stay, as they may come back. `not_playable` names those: kinds with `only_playable`
  ("life") leave them out (`refresh.with_playable_songs`; kept as `left_out` in the registry). It asks Spotify each time, as the countries in the cache get old.
- `registry.py`: git-ignored `data/playlists.toml` maps playlists to what builds them (`kind`, `source`), so they
  are rebuilt in place (keeping URL and visibility); `register_era_playlists` finds existing ones by name;
  an era renamed in its file is found by the dates kept in the registry (`current_era`, `find_registered`).
- `refresh.py`: `refresh_playlists(sp, history, names=None, dry_run=True)` rebuilds registered playlists and returns
  their diffs;
  `create_registered_playlist` creates one of a kind (see `kinds.py`), registers it and returns its entry (dry run by default); `NotRegistered` if it was made but the registry can't be saved.
- `selection.py`: `best_songs`: the end of every ranking (limit per artist, then length).
- `rediscover.py`: `rediscover_ranking(history, eras, weights)`: songs whose weighted plays in the export's last 6
  months are at most 10 % of those in their best era, by best era score, ≤ 2 per artist, 50 songs
  (ADR 0005).
- `evergreens.py`: `evergreen_ranking(history, eras, weights)`: staying power × log(1 + all weighted plays), staying
  power = √(share of all eras × share of eras since its first), an era counting from 3 weighted plays; in ≥ 25 % of all
  eras, played in the export's last 12 months, ≤ 2 per artist, 75 songs (ADR 0006).
- `long_obsessions.py`: `long_obsessions(history, weights)`: songs with ≥ 30 weighted plays in their best 90 days
  (versions merged), in time order; no limit.
- `life_in_songs.py`: `life_in_songs(history, eras, weights)`: 50 places shared equally over the eras (≥ 5), one song per artist (more only to fill it), by era score;
  in the order of the eras, and of each song's best week in its era.
- `found_in.py`: `found_in(history, year)`: songs first played that year by plays since (≥ 5), ≤ 5 per artist, 50 songs; `years_found`: years that fill one.
- `got_away.py`: `got_away(history, eras, weights)`: the pool: 3–12 plays, heard to the end on ≥ 3 days, ≤ 20 % skipped, silent for 12 months, in no
  era playlist, Rediscover or Evergreens. `next_hand` deals 50 at random, ≤ 2 per artist, none twice until all were dealt (ADR 0017). The entry in the
  registry has the hand (`songs`) and those before it (`dealt`); a new export doesn't change a hand.
- `seasonal.py`: `SEASONS` (name → months), `seasonal_ranking(history, months, weights)`: lift within each year × summed
  yearly log volume; ≥ 2 years with ≥ 2 weighted plays, lift ≥ 1.2, ≤ 2 per artist, up to 50 songs.
- `cleanup.py`: `cleanup_report(sp, history, names=None)`: per own playlist, songs you keep skipping (`song_skips`: forward
  button before half of the track, compared with your usual share in those months), duplicates, other versions and songs
  unavailable in your country. Read-only; `generated` marks playlists from the registry, where removals don't last.

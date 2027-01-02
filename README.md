# Leitmotif

[![CI](https://github.com/Tophyan1/leitmotif/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Tophyan1/leitmotif/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue)](pyproject.toml)
[![License: MITNC-1.1](https://img.shields.io/badge/license-MITNC--1.1-blue)](#license)

The eras of your life, from your Spotify history.

A leitmotif is a theme that returns whenever a certain person, place or moment does.

A toolkit for your own Spotify data: listening stats from your Extended Streaming History export, and playlists built from
them, such as one playlist per era of your life. Everything runs locally, with your own export and your own Spotify app.

![The website's overview of an invented listening history](docs/images/overview.png)

- **Eras:** finds the periods your listening fell into, and names them after what stood out.
- **Obsessions:** the songs you couldn't stop playing, and whether they burnt out or stayed.
- **Any day, month or year:** top songs and artists, habits, taste and personal records.
- **For fun:** your history as a film, and a game in which you guess the year.
- **Playlists:** one per era, your life in 50 songs, songs to rediscover, evergreens, finds of each year and seasons.

![The timeline of an invented listener: the songs they couldn't stop playing, era by era](docs/images/timeline.png)

[Everything it can do](docs/features.md), and what works without a Spotify app.

Not affiliated with or endorsed by Spotify.

## Try it without your own data

With [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/) installed:

```sh
git clone https://github.com/Tophyan1/leitmotif.git
cd leitmotif
uv run leitmotif --demo
```

This opens the website with an invented listener: made-up artists, songs and covers. It needs no export and no Spotify app,
and never asks Spotify anything. Stop it with Ctrl+C.

## Setup

You need:

- [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/)
- your Extended streaming history
- **your own Spotify developer app: highly recommended.** You register it on
  [Spotify for Developers](https://developer.spotify.com/dashboard), and its client ID and secret let this project look up
  songs and artists in Spotify's API and create playlists in your account. It's free, takes a few minutes and needs Spotify
  Premium; the getting-started notebook walks you through it. Much of this project builds on it: playlists, covers and
  artist pictures, genres, the age of your music, and song lengths, which make eras and skips more exact. Without one you
  still get the other statistics, less exact eras and a plainer website.

1. **Request your export now:** Spotify → Account → Privacy settings → **Extended streaming history** (not "Account data").
   It can take days to weeks, and you get an email when it's ready.
2. **Get the code and install it:**

   ```sh
   git clone https://github.com/Tophyan1/leitmotif.git
   cd leitmotif
   uv sync
   uv run pre-commit install   # only if you'll change the code
   ```

3. **Open the getting-started notebook**, from the same folder, and follow it from the top:

   ```sh
   uv run jupyter lab notebooks/getting_started.ipynb
   ```

It imports the export, helps you create the Spotify app (step 2, which you can do while you wait for the export), shows
your first stats, finds the eras in your listening and previews playlists. Nothing changes on Spotify unless you set
`dry_run=False` yourself.

`data/` and `.env` are git-ignored: your listening data and keys stay on your machine. Spotify's API only gets the IDs of
songs and artists to look up, and the playlists you create.

Besides the eras found in your listening, you can write down your own: copy `eras.example.toml` to `data/eras.toml`.

## Notebooks

- `notebooks/getting_started.ipynb`: the first run with your own export, step by step
- `notebooks/stats.ipynb`: top tracks, artists and genres, skips, listening over time, listening patterns (hours, devices,
  shuffle, skipping), new songs and the age of your music
- `notebooks/era_playlists.ipynb`: preview and create one playlist per era, hand-entered or found in the data (dry
  run by default)
- `notebooks/playlist_cleanup.ipynb`: songs you keep skipping, duplicates and unavailable songs in your playlists
  (report only)

Put your own notebooks in `notebooks/personal/`, which is git-ignored.

## Website

```sh
uv run leitmotif
```

opens your music history in the browser: numbers, top songs and artists, your eras, habits, taste and records, for all
time, a year, a month, an era or any dates. It can also make playlists and keep them up to date.
[docs/website.md](docs/website.md) describes the pages.

It runs on your computer only; stop it with Ctrl+C. Add `--update` to first fetch the details of songs that are new since
last time. Nothing on Spotify changes until you confirm it.

Stop the website before you update the code: Windows can't replace the command while it runs, and `uv` then says that
`leitmotif.exe` is being used by another process.

## A new export

When Spotify sends you a newer export, close anything that uses the current one and run:

```sh
uv run leitmotif-new-export "path/to/my_spotify_data.zip"
```

It checks that the new export has every play of the current one, shows what's new (months, tracks, eras) and then switches.
If a play is missing, it lists what and changes nothing. The previous export is kept next to it under another name; your
era files and playlists stay as they are. Add `--check` to only check.

## Using the code

The notebooks and the website use the package in `src/leitmotif/`, and so can your own notebooks:
`export.load_history()` loads your export, and `stats`, `eras` and `obsessions` are good places to start. Each module
begins with a description of what it does.

To change the code, see [CONTRIBUTING.md](CONTRIBUTING.md). Design decisions are recorded in `docs/adr/`.

## License

[MIT + No Capture (MITNC-1.1)](LICENSE): free to use, change and share under the same license, except for the AI companies
it excludes. It is source-available, not an OSI-approved open source license. The libraries in
`src/leitmotif/web/static/vendor/` keep their own licenses.

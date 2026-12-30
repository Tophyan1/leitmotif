# The website

Start it with `uv run python -m leitmotif.web`.

It runs on your computer only; stop it with Ctrl+C. Add `--update` to first fetch the details of songs that are new since
last time. Covers and artist pictures are downloaded from Spotify when first shown.

## Choosing a period

Every page can show all time, a year, a month, an era or any dates, except Eras and Playlists, which are the same for all.
Choose a period on the strip at the top (drag over months for several, "All time" for everything) or in the menu next to
the title. Faint gaps between the eras on the strip are periods that fit no era.

## Pages

- **Overview:** numbers, top songs and artists, and when you listened. A year also shows its eras, the top song and artist
  of each month and the songs that define it.
- **Timeline:** the songs you couldn't stop playing
- **Eras:** your eras, each with a page of its own
- **Songs** and **Artists:** everything you played. Each song and artist has a page, also found through the search (press `/`).
- **Habits:** when, on what and how you listen
- **Taste:** genres, variety, songs new to you and the age of the music
- **Compare:** two periods beside each other
- **Records:** your personal bests
- **Playlists:** keeps the playlists you made with this project up to date

## Playlists

The Playlists page lists the playlists you made with this project and the songs each should have now. Press "Check" to compare one
with Spotify: it shows which songs an update would add, remove or replace, and "Update" then makes those changes. "Not made
yet" has playlists it can still make for you, such as one per era or season.

- Nothing on Spotify changes until you confirm it, and the website never deletes a playlist.
- New playlists are public, as Spotify ignores the setting. You can make them private in the Spotify app.
- Checking, updating and making need your Spotify app and the login a notebook saved. If you haven't logged in yet, run
  `notebooks/playlist_cleanup.ipynb` once.

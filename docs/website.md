# The website

Start it with `uv run leitmotif`. This page is about using it; [What it can do](features.md) says what each feature is for.

`uv run leitmotif --demo` shows an invented listener instead, without an export and without asking Spotify.

It runs on your computer only; stop it with Ctrl+C. Add `--update` to first fetch the details of songs that are new since
last time. Covers and artist pictures are downloaded from Spotify when first shown.

## Choosing a period

Every page can show all time, a year, a month, an era or any dates, except Eras and Playlists, which are the same for all.
Choose a period on the strip at the top (drag over months for several, "All time" for everything) or in the menu next to
the title. Faint gaps between the eras on the strip are periods that fit no era.

## Pages

- **Overview:** numbers, top songs and artists, and when you listened. A year also shows its eras, the top song and artist
  of each month and the songs that define it. All time has this week in other years, a soundtrack with a cover per month, and a
  calendar: press a day to see it song by song.
- **Timeline:** the songs you couldn't stop playing, and what became of them in the year after
- **Eras:** your eras, each with a page of its own, and which of them sound alike
- **Songs** and **Artists:** everything you played. "First played in this period" leaves only the songs you had never played before, and "After release" is how long after a song came out you first played it, ever. Each song and artist has a page, also found through the search (press `/`).
- **Habits:** when, on what and how you listen
- **Taste:** genres, who ruled when, variety, songs new to you, comebacks and the age of the music
- **Compare:** two periods beside each other
- **Records:** your personal bests
- **Playlists:** keeps the playlists you made with this project up to date

Not in the menu, but below the soundtrack on the Overview of all time:

- **▶ Play it back:** your history as a film, week by week. Choose a year or an era to play only that. The arrow keys go a week
  back or on.
- **Guess the year:** a game of up to ten rounds with songs you played a lot in one year and hardly in another.

"Where you were", at the bottom of the Overview of all time or a year, shows stays outside your usual country. It is hidden until
you press "Show countries".

## Playlists

The Playlists page lists the playlists you made with this project and the songs each should have now. Press "Check" to compare one
with Spotify: it shows which songs an update would add, remove or replace, and "Update" then makes those changes. "Not made
yet" has playlists it can still make for you, such as one per era or season. "Found in a year" has one for each year with enough
songs, whether it is made yet or not.

"The ones that got away" has 50 random songs of many, and keeps them until you press "Deal 50 new songs". That only chooses them:
check and update to put them on Spotify.

"My life in 50 songs" only has songs that Spotify can play in your country. Press "Check songs" before you make it: the next best songs
then take the places of those it can't play. Later checks look again, so a song that comes back gets its place again. Other playlists
keep such songs.

- Nothing on Spotify changes until you confirm it, and the website never deletes a playlist.
- New playlists are public, as Spotify ignores the setting. You can make them private in the Spotify app.
- Checking, updating and making playlists need your Spotify app and the login a notebook saved. If you haven't logged in yet, run
  `notebooks/playlist_cleanup.ipynb` once.

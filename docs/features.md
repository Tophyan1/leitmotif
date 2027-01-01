# What it can do

What each feature shows, and the question it answers. [The website](website.md) has almost all of it; the notebooks have the
playlist cleanup and more statistics.

You need your own Extended Streaming History from Spotify. Some features also need a Spotify app of your own, which is free but
requires Spotify Premium:

- 🔑 **needs an app**
- ◐ **works without one, but is less exact or leaves something out**

Everything else needs only the export. Covers and artist pictures always need an app, as the export has none. The pictures
on this page show an invented listener: the artists, songs, plays and covers are made up. See it for yourself with
`uv run leitmotif --demo`, which needs no export.

## Your history

![The overview of all time: hours of music, plays, songs, artists and the longest streak](images/overview.png)

- **Overview:** *how much did I listen, and to what?* Hours, plays, top songs and artists, your busiest day and longest streak, for
  everything, a year, a month, an era or any dates. A year also has its favourite of each month and the songs that define it.
- **First played then:** *what did I find that year?* The songs you had never played before a year, month, era or any dates: the most
  played ones on its page, and all of them in the list of songs.
- **Calendar and single days:** *what did I play that day?* Every day is a square, darker for more music. Press one to see
  that day song by song, with its sessions.
- **This week in other years:** *what was I playing at this time of year?* The song you played most in this week of each earlier year.
- **After release** 🔑: *was I there when it came out?* How long after its release you first played a song on Spotify: on its page, in the
  list of songs, and for the songs first played in a period. Remasters and compilations are called "this version", if labelled as such.
- **Songs and artists:** *how long has this been a favourite?* Lists of everything you played, to sort and filter. Each song and
  artist you played a few times has a page: plays per month, its best 90 days, when it reached 10, 50 or 100 plays, and its share of each era.
- **Search:** finds a song or artist, whatever the accents or capitals.
- **Compare:** *what changed?* Two periods beside each other. If they differ in length, as averages per 30 days.

## Eras and obsessions

![A list of eras, each with its name, dates and covers](images/eras.png)

- **Eras** ◐: *which periods did my listening fall into?* An era is at least 12 weeks in which you kept playing much the same songs. They are
  found by comparing the weeks of your history ([how](adr/0004-detect-eras-from-track-profiles.md)). Each gets a name from what stood
  out and when, such as "Disco Summer", and a short description; you can change both. Genres in names need an app.
- **Your own eras:** a school, a job or a city, written down in a file, are shown beside the ones that were found.
- **Songs that define an era** ◐: *what made it different?* Songs you played a lot then, and more than at other times.
- **Eras alike:** *did I ever go back to an old sound?* Every era compared with every other, and the songs two of them share.
- **Obsessions** ◐: *which songs couldn't I stop playing?* A timeline of songs by their best 7 days, or by their best 90 for the ones
  that lasted.
- **The year after:** *do I burn songs out?* What became of each obsession: burnt out, faded slowly or stayed
  ([the rule](adr/0014-group-faded-obsessions-by-their-later-plays.md)).

![The timeline of obsessions, with the biggest ones as covers over the eras](images/timeline.png)

## Habits and taste

![Plays by weekday and hour, darker for more](images/habits.png)

- **Hours:** *when do I listen?* By weekday and hour, and by hour for each year, in local time.
- **Devices and how songs start:** on what you listen, and whether you picked the song, it came next or shuffle chose it.
- **Skips** ◐: how often you skip, over the years, and with and without shuffle.
- **Sessions:** how long you listen without a break of more than half an hour, and your longest sessions.
- **Genres** 🔑: your biggest genres, and the top ones of each year.
- **Who ruled when:** the eight artists you spent most time with in each year, and how they rose and fell.
- **Variety:** *do I play more different artists than I used to?* Years with more and less music compare fairly.
- **New songs:** *how much of my listening is new to me?* Also which year's discoveries you still play.
- **Age of the music** 🔑: how old songs were when you played them, and the decades they came out in.
- **Comebacks:** songs that returned after more than a year of silence, and stayed.
- **Places:** stays outside your usual country, and what you played there. Hidden until you ask for it.

## For fun

- **Soundtrack:** the song you played most in each month, as a wall of covers.
- **The film:** your history played back week by week, with the covers growing and shrinking.
- **Guess the year:** three songs you played a lot in one month. Which year was it?
- **Records:** your personal bests, such as the most music in a day, the most plays of one song in a row, the quickest to 100 plays, the
  longest streak and the biggest comeback.

## Playlists

The songs are worked out from your export. Putting them on Spotify needs an app 🔑. Nothing on Spotify changes until you
confirm it, and playlists you already made can be brought up to date in place. New playlists are public, as Spotify ignores
the setting; you can make them private in the Spotify app.

| Playlist | What is in it |
|---|---|
| **One per era** | Up to 100 songs that define the era, and always its 15 most played ([how they are ranked](adr/0003-score-era-tracks-by-their-best-week.md)) |
| **Rediscover** | Up to 50 songs that once defined an era and that you have hardly played in the last six months ([rule](adr/0005-rediscover-songs-with-little-recent-listening.md)) |
| **Evergreens** | Up to 75 songs that keep coming back, era after era ([rule](adr/0006-judge-evergreens-by-the-eras-since-they-arrived.md)) |
| **Obsessions** | Every song you kept playing for months, in the order it happened |
| **My life in 50 songs** | A few songs from each era, mostly one per artist, in the order you lived through them. Needs at least five eras. Songs that Spotify can't play in your country are left out, and the next best take their places |
| **The ones that got away** | 50 random songs of those you heard to the end a few times and then forgot. "Deal 50 new songs" gives you others, and none comes back until all have had their turn ([why random](adr/0017-deal-forgotten-songs-like-cards.md)) |
| **Found in 2024**, and every other year with enough songs | The 50 songs you first played that year and have played most since, at most five per artist |
| **Spring, Summer, Autumn, Winter, December** | Up to 50 songs that you played more in that season than in the rest of the year, in at least two years |

**Cleanup report** 🔑: *what could go from my playlists?* Lists songs you keep skipping, duplicates, other versions of a song in the
list, and songs that can't be played in your country. It only reports, and never changes a playlist.

## How things are counted

- **A play** counts from 30 seconds, as Spotify counts streams ([ADR 0012](adr/0012-count-plays-from-30-seconds.md)). Eras, obsessions and playlists instead
  weigh every play by how much of the song you heard and whether you picked it ([ADR 0002](adr/0002-rank-era-playlists-by-era-score.md)).
- **A song** is one song, whether you played the single, the album version or a radio edit. Remixes are songs of their own
  ([ADR 0008](adr/0008-one-song-across-releases-and-edits.md)).
- **A skip** is pressing forward before half of the song. Without an app its length isn't known, and only the first 30 seconds count
  ([ADR 0010](adr/0010-count-early-forwards-as-skips.md)).
- **Every artist** of a song gets the full play, so the hours of all artists add up to more than you listened. Without an app, only
  the artist the album is filed under is known ([ADR 0015](adr/0015-count-a-play-for-every-artist-of-the-song.md)).

# 0015. Count a play for every artist of the song

- **Status:** Accepted
- **Date:** 2026-12-30
- **Deciders:** repo owner

## Context

The export names one artist per play: the one the album is filed under. Spotify credits every artist of a song, and many
songs have several. Someone heard often as a guest was almost invisible.

## Decision

A play counts in full for each artist credited on the song, in every statistic about artists: top artists, lists, artist
pages, search, variety, comparisons, records, and whom a session was mostly spent with. A play counts once for each genre
any of its artists has.

`songs.each_artist` is the one place for this: it gives a row per play and artist. Totals, such as hours, and what shares are
of, come from the plays themselves. The artists are in the metadata cache; without a song's details only the export's artist
counts.

Three things stay with the export's artist:

- which tracks are the same song (ADR 0008);
- the limit of songs per artist in playlists;
- detecting eras and naming them.

## Consequences

- There are more artists in every list, and those heard mostly as guests rank much higher.
- The hours of all artists add up to more than was listened to, as those of genres already did. The
  Artists page says so.
- Artists who mostly appear together get about the same figures. Of equals, the one the album is filed under comes first.
- Variety is higher than before. Years still compare fairly, as all are counted alike.
- A little more of the listening time has a known genre.
- Before the details of songs are fetched, the figures are those of the old rule.

## Alternatives considered

- Split a play between its artists: the hours add up, but an artist's hours no longer say how long you heard them.
- Only show all artists and count one: simplest, but the pages of guests would miss most of their songs.
- Name eras after any artist too: tried, but eras were then named after a singer heard only through
  another artist's songs, and the limits for names were tuned with one artist per play.

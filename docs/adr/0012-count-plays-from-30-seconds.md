# 0012. Count plays from 30 seconds

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** repo owner

## Context

The export has a row for everything that was started, however briefly. Plays shorter than 30 seconds can be many, but are hardly
any of the listening time, and most end with the forward button. Counting them changes which songs are the most played, and
adds many songs that were never really heard.

Spotify [counts a stream](https://support.spotify.com/us/artists/article/how-we-count-streams/) when a song is played for
at least 30 seconds. The statistics did the same, but each module had its own copy of the rule, about 17 in all.

## Decision

A play counts from 30 seconds (30,000 ms or more). This goes for every number on the website that is about plays: how many,
of which songs and artists, on which days, and the time spent. The rule is `counted` in `export.py`, and new statistics
use it.

These look at shorter plays too:

- Skips, as most of them are shorter (ADR 0010).
- Era scores, obsessions and playlists, which weigh each play by how much of the song was heard (ADR 0002).
- Era detection, which compares what was played from week to week (ADR 0004).
- Listening sessions, which are about the time between plays. Only a session with less than 30 seconds of music is left out.
- The rankings in `stats.py`, where the caller chooses the shortest play (`plays(history, min_ms_played=...)`).

## Consequences

- Numbers mean the same on every page, and are close to what Spotify itself would count.
- The rule needs no song lengths, so it works for the whole export before anything is fetched from Spotify.
- Half a minute of a long song counts as much as all of it.
- Hours are slightly lower than the export's total.

## Alternatives considered

- Count everything that was started: songs that were only passed over would rank among the most played.
- Count from half of the song: gives much the same top songs, but it needs every song's length.
- Weigh plays in the statistics too: better for ranking songs, but "played 12.5 times" is hard to read.

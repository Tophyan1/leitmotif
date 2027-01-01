# 0017. Deal forgotten songs like cards

- **Status:** Accepted
- **Date:** 2027-01-01
- **Deciders:** repo owner

## Context

"The ones that got away" should have songs you liked, heard a few times and forgot, without them ever defining an era. Rediscover
can't find those: it goes by an era score, which needs many plays.

With so few plays, little says whether you liked a song. Starting it yourself is too rare to go by. Hearing it to the end on
several days finds songs you liked and forgot, but also many that were only background, as a blind test showed. Nothing
tried told the two apart any better: not the years between the first and the last play, nor the plays, skips or shuffle.

## Decision

- **The rule makes a pool, not a ranking.** In it are songs with 3 to 12 plays of at least 30 seconds, at least 80 % of them heard on 3
  different days or more, skipped in at most 20 % of plays, and not played in the last 12 months of the export. Songs in the playlist of an era,
  Rediscover or Evergreens are left out.
- **A playlist is a random hand of 50**, at most 2 per artist. None comes back until all have had their turn.
- **The hand is kept** in `data/playlists.toml`, with the songs dealt before it. Only "Deal 50 new songs" changes it, and that
  changes nothing on Spotify: a check and an update do, as for any playlist (ADR 0013).

## Consequences

- Many of the songs will be ones you don't care for, and the playlist doesn't pretend to know which.
- The songs stay when you play them again, though they aren't in the pool any more. Otherwise listening to the playlist would empty it.
- The last hand of a round can be smaller than 50.
- Songs count as dealt once you ask for the next ones, also if they were never put on Spotify.

## Alternatives considered

- The 50 best by some sign: no sign ranks them, and it would show the same songs every time.
- A new random draw each time: every check would be outdated at once, and songs would come back while others never had a turn.
- New songs with every update: you could no longer update without losing the songs you have.
- Deal and update with one button: quicker, but you wouldn't see the songs first.

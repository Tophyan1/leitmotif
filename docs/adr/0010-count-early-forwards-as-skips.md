# 0010. Count early forwards as skips

- **Status:** Accepted
- **Date:** 2026-12-27
- **Deciders:** repo owner

## Context

The code had three definitions of a skip: the export's `skipped` flag (skip rates and the filter for real listens), any play
ended with the forward button (the skip chart), and the forward button before half of the track (playlist cleanup). They
give very different numbers.

The flag is unusable for older plays. [Oliver Hamlet](https://blog.ortham.net/posts/2024-12-21-spotify-streaming-history-part-1/)
found it false on every play from April 2015 to 16 October 2022, whatever `reason_end` says.
Since then the flag is true exactly when `reason_end` is `fwdbtn`, `backbtn` or
`endplay`. Ranked by the flag, the most skipped songs are others than by early forwards.

## Decision

A skip is a play ended with the forward button (`reason_end` is `fwdbtn`) before half of the track; if the track's length
isn't known, before 30 seconds. The rule is in `skips.py`, and every feature uses it. The `skipped` flag isn't used.

## Consequences

- Skips mean the same in all years and features, so their numbers can be compared.
- The most skipped songs can now also be from the years without the flag.
- Lengths come from the metadata cache. Until it is filled, skips between 30 seconds and half of the track are missed.
- Going back or picking another song isn't a skip, so the numbers are a little lower than Spotify's own flag since 2022.
- Rankings, eras and playlists don't change: they weigh plays by how much was heard (ADR 0002).

## Alternatives considered

- Repair the flag with `reason_end` (`fwdbtn`, `backbtn`, `endplay` or `unknown`), as the post suggests: right for what
  Spotify means by a skip, but going back or picking another song says little about the one that was playing.
- Any use of the forward button: also counts songs that were mostly heard.
- Use the flag from October 2022 on: skips would mean something else before and after.

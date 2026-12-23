# 0002. Rank era playlists by era score instead of raw stream count

- **Status:** Accepted; volume term amended by [0003](0003-score-era-tracks-by-their-best-week.md)
- **Date:** 2026-12-23
- **Deciders:** repo owner

## Context

Era playlists took each era's most streamed tracks. Raw counts favour songs played steadily for years, so many of an
era's top songs were also at the top of other eras, and playlists looked alike. Counts
also treat a 4-second skip like a full listen, and a track that happened to come up on shuffle like one picked on
purpose.

Two alternatives were compared against raw counts on the same eras (top 25 per era):

- smoothed lift over the track's usual share × log volume, every play counted equally: the fewest repeats between eras;
- the same with plays weighted by completion and start-reason intent: a few more, but still far fewer than raw counts.

The specificity metrics can't tell whether the weights pick *liked* tracks, so the lists were also
compared by hand, and the weighted version was judged best.

## Decision

We will rank era playlist tracks by the era score in `leitmotif.scoring`: log(1 + weighted plays in the era) ×
smoothed lift (pseudocount 5, clipped to 1–10). Plays are weighted by the share of the track heard (capped at 1) ×
an intent factor for how the play started (×0.7 on shuffle). This is the default (`ranking="score"`); raw stream
count remains available as `ranking="streams"`.

## Consequences

- Era playlists are more distinct from each other and favour the songs that belong to that era.
- Ranking by score needs track durations from the Spotify API (cached), so a first run fetches metadata.
- The score has tunable parts (weights, pseudocount, clip range) that are judged by reading the lists, not by a
  metric; changes to them are tracked as experiments against this ranking.
- Playlists created before this change are not comparable with new ones.

## Alternatives considered

- Raw stream count: evergreens dominate every era.
- Lift without play weights: most era-specific on the metrics, but judged worse than the weighted version.
- Further ideas (peak-week filter, binge caps, discovery-anchored eras) are not tried yet.

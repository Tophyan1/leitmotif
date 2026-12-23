# 0003. Score era tracks by their best 7 days, not their total plays

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** repo owner
- **Amends:** [0002](0002-rank-era-playlists-by-era-score.md) (the volume part of the era score; the rest stands)

## Context

ADR 0002 ranks era tracks by log(1 + weighted plays in the era) × smoothed lift. The open question was which
listening shape defines an era: songs played steadily throughout it, or songs played intensely for a short while.

Each option replaced only the volume term. Where that changed the top of an era's list visibly, the new list went to a
blind A/B comparison against the current score:

- volume = active days in the era ("steady"): never won;
- volume = most weighted plays in any 7 days ("obsessive"): won clearly, and reached the bar that was set beforehand.

Other tuning tried at the same time (shuffle factor, start weights, pseudocount, lift cap) changed the lists too
little to matter or lost its A/B, so it stays as in ADR 0002.

## Decision

We will compute the era score's volume term as log(1 + the most weighted plays in any 7 consecutive calendar days
(UTC) within the era), `volume="burst"`, the default of `scoring.era_scores`. Lift, play weights, pseudocount and
lift cap are unchanged. The previous volume (all weighted plays in the era) stays available as `volume="total"`.

## Consequences

- Era playlists favour the songs that were on repeat at some point in the era over songs that ran in the
  background all along.
- Rankings change. Playlists made before this change are not
  comparable with new ones.
- The window length (7 days) is a new setting; it was not tuned.

## Alternatives considered

- Total weighted plays (ADR 0002): lost to the 7-day burst in blind A/B.
- Active days ("steady"): never won its A/B.
- Mixing burst and total: not tried; would need its own A/B against this decision.

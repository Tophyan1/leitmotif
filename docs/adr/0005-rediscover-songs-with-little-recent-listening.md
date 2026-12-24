# 0005. Rediscover songs that faded to 10 % of their best era

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** repo owner

## Context

The Rediscover playlist brings back songs that once defined an era and have mostly faded. "Faded" needs a limit: a
strict one also drops big favourites that still come up now and then on shuffle; a loose one lets in songs that never
went away. Requiring no recent plays at all was ruled out from the start.

Limits of 5 % and 10 % were compared: the songs that were only in one of the two lists went to a blind A/B, with the bar for
switching to 5 % set beforehand. The 5 % limit never won.

## Decision

We will treat a song as faded when its weighted plays in the last 6 months of the export are at most 10 % of its
weighted plays in its best era, the one where its era score (ADR 0003) is highest. Faded songs are ranked by that
score, at most 2 per artist, 50 songs. These are the defaults of `rediscover.rediscover_ranking`.

Releases with the same title and artist count as one song, so a song still played from another release isn't faded.

## Consequences

- Songs with a few recent plays can appear, more of them the bigger the song was in its era.
- "Recent" ends at the export's last play, so the playlist changes only with a new export or new eras.
- Remixes and edits with their own titles count as separate songs.
- The 6 months, the artist limit and the length were chosen by hand; they were not tested.

## Alternatives considered

- At most 5 %: no win in the blind trials.
- Limits above 10 %: not tried; would need their own A/B against this decision.

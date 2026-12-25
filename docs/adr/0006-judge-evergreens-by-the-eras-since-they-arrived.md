# 0006. Judge evergreens partly by the eras since they arrived

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** repo owner

## Context

The Evergreens playlist ranked songs by the share of all eras in which they had real listening (3 or more weighted
plays) × log(1 + all weighted plays). A song released recently can't have counted in eras before it existed, so it
ranked low however faithfully it was played, even if it counted in every era since its release.

Options were compared by the songs they replaced:

- only the eras since the song first counted, in a minimum number of eras: brought in many songs that had come and
  gone for most of the export, or with a higher minimum shut out good newer ones;
- that share smoothed by some extra eras: in between, depending on how many;
- the geometric mean of both shares, in at least a quarter of all eras: replaced few songs, and the right ones.

The change was judged from the lists; there was no blind A/B.

## Decision

We will score evergreens by √(share of all eras × share of the eras since the first one the song counted in) ×
log(1 + all weighted plays). A song must count in at least 25 % of all eras. The playlist grows from 50 to 75 songs, as
most of the songs the new rule pushed out ranked just below 50. These are the defaults of
`evergreens.evergreen_ranking`; the other limits are unchanged (a play in the export's last 12 months, at most 2 songs
per artist).

## Consequences

- Newer songs played in every era since they arrived rank among the older ones.
- "Arrived" is the first era the song counted in, not its release date, so an old song discovered late counts as new.
- Songs from the latest eras still have to wait until they count in a quarter of all eras.

## Alternatives considered

- Share of all eras only (the previous rule): unfair to newer songs.
- Share since the first era only: pushes out too many long-running songs.
- Smoothing that share: similar lists, with one more number to choose.

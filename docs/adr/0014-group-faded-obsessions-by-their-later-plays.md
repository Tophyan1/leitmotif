# 0014. Group faded obsessions by their later plays

- **Status:** Accepted
- **Date:** 2026-12-30
- **Deciders:** repo owner

## Context

The website shows what happened to each obsession (a song's best 7 days) in the year after, in three groups: burnt out,
faded slowly, stayed. That needs a rule. A good one should say something about the time after it: whether the song is still
played in the second year.

Several measures of the first year were compared by how well they agree with the plays in the second (rank correlation), from
best to worst:

1. Plays in months 7 to 12
2. The same, corrected for how much was listened to in those months
3. The forecast of a fitted decay curve, a power law or a fixed half-life
4. Plays per month in months 7 to 12 compared with months 1 to 6
5. The day by which half of the year's plays had happened
6. Plays in the best week, which says almost nothing

If the second year is corrected for listening too, the first three are equal. There was no clear sign of separate groups: a
mixture of two or three normal distributions fits the measures hardly better than one, or not at all.

## Decision

The measure is the number of plays (of at least 30 seconds, ADR 0012) in months 7 to 12 after the best week, a month being
30 days: 0 to 5 is burnt out, 6 to 11 faded slowly, 12 or more, about two a month, stayed. The rule is in `fading.py`. Songs
are sorted by the same number, and an obsession is left out until a year of history has followed it.

## Consequences

- The rule is one number that anyone can check on the song's page.

- The limits are round numbers on a gradual scale. Songs near them could be in either group.
- It says nothing certain about a single song: one that stayed can still have no plays in its second year.
- Someone who listens much less will see more songs burnt out, as the count isn't corrected for that.

## Alternatives considered

- Fit a decay curve and group by half-life: no better, as many songs have few plays in that year, and harder to
  explain.
- Correct for how much was listened to: no better. Worth another look if a history has very uneven years.
- Two time spans (burnt out: under 9 plays in months 4 to 12; stayed: at least 12 in months 7 to 12): the first proposal,
  with more to explain and no gain shown.
- "Stayed" from 18 plays: leaves out songs that were still played a lot in the second year.
- No groups, only sorted: the most honest, but harder to read.

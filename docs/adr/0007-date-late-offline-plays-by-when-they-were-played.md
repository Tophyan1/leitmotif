# 0007. Date late offline plays by when they were played

- **Status:** Accepted
- **Date:** 2026-12-26
- **Deciders:** repo owner

## Context

The export's `ts` is normally when a play ended. Offline plays can instead be logged when the device came back online:
some are over an hour late, and a few up to a month. Plays from two weeks
then look like one evening, which moves them to the wrong week or era and can fake a binge.

`offline_timestamp` holds when a play started by the device's clock. Older exports only have it for offline plays, newer
ones also for online plays.

## Decision

When loading the history, an offline play logged over an hour after its start plus the time played gets that as its
`ts`. The export's own time is kept in `logged_at`. Plays without a plausible `offline_timestamp` (at most 31 days before
and one hour after the logged time) are left alone, and so are all online plays.

## Consequences

- Every ranking, chart and playlist uses the corrected dates without doing anything itself.
- Plays logged in batches without an `offline_timestamp` keep the wrong date.
- `ts` no longer always equals the export's value. `scripts/check_export_completeness.py` reads the files itself, so it
  still compares the original times.

## Alternatives considered

- Correct the dates in each feature: easy to forget in one, and they would disagree.
- Correct online plays too: there, the gap can simply be a pause, and the logged time is the real end.

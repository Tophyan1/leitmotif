# 0004. Detect music eras from weekly track profiles with longer smoothing

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** repo owner
- **Note:** the detection code has since moved from `eras.py` to `detection/coherent_eras.py`, and `runs.py` to `detection/runs.py`

## Context

`eras.coherent_eras` finds music eras on its own: stretches of weeks whose listening resembles each other. Its first
settings (bar 0.65, at least 8 weeks, 4-week smoothing, at least 40 weighted plays a week, weeks compared by artist)
gave eras that looked right.

A sweep of 378 settings scored each run on proxy metrics (coherence, distinctness, specificity, stability). The
finalists were then compared blind against the current eras, one comparison per pair:

- the current eras beat the coarser finalists, including one that beat them on every proxy;
- a finer run (bar 0.75, smoothing 8) beat the current eras;
- a run comparing weeks by track (bar 0.5, at least 12 weeks, smoothing 8, at least 20 plays) beat that finer
  run, and then beat the current eras directly.

## Decision

We will default era detection (`runs.DetectionParams`, `eras.coherent_eras`, `eras.weekly_profiles`) to weekly track
profiles, bar 0.5, at least 12 weeks per era, 8-week smoothing and at least 20 weighted plays per smoothed week.

## Consequences

- Saved runs made with the old
  defaults stay in `data/runs/era-detection/` and can still be compared.
- Artist profiles remain available with `by="artist"`, but need a higher bar (around 0.65): artist weeks look more
  alike than track weeks.
- The evidence is a few single comparisons. That is acceptable while detected eras are only saved and not used for
  playlists; before they drive playlists, a re-check is worth doing.
- Re-check on 2026-12-27, now that detected eras drive playlists: the defaults still give the same eras.
  In repeats on a random part of the plays, nearly all were found again nearly every time; the shortest was the least
  certain. The bar and the smoothing decide how finely it splits. So the eras don't hang on single plays, but how many is right stays a matter of taste: the re-check added no
  new blind comparisons.
- The proxy metrics did not predict the blind choices, so future detection changes are judged by blind A/B, with
  the proxies used only to screen.

## Alternatives considered

- Keep the first settings: lost to two finer splits in blind A/B.
- The proxy-metric winner (bar 0.70, smoothing 8, artist): lost to the first settings.
- The finer artist run: beat the first settings but lost to the chosen run.

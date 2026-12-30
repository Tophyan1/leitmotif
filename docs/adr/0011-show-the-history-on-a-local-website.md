# 0011. Show the history on a local website

- **Status:** Accepted; changes "There is no hosted or web interface" in ADR 0001; ADR 0013 lets it change playlists
- **Date:** 2026-12-29
- **Deciders:** repo owner

## Context

The music history page is one HTML file with everything worked out in advance. It has grown to eras, obsessions, a search,
yearly numbers, variety and sessions, and many more statistics are planned, for eras as well as years. Every
statistic for every period can't be prepared in one file, and its single template is hard to extend.

Calculating on request is fast enough: about 0.1 seconds for the overview of a year and under a second for a whole
history of many years.

## Decision

We will show the history on a website that runs on the user's own computer: `uv run python -m leitmotif.web`.

- A FastAPI server calculates on request with the package's modules. Statistics stay outside `web/`.
- Every page is about a period, given in its address: all time, a year, a month, an era or any dates. A play belongs to the
  period it started in, and songs are merged over the whole history first.
- The pages use Preact and htm from one file kept in the repo, without a build step.
- It answers only on 127.0.0.1 and only to that name, only reads, and loads nothing from other sites. The server itself
  downloads covers and pictures from Spotify when they are first shown, and keeps them.

It replaces the history page, which was removed once the website covered it. Nothing is hosted; ADR 0001 otherwise stands.

## Consequences

- A new statistic works for every period, and there is room for pages of its own.
- There is no longer one file to keep or send, and the site only works while the server runs.
- FastAPI and uvicorn are new dependencies, and testing needs a browser (Playwright), also in CI.
- Frontend code has no type checks; the browser tests have to catch its mistakes.
- Some of the older statistics go by when a play ended. They need care when they move to the site.

## Alternatives considered

- Keep the single page: no server, but every addition makes it larger, and only prepared periods are possible.
- A static website: could be hosted or sent, but has the same limit.
- React or Svelte: more tools and type checks, but everyone would need Node.js to build it.
- Plain JavaScript without a library: no dependency, but many pages sharing one period make updating by hand error-prone.

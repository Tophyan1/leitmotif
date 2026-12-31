# 0001. Build a private, local Spotify toolkit

- **Status:** Accepted; ADR 0011 adds a local website, [ADR 0016](0016-make-the-repository-public.md) makes the repository public
- **Date:** 2026-12-23
- **Deciders:** repo owner

## Context

The repo grew from exploratory notebooks into three parts at different stages: a working era-playlist
generator, ideas and exploratory code for listening statistics ("Better Wrapped"), and a data
pipeline that loads the Extended Streaming History export and fetches metadata from the Spotify Web API.
More Spotify features are expected. The owner is the main user; a few friends may get access to the
repo later and would run it with their own data. A Spotify app that isn't approved for public use only
lets a short allowlist of users log in.

## Decision

We will build a general-purpose Spotify toolkit as a Python package, kept in a private repository and
run locally.

- Logic lives in the `leitmotif` package, organised by feature on shared foundations (export loading,
  Spotify client, metadata cache). Analyses and playlists built from those analyses are the core.
- Notebooks are the main interface and stay thin; commands are added when a task becomes repetitive.
  There is no hosted or web interface.
- Each user runs it with their own export and their own Spotify app credentials. Nothing personal
  (listening data, credentials, personal configuration such as eras) is committed.

## Consequences

- Features become reusable across notebooks and commands, and testable.
- Code must not assume one person's export: files are found by pattern, and content variations are handled.
- Personal settings need git-ignored config files, which adds a setup step for each user.
- Sharing means giving friends access to the private repo; it never means running a public service, so
  the allowlist limit doesn't apply.

## Alternatives considered

- Personal notebooks only: least effort, but doesn't scale to more features or other users.
- A tool for anyone (public, possibly a web app): needs approval for public Spotify use and support
  for every export variant; not needed now.
- Portfolio piece: optimises for presentation rather than use.

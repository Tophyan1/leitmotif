# 0016. Make the repository public

- **Status:** Accepted; changes "kept in a private repository" in ADR 0001
- **Date:** 2026-12-31
- **Deciders:** repo owner

## Context

ADR 0001 kept the repository private and shared it with a few friends at most. The code no longer depends on one person's
export, a notebook leads through the first run, and nothing personal is tracked. Others with an export could use it as it is.

## Decision

The code is published in a new repository with its commit history; the old pull requests aren't part of it. It stays a tool that everyone runs on their own computer, with their
own export and their own Spotify app. It will not become a hosted service.

## Consequences

- Anyone can read the code and every commit, so the rule that nothing personal is committed matters more: a
  public repository can be copied within minutes, and making it private again doesn't undo that.
- Spotify's limit on who can log in to an app that isn't approved still doesn't matter, as everyone uses their own app.
- Issues are open to everyone, without a promise of support.
- The project no longer calls itself "Better Wrapped", as Wrapped is Spotify's name, and says that it isn't affiliated with Spotify.

## Alternatives considered

- Stay private and invite people one by one: nothing to prepare, but hardly anyone would find it.
- Without the history: simplest, but loses how the code and its decisions came about.
- A hosted website: easiest for users, but needs Spotify's approval and would mean keeping other people's listening data.

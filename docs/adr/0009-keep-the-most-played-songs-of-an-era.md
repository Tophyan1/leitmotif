# 0009. Keep the most played songs of an era in its playlist

- **Status:** Accepted
- **Date:** 2026-12-27
- **Deciders:** repo owner

## Context

Era playlists rank songs by volume × lift over their usual share (ADRs 0002, 0003), so all-time favourites rank low. With a
song's releases counted together (ADR 0008), some songs left the playlists of eras in which they were among the most
played. Favourites should leave era playlists, except
where they were extra popular in that time.

## Decision

The most played songs of an era, by weighted plays, are always in its playlist: 15 % of its length, so 15 of 100. They
replace the lowest scores, and the order stays by score.

## Consequences

- This keeps a few songs that would otherwise be left out.
- Such a song is usually near the end of the playlist, as its score is low.
- The "defining songs" on an era's page of the website don't use this rule; they are only about what set an era apart.

## Alternatives considered

- The 10 most played: keeps hardly any song that the score leaves out.
- The 20 most played: keeps many, mostly the same few favourites in several eras.

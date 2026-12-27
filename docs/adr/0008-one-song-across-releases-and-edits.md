# 0008. One song across releases and edits

- **Status:** Accepted
- **Date:** 2026-12-27
- **Deciders:** repo owner

## Context

Spotify has one song under several URIs: the single, the album, re-uploads, edits. Rediscover, Evergreens, seasonal
playlists and obsessions combined tracks with exactly the same title and artist. Era playlists combined nothing, so some
places went to a song already in the list, and favourites whose plays were spread over URIs
looked specific to one era.

Equal titles are not enough either way: they join different recordings with the same name and miss the same one
under another name ("feat. …", "Remastered 2010", another spelling of the artist). The recording code (ISRC) finds most of
those, but some releases carry the code of another version: a long edit with the code of the short one, or two versions of a
song in different languages.

## Decision

Two tracks are the same song if they have

- the same artist and title, ignoring case, "feat. …" and "Remastered", and lengths at most 15 seconds apart, or
- the same ISRC, lengths at most 15 seconds apart and no difference in a language named in the title.

Titles that name a version of another length (radio, video, single, album, original, extended, long or short mix, edit or
version) belong to the song whatever their length. Remixes, club mixes, sped-up, nightcore, karaoke and language versions
stay separate songs.

A song is shown as its most played track; in era playlists, as the track played most in that era, because people switch
versions, such as from the short to the extended one. In playlists, a track Spotify can't play in the user's country is replaced by the
song's most played one that it can; if there is none, the track stays. The rule is in `songs.py` and applies to all
rankings, statistics per song and the cleanup report.

## Consequences

- Playlists have a song once. Songs played for years under several URIs rank lower in single eras.
- Someone who likes both the radio edit and the extended mix only gets the one they play more.
- Lengths and ISRCs come from the metadata cache; tracks not in it are matched by title and artist only.
- Era detection still counts tracks: moving to another version of a song is part of what sets eras apart. With songs or
  only identical recordings combined, there are fewer eras; the settings were chosen by blind A/B on tracks, so
  changing that needs a new comparison.

## Alternatives considered

- Lengths at most 10 seconds apart: splits album and single versions of a few songs; 15 seconds joined no wrong ones.
- ISRC alone: wrong for some releases, missing for a few tracks.
- Keeping edits of different lengths separate: splits plays of what is mostly the same recording.

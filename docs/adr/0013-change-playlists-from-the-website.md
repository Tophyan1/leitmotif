# 0013. Change playlists from the website

- **Status:** Accepted; changes "only reads" in ADR 0011
- **Date:** 2026-12-30
- **Deciders:** repo owner

## Context

The playlists this project makes should change with the history and the eras. Updating them meant opening a notebook,
previewing the changes and running it again with `dry_run=False`. The website already shows what each playlist should
have now, but ADR 0011 only lets it read.

Letting it write has risks that reading doesn't: a playlist can change between looking and pressing, a request can fail
halfway, and another website open in the same browser could send requests to it.

## Decision

The website can update the playlists this project made and make the ones it could build but that don't exist yet.

- **Only from a confirmed button.** Spotify is asked nothing about playlists until you press "Check", "Update" or "Make
  playlist", and the last two ask once more. One playlist is changed at a time.
- **Only what you saw.** An update writes what the last check showed. If the playlist, the history or the eras give a
  different result since then, nothing is changed and it asks for a new check.
- **Never twice.** Requests that add something aren't repeated after a server error, as the first one may have worked. If
  a change stops partway, the page says so.
- **Only from its own pages.** Anything but reading needs the site's own address as the `Origin`.
- **No login.** It uses the login a notebook saved, and says what to do when there is none.
- **No deleting**, and no changes to playlists this project didn't make.

ADR 0011 otherwise stands: the site runs on the user's own computer and only answers there.

## Consequences

- Keeping playlists up to date no longer needs a notebook. Era playlists made with other settings and the clean-up report
  still do.
- A mistake in the website can now change something on Spotify, so tests use a made-up account and can't reach the real one.
- An update always needs a check first, and every check looks up all the playlist's songs, which counts towards Spotify's
  request limit.
- Spotify ignores the request to make a playlist private, so new ones are public. The page warns before and after; only
  the Spotify app can change it.

## Alternatives considered

- Keep the site read-only and update in a notebook: nothing can go wrong from the browser, but the changes are shown in one
  place and made in another.
- Update everything with one button: quicker, but nobody would look at the changes of 28 playlists first.
- A login on the website: one step fewer the first time, but more code that handles credentials.

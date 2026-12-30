"""Stand-ins for the Spotify client, shared by the tests that write playlists. They refuse what Spotify would refuse, or
answer without saying that something is missing."""

import re

import requests

SCOPES = {"playlist-modify-public", "playlist-modify-private", "playlist-read-private"}


def check_page(limit, fields=None):
    """Spotify gives at most 50 entries at a time, and with `fields` only what they name: without `next` the first page
    looks like the only one, and a song is an entry's `item`."""
    assert 1 <= limit <= 50, f"{limit} entries at a time"
    if fields is not None:
        assert "next" in re.sub(r"\(.*\)", "", fields).split(","), f"no next page in {fields!r}"
        assert "item" in re.findall(r"\w+", fields), f"no item in {fields!r}"


def check_batch(uris):
    assert 1 <= len(uris) <= 100, f"{len(uris)} songs in one request"


class FakeCatalogue:
    """Spotify's track lookup: everything is playable except `unavailable`."""

    unavailable = ()

    def tracks(self, uris, market=None):
        assert market == "from_token" and len(uris) <= 50
        return {"tracks": [{"uri": uri, "is_playable": uri not in self.unavailable} for uri in uris]}


class FakeSpotify(FakeCatalogue):
    """Like Spotify, creates every playlist public whatever is asked."""

    def __init__(self, ignore_private=False):
        self.added = []
        self.created = []
        self.public = {}
        self.ignore_private = ignore_private

    def current_user_playlist_create(self, name, public, description):
        self.created.append((name, description))
        self.public[name] = True
        return {"id": name, "external_urls": {"spotify": f"https://open.spotify.com/playlist/{name}"}}

    def playlist_change_details(self, playlist_id, public=None):
        if public is not None and not self.ignore_private:
            self.public[playlist_id] = public

    def playlist(self, playlist_id, fields=None):
        return {"public": self.public[playlist_id]}

    def current_user_unfollow_playlist(self, playlist_id):
        del self.public[playlist_id]

    def playlist_add_items(self, playlist_id, uris):
        check_batch(uris)
        self.added.append(list(uris))


class FakePlaylistItems(FakeCatalogue):
    """A Spotify playlist with tracks, served in pages of 2 like the API's paging."""

    def __init__(self, uris):
        self.uris = list(uris)
        self.calls = []

    def playlist_items(self, playlist_id, fields=None, limit=50, additional_types=None, offset=0):
        check_page(limit, fields)
        items = [{"item": {"uri": uri, "type": "track"}} for uri in self.uris[offset : offset + 2]]
        more = offset + 2 < len(self.uris)
        return {"items": items, "next": offset + 2 if more else None}

    def next(self, page):
        return self.playlist_items(None, offset=page["next"])

    def playlist_replace_items(self, playlist_id, uris):
        check_batch(uris)
        self.calls.append(("replace", len(uris)))
        self.uris = list(uris)

    def playlist_add_items(self, playlist_id, uris):
        check_batch(uris)
        self.calls.append(("add", len(uris)))
        self.uris += list(uris)


class FakeAccount(FakeCatalogue):
    """An account with `playlists` (ID -> tracks as (URI, title, artist)), of which only those in `listed` still show.
    New playlists are public. `writes` are the changes made; `fail_after` makes the ones after that many fail."""

    def __init__(self, playlists):
        self.playlists = playlists
        self.listed = list(playlists)
        self.problem = None  # raised by the next requests
        self.names = {}
        self.private = set()
        self.writes = []
        self.fail_after = None

    def client(self, scope=None, saved_login=False):
        """Instead of `spotify_client` on the website, which may never start a login."""
        assert saved_login is True, "this would open a login and wait for it"
        assert set((scope or "").split()) >= SCOPES, f"not allowed with {scope!r}"
        return self

    def _write(self, *what):
        if self.fail_after is not None and len(self.writes) >= self.fail_after:
            raise requests.ConnectionError("offline")
        self.writes.append(what)

    def current_user_playlist_create(self, name, public, description):
        self._write("create", name, description)
        new = f"new{len(self.names)}"
        self.names[new], self.playlists[new] = name, []
        self.listed.append(new)
        return {"id": new, "external_urls": {"spotify": f"https://open.spotify.com/playlist/{new}"}}

    def playlist_change_details(self, playlist_id, public=None):
        pass

    def playlist(self, playlist_id, fields=None):
        return {"public": playlist_id not in self.private}

    def current_user_unfollow_playlist(self, playlist_id):
        self.listed.remove(playlist_id)

    def playlist_replace_items(self, playlist_id, uris):
        check_batch(uris)
        self._write("replace", playlist_id)
        self.playlists[playlist_id] = [(uri, uri, "Somebody") for uri in uris]

    def playlist_add_items(self, playlist_id, uris):
        check_batch(uris)
        self._write("add", playlist_id)
        self.playlists[playlist_id] += [(uri, uri, "Somebody") for uri in uris]

    def current_user(self):
        if self.problem:
            raise self.problem
        return {"id": "me"}

    def current_user_playlists(self, limit=50):
        check_page(limit)
        return {"items": [{"name": "Same", "id": one, "owner": {"id": "me"}} for one in self.listed], "next": None}

    def playlist_items(self, playlist_id, fields=None, limit=50, market=None, additional_types=()):
        check_page(limit, fields)
        tracks = self.playlists[playlist_id]
        items = [{"type": "track", "uri": uri, "name": name, "artists": [{"name": by}]} for uri, name, by in tracks]
        return {"items": [{"item": item} for item in items], "next": None}

"""Stand-ins for the Spotify client, shared by the tests that write playlists."""

import requests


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
        self.added.append(list(uris))


class FakePlaylistItems(FakeCatalogue):
    """A Spotify playlist with tracks, served in pages of 2 like the API's paging."""

    def __init__(self, uris):
        self.uris = list(uris)
        self.calls = []

    def playlist_items(self, playlist_id, fields=None, additional_types=None, offset=0):
        items = [{"item": {"uri": uri, "type": "track"}} for uri in self.uris[offset : offset + 2]]
        more = offset + 2 < len(self.uris)
        return {"items": items, "next": offset + 2 if more else None}

    def next(self, page):
        return self.playlist_items(None, offset=page["next"])

    def playlist_replace_items(self, playlist_id, uris):
        self.calls.append(("replace", len(uris)))
        self.uris = list(uris)

    def playlist_add_items(self, playlist_id, uris):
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
        self._write("replace", playlist_id)
        self.playlists[playlist_id] = [(uri, uri, "Somebody") for uri in uris]

    def playlist_add_items(self, playlist_id, uris):
        self._write("add", playlist_id)
        self.playlists[playlist_id] += [(uri, uri, "Somebody") for uri in uris]

    def current_user(self):
        if self.problem:
            raise self.problem
        return {"id": "me"}

    def current_user_playlists(self, limit=50):
        return {"items": [{"name": "Same", "id": one, "owner": {"id": "me"}} for one in self.listed], "next": None}

    def playlist_items(self, playlist_id, limit=50, market=None, additional_types=()):
        tracks = self.playlists[playlist_id]
        items = [{"type": "track", "uri": uri, "name": name, "artists": [{"name": by}]} for uri, name, by in tracks]
        return {"items": [{"item": item} for item in items], "next": None}

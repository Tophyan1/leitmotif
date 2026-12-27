"""Stand-ins for the Spotify client, shared by the tests that write playlists."""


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

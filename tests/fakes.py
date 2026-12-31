"""A stand-in for Spotify, for every test that asks it something."""

import json
import re
from urllib.parse import parse_qsl, urlsplit

import spotipy

API = "https://api.spotify.com/v1/"
SCOPES = {"playlist-modify-public", "playlist-modify-private", "playlist-read-private"}
URI = re.compile(r"spotify:(track|episode):[0-9A-Za-z]+")


class FakeSpotify(spotipy.Spotify):
    """A logged-in account, "me". It is the real client up to the request, which goes to the methods below instead of
    the internet. They answer like Spotify and fail the test for what Spotify would refuse.

    `playlists`: ID -> entries, each a URI, a (URI, title, artist), or a whole entry as Spotify gives it. Only those in
    `listed` show in the account: Spotify still answers for a deleted playlist. New ones get the IDs "new0", "new1" ...
    and are public whatever is asked; with `ignore_private` they can't be made private afterwards either, as now.
    """

    page_size = 2  # much smaller than Spotify's, so that few entries take several pages

    def __init__(self, playlists=None, ignore_private=False):
        super().__init__(auth="none", requests_session=False)
        self.playlists = {playlist: list(entries) for playlist, entries in (playlists or {}).items()}
        self.listed = list(self.playlists)
        self.names = {}  # ID -> name, if it isn't the same
        self.owners = {}  # ID -> owner, if it isn't "me"
        self.private = set()
        self.ignore_private = ignore_private
        self.unavailable = ()  # URIs that can't be played in this country
        self.unknown = ()  # URIs of tracks and artists that Spotify doesn't know
        self.details = {}  # URI -> more or other fields of a track or artist
        self.looked_up = []  # the URIs of each request for tracks or artists
        self.writes = []  # what was changed, e.g. ("add", ID, number of songs)
        self._failures = []

    def client(self, scope=None, saved_login=False):
        """Instead of `spotify_client` on the website, which may never start a login."""
        assert saved_login is True, "this would open a login and wait for it"
        assert set((scope or "").split()) >= SCOPES, f"not allowed with {scope!r}"
        return self

    def fail(self, error, request="", after=0):
        """Raise `error` for requests that match this pattern, e.g. "POST .*/items", once `after` of them worked."""
        self._failures.append([error, re.compile(request), after])

    def recover(self):
        self._failures.clear()

    def uris(self, playlist):
        return [entry["item"]["uri"] for entry in map(self._entry, self.playlists[playlist]) if entry["item"]]

    @property
    def created(self):
        """The (name, description) of every playlist made, also of those deleted again."""
        return [what[1:] for what in self.writes if what[0] == "create"]

    @property
    def public(self):
        """Name -> whether everybody can see it, of the playlists in the account."""
        return {self.names.get(one, one): one not in self.private for one in self.listed}

    def _internal_call(self, method, url, payload, params):
        address = urlsplit(url.removeprefix(API))
        given = {key: str(value) for key, value in params.items() if value is not None}
        query = dict(parse_qsl(address.query)) | given
        request = f"{method} {address.path.strip('/')}"
        for failure in self._failures:
            error, pattern, working = failure
            if pattern.match(request):
                if not working:
                    raise error
                failure[2] -= 1
        body = json.loads(json.dumps(payload))  # as it is sent, so nothing JSON doesn't have
        for pattern, answer in self._ANSWERS.items():
            if found := re.fullmatch(pattern, request):
                playlist = found.groupdict().get("playlist")
                if playlist is not None and playlist not in self.playlists:
                    raise spotipy.SpotifyException(404, -1, f"{url}:\n Resource not found")
                return answer(self, *found.groups(), query=query, body=body)
        raise AssertionError(f"Spotify has no {request!r}, or this stand-in doesn't know it")

    def _me(self, query, body):
        return {"id": "me"}

    def _own_playlists(self, query, body):
        rows = [
            one and {"id": one, "name": self.names.get(one, one), "owner": {"id": self.owners.get(one, "me")}}
            for one in self.listed
        ]
        return self._page("me/playlists", rows, query)

    def _create(self, query, body):
        assert body["name"], "a playlist needs a name"
        new = f"new{len(self.created)}"
        self.writes.append(("create", body["name"], body["description"]))
        self.names[new], self.playlists[new] = body["name"], []
        self.listed.append(new)
        return {"id": new, "external_urls": {"spotify": f"https://open.spotify.com/playlist/{new}"}}

    def _playlist(self, playlist, query, body):
        answer = {"id": playlist, "name": self.names.get(playlist, playlist), "public": playlist not in self.private}
        return _only(answer, query.get("fields"))

    def _change(self, playlist, query, body):
        self.writes.append(("change", playlist, body))
        if body.get("public") is False and not self.ignore_private:
            self.private.add(playlist)

    def _delete_playlist(self, playlist, query, body):
        self.writes.append(("delete", playlist))
        self.listed.remove(playlist)

    def _items(self, playlist, query, body):
        rows = [self._entry(entry) for entry in self.playlists[playlist]]
        if "market" not in query:  # then Spotify doesn't say what can be played, or what it plays instead
            hidden = ("is_playable", "linked_from")
            rows = [
                row | {"item": row["item"] and {key: row["item"][key] for key in row["item"] if key not in hidden}}
                for row in rows
            ]
        return _only(self._page(f"playlists/{playlist}/items", rows, query), query.get("fields"))

    def _add(self, playlist, query, body):
        uris = self._checked(body["uris"] if isinstance(body, dict) else body)
        self.writes.append(("add", playlist, len(uris)))
        self.playlists[playlist] += uris

    def _replace(self, playlist, query, body):
        uris = self._checked(body["uris"])
        self.writes.append(("replace", playlist, len(uris)))
        self.playlists[playlist] = uris

    def _tracks(self, query, body):
        return {"tracks": self._looked_up("track", query)}

    def _track(self, track, query, body):
        return self._about(f"spotify:track:{track}", "market" in query)

    def _artists(self, query, body):
        return {"artists": self._looked_up("artist", query)}

    _ANSWERS = {  # noqa: RUF012
        r"GET me": _me,
        r"GET me/playlists": _own_playlists,
        r"POST me/playlists": _create,
        r"GET playlists/(?P<playlist>\w+)": _playlist,
        r"PUT playlists/(?P<playlist>\w+)": _change,
        r"DELETE playlists/(?P<playlist>\w+)/followers": _delete_playlist,
        r"GET playlists/(?P<playlist>\w+)/items": _items,
        r"POST playlists/(?P<playlist>\w+)/items": _add,
        r"PUT playlists/(?P<playlist>\w+)/items": _replace,
        r"GET tracks": _tracks,
        r"GET tracks/(\w+)": _track,
        r"GET artists": _artists,
    }

    def _page(self, path, rows, query):
        limit, offset = int(query.get("limit", 20)), int(query.get("offset", 0))
        assert 1 <= limit <= 50, f"{limit} entries at a time"
        end = offset + min(limit, self.page_size)
        following = "&".join(f"{key}={value}" for key, value in (query | {"offset": end}).items())
        return {"items": rows[offset:end], "next": f"{API}{path}?{following}" if end < len(rows) else None}

    def _checked(self, uris):
        assert 1 <= len(uris) <= 100, f"{len(uris)} songs in one request"
        assert all(URI.fullmatch(uri) for uri in uris), f"not all of these are songs: {uris}"
        return uris

    def _entry(self, entry):
        if isinstance(entry, dict):
            return entry
        uri, *about = (entry,) if isinstance(entry, str) else entry
        track = self._about(uri, playable=True)
        if about:
            track |= {"name": about[0], "artists": [{"name": about[1]}]}
        return {"item": track}

    def _looked_up(self, kind, query):
        ids = query["ids"].split(",")
        assert 1 <= len(ids) <= 50 and all(ids), f"{len(ids)} {kind}s in one request"
        uris = [f"spotify:{kind}:{one}" for one in ids]
        self.looked_up.append(uris)
        return [self._about(uri, "market" in query) for uri in uris]

    def _about(self, uri, playable):
        if uri in self.unknown:
            return None
        kind, name = uri.split(":")[1:]
        found = {"uri": uri, "type": kind, "name": name}
        if kind == "track":
            found |= {"duration_ms": 200_000, "artists": [{"uri": "spotify:artist:Somebody", "name": "Somebody"}]}
            found |= {"is_playable": uri not in self.unavailable} if playable else {}
        else:
            found |= {"genres": []}
        return found | self.details.get(uri, {})


def _only(answer, fields):
    """The parts of an answer that `fields` names, e.g. "items(item(uri,type)),next"; Spotify leaves out the rest
    without a word."""
    if fields is None:
        return answer
    wanted, name, depth, inside = {}, "", 0, ""
    for character in fields + ",":
        if character == ")":
            depth -= 1
        if depth:
            inside += character
        elif character == ",":
            wanted[name], name, inside = inside or None, "", ""
        elif character not in "()":
            name += character
        if character == "(":
            depth += 1
    assert depth == 0, f"brackets don't match in {fields!r}"

    def part(value, names):
        if isinstance(value, list):
            return [part(one, names) for one in value]
        return _only(value, names) if isinstance(value, dict) else value

    return {key: part(answer[key], names) for key, names in wanted.items() if key in answer}

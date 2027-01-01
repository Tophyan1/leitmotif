"""The web server: the pages, and the data they ask for. It only answers this computer, and changes
playlists on Spotify only when you press a button for it."""

import mimetypes
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from leitmotif.client import PROBLEMS, explain
from leitmotif.files import UnreadableFile
from leitmotif.periods import PeriodError
from leitmotif.playlists.changing import NoSuchPlaylist, NotSaved
from leitmotif.playlists.writing import StoppedPartway
from leitmotif.web.compare import compare_of
from leitmotif.web.eras import eras_page
from leitmotif.web.film import film_of
from leitmotif.web.guess import guess_page
from leitmotif.web.habits import habits_of
from leitmotif.web.library import Library, NotFound
from leitmotif.web.models import (
    ArtistPage,
    Artists,
    Check,
    Compare,
    Eras,
    Film,
    Found,
    Guess,
    Habits,
    History,
    Made,
    Overview,
    Places,
    PlaylistPage,
    Playlists,
    Records,
    SongPage,
    Songs,
    Taste,
    Timeline,
)
from leitmotif.web.music import artist_page, artists_page, search, song_page, songs_page
from leitmotif.web.overview import history_choices, overview_of
from leitmotif.web.places import places_of
from leitmotif.web.playlists import check_of, deal, find_playable, make, playlist_page, playlists_page, update
from leitmotif.web.records import records_of
from leitmotif.web.taste import taste_of
from leitmotif.web.timeline import timeline_of

STATIC = Path(__file__).parent / "static"
PAGES = [
    "/",
    "/timeline",
    "/eras",
    "/songs",
    "/artists",
    "/song",
    "/artist",
    "/habits",
    "/taste",
    "/compare",
    "/records",
    "/playlists",
    "/playlist",
    "/film",
    "/guess",
]
HEADERS = {
    # Nothing from the internet, and no code or styles inside the page, so a song title can't become code
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",  # other websites can't show your pictures or run the scripts
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
A_WEEK = "private, max-age=604800"
# Python takes these from the Windows registry, where other programs change them; browsers don't run "text/plain"
FILE_TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}


def create_app(library: Library) -> FastAPI:
    """The site for this library."""
    for ending, kind in FILE_TYPES.items():
        mimetypes.add_type(kind, ending)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # Another website can point its own name at this computer, and the browser would let it read everything here. Its
    # requests still carry that name, so they are refused.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def add_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # Any website can send a request here, also without reading the answer; the browser says which one it is
        if request.method not in ("GET", "HEAD") and request.headers.get("Origin") != str(request.base_url).rstrip("/"):
            response: Response = JSONResponse({"detail": "Only this site itself can ask for this"}, status_code=403)
        else:
            response = await call_next(request)
        response.headers.update(HEADERS)
        response.headers.setdefault("Cache-Control", "no-cache")  # so a new version or export shows at once
        return response

    @app.exception_handler(PeriodError)
    @app.exception_handler(NotFound)
    @app.exception_handler(NoSuchPlaylist)
    def not_found(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(UnreadableFile)
    def unreadable(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.get("/api/history")
    def history() -> History:
        return history_choices(library)

    @app.get("/api/overview")
    def overview(period: str = "all") -> Overview:
        return overview_of(library, period)

    @app.get("/api/timeline")
    def timeline(period: str = "all") -> Timeline:
        return timeline_of(library, period)

    @app.get("/api/eras")
    def eras(period: str = "all") -> Eras:
        return eras_page(library, period)

    @app.get("/api/film")
    def film(period: str = "all") -> Film:
        return film_of(library, period)

    @app.get("/api/guess")
    def guess(period: str = "all") -> Guess:
        return guess_page(library, period)

    @app.get("/api/places")
    def places() -> Places:
        return places_of(library)

    @app.get("/api/songs")
    def songs(period: str = "all", id: str = "") -> Songs:
        return songs_page(library, period, id or None)

    @app.get("/api/artists")
    def artists(period: str = "all") -> Artists:
        return artists_page(library, period)

    @app.get("/api/song")
    def song(id: str, period: str = "all") -> SongPage:
        return song_page(library, period, id)

    @app.get("/api/artist")
    def artist(id: str, period: str = "all") -> ArtistPage:
        return artist_page(library, period, id)

    @app.get("/api/habits")
    def habits(period: str = "all") -> Habits:
        return habits_of(library, period)

    @app.get("/api/taste")
    def taste(period: str = "all") -> Taste:
        return taste_of(library, period)

    @app.get("/api/compare")
    def compare(period: str = "all", id: str = "") -> Compare:
        return compare_of(library, period, id or None)

    @app.get("/api/records")
    def records(period: str = "all") -> Records:
        return records_of(library, period)

    @app.get("/api/playlists")
    def playlists(period: str = "all") -> Playlists:
        return playlists_page(library, period)

    @app.get("/api/playlist")
    def playlist(id: str, period: str = "all") -> PlaylistPage:
        return playlist_page(library, period, id)

    @app.post("/api/check")
    def check(id: str) -> Check:
        with _in_words():
            return check_of(library, id)

    @app.post("/api/update")
    def update_playlist(id: str, checked: str) -> Check:
        with _in_words():
            return update(library, id, checked)

    @app.post("/api/make")
    def make_playlist(id: str, version: str) -> Made:
        with _in_words():
            return make(library, id, version)

    @app.post("/api/deal")
    def deal_songs(id: str, version: str) -> PlaylistPage:
        with _in_words():
            return deal(library, id, version)

    @app.post("/api/playable")
    def ask_playable(id: str) -> PlaylistPage:
        with _in_words():
            return find_playable(library, id)

    @app.get("/api/search")
    def find(text: str) -> Found:
        return search(library, text)

    @app.get("/covers/{album}")
    def cover(album: str) -> FileResponse:
        return _picture(library.pictures.cover(album))

    @app.get("/pictures/{artist}")
    def picture(artist: str) -> FileResponse:
        return _picture(library.pictures.picture(artist))

    for page in PAGES:
        app.add_api_route(page, _index, methods=["GET"], include_in_schema=False)
    app.mount("/static", StaticFiles(directory=STATIC))
    return app


@contextmanager
def _in_words() -> Iterator[None]:
    """What went wrong with Spotify or our own files, as an answer: 503 if nothing changed on Spotify, 409 if
    what the page showed isn't true any more, 502 if a change stopped partway."""
    try:
        yield
    except PROBLEMS as problem:
        raise HTTPException(503, explain(problem)) from problem
    except NotSaved as problem:
        raise HTTPException(503, str(problem)) from problem
    except UnreadableFile:
        raise  # has its own answer
    except ValueError as problem:
        raise HTTPException(409, str(problem)) from problem
    except StoppedPartway as problem:
        reason = problem.__cause__
        said = f"{problem.advice}. {explain(reason)}" if isinstance(reason, PROBLEMS) else str(problem)
        raise HTTPException(502, said) from problem


def _index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


def _picture(file: Path | None) -> FileResponse:
    if file is None:
        raise HTTPException(404, "No picture")
    return FileResponse(file, media_type="image/webp", headers={"Cache-Control": A_WEEK})

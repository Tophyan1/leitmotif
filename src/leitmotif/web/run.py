"""What it takes to start the site, from the command line (`__main__`) or a notebook (`open_site`)."""

import socket
import time
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from threading import Event, Thread

import pandas as pd
import uvicorn

from leitmotif.client import PROBLEMS, explain, spotify_client
from leitmotif.export import tracks_only
from leitmotif.files import UnreadableFile
from leitmotif.metadata import artist_uris, get_artists, get_tracks
from leitmotif.web.app import create_app
from leitmotif.web.eras import eras_page
from leitmotif.web.habits import habits_of
from leitmotif.web.library import Library
from leitmotif.web.music import profiles
from leitmotif.web.playlists import playlists_page
from leitmotif.web.records import records_of
from leitmotif.web.taste import taste_of
from leitmotif.web.timeline import timeline_of

HOST = "127.0.0.1"  # this computer only
PORT = 8750
_running: list[tuple[uvicorn.Server, Event, list[Thread]]] = []  # the site `open_site` started, if any


def open_site(history: pd.DataFrame) -> str:
    """Start the site in the background, open it in the browser and return its address. For notebooks: it runs until
    the kernel stops, and starting it again replaces it. Raises `ValueError` if the history has no music."""
    close_site()
    update(history)
    library = Library(history)
    port = PORT
    if in_use(port):  # by a site started elsewhere, maybe with another history
        with socket.socket() as free:
            free.bind((HOST, 0))
            port = free.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(library), host=HOST, port=port, log_level="warning", timeout_graceful_shutdown=2)
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("The website didn't start; the messages above may say why")
    closing = Event()
    preparing = Thread(target=prepare, args=[library, closing], daemon=True)
    _running.append((server, closing, [thread, preparing]))
    preparing.start()
    address = f"http://{HOST}:{port}/"
    webbrowser.open(address)
    return address


def close_site() -> None:
    """Stop the site that `open_site` started, if it runs, and what it is still calculating."""
    while _running:
        server, closing, threads = _running.pop()
        server.should_exit = True
        closing.set()
        for thread in threads:
            thread.join()


def in_use(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex((HOST, port)) == 0


def update(history: pd.DataFrame) -> None:
    """Fetch the details of songs and artists that aren't in the cache yet; goes on without if Spotify can't be
    reached."""
    try:
        sp = spotify_client()
        tracks = get_tracks(sp, tracks_only(history)["spotify_track_uri"].value_counts().index)
        get_artists(sp, artist_uris(tracks))
        print("All songs and artists have their details")
    except PROBLEMS as problem:
        print(f"Going on without all details: {explain(problem)}")


def prepare(library: Library, closing: Event | None = None) -> None:
    """Calculate what takes longest, so it is ready when you open it; until then the site already works. Stops after
    the current calculation once `closing` is set."""
    steps: list[Callable[[], object]] = [
        lambda: timeline_of(library, "all"),
        lambda: eras_page(library, "all"),
        lambda: profiles(library, library.calendar()),
        lambda: habits_of(library, "all"),
        lambda: taste_of(library, "all"),
        lambda: records_of(library, "all"),
        lambda: playlists_page(library, "all"),
    ]
    for step in steps:
        if closing is not None and closing.is_set():
            return
        with suppress(UnreadableFile):  # the pages that need the file say what is wrong with it
            step()

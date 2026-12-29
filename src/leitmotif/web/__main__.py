"""Start the site: `uv run python -m leitmotif.web`, and stop it with Ctrl+C."""

import argparse
import socket
import webbrowser
from threading import Thread, Timer

import pandas as pd
import requests
import spotipy
import uvicorn
from spotipy.oauth2 import SpotifyOauthError

from leitmotif.client import RateLimited, spotify_client
from leitmotif.export import history_files, load_history, tracks_only
from leitmotif.metadata import artist_uris, get_artists, get_tracks
from leitmotif.paths import HISTORY_DIR
from leitmotif.web.app import create_app
from leitmotif.web.eras import eras_page
from leitmotif.web.habits import habits_of
from leitmotif.web.library import Library
from leitmotif.web.music import profiles
from leitmotif.web.records import records_of
from leitmotif.web.taste import taste_of
from leitmotif.web.timeline import timeline_of

HOST = "127.0.0.1"  # this computer only
PORT = 8750


def update(history: pd.DataFrame) -> None:
    """Fetch the details of songs and artists that aren't in the cache yet; goes on without if Spotify can't be
    reached."""
    try:
        sp = spotify_client()
        tracks = get_tracks(sp, tracks_only(history)["spotify_track_uri"].value_counts().index)
        get_artists(sp, artist_uris(tracks))
        print("All songs and artists have their details")
    except KeyError as missing:
        print(f"Going on without new details: {missing.args[0]} is missing in .env")
    except (RateLimited, SpotifyOauthError, spotipy.SpotifyException, requests.RequestException) as problem:
        print(f"Going on without all details: {problem}")


def prepare(library: Library) -> None:
    """Calculate what takes longest, so it is ready when you open it; until then the site already works."""
    timeline_of(library, "all")
    eras_page(library, "all")
    profiles(library, library.calendar())
    habits_of(library, "all")
    taste_of(library, "all")
    records_of(library, "all")


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m leitmotif.web", description="Your music history as a website")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open it in the browser")
    parser.add_argument(
        "--update", action="store_true", help="first fetch missing song and artist details from Spotify"
    )
    options = parser.parse_args(arguments)

    with socket.socket() as probe:
        if probe.connect_ex((HOST, options.port)) == 0:
            raise SystemExit(f"Port {options.port} is in use: is the site running already? Or choose another --port")
    if not history_files():
        raise SystemExit(f"No history files in {HISTORY_DIR}; see the README")
    print("Loading your history ...")
    history = load_history()
    if options.update:
        update(history)
    try:
        library = Library(history)
    except ValueError as problem:
        raise SystemExit(str(problem)) from problem
    address = f"http://{HOST}:{options.port}/"
    print(f"Your music history is at {address} (Ctrl+C stops it)")
    if not options.no_browser:
        Timer(1, webbrowser.open, [address]).start()
    Thread(target=prepare, args=[library], daemon=True).start()
    uvicorn.run(create_app(library), host=HOST, port=options.port, log_level="warning")


if __name__ == "__main__":
    main()

"""Start the site: `uv run leitmotif`, and stop it with Ctrl+C."""

import argparse
import webbrowser
from threading import Event, Thread, Timer

import uvicorn

from leitmotif.demo import demo_library
from leitmotif.export import history_files, load_history
from leitmotif.paths import HISTORY_DIR
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.run import HOST, PORT, in_use, prepare, update


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="leitmotif", description="Your music history as a website")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open it in the browser")
    parser.add_argument(
        "--update", action="store_true", help="first fetch missing song and artist details from Spotify"
    )
    parser.add_argument("--demo", action="store_true", help="show an invented listener instead of your own history")
    options = parser.parse_args(arguments)
    if options.demo and options.update:
        parser.error("--demo never asks Spotify, so it can't be used with --update")

    if in_use(options.port):
        raise SystemExit(f"Port {options.port} is in use: is the site running already? Or choose another --port")
    if options.demo:
        print("Inventing a listener and drawing the covers; this takes a moment ...")
        with demo_library() as invented:
            serve(invented, options.port, not options.no_browser)
        return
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
    serve(library, options.port, not options.no_browser)


def serve(library: Library, port: int, browser: bool) -> None:
    """Run the site until Ctrl+C."""
    address = f"http://{HOST}:{port}/"
    print(f"{'The demo' if library.demo else 'Your music history'} is at {address} (Ctrl+C stops it)")
    if browser:
        Timer(1, webbrowser.open, [address]).start()
    closing = Event()
    Thread(target=prepare, args=[library, closing], daemon=True).start()
    try:
        uvicorn.run(create_app(library), host=HOST, port=port, log_level="warning")
    finally:
        closing.set()


if __name__ == "__main__":
    main()

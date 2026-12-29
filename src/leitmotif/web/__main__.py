"""Start the site: `uv run python -m leitmotif.web`, and stop it with Ctrl+C."""

import argparse
import webbrowser
from threading import Thread, Timer

import uvicorn

from leitmotif.export import history_files, load_history
from leitmotif.paths import HISTORY_DIR
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.run import HOST, PORT, in_use, prepare, update


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m leitmotif.web", description="Your music history as a website")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open it in the browser")
    parser.add_argument(
        "--update", action="store_true", help="first fetch missing song and artist details from Spotify"
    )
    options = parser.parse_args(arguments)

    if in_use(options.port):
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

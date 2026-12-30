"""Switch to a new Extended Streaming History export, only if it has every play of the current one.

    uv run python -m leitmotif.new_export "path/to/my_spotify_data.zip"          # check, report, switch
    uv run python -m leitmotif.new_export "path/to/my_spotify_data.zip" --check  # check only

Takes Spotify's zip or an extracted folder, which stays where it is. Switching is the last step, so if anything fails
before it (no connection, a broken file), nothing has changed. The previous export is renamed, never deleted, and
playlists aren't touched.
"""

import argparse
import datetime as dt
import io
import sys
import tempfile
import zipfile
import zlib
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pandas as pd

from leitmotif.client import NoSpotifyApp, RateLimited, spotify_client
from leitmotif.detection.runs import run_detection
from leitmotif.era_names import is_automatic, name_eras
from leitmotif.eras import DETECTED_ERAS_FILE, Era, closest_era, load_eras, music_eras_only
from leitmotif.export import ARTIST, MS_PER_HOUR, TITLE, load_history, tracks_only
from leitmotif.genres import known_genres
from leitmotif.paths import HISTORY_DIR
from leitmotif.scoring import listening_weights

Detect = Callable[[pd.DataFrame], tuple[list[Era], list[Era]]]
HISTORY_PATTERN = "Streaming_History_*.json"
PLAY_KEY = ["logged_at", "item", "ms_played"]
DAMAGED_ZIP = (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, ValueError)  # what reading one can raise
Files = dict[str, Callable[[], bytes]]  # name -> reads the file


class ExportError(Exception):
    """The new export can't be used; the message says why."""


def unpack(source: Path, target: Path) -> None:
    """Copy the history files of a zip or folder, at any depth, directly into the folder `target`."""
    files: Files
    if source.is_dir():
        files = {str(f.relative_to(source)): f.read_bytes for f in source.rglob("*.json")}
        _copy_history(files, source, target)
    elif zipfile.is_zipfile(source):
        try:
            with zipfile.ZipFile(source) as archive:
                files = {i.filename: partial(_read_zipped, archive, i) for i in archive.infolist() if not i.is_dir()}
                _copy_history(files, source, target)
        except DAMAGED_ZIP as error:
            raise ExportError(f"{source} is damaged, so nothing was switched; download it again ({error!r})") from error
    elif source.is_file():
        raise ExportError(f"{source} isn't a zip, or only a part of one; download it again")
    else:
        raise ExportError(f"Not a zip or folder: {source}")


def _read_zipped(archive: zipfile.ZipFile, file: zipfile.ZipInfo) -> bytes:
    try:
        return archive.read(file)
    except OSError as error:  # a damaged index can point to a place that isn't in the zip
        raise zipfile.BadZipFile(f"{file.filename} can't be read: {error}") from error


def _copy_history(files: Files, source: Path, target: Path) -> None:
    names = [Path(name).name for name in files]
    history = [(Path(name).name, name) for name in files if Path(name).match(HISTORY_PATTERN)]
    if not history:
        if any(name.startswith("StreamingHistory_music") for name in names):
            raise ExportError(f"{source} is the Account data export; request 'Extended streaming history' instead")
        raise ExportError(f"No {HISTORY_PATTERN} in {source}")
    if len({name for name, _ in history}) < len(history):
        raise ExportError(f"{source} has more than one export in it; give the folder of one")
    for name, path in history:  # only the file name is used, so nothing can land outside `target`
        (target / name).write_bytes(files[path]())


def read_plays(folder: Path) -> pd.DataFrame:
    """Every play in an export, audio and video, with what was played as `item`."""
    plays = load_history(folder, include_video=True)
    item = plays["spotify_track_uri"].fillna(plays["spotify_episode_uri"]).fillna(plays["audiobook_uri"])
    return plays.assign(item=item.fillna("?").astype("object"))


def missing(other: pd.DataFrame, reference: pd.DataFrame, key: list[str]) -> pd.DataFrame:
    """Rows of `other` (by `key`, counting repeats) that `reference` doesn't have, with a `count` column."""
    have = reference.groupby(key, dropna=False).size()
    want = other.groupby(key, dropna=False).size()
    short = (want - have.reindex(want.index).fillna(0)).clip(lower=0).astype(int)
    return short[short > 0].rename("count").reset_index()


def plays_per_month(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
    """Months whose number of music plays differs: `before`, `after` (plays) and `hours` (after)."""
    old, new = _monthly(before), _monthly(after)
    months = old.index.union(new.index)
    old, new = old.reindex(months, fill_value=0), new.reindex(months, fill_value=0)
    table = pd.DataFrame({"before": old["plays"], "after": new["plays"], "hours": new["hours"].round(1)})
    return table[table["before"] != table["after"]]


def _monthly(history: pd.DataFrame) -> pd.DataFrame:
    music = tracks_only(history)
    by_month = music.groupby(music["ts"].dt.strftime("%Y-%m"))["ms_played"]
    return pd.DataFrame({"plays": by_month.size(), "hours": by_month.sum() / MS_PER_HOUR})


def era_changes(before: list[Era], after: list[Era]) -> list[str]:
    """What changed between two detections, one line per era that moved, is new or is gone.

    Two eras are the same one if each is the other's largest overlap.
    """
    before, after = music_eras_only(before), music_eras_only(after)

    lines, matched = [], []
    for era in before:
        match = closest_era(era, after)
        if match is None or closest_era(match, before) is not era:
            lines.append((era.start, f"gone:  {era.name} ({era.start} to {era.end})"))
            continue
        matched.append(match)
        if (match.start, match.end) != (era.start, era.end):
            lines.append(
                (era.start, f"moved: {era.name}: {era.start} to {era.end} is now {match.start} to {match.end}")
            )
    for era in after:
        if era not in matched:
            idea = "" if is_automatic(era.name) else f', for example "{era.name}"'
            lines.append((era.start, f"new:   {era.start} to {era.end}{idea}"))
    return [text for _, text in sorted(lines)]


def switch(new: Path, history_dir: Path, last_play: dt.date | None) -> Path | None:
    """Put the folder `new` in place of `history_dir`; returns where the previous export went."""
    previous = None
    if history_dir.exists():
        name = f"{history_dir.name} - until {last_play}"
        previous = history_dir.with_name(name)
        number = 2
        while previous.exists():
            previous = history_dir.with_name(f"{name} ({number})")
            number += 1
        history_dir.rename(previous)
    try:
        new.rename(history_dir)
    except OSError:
        if previous is not None:
            previous.rename(history_dir)
        raise
    return previous


def import_export(
    source: Path, history_dir: Path = HISTORY_DIR, check_only: bool = False, detect: Detect | None = None
) -> bool:
    """Check the export in `source` against the one in `history_dir` and switch to it if complete.

    `detect(history)` returns the known and the newly detected eras; they are only for the report, so they are
    skipped without a Spotify app or when its request limit is reached. Prints a report; returns whether it switched.
    """
    history_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="new-export-", dir=history_dir.parent) as staging:
        folder = Path(staging) / "export"  # next to the current export, so switching is only a rename
        folder.mkdir()
        unpack(source, folder)
        try:
            new = read_plays(folder)
        except (ValueError, TypeError, KeyError, FileNotFoundError) as error:
            raise ExportError(f"Can't read the new export: {error}") from error
        if new.empty:
            raise ExportError(f"There are no plays in {source}: its history files are empty, so nothing was switched")
        print(f"New export:     {_describe(new)}")

        old = read_plays(history_dir) if history_dir.exists() else None
        if old is None:
            print("Current export: none")
        else:
            print(f"Current export: {_describe(old)}")
            gaps = missing(old, new, PLAY_KEY)
            if len(gaps):
                raise ExportError(_describe_gaps(gaps, old))
            print("Complete: the new export has every play of the current one")
            if len(new) == len(old):
                print("Nothing new in it, so the current export stays.")
                return False

        history = load_history(folder)
        before = load_history(history_dir) if old is not None else history.iloc[:0]
        _print_changes(before, history)
        if check_only:
            print("\nOnly checked, nothing switched.")
            return False
        if detect is not None:
            try:
                known, found = detect(history)
            except (NoSpotifyApp, RateLimited) as problem:
                print(f"\nEras not compared: {problem}")
            else:
                _print_eras(known, found)

        previous = switch(folder, history_dir, old["logged_at"].max().date() if old is not None else None)
        print(f"\nSwitched to the new export: {history_dir}")
        if previous is not None:
            print(f"The previous one is kept in: {previous}")
        return True


def _describe(plays: pd.DataFrame) -> str:
    return f"{len(plays):,} plays, {plays['logged_at'].min():%Y-%m-%d} to {plays['logged_at'].max():%Y-%m-%d}"


def _describe_gaps(gaps: pd.DataFrame, old: pd.DataFrame) -> str:
    count = gaps["count"].sum()
    years = gaps.groupby(gaps["logged_at"].dt.year)["count"].sum()
    text = (
        f"{count:,} of the current export's {len(old):,} plays are missing from the new one, so nothing was switched."
    )
    text += "\nMissing per year: " + ", ".join(f"{year}: {n:,}" for year, n in years.items())
    if count > len(old) / 2:
        text += "\nThat is most of them: is it another account's export, or only a part of one?"
    names = old.drop_duplicates(PLAY_KEY).set_index(PLAY_KEY)[TITLE]
    examples: list[Any] = list(gaps.head(5).itertuples())
    for play in examples:
        name = names[(play.logged_at, play.item, play.ms_played)]
        what = play.item if pd.isna(name) else name
        text += f"\n  {play.logged_at:%Y-%m-%d %H:%M}  {what}, {play.ms_played / 1000:.0f} s"
    return text


def _print_changes(before: pd.DataFrame, after: pd.DataFrame) -> None:
    old, new = tracks_only(before), tracks_only(after)
    hours = (new["ms_played"].sum() - old["ms_played"].sum()) / MS_PER_HOUR
    added = f"{len(new) - len(old):,} plays, {hours:,.0f} hours"
    songs, artists = (
        len(set(new[column].dropna()) - set(old[column].dropna())) for column in ("spotify_track_uri", ARTIST)
    )
    print(f"\nNew music: {added}; {songs:,} tracks and {artists:,} artists for the first time")
    months = plays_per_month(before, after)
    if len(old):
        print(months.rename_axis("month").to_string())


def _print_eras(known: list[Era], found: list[Era]) -> None:
    eras = music_eras_only(found)
    if not known:
        print(f"\nEras: {len(eras)} detected")
        print("\n".join(f"  {era.start} to {era.end}" for era in eras))
        return
    changes = era_changes(known, found)
    print(
        f"\nEras: {len(music_eras_only(known))} known, {len(eras)} detected now" + (":" if changes else ", no changes")
    )
    print("\n".join(f"  {line}" for line in changes))


def _detect(history: pd.DataFrame) -> tuple[list[Era], list[Era]]:
    weights = listening_weights(spotify_client(), history)
    run = run_detection(history, weights)
    print(f"\nDetection saved as run {run.id}")
    known = load_eras(DETECTED_ERAS_FILE) if DETECTED_ERAS_FILE.exists() else []
    return known, name_eras(history, run.eras, known_genres(history), weights)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("export", type=Path, help="Spotify's zip, or the folder extracted from it")
    parser.add_argument("--check", action="store_true", help="only check and report, don't switch")
    args = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # song names the console can't show
    try:
        first = not HISTORY_DIR.exists()  # nothing to compare eras with, and maybe no Spotify app yet
        switched = import_export(args.export, check_only=args.check, detect=None if first else _detect)
    except ExportError as error:
        raise SystemExit(str(error)) from None
    except PermissionError as error:
        raise SystemExit(f"Not switched, a file is in use; close what has it open and retry: {error}") from None
    if switched and first:
        print("\nNext: notebooks/getting_started.ipynb")
    elif switched:
        print("\nEra files and playlists are unchanged. To follow up: start the website")
        print("(uv run python -m leitmotif.web --update) and preview refresh_playlists().")


if __name__ == "__main__":
    main()

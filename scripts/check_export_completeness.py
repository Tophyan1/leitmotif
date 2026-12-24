"""Check that one Spotify export has every play that other exports have.

Run before deleting older exports, or when a new export arrives:

    uv run python scripts/check_export_completeness.py "data/Spotify Extended Streaming History" \\
        --extended "data/Spotify Extended Streaming History - Old" --account "data/Spotify Account Data"

The first folder is the export in use (Extended Streaming History). Others are checked against it:

- `--extended`: other Extended Streaming History folders, matched on (end time, track/episode URI, ms played);
- `--account`: Account Data folders, whose `StreamingHistory_music_*.json` is a simplified year of history with
  minute end times and names only. Matched on (minute, track, artist, ms played), then on (minute, ms played),
  because names differ between the two (the account data names the track artist, the extended history the album
  artist; remasters get renamed).

Read-only. Repeated identical plays are counted, so a play that appears twice in one export and once in the other
counts as one missing. Spotify's "Unknown Track" fragments under 30 s are reported separately: they never count as
plays.
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

KEY = ["ts", "item", "ms_played"]
MIN_PLAY_MS = 30_000


def read_extended(folder: Path) -> pd.DataFrame:
    files = sorted(folder.glob("Streaming_History_*.json"))
    if not files:
        sys.exit(f"No Streaming_History_*.json in {folder}")
    rows = [row for f in files for row in json.loads(f.read_text(encoding="utf-8"))]
    df = pd.DataFrame(rows)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    item = pd.Series(pd.NA, index=df.index, dtype="object")
    for column in ["spotify_track_uri", "spotify_episode_uri", "audiobook_uri"]:
        if column in df:
            item = item.fillna(df[column])
    df["item"] = item.fillna("?")
    return df


def missing(other: pd.DataFrame, reference: pd.DataFrame, key: list[str]) -> pd.DataFrame:
    """Rows of `other` (by `key`, counting repeats) that `reference` doesn't have, with a `count` column."""
    have = reference.groupby(key, dropna=False).size()
    want = other.groupby(key, dropna=False).size()
    short = (want - have.reindex(want.index).fillna(0)).clip(lower=0)
    return short[short > 0].rename("count").reset_index()


def describe(name: str, df: pd.DataFrame) -> None:
    print(f"{name}: {len(df)} rows, {df['ts'].min():%Y-%m-%d} to {df['ts'].max():%Y-%m-%d}")


def check_extended(reference: pd.DataFrame, folder: Path) -> int:
    other = read_extended(folder)
    describe(f"\n{folder}", other)
    gaps = missing(other, reference, KEY)
    print(f"  missing from the reference: {int(gaps['count'].sum()) if len(gaps) else 0}")
    if len(gaps):
        print(gaps.assign(year=gaps["ts"].dt.year).groupby("year")["count"].sum().to_string())
    return int(gaps["count"].sum()) if len(gaps) else 0


def check_account(reference: pd.DataFrame, folder: Path) -> int:
    files = sorted(folder.glob("StreamingHistory_music_*.json"))
    if not files:
        print(f"\n{folder}: no StreamingHistory_music_*.json, skipped")
        return 0
    acc = pd.DataFrame([row for f in files for row in json.loads(f.read_text(encoding="utf-8"))])
    acc["minute"] = pd.to_datetime(acc["endTime"], utc=True)
    print(f"\n{folder}: {len(acc)} rows, {acc['minute'].min():%Y-%m-%d} to {acc['minute'].max():%Y-%m-%d}")

    ref = reference.assign(minute=reference["ts"].dt.floor("min")).rename(
        columns={
            "master_metadata_track_name": "trackName",
            "master_metadata_album_artist_name": "artistName",
            "ms_played": "msPlayed",
        }
    )
    ref = ref[ref["minute"].between(acc["minute"].min(), acc["minute"].max())]
    by_name = missing(acc, ref, ["minute", "trackName", "artistName", "msPlayed"])
    if by_name.empty:
        print("  missing from the reference: 0")
        return 0
    by_time = missing(by_name.drop(columns="count").merge(acc), ref, ["minute", "msPlayed"])
    renamed = int(by_name["count"].sum() - (by_time["count"].sum() if len(by_time) else 0))
    print(f"  matched only by minute and ms played (names differ): {renamed}")
    if by_time.empty:
        print("  missing from the reference: 0")
        return 0
    rows = by_time.merge(acc, on=["minute", "msPlayed"]).drop_duplicates(["minute", "msPlayed"])
    fragments = rows[(rows["trackName"] == "Unknown Track") & (rows["msPlayed"] < MIN_PLAY_MS)]
    real = rows.drop(fragments.index)
    print(
        f"  'Unknown Track' fragments under 30 s, not in the reference: {len(fragments)}"
        f" ({fragments['msPlayed'].sum() / 60_000:.1f} min)"
    )
    print(f"  missing from the reference: {len(real)}")
    if len(real):
        print(real[["minute", "trackName", "artistName", "msPlayed"]].head(20).to_string(index=False))
    return len(real)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("reference", type=Path, help="Extended Streaming History folder in use")
    parser.add_argument("--extended", type=Path, nargs="*", default=[], help="other Extended Streaming History folders")
    parser.add_argument("--account", type=Path, nargs="*", default=[], help="Account Data folders")
    args = parser.parse_args()

    reference = read_extended(args.reference)
    describe(f"Reference {args.reference}", reference)
    print(f"  exact duplicate rows (Spotify's own): {int(reference.duplicated().sum())}")
    total = sum(check_extended(reference, f) for f in args.extended)
    total += sum(check_account(reference, f) for f in args.account)
    print(
        f"\n{'Complete' if total == 0 else f'{total} plays missing'}: checked against {len(args.extended) + len(args.account)} export(s)"
    )
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()

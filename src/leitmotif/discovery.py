"""How much of your listening is new to you, and how old the music was when you played it.

Songs are counted, not tracks (ADR 0008), and only plays of at least 30 seconds. Release dates come from the metadata
cache (`scoring.listening_weights` fills it); nothing is fetched here. The year in the ISRC is no help where Spotify's
date is that of a re-release: some labels put the same year in all their codes.
"""

import datetime as dt
from dataclasses import dataclass
from typing import Any, Literal

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, TITLE, counted, played_uris
from leitmotif.grouping import every_period, period_starts, to_periods
from leitmotif.metadata import cached_recordings
from leitmotif.songs import merge_releases

AgeUnit = Literal["day", "week", "month", "year"]

NEW_DAYS = 90  # a song is new to you this long after its first play
JUDGED_AFTER_DAYS = 180  # whether you kept a song is only judged this long after its first play
STILL_MONTHS = 6  # at the end of the history: songs played in them are those you still play
WARM_UP_MONTHS = 12  # at first every song looks new
REGULAR_PLAYS = 20  # in a month: the first one with this many starts regular listening; before are only stray plays
AGES = ["Under 1 year", "1 to 10 years", "Over 10 years"]


def song_releases(history: pd.DataFrame) -> pd.DataFrame:
    """Per song: when you `discovered` it (its first play of at least 30 seconds), when it was `released` (the earliest
    date among its releases you played; empty if unknown) and its `plays`, most played first."""
    songs = (
        song_plays(history)
        .groupby("spotify_track_uri")
        .agg(
            name=(TITLE, "first"),
            artist=(ARTIST, "first"),
            discovered=("discovered", "first"),
            released=("released", "first"),
            plays=("started", "size"),
        )
    )
    return songs.sort_values("plays", ascending=False, kind="stable").reset_index()


def discovery_rate(history: pd.DataFrame, freq: str = "QS", min_plays: int = 50) -> pd.DataFrame:
    """Per period: `New to you`, the share of plays within 90 days of discovering the song; `Discovered`, the songs
    first played then; and `Kept`, the share of those you played again more than 90 days later.

    Periods with fewer than `min_plays` plays are empty, and so are those starting in the first 12 months of regular
    listening. `Kept` leaves out songs discovered in the history's last 180 days.
    """
    plays = song_plays(history)
    period = period_starts(plays, freq)
    songs = pd.DataFrame({"period": period.groupby(plays["spotify_track_uri"]).min(), "kept": _kept(plays)})
    size = period.value_counts().sort_index()
    table = pd.DataFrame(
        {
            "New to you": _new(plays).groupby(period).mean(),
            "Discovered": songs.groupby("period").size().reindex(size.index, fill_value=0).astype("Int64"),
            "Kept": songs.groupby("period")["kept"].mean().reindex(size.index),
        }
    )
    shown = (size >= min_plays) & (size.index >= warmed_up(plays))
    return every_period(table[shown], freq)


@dataclass(frozen=True)
class Discoveries:
    """What was new to you in some plays; the shares are None if there is nothing to take one of."""

    new: float | None  # the share of plays within 90 days of discovering the song
    kept: float | None  # the share of the songs you played again more than 90 days later, of those that can be judged
    songs: int  # discovered then


def discoveries(plays: pd.DataFrame, chosen: pd.Series) -> Discoveries:
    """The same as `discovery_rate`, for the `chosen` ones (true or false for each) of the `song_plays`.

    Plays in the first 12 months of regular listening don't count, as every song looks new then.
    """
    then = plays[chosen & (plays["started"] >= warmed_up(plays))]
    found = then.loc[then["started"] == then["discovered"], "spotify_track_uri"].unique()
    kept = _kept(plays).reindex(found).dropna()
    return Discoveries(
        new=float(_new(then).mean()) if len(then) else None,
        kept=float(kept.mean()) if len(kept) else None,
        songs=len(found),
    )


def first_plays(plays: pd.DataFrame) -> "pd.Series[pd.Timestamp]":
    """Per song (URI) of the `song_plays`: when you discovered it, also in the first 12 months."""
    first: pd.Series[pd.Timestamp] = plays.groupby("spotify_track_uri")["discovered"].first()
    return first


def _new(plays: pd.DataFrame) -> pd.Series:
    return (plays["started"] - plays["discovered"]) <= pd.Timedelta(days=NEW_DAYS)


def _kept(plays: pd.DataFrame) -> pd.Series:
    """Per song: 1 if you kept playing it, 0 if not, empty if it's too early to say."""
    song = plays["spotify_track_uri"]
    kept = (~_new(plays)).groupby(song).any().astype(float)
    early = plays["started"].max() - pd.Timedelta(days=JUDGED_AFTER_DAYS)
    return kept.where(plays.groupby(song)["discovered"].first() <= early)


def layers(plays: pd.DataFrame, freq: str = "QS", min_plays: int = 50) -> pd.DataFrame:
    """Per period of the `song_plays`: the share of plays per year you discovered the song in.

    The first year is that when regular listening began, and has everything from before it too: you may have known those
    songs already. Periods with fewer than `min_plays` plays are empty.
    """
    if regular_since(plays) is None:
        return pd.DataFrame()
    period = to_periods(plays["started"], freq)
    counts = plays.groupby([period, layer_of(plays)]).size().unstack(fill_value=0)
    total = counts.sum(axis=1)
    return every_period(counts.div(total, axis=0)[total >= min_plays], freq)


def layer_of(plays: pd.DataFrame) -> pd.Series:
    """The year each song was discovered in, as in `layers`."""
    regular = regular_since(plays)
    found: pd.Series = plays["discovered"].dt.year.rename("layer")
    return found if regular is None else found.where(found >= regular.year, regular.year)


def still_played(plays: pd.DataFrame, limit: int, months: int = STILL_MONTHS) -> tuple[dt.date, pd.DataFrame]:
    """The songs you played most in the last `months` months of these `song_plays`, up to `limit` per layer: `layer`,
    uri, `name`, `artist` and `plays` then. With the day those months began."""
    since = plays["started"].max().normalize() - pd.DateOffset(months=months)
    recent = plays.assign(layer=layer_of(plays))[plays["started"] >= since]
    songs = (
        recent.groupby("spotify_track_uri")
        .agg(layer=("layer", "first"), name=(TITLE, "first"), artist=(ARTIST, "first"), plays=("started", "size"))
        .sort_values("plays", ascending=False, kind="stable")
        .reset_index()
    )
    return since.date(), songs.groupby("layer").head(limit).reset_index(drop=True)


def release_ages(history: pd.DataFrame, freq: str = "QS", min_plays: int = 50) -> pd.DataFrame:
    """Per period: the share of plays per age of the song when you played it, of the plays whose release date is known,
    and `Known date`, the share of all plays that is.

    A song played before its release date (Spotify has some wrong) counts as under 1 year. Periods with fewer than
    `min_plays` plays with a known date are empty.
    """
    plays = song_plays(history)
    period = period_starts(plays, freq)
    known = plays["released"].notna()
    age = ages(plays)
    counts = age[known].groupby([period[known], age[known]]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=AGES, fill_value=0)
    total = counts.sum(axis=1)
    shares = counts.div(total, axis=0).assign(**{"Known date": known.groupby(period).mean().reindex(total.index)})
    return every_period(shares[total >= min_plays].rename_axis(columns=None), freq)


def ages(plays: pd.DataFrame) -> pd.Series:
    """How old the song was at each of these `song_plays`: one of `AGES`, or empty without a release date."""
    age = pd.Series(AGES[2], index=plays.index, dtype="object")
    for name, years in [(AGES[1], 10), (AGES[0], 1)]:
        age[plays["started"] < plays["released"] + pd.DateOffset(years=years)] = name
    return age.where(plays["released"].notna())


def release_decades(history: pd.DataFrame) -> pd.DataFrame:
    """Plays, hours and share of plays per decade the songs were released in; "Unknown" for those without a date."""
    return decades(song_plays(history))


def decades(plays: pd.DataFrame) -> pd.DataFrame:
    """`release_decades` of these `song_plays`."""
    year = plays["released"].dt.year
    decade = (year // 10 * 10).map(lambda y: "Unknown" if pd.isna(y) else f"{y:.0f}s").rename("decade")
    table = plays.groupby(decade).agg(plays=("ms_played", "size"), hours=("ms_played", "sum"))
    return table.assign(hours=table["hours"] / MS_PER_HOUR, share=table["plays"] / len(plays))


def song_plays(history: pd.DataFrame) -> pd.DataFrame:
    """Plays of at least 30 seconds, one URI per song, with `started` (UTC, without a time zone here), and the song's
    `discovered` and `released`."""
    merged = merge_releases(history)
    song = merged["spotify_track_uri"]
    played = played_uris(merged)
    released = cached_recordings()["release_date"].reindex(played).set_axis(merged.index)
    merged = merged.assign(
        started=merged["started"].dt.tz_localize(None), released=released.groupby(song).transform("min")
    )
    plays = counted(merged)
    return plays.assign(discovered=plays.groupby("spotify_track_uri")["started"].transform("min"))


@dataclass(frozen=True)
class Age:
    """How old a song was when you first played it."""

    days: int  # to sort by
    amount: int  # in `unit`; 0 is the day (or month, or year) it came out
    unit: AgeUnit
    about: bool  # only the year or month it came out is known
    reissue: bool  # by the date of a remaster, compilation or the like, so the song itself may be older


def first_ages(history: pd.DataFrame) -> dict[str, Age]:
    """Per song (URI): its age at the first play of at least 30 seconds, also in the first 12 months. Goes by the
    earliest release you played. Songs without a release date, or played before it, are left out."""
    merged = merge_releases(history)
    found = pd.DataFrame({"song": merged["spotify_track_uri"], "played": played_uris(merged)}).drop_duplicates()
    found = found.join(cached_recordings()[["release_date", "date_unit", "reissue"]], on="played")
    found = found.dropna(subset=["song", "release_date"]).assign(
        vague=lambda table: table["date_unit"] != "day", reissue=lambda table: table["reissue"].astype(bool)
    )
    found = found.sort_values(["release_date", "reissue", "vague"], kind="stable").drop_duplicates("song")
    first = first_plays(song_plays(merged))
    rows: list[Any] = list(found.itertuples())
    ages = {r.song: _age(first[r.song], r.release_date, r.date_unit, r.reissue) for r in rows if r.song in first.index}
    return {song: age for song, age in ages.items() if age is not None}


def _age(first: pd.Timestamp, released: pd.Timestamp, known: str, reissue: bool) -> Age | None:
    days = (first.normalize() - released).days
    if days < (-1 if known == "day" else 0):  # a day early is a matter of time zones
        return None
    days = max(days, 0)
    months = (first.year - released.year) * 12 + first.month - released.month
    if known == "year":
        return Age(days, first.year - released.year, "year", True, reissue)
    if known == "day":
        if days < 14:
            return Age(days, days, "day", False, reissue)
        if days < 61:
            return Age(days, days // 7, "week", False, reissue)
        months -= first.day < released.day
    if months < 24:
        return Age(days, months, "month", known == "month", reissue)
    return Age(days, months // 12, "year", known == "month", reissue)


def warmed_up(plays: pd.DataFrame) -> pd.Timestamp:
    """When 12 months of regular listening have passed; never if there was no regular listening."""
    regular = regular_since(plays)
    return pd.Timestamp.max if regular is None else regular + pd.DateOffset(months=WARM_UP_MONTHS)


def regular_since(plays: pd.DataFrame) -> pd.Timestamp | None:
    """When regular listening began: the start of the first month with 20 plays of at least 30 seconds, for every
    feature. None if there is no such month."""
    months = period_starts(counted(plays), "MS").value_counts()
    regular = months.index[months >= REGULAR_PLAYS]
    return regular.min() if len(regular) else None

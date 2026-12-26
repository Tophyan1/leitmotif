"""When plays really started, in the local time of the country they were played in."""

from functools import cache
from importlib import resources

import pandas as pd

UNKNOWN_COUNTRY = "ZZ"
MAX_OFFLINE = pd.Timedelta(days=31)  # Spotify wants to go online at least every 30 days
# Where the time zone database doesn't list the zone most people live in first.
MAIN_ZONES = {
    "AU": "Australia/Sydney",
    "BR": "America/Sao_Paulo",
    "CA": "America/Toronto",
    "RU": "Europe/Moscow",
    "UA": "Europe/Kyiv",
}


@cache
def country_zones() -> dict[str, tuple[str, bool]]:
    """Country code → its most common time zone, and whether the country has zones with different clocks."""
    listed: dict[str, list[str]] = {}
    for line in (resources.files("tzdata") / "zoneinfo" / "zone.tab").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            country, _, zone = line.split("\t")[:3]
            listed.setdefault(country, []).append(zone)
    winter_and_summer = pd.DatetimeIndex(["2026-01-01", "2026-07-01"], tz="UTC")

    def clocks(zone: str) -> tuple[pd.Timestamp, ...]:
        return tuple(winter_and_summer.tz_convert(zone).tz_localize(None))

    return {c: (MAIN_ZONES.get(c, zones[0]), len({clocks(z) for z in zones}) > 1) for c, zones in listed.items()}


def play_starts(history: pd.DataFrame) -> pd.Series:
    """When each play started (UTC).

    `ts` is when a play was logged: normally its end, but for offline plays it can be when the device came back
    online, up to weeks later. `offline_timestamp` holds the start (in seconds, or milliseconds), also for online
    plays in newer exports. Without a plausible one, the start is `ts` minus the time played.
    """
    seconds = history["offline_timestamp"].astype("Float64").astype("float")
    seconds = seconds.where(seconds < 1e11, seconds / 1000)
    logged = pd.to_datetime(seconds.round(), unit="s", utc=True)
    delay = history["ts"] - logged
    plausible = delay.between(-pd.Timedelta(hours=1), MAX_OFFLINE)
    estimate = history["ts"] - pd.to_timedelta(history["ms_played"], unit="ms")
    return logged.where(plausible, estimate).rename("started")


def local_times(history: pd.DataFrame) -> pd.DataFrame:
    """Per play: `started` (UTC), `country`, `zone` and `local`, the wall-clock time it started.

    The zone follows from `conn_country`, daylight saving included. Countries with several zones use their most
    common one (see `zones_used`). A play without a known country uses that of the nearest play in time.
    """
    times = pd.DataFrame({"started": play_starts(history), "country": history["conn_country"].astype("object")})
    known = times["country"].isin(country_zones().keys())
    if not known.any():
        raise ValueError("No play has a known country (conn_country)")
    if not known.all():
        missing = times.loc[~known, ["started"]].sort_values("started")
        nearest = pd.merge_asof(
            missing, times[known].sort_values("started"), on="started", direction="nearest"
        ).set_axis(missing.index)
        times.loc[nearest.index, "country"] = nearest["country"]
    times["zone"] = times["country"].map({country: zone for country, (zone, _) in country_zones().items()})
    local = [group.dt.tz_convert(zone).dt.tz_localize(None) for zone, group in times.groupby("zone")["started"]]
    times["local"] = pd.concat(local).reindex(times.index)
    return times


def zones_used(times: pd.DataFrame) -> pd.DataFrame:
    """Plays per country in `local_times`, with the zone used; `approximate` marks countries with several zones."""
    used = times.groupby(["country", "zone"]).size().rename("plays").reset_index()
    used["approximate"] = used["country"].map({country: several for country, (_, several) in country_zones().items()})
    return used.sort_values("plays", ascending=False, ignore_index=True)

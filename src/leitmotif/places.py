"""Stays outside your usual country, from the country each play came from.

The export's country is that of the connection, so while you are away some plays can still say you are at home (a
foreign SIM card does that), and single plays can come from anywhere (a VPN). So plays from home don't end a stay, and
a few plays don't make one.
"""

import pandas as pd

GAP_DAYS = 21  # without any play from there: longer means you were back in between
MIN_PLAYS = 10


def home_country(countries: pd.Series) -> str:
    """The country with most plays."""
    return str(countries.value_counts().index[0])


def stays(times: pd.DataFrame, gap_days: int = GAP_DAYS, min_plays: int = MIN_PLAYS) -> pd.DataFrame:
    """Every stay outside the usual country in time order, from `localtime.local_times`: its `countries`, most played in
    first, and the UTC days of the `first` and `last` play from there. Visits that overlap are one stay: a trip on which
    you crossed a border and came back."""
    away = times[times["country"] != home_country(times["country"])].sort_values("started", kind="stable")
    apart = away["started"].groupby(away["country"]).diff() > pd.Timedelta(days=gap_days)
    visits = (
        away.assign(visit=apart.groupby(away["country"]).cumsum())
        .groupby(["country", "visit"])["started"]
        .agg(["min", "max", "size"])
        .reset_index()
    )
    visits = visits[visits["size"] >= min_plays].sort_values("min", kind="stable")
    visits["stay"] = (visits["min"] > visits["max"].cummax().shift()).cumsum()
    countries = visits.groupby(["stay", "country"], sort=False, as_index=False).agg(
        {"min": "min", "max": "max", "size": "sum"}
    )  # one you came back to during the stay counts once
    found = countries.sort_values("size", ascending=False, kind="stable").groupby("stay")
    return pd.DataFrame(
        {
            "countries": found["country"].agg(list),
            "first": found["min"].min().dt.tz_localize(None).dt.normalize(),
            "last": found["max"].max().dt.tz_localize(None).dt.normalize(),
        }
    ).reset_index(drop=True)

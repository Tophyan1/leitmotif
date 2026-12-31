import pandas as pd
import pytest

from leitmotif.charts import heatmap, share_lines, stacked_shares
from leitmotif.export import read_history_files
from leitmotif.grouping import to_periods
from leitmotif.localtime import country_zones, local_times, zones_used
from leitmotif.patterns import device_shares, plays_by_hour, skip_shares, start_shares

from .conftest import play


@pytest.fixture
def load(tmp_path):
    def _load(*records):
        pd.Series(records).to_json(tmp_path / "h.json", orient="values")
        return read_history_files([tmp_path / "h.json"])

    return _load


def at(ts, country="AT", **fields):
    return play(ts, "a", ms=0) | {"conn_country": country} | fields


def test_local_time_follows_country_and_daylight_saving(load):
    times = local_times(
        load(at("2024-01-01T23:30:00Z"), at("2024-07-01T12:00:00Z"), at("2024-07-02T12:00:00Z", country="CA"))
    )
    assert times["local"].astype(str).tolist() == ["2024-01-02 00:30:00", "2024-07-01 14:00:00", "2024-07-02 08:00:00"]


def test_unknown_country_uses_the_nearest_play(load):
    times = local_times(
        load(
            at("2024-01-01T10:00:00Z", country="GR"),
            at("2024-01-01T11:00:00Z", country="ZZ"),
            at("2024-01-02T09:00:00Z", country=None),
            at("2024-01-02T10:00:00Z", country="AT"),
        )
    )
    assert times["country"].tolist() == ["GR", "GR", "AT", "AT"]


def test_zones_used_marks_countries_with_several_zones(load):
    history = load(at("2024-01-01T10:00:00Z"), at("2024-01-02T10:00:00Z"), at("2024-01-03T10:00:00Z", country="US"))
    used = zones_used(local_times(history))
    assert used[["country", "plays", "approximate"]].values.tolist() == [["AT", 2, False], ["US", 1, True]]
    assert country_zones()["DE"] == ("Europe/Berlin", False)  # two zones, same clocks


def test_the_start_of_a_play_uses_the_offline_timestamp_when_plausible(load):
    start = int(pd.Timestamp("2024-01-01T08:00:00Z").timestamp())
    history = load(
        at("2024-01-10T10:00:00Z", offline_timestamp=start),  # synced nine days later
        at("2024-01-10T10:00:01Z", offline_timestamp=start * 1000),
        at("2024-01-10T10:00:02Z", offline_timestamp=0, ms_played=2_000),
        at("2024-01-10T10:00:10Z", ms_played=10_000),
    )
    starts = history["started"].dt.strftime("%m-%d %H:%M:%S").tolist()
    assert starts == ["01-01 08:00:00"] * 2 + ["01-10 10:00:00"] * 2


def test_plays_by_hour(load):
    history = load(at("2024-01-01T23:30:00Z"), at("2024-01-02T23:10:00Z", ms_played=0), at("2025-01-01T10:00:00Z"))
    table = plays_by_hour(history)
    assert table.shape == (7, 24) and table.loc["Tuesday", 0] == 1 and table.loc["Wednesday", 0] == 1
    by_year = plays_by_hour(history, rows="year")
    assert by_year.loc[2024, 0] == 2 and by_year.loc[2025, 11] == 1
    with pytest.raises(ValueError, match="by must be"):
        plays_by_hour(history, by="popularity")


def test_device_shares(load):
    platforms = ["android", "iOS 17.1 (iPhone12,1)", "Windows 10 (10.0.17134; x64)", "OS X 10.15 [x86 8]"]
    platforms += [
        "web_player windows 10;chrome 72;desktop",
        "Partner google cast_tv;Chromecast",
        "Partner android_tv x",
    ]
    platforms += [None]
    history = load(*(at("2024-01-01T10:00:00Z", platform=p) for p in platforms))
    shares = device_shares(history, min_plays=1).iloc[0]
    assert (shares * 8).to_dict() == {"Phone or tablet": 2, "Computer": 3, "Speaker, TV or car": 2, "Other": 1}


def test_start_shares_and_thin_periods(load):
    history = load(
        at("2024-01-01T10:00:00Z", shuffle=True),  # picked, although shuffle is on
        at("2024-01-01T11:00:00Z", shuffle=True, reason_start="fwdbtn"),
        at("2024-01-01T12:00:00Z", reason_start="trackdone"),
        at("2024-01-01T13:00:00Z", reason_start="trackdone", shuffle=None),
        at("2024-05-01T10:00:00Z"),
        *(at("2024-08-01T10:00:00Z") for _ in range(2)),
    )
    shares = start_shares(history, min_plays=2)
    assert shares.index.strftime("%Y-%m").tolist() == ["2024-01", "2024-04", "2024-07"]
    assert shares.iloc[0].to_dict() == {"Shuffle": 0.25, "Next in order": 0.5, "Picked": 0.25}
    assert shares.iloc[1].isna().all() and shares.iloc[2]["Picked"] == 1


def test_skip_shares(load):
    history = load(
        at("2024-01-01T10:00:00Z", shuffle=True, reason_end="fwdbtn"),
        at("2024-01-01T11:00:00Z", shuffle=True),
        at("2024-01-01T12:00:00Z"),
        at("2024-01-01T13:00:00Z"),
    )
    assert skip_shares(history, min_plays=2).iloc[0].tolist() == [0.25, 0.5, 0.0]


def test_charts_draw_every_value(load):
    history = load(at("2024-01-01T10:00:00Z", reason_end="fwdbtn"), at("2024-08-01T10:00:00Z", platform="<x>"))
    assert heatmap(plays_by_hour(history)).count("<title>") == 7 * 24
    shares = stacked_shares(device_shares(history, min_plays=1))
    assert shares.count("<title>") == 2 and "2024, Jan–Mar" in shares
    assert share_lines(skip_shares(history, min_plays=1)).count("<title>") == 4  # nothing was played on shuffle
    assert all("Not enough listening" in chart(pd.DataFrame()) for chart in (heatmap, stacked_shares, share_lines))


@pytest.mark.parametrize("chart", [share_lines, stacked_shares])
def test_share_charts_explain_too_little_data(load, chart):
    assert "Not enough listening" in chart(skip_shares(load(at("2024-01-01T10:00:00Z"))))


@pytest.mark.parametrize(
    ("freq", "starts"),
    [
        ("MS", ["2024-03-01", "2024-03-01", "2024-04-01", "2023-12-01"]),
        ("QS", ["2024-01-01", "2024-01-01", "2024-04-01", "2023-10-01"]),
        ("YS", ["2024-01-01", "2024-01-01", "2024-01-01", "2023-01-01"]),
    ],
)
def test_periods_start_on_their_first_day(freq, starts):
    times = ["2024-03-31T08:00Z", "2024-03-31T23:59Z", "2024-04-01T00:00Z", "2023-12-31T23:59Z"]
    started = pd.Series(pd.to_datetime(times), index=[7, 3, 5, 1])
    periods = to_periods(started, freq)
    assert periods.index.tolist() == [7, 3, 5, 1]
    assert periods.dt.strftime("%Y-%m-%d").tolist() == starts
    assert to_periods(started[:0], freq).dtype == periods.dtype

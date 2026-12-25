import xml.etree.ElementTree as ET

import pandas as pd
import pytest

from leitmotif.export import song_titles
from leitmotif.obsessions import biggest_per_period, obsessions
from leitmotif.playlists import Era
from leitmotif.scoring import best_windows
from leitmotif.timeline import obsession_timeline

from .conftest import play
from .test_rediscover import history_from, names, plays


@pytest.fixture
def history(tmp_path):
    binge = [play(f"2024-03-{day:02}T{hour:02}:00:00Z", "binge", artist="X") for day in (4, 5) for hour in range(5)]
    records = [*binge, *plays("binge", 1, 3, artist="X"), *plays("daily", 5, 9), *plays("rare", 6, 4)]
    return history_from(tmp_path, records)


def test_finds_the_best_week_and_when(history):
    found = obsessions(history)
    assert names(found) == ["binge", "daily"]  # "rare" is below 7 plays in a week
    assert found["burst"].tolist() == [10.0, 7.0]
    assert found["streams"].tolist() == [10, 7]
    assert found["start"].dt.strftime("%Y-%m-%d").tolist() == ["2024-03-04", "2024-05-01"]
    assert found["end"].dt.strftime("%Y-%m-%d").tolist() == ["2024-03-10", "2024-05-07"]
    assert found["share"].tolist() == pytest.approx([1.0, 1.0])


def test_share_counts_the_other_songs(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 7), *plays("b", 1, 7), *plays("b", 2, 1)])
    assert obsessions(history)["share"].tolist() == pytest.approx([0.5, 0.5])


def test_weights_period_and_limit(history):
    assert names(obsessions(history, history["ms_played"] * 0 + 0.8)) == ["binge"]
    found = obsessions(history, start="2024-01-01", end="2024-02-01", min_burst=1)
    assert found["burst"].tolist() == [3.0]
    assert names(obsessions(history, min_burst=0, limit=1)) == ["binge"]
    assert obsessions(history, min_burst=99).empty


def test_biggest_per_period(history):
    found = obsessions(history, min_burst=0)
    assert names(biggest_per_period(found, "M")) == ["binge", "daily", "rare"]
    assert names(biggest_per_period(found, "Y", n=2)) == ["binge", "daily"]


def test_best_windows_keeps_the_earliest_of_equal_windows(history):
    music = history.assign(weight=0.1)
    best = best_windows(music[music["spotify_track_uri"] == "spotify:track:daily"])
    assert best["start"].tolist() == [pd.Timestamp("2024-05-01", tz="UTC")]
    assert best["burst"].tolist() == pytest.approx([0.7])


def test_timeline_is_valid_svg_with_every_song_and_era(tmp_path):
    records = [r | {"master_metadata_track_name": "Rock & <Roll>"} for r in plays("a", 1, 7)]
    found = obsessions(history_from(tmp_path, [*records, *plays("b", 5, 8)]))
    eras = [Era("Era 01 · One & only", "2024-01-01", "2024-04-01"), Era("Gap", "2024-04-01", "2024-05-01", "quiet")]
    svg = ET.fromstring(obsession_timeline(found, eras))
    titles = [t.text for t in svg.iter("{http://www.w3.org/2000/svg}title")]
    assert len(titles) == 3  # one era, two songs
    assert any(t.startswith("Rock & <Roll>") for t in titles)
    with pytest.raises(ValueError):
        obsession_timeline(found.iloc[:0])


@pytest.mark.parametrize(
    ("title", "song"),
    [
        ("Tick Tick Tick - Someone Remix", "tick tick tick"),
        ("I Will Call You up (feat. Someone) - Radio Edit", "i will call you up"),
        ("Daydreamed - Extended Mix", "daydreamed"),
        ("Cloud Power - Re-mastered", "cloud power"),
        ("Song (Sped Up)", "song"),
        ("Party at my place 2", "party at my place 2"),
        ("Olive - Deliverance", "olive - deliverance"),  # "live" only as a whole word
        ("Tick Tick Tick / Tock Tock (Battle Mashup)", "tick tick tick / tock tock (battle mashup)"),
        ("(Radio Edit)", "(radio edit)"),
    ],
)
def test_song_titles_drop_version_suffixes(title, song):
    assert song_titles(pd.Series([title], dtype="string")).tolist() == [song]


def test_versions_and_longer_windows(tmp_path):
    def named(track, title, month, count, artist="K"):
        return [r | {"master_metadata_track_name": title} for r in plays(track, month, count, artist=artist)]

    records = [*named("a", "Cha", 1, 9), *named("b", "Cha - X Remix", 2, 6), *named("c", "Cha", 1, 7, artist="Other")]
    history = history_from(tmp_path, records)
    assert obsessions(history, days=90)["end"].max() == pd.Timestamp("2024-02-06", tz="UTC")  # the last play
    assert obsessions(history, days=60, min_burst=0)["burst"].tolist() == [9.0, 7.0, 6.0]
    found = obsessions(history, days=60, versions=True)
    assert (names(found), found["burst"].tolist(), found["name"].tolist()) == (["a", "c"], [15.0, 7.0], ["Cha", "Cha"])

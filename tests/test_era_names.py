import pytest

from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.era_names import MAX_DESCRIPTION, is_automatic, name_eras
from leitmotif.songs import short_title

from .conftest import era, history_from, play, plays, taste_history

SPRING, SUMMER = (
    era("2024-03 to 2024-05", "2024-03-01", "2024-06-01"),
    era("2024-06 to 2024-08", "2024-06-01", "2024-09-01"),
)


def many(month, artists, count=10, year=2024):
    """`count` plays of one song of each artist."""
    return [record for name in artists for record in plays(f"{name}{month}", month, count, name, year)]


def named(tmp_path, records, eras, genres=None):
    return [era.name for era in name_eras(history_from(tmp_path, records), eras, genres)]


def test_detected_eras_have_automatic_names(tmp_path):
    found = coherent_eras(
        weekly_profiles(taste_history(tmp_path), by="artist"), min_weeks=4, smooth_weeks=1, min_plays=1
    )
    assert found
    assert all(is_automatic(one.name) for one in found)
    assert not is_automatic("Winter songs")


def test_an_era_is_named_after_the_artist_and_season_that_stood_out(tmp_path):
    records = many(4, ["Always", "A"]) + many(7, ["Always", "B"])
    assert named(tmp_path, records, [SPRING, SUMMER]) == ["A Spring", "B Summer"]


def mix(month, shares):
    """A hundred plays of 200 seconds in a month, as many of each artist as `shares` says."""
    assert sum(shares.values()) == 100
    artists = [name for name, count in shares.items() for _ in range(count)]
    return [
        play(f"2024-{month:02}-{1 + n % 28:02}T{n // 28:02}:{n % 28:02}:00Z", f"{name}{month}", artist=name)
        for n, name in enumerate(artists)
    ]


@pytest.mark.parametrize(
    ("spring", "summer", "name"),
    [
        # Share × log2((share + 0.005) / (usual + 0.005)), for Big and for Small:
        # 0.5 × log2(0.505 / 0.185) = 0.72 and 0.3 × log2(0.305 / 0.005) = 1.78
        ({"Big": 50, "Small": 30, "x": 10, "y": 10}, {"Big": 18, "Else": 82}, "Small"),
        # 0.6 × log2(0.605 / 0.105) = 1.52 and 0.13 × log2(0.135 / 0.005) = 0.62
        ({"Big": 60, "Small": 13, "x": 10, "y": 10, "z": 7}, {"Big": 10, "Else": 90}, "Big"),
        # Big scores 0.8 × log2(0.805 / 0.405) = 0.79, but is only twice its usual share. Small has 0.62
        ({"Big": 80, "Small": 13, "x": 7}, {"Big": 40, "Else": 60}, "Small"),
        # 2.5 times the usual share is enough: 0.5 × log2(0.505 / 0.205) = 0.65, again with 0.62 for Small
        ({"Big": 50, "Small": 13, "x": 10, "y": 10, "z": 9, "q": 8}, {"Big": 20, "Else": 80}, "Big"),
        # Big scores 0.9 × log2(0.905 / 0.455) = 0.89 and Small 0.1 × 4.39 = 0.44, but both are ruled out: Big is played
        # as much at other times, and Small is under 12 %. Then the one that stood out most counts after all
        ({"Big": 90, "Small": 10}, {"Big": 45, "Else": 55}, "Big"),
        # 12 % is enough: 0.12 × log2(0.125 / 0.005) = 0.56. Big scores 0.86 × log2(0.865 / 0.505) = 0.67, not by far
        ({"Big": 86, "Small": 12, "x": 2}, {"Big": 50, "Else": 50}, "Small"),
    ],
)
def test_a_large_usual_artist_against_a_small_unusual_one(tmp_path, spring, summer, name):
    assert named(tmp_path, mix(4, spring) + mix(7, summer), [SPRING, SUMMER])[0] == f"{name} Spring"


def test_the_usual_share_is_the_average_of_the_other_eras(tmp_path):
    """Big has 50 % against 36 and 0, so 18 on average: 0.72 as above. Small scores 0.3 × log2(0.305 / 0.105) = 0.46.
    Against the most of the others, Big would be at 0.23 and not stand out by far, and Small would win."""
    autumn = era("2024-09 to 2024-11", "2024-09-01", "2024-12-01")
    spring, summer = {"Big": 50, "Small": 30, "x": 10, "y": 10}, {"Big": 36, "Small": 10, "Else": 54}
    records = mix(4, spring) + mix(7, summer) + mix(10, {"Small": 10, "Other": 90})
    assert named(tmp_path, records, [SPRING, SUMMER, autumn])[0] == "Big Spring"


@pytest.mark.parametrize(("share", "said"), [(9, False), (10, True)])
def test_a_genre_is_unusual_from_a_tenth_of_the_time(tmp_path, share, said):
    records = mix(4, {"Jay": share, "Always": 100 - share}) + mix(7, {"Always": 100})
    first, _ = name_eras(history_from(tmp_path, records), [SPRING, SUMMER], {"Jay": ["jazz"], "Always": ["pop"]})
    assert ("More jazz than usual." in first.description) == said


def test_no_two_eras_are_named_after_the_same_artist(tmp_path):
    autumn = era("2024-09 to 2024-11", "2024-09-01", "2024-12-01")
    records = many(4, ["A", "C"], 20) + many(7, ["A", "B"], 20) + many(10, ["D"], 20)
    names = named(tmp_path, records, [SPRING, SUMMER, autumn])
    assert len({name.rsplit(" ", 1)[0] for name in names}) == 3


def test_a_genre_of_many_artists_stands_out_when_no_artist_does(tmp_path):
    small = [f"S{n}" for n in range(10)]  # 10 % each, so none is large enough
    records = many(4, small) + many(7, ["B"], 20)
    assert named(tmp_path, records, [SPRING, SUMMER], {name: ["uk dance"] for name in small}) == [
        "UK Dance Spring",
        "B Summer",
    ]
    assert named(tmp_path / "2", records, [SPRING, SUMMER])[0].startswith("S")  # genres aren't known


def test_a_genre_of_one_artist_is_no_genre(tmp_path):
    small = [f"S{n}" for n in range(10)]
    records = many(4, small) + many(7, ["B"], 20)
    assert named(tmp_path, records, [SPRING, SUMMER], {"S3": ["polka"]})[0] != "Polka Spring"


def test_the_season_is_the_one_with_most_listening(tmp_path):
    long = era("2023-11 to 2024-04", "2023-11-01", "2024-05-01")
    records = many(12, ["A"], 20, 2023) + many(1, ["A"], 20) + many(4, ["A"], 28)
    assert named(tmp_path, records, [long]) == ["A Winter"]


def test_long_eras_are_years(tmp_path):
    assert named(tmp_path, many(4, ["A"]), [era("2024-01 to 2024-12", "2024-01-01", "2024-12-31")]) == ["A Year"]


def test_what_was_written_by_hand_stays(tmp_path):
    mine = era("My spring", "2024-03-01", "2024-06-01", description="Rain")
    half = era("My summer", "2024-06-01", "2024-09-01")
    gap = era("quiet 2024-09 to 2024-10", "2024-09-01", "2024-11-01", kind="quiet")
    empty = era("2025-01 to 2025-03", "2025-01-01", "2025-04-01")
    history = history_from(tmp_path, many(4, ["A"]) + many(7, ["B"]) + many(9, ["C"]))
    kept, described, *others = name_eras(history, [mine, half, gap, empty])
    assert kept == mine
    assert described.name == "My summer"
    assert described.description == "Mostly B (100% of your listening). Defined by Song B7."
    assert others == [gap, empty]


def test_the_description(tmp_path):
    records = many(4, ["A"], 20) + many(4, ["C", "D"], 5) + many(7, ["B"], 20)
    first, _ = name_eras(history_from(tmp_path, records), [SPRING, SUMMER], {"A": ["polka"], "B": ["jazz"]})
    assert first.description == (
        "Mostly A (67% of your listening), then C and D. More polka than usual. "
        "Defined by Song A4, Song C4 and Song D4."
    )


def test_a_single_era_has_no_usual_genre(tmp_path):
    only = name_eras(history_from(tmp_path, many(4, ["A"])), [SPRING], {"A": ["polka"]})[0]
    assert "usual" not in only.description


def test_a_description_fits_in_a_playlist(tmp_path):
    records = [
        play(f"2024-04-{d:02}T10:00:00Z", f"{n}" + "x" * 120, artist=f"Artist {n}")
        for n in range(3)
        for d in range(1, 9)
    ]
    described = name_eras(history_from(tmp_path, records), [SPRING])[0].description
    assert described.startswith("Mostly Artist")
    assert len(described) <= MAX_DESCRIPTION


def test_nothing_to_name(tmp_path):
    history = history_from(tmp_path, [play("2024-04-01T10:00:00Z", episode="e")])
    assert name_eras(history, [SPRING]) == [SPRING]
    assert name_eras(history, []) == []


@pytest.mark.parametrize(
    "title, short",
    [
        ("Walking Low - Dj Someone Speed Remix", "Walking Low"),
        ("Moving Along (feat. Some One) - Radio Edit", "Moving Along"),
        ("Friday Night\u202c\u202c", "Friday Night"),
        ("Daylight (Techno)", "Daylight (Techno)"),
        ("(Live)", "(Live)"),
    ],
)
def test_short_titles(title, short):
    assert short_title(title) == short

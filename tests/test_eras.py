import pandas as pd
import pytest

from leitmotif.eras import Era, load_eras, music_eras_only, periods_between, save_eras
from leitmotif.files import UnreadableFile, reading
from leitmotif.paths import REPO_ROOT

from .conftest import era, history_from, play


def test_load_eras_accepts_dates_strings_and_comments(tmp_path):
    path = tmp_path / "eras.toml"
    path.write_text(
        """
[[era]]
name = "x"  # a comment on the name
start = 2024-01-01
end = "2024-02-01"  # a comment on the end date
""",
        encoding="utf-8",
    )
    assert load_eras(path) == [era("x", "2024-01-01", "2024-02-01")]


def test_example_eras_file_is_valid():
    assert load_eras(REPO_ROOT / "eras.example.toml")


def test_era_kind_is_validated():
    with pytest.raises(ValueError, match="Era kind must be"):
        era("x", "2024-01-01", "2024-02-01", kind="party")


@pytest.mark.parametrize("start, end", [("2024-02-01", "2024-01-01"), ("2024-01-01", "2024-01-01")])
def test_era_must_end_after_it_starts(start, end):
    with pytest.raises(ValueError, match="must end after"):
        era("x", start, end)


def test_era_dates_must_be_dates():
    with pytest.raises(TypeError):
        Era("x", "2024-01-01", "2024-02-01")
    with pytest.raises(TypeError):
        Era("x", pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01"))


def test_load_eras_rejects_an_impossible_date(tmp_path):
    path = tmp_path / "eras.toml"
    path.write_text('[[era]]\nname = "x"\nstart = "2024-13-45"\nend = "2024-02-01"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="month must be"):
        load_eras(path)


def test_save_and_load_eras_keep_kind(tmp_path):
    eras = [era("a", "2024-01-01", "2024-02-01"), era("gap", "2024-02-01", "2024-03-01", kind="transition")]
    save_eras(eras, tmp_path / "eras.toml", header="test")
    assert load_eras(tmp_path / "eras.toml") == eras
    assert music_eras_only(eras) == eras[:1]


def daily(month, plays_a_day, track="a", days=28):
    return [
        play(f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z", track)
        for day in range(1, days + 1)
        for hour in range(plays_a_day)
    ]


def test_periods_between_eras(tmp_path):
    history = history_from(tmp_path, [*daily(1, 4), *daily(2, 4), *daily(3, 1), *daily(4, 4)])
    eras = [era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-03-01", "2024-03-02")]
    assert [(p.kind, str(p.start), str(p.end)) for p in periods_between(history, eras)] == [
        ("transition", "2024-02-01", "2024-03-01"),
        ("quiet", "2024-03-02", "2024-04-29"),
    ]
    eras = [era("One", "2024-01-01", "2024-03-01"), era("Two", "2024-04-01", "2025-01-01")]
    assert [p.kind for p in periods_between(history, eras)] == ["quiet"]


def test_periods_between_skips_short_empty_and_overlapped_ones(tmp_path):
    history = history_from(tmp_path, [*daily(1, 4), *daily(4, 4)])
    short = [era("One", "2024-01-01", "2024-01-15"), era("Two", "2024-01-22", "2024-05-01")]
    assert periods_between(history, short) == []
    empty = [era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-04-01", "2024-05-01")]
    assert periods_between(history, empty) == []
    nested = [era("Long", "2024-01-01", "2024-05-01"), era("Inside", "2024-01-05", "2024-01-10")]
    assert periods_between(history, nested) == []


def test_nothing_is_between_eras_without_music(tmp_path):
    podcast = [play("2024-01-01T10:00:00Z", episode="e")]
    assert periods_between(history_from(tmp_path, podcast), []) == []


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("[[era]\n", "at line 1"),
        ("[[era]]\nname = 'x'\nstart = 2024-01-01\n", "'end' is missing"),
        ("[[era]]\nname = 'x'\nstart = 'soon'\nend = 2024-02-01\n", "soon"),
        ("era = 5\n", "not iterable"),
        ("", "'era' is missing"),
    ],
)
def test_what_is_wrong_with_a_file_is_said(tmp_path, text, why):
    path = tmp_path / "eras.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(UnreadableFile, match=rf"^eras\.toml can't be read: .*{why}.*Correct it in "):
        load_eras(path)


def test_a_file_in_use_and_a_missing_one(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_eras(tmp_path / "eras.toml")
    with pytest.raises(UnreadableFile, match=r"can't be opened\. Close any program"), reading(tmp_path / "eras.toml"):
        raise PermissionError

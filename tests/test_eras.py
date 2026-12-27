import pandas as pd
import pytest

from leitmotif.eras import Era, load_eras, music_eras_only, save_eras
from leitmotif.paths import REPO_ROOT

from .conftest import era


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
    with pytest.raises(ValueError):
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
    with pytest.raises(ValueError):
        load_eras(path)


def test_save_and_load_eras_keep_kind(tmp_path):
    eras = [era("a", "2024-01-01", "2024-02-01"), era("gap", "2024-02-01", "2024-03-01", kind="transition")]
    save_eras(eras, tmp_path / "eras.toml", header="test")
    assert load_eras(tmp_path / "eras.toml") == eras
    assert music_eras_only(eras) == eras[:1]

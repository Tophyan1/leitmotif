import pytest

from leitmotif.eras import Era, load_eras, music_eras_only, save_eras
from leitmotif.paths import REPO_ROOT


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
    assert load_eras(path) == [Era("x", "2024-01-01", "2024-02-01")]


def test_example_eras_file_is_valid():
    assert load_eras(REPO_ROOT / "eras.example.toml")


def test_era_kind_is_validated():
    with pytest.raises(ValueError):
        Era("x", "2024-01-01", "2024-02-01", kind="party")


def test_save_and_load_eras_keep_kind(tmp_path):
    eras = [Era("a", "2024-01-01", "2024-02-01"), Era("gap", "2024-02-01", "2024-03-01", kind="transition")]
    save_eras(eras, tmp_path / "eras.toml", header="test")
    assert load_eras(tmp_path / "eras.toml") == eras
    assert music_eras_only(eras) == eras[:1]

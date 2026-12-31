import pandas as pd
import pytest

from leitmotif.detection.abtest import ABTest, _render, describe_eras, describe_ranking

from .conftest import era, play, write_export


def test_pairs_are_stored_with_random_sides(tmp_path):
    ab = ABTest("x", ab_dir=tmp_path, seed=1)
    sides = set()
    for i in range(10):
        ab.add_pair(f"era {i}", {"old": ["a"], "new": ["b"]})
    for t in ab.trials():
        assert {t["A"], t["B"]} == {"old", "new"}
        assert t[f"items_{'A' if t['A'] == 'old' else 'B'}"] == ["a"]
        sides.add(t["A"])
    assert sides == {"old", "new"}  # both orders occur
    assert len(ab.pending()) == 10


def test_results_hidden_until_all_answered(tmp_path):
    ab = ABTest("x", ab_dir=tmp_path, seed=0)
    first = ab.add_pair("one", {"old": ["a"], "new": ["b"]})
    second = ab.add_pair("two", {"old": ["a"], "new": ["b"]})
    new_side = next(t for t in ab.trials() if t["id"] == first)
    ab.answer(first, "A" if new_side["A"] == "new" else "B")
    with pytest.raises(RuntimeError):
        ab.results()
    assert ab.results(reveal_partial=True).loc["new", "win"] == 1

    ab.answer(second, "same")
    results = ABTest("x", ab_dir=tmp_path).results()  # reloads from disk
    assert results.loc["new"].tolist() == [1, 1, 0]
    assert results.loc["old"].tolist() == [0, 1, 1]


def test_answer_validation(tmp_path):
    ab = ABTest("x", ab_dir=tmp_path)
    trial = ab.add_pair("one", {"a": [], "b": []})
    with pytest.raises(ValueError, match="Answer must be"):
        ab.answer(trial, "maybe")
    with pytest.raises(KeyError):
        ab.answer("nope", "A")
    with pytest.raises(ValueError, match="exactly two variants"):
        ab.add_pair("three", {"a": [], "b": [], "c": []})


def test_describe_ranking_hides_scores_and_render_escapes():
    ranking = pd.DataFrame({"name": ["Song <1>"], "artist": ["X & Y"], "score": [3.2]})
    lines = describe_ranking(ranking)
    assert lines == ["Song <1> (X & Y)"]
    html = _render({"context": "c", "question": "q", "items_A": lines, "items_B": []}, 1, 1)
    assert "Song &lt;1&gt; (X &amp; Y)" in html and "3.2" not in html


def test_described_eras_name_defining_tracks_not_the_most_played(tmp_path):
    from leitmotif.export import load_history

    # "ever" is played most in March, but as much in every other month; "era" only in March
    records = [play(f"2024-{m:02d}-{d:02d}T10:00:00Z", "ever") for m in range(1, 13) for d in range(1, 21)]
    records += [play(f"2024-03-{d:02d}T12:00:00Z", "era") for d in range(1, 16)]
    history = load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))
    lines = describe_eras(history, [era("March", "2024-03-01", "2024-04-01")], tracks=4)
    assert lines[0].endswith("| Song era; Song ever")
    others = [
        play(f"2024-03-{d:02d}T{h}:00:00Z", t) for t, h in (("x", 13), ("y", 14), ("z", 15)) for d in range(1, 16)
    ]
    history = load_history(write_export(tmp_path / "more", {"Streaming_History_Audio_0.json": records + others}))
    lines = describe_eras(history, [era("March", "2024-03-01", "2024-04-01")], tracks=4)
    assert "Song ever" not in lines[0]

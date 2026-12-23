import pandas as pd
import pytest

from leitmotif.abtest import ABTest, _render, describe_ranking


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
    with pytest.raises(ValueError):
        ab.answer(trial, "maybe")
    with pytest.raises(KeyError):
        ab.answer("nope", "A")
    with pytest.raises(ValueError):
        ab.add_pair("three", {"a": [], "b": [], "c": []})


def test_describe_ranking_hides_scores_and_render_escapes():
    ranking = pd.DataFrame({"name": ["Song <1>"], "artist": ["X & Y"], "score": [3.2]})
    lines = describe_ranking(ranking)
    assert lines == ["Song <1> (X & Y)"]
    html = _render({"context": "c", "question": "q", "items_A": lines, "items_B": []}, 1, 1)
    assert "Song &lt;1&gt; (X &amp; Y)" in html and "3.2" not in html

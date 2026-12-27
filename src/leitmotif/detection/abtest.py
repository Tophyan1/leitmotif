"""Blind A/B judging: show two variants side by side as A and B in random order, record which one reads better.

Trials and answers are kept in `data/ab/<experiment>.jsonl`, one JSON object per line, including which variant was
shown on which side. Results (`ABTest.results`) stay hidden until every trial is answered, so earlier answers
can't sway later ones.

Typical use: `ab = ABTest("era-detection")`, `ab.add_pair(context, {"run1": items1, "run2": items2})` for each
comparison, then `ab.judge()` in a notebook.
"""

import datetime as dt
import json
import random
import uuid
from pathlib import Path
from typing import Any, Literal, TypedDict, get_args

import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era, music_eras_only
from leitmotif.export import filter_by_date
from leitmotif.paths import DATA_DIR
from leitmotif.songs import merge_releases
from leitmotif.stats import plays, top_artists

AB_DIR = DATA_DIR / "ab"
Side = Literal["A", "B"]
Answer = Literal["A", "B", "same"]
ANSWERS: tuple[Answer, ...] = get_args(Answer)
SIDES: tuple[tuple[Side, Side], ...] = (("A", "B"), ("B", "A"))  # each side with the other


class Trial(TypedDict):
    """One comparison: which variant is `A` and which `B`, what was shown for each, and the answer (None: pending)."""

    id: str
    context: str
    question: str
    A: str
    B: str
    items_A: list[str]
    items_B: list[str]
    answer: Answer | None
    answered_at: str | None


class ABTest:
    """One experiment's trials and answers, stored in `<ab_dir>/<experiment>.jsonl`."""

    def __init__(self, experiment: str, ab_dir: Path = AB_DIR, seed: int | None = None) -> None:
        self.experiment = experiment
        self.path = ab_dir / f"{experiment}.jsonl"
        self._random = random.Random(seed)

    def trials(self) -> list[Trial]:
        """All trials, in the order they were added."""
        if not self.path.exists():
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def add_pair(self, context: str, variants: dict[str, list[str]], question: str = "Which reads better?") -> str:
        """Add one comparison of two variants (name -> lines to show). Sides are assigned at random."""
        if len(variants) != 2:
            raise ValueError("A trial compares exactly two variants")
        names = list(variants)
        self._random.shuffle(names)
        trial: Trial = {
            "id": uuid.uuid4().hex[:8],
            "context": context,
            "question": question,
            "A": names[0],
            "B": names[1],
            "items_A": variants[names[0]],
            "items_B": variants[names[1]],
            "answer": None,
            "answered_at": None,
        }
        self._write([*self.trials(), trial])
        return trial["id"]

    def pending(self) -> list[Trial]:
        """Trials not answered yet."""
        return [t for t in self.trials() if t["answer"] is None]

    def answer(self, trial_id: str, choice: Answer) -> None:
        """Record "A", "B" or "same" for a trial."""
        if choice not in ANSWERS:
            raise ValueError(f"Answer must be one of {ANSWERS}")
        trials = self.trials()
        for t in trials:
            if t["id"] == trial_id:
                t["answer"] = choice
                t["answered_at"] = dt.datetime.now().replace(microsecond=0).isoformat()
                break
        else:
            raise KeyError(f"No trial {trial_id!r} in {self.experiment}")
        self._write(trials)

    def results(self, reveal_partial: bool = False) -> pd.DataFrame:
        """Wins, losses and ties per variant. Refuses while trials are pending, unless `reveal_partial`."""
        trials = self.trials()
        if not reveal_partial and any(t["answer"] is None for t in trials):
            raise RuntimeError(f"{len(self.pending())} trials still unanswered; results stay hidden until then")
        rows = []
        for t in trials:
            if t["answer"] is None:
                continue
            for side, other in SIDES:
                outcome = "tie" if t["answer"] == "same" else "win" if t["answer"] == side else "loss"
                rows.append({"variant": t[side], "opponent": t[other], "context": t["context"], "outcome": outcome})
        if not rows:
            return pd.DataFrame(columns=["variant", "win", "tie", "loss"])
        table = pd.DataFrame(rows).pivot_table(
            index="variant", columns="outcome", values="context", aggfunc="count", fill_value=0
        )
        return table.reindex(columns=["win", "tie", "loss"], fill_value=0).sort_values("win", ascending=False)

    def judge(self) -> Any:
        """Notebook widget: shows the next pending trial with A / same / B buttons, until none are left."""
        import ipywidgets as widgets  # only needed in notebooks
        from IPython.display import HTML, display

        output = widgets.Output()
        buttons = [widgets.Button(description=label) for label in ("A is better", "Same", "B is better")]
        answers: tuple[Answer, ...] = ("A", "same", "B")
        choices = dict(zip(buttons, answers, strict=True))

        def show() -> None:
            output.clear_output()
            remaining = self.pending()
            with output:
                if not remaining:
                    print(f"All {len(self.trials())} trials answered. Results: ab.results()")
                    for b in buttons:
                        b.disabled = True
                    return
                t = remaining[0]
                page = _render(t, len(self.trials()) - len(remaining) + 1, len(self.trials()))
                display(HTML(page))  # type: ignore[no-untyped-call]

        def click(button: Any) -> None:
            remaining = self.pending()
            if remaining:
                self.answer(remaining[0]["id"], choices[button])
            show()

        for b in buttons:
            b.on_click(click)
        show()
        return widgets.VBox([output, widgets.HBox(buttons)])

    def _write(self, trials: list[Trial]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in trials)
        tmp.replace(self.path)


def describe_ranking(ranking: pd.DataFrame, n: int = 25) -> list[str]:
    """Lines "name (artist)" for the first `n` rows of a track ranking, without any scores."""
    return [f"{row['name']} ({row['artist']})" for _, row in ranking.head(n).iterrows()]


def describe_eras(
    history: pd.DataFrame, eras: list[Era], weights: pd.Series | None = None, tracks: int = 4, artists: int = 3
) -> list[str]:
    """One line per era (music eras only): dates, weeks, top artists and most defining tracks."""
    lines = []
    merged = merge_releases(history)
    for era in music_eras_only(eras):
        part = plays(filter_by_date(history, era.start, era.end), min_ms_played=30_000)
        names = top_artists(part, limit=artists)["master_metadata_album_artist_name"].tolist()
        top = era_ranking(history, era, limit=tracks, weights=weights, keep_share=0, merged=merged)["name"].tolist()
        lines.append(f"{era.start} to {era.end} ({era.days // 7} w): {', '.join(names)} | {'; '.join(top)}")
    return lines


def _render(trial: Trial, number: int, total: int) -> str:
    def column(side: Side, lines: list[str]) -> str:
        items = "".join(f"<li>{_escape(line)}</li>" for line in lines)
        return f"<div style='flex:1;min-width:0'><h3>{side}</h3><ol>{items}</ol></div>"

    return (
        f"<p><b>Trial {number} of {total}</b>: {_escape(trial['context'])}. {_escape(trial['question'])}</p>"
        f"<div style='display:flex;gap:2em'>{column('A', trial['items_A'])}{column('B', trial['items_B'])}</div>"
    )


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

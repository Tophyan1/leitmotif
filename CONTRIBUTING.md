# Working on the code

```sh
uv run pre-commit install   # once
uv run playwright install chromium   # once, for the website's tests
uv run pytest         # add --cov for coverage; CI needs at least 90 %
uv run pytest -n auto # faster on a computer with several cores; no gain on GitHub
uv run pytest -m "not slow"   # without the notebooks and the browser
uv run mypy           # type checks
uv run ruff check     # lint
```

Pre-commit runs ruff, mypy, oxlint (the website's JavaScript), nbstripout (notebook outputs are never committed), gitleaks and basic file checks.
GitHub runs the same checks (except gitleaks) and the tests on every pull request.
The tests also run the getting-started and stats notebooks with a made-up export. Dependabot suggests updates once a month.
Design decisions are recorded in `docs/adr/`, and `CLAUDE.md` and `.claude/rules/` describe every module.

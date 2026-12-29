"""The website: your listening history in the browser, served from your own computer only.

    uv run python -m leitmotif.web

`library` has the history and everything calculated from it, `overview` and the like turn that into what a page shows
(`models`), `app` serves it, and `static/` has the pages. Statistics belong in the modules outside this package.
"""

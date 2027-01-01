"""Asking the site without a browser."""

from fastapi.testclient import TestClient

from leitmotif.web.app import create_app
from leitmotif.web.library import Library


def site(history, era_files=None):
    return TestClient(create_app(Library(history, era_files or {})), base_url="http://127.0.0.1:8750")


def overview(client, period):
    response = client.get("/api/overview", params={"period": period})
    assert response.status_code == 200, response.text
    return response.json()


def get(client, page, **asked):
    response = client.get(f"/api/{page}", params=asked)
    assert response.status_code == 200, response.text
    return response.json()


SITE = {"Origin": "http://127.0.0.1:8750"}

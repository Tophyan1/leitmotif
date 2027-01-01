import zipfile
from contextlib import nullcontext
from functools import partial
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest

from leitmotif import new_export
from leitmotif.client import NoSpotifyApp, RateLimited
from leitmotif.eras import save_eras
from leitmotif.new_export import ExportError, era_changes, import_export
from leitmotif.web import __main__ as web_command
from leitmotif.web.library import Library

from .conftest import RECORDS, era, play, write_export

AUDIO = "Streaming_History_Audio_2024.json"
NEWER = [*RECORDS, play("2024-03-05T10:00:00Z", "d"), play("2024-03-06T10:00:00Z", "a")]


@pytest.fixture
def current(tmp_path):
    return write_export(tmp_path / "data" / "history", {AUDIO: RECORDS})


def contents(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


def zipped(tmp_path, records, name=AUDIO, compression=zipfile.ZIP_STORED):
    folder = write_export(tmp_path / "download", {name: records})
    path = tmp_path / "my_spotify_data.zip"
    with zipfile.ZipFile(path, "w", compression) as archive:
        archive.write(folder / name, f"Spotify Extended Streaming History/{name}")
    return path


def test_complete_export_is_switched_in_and_the_old_one_kept(tmp_path, current, capsys):
    old, source = contents(current), zipped(tmp_path, NEWER)
    assert import_export(source, current)
    assert contents(current) == contents(tmp_path / "download")
    assert contents(current.with_name("history - until 2024-02-02")) == old
    assert source.exists()
    assert sorted(f.name for f in current.parent.iterdir()) == ["history", "history - until 2024-02-02"]
    output = capsys.readouterr().out
    assert "2 plays" in output and "1 tracks" in output and "2024-03" in output


def test_the_report_has_only_the_new_hours(tmp_path, current, capsys):
    hour = 3_600_000
    longer = [*RECORDS, play("2024-03-05T10:00:00Z", "d", ms=hour), play("2024-03-06T10:00:00Z", "a", ms=hour)]
    assert import_export(zipped(tmp_path, longer), current)
    assert "New music: 2 plays, 2 hours; 1 tracks" in capsys.readouterr().out


def test_folder_source_stays_and_kept_exports_are_never_overwritten(tmp_path, current):
    kept = write_export(current.with_name("history - until 2024-02-02"), {"mine.json": []})
    source = write_export(tmp_path / "download", {AUDIO: NEWER})
    assert import_export(source, current)
    assert (source / AUDIO).exists()
    assert list(contents(kept)) == ["mine.json"]
    assert current.with_name("history - until 2024-02-02 (2)").is_dir()


@pytest.mark.parametrize(
    "records",
    [
        NEWER[1:],  # a play is gone
        [*NEWER[:3], play("2024-01-04T10:00:00Z", "b", ms=1_000), *NEWER[4:]],  # a play is shorter
    ],
)
def test_incomplete_export_changes_nothing(tmp_path, current, records):
    before = contents(current)
    with pytest.raises(ExportError, match="1 of the current export's 7 plays are missing"):
        import_export(zipped(tmp_path, records), current)
    assert contents(current) == before
    assert [f.name for f in current.parent.iterdir()] == ["history"]


def test_repeated_plays_are_counted(tmp_path):
    current = write_export(tmp_path / "data" / "history", {AUDIO: [*RECORDS, RECORDS[0]]})
    with pytest.raises(ExportError, match="1 of the current"):
        import_export(zipped(tmp_path, NEWER), current)


def test_same_export_or_check_only_changes_nothing(tmp_path, current):
    before = contents(current)
    assert not import_export(current, current)
    assert not import_export(zipped(tmp_path, NEWER), current, check_only=True)
    assert contents(current) == before
    assert [f.name for f in current.parent.iterdir()] == ["history"]


def test_failure_before_the_switch_changes_nothing(tmp_path, current):
    def offline(history):
        raise ConnectionError

    before = contents(current)
    with pytest.raises(ConnectionError):
        import_export(zipped(tmp_path, NEWER), current, detect=offline)
    assert contents(current) == before
    assert [f.name for f in current.parent.iterdir()] == ["history"]


@pytest.mark.parametrize("problem", [RateLimited(3600), NoSpotifyApp("no app")])
def test_request_limit_or_no_app_only_skips_the_era_comparison(tmp_path, current, capsys, problem):
    def limited(history):
        raise problem

    assert import_export(zipped(tmp_path, NEWER), current, detect=limited)
    assert contents(current) == contents(tmp_path / "download")
    assert "Eras not compared" in capsys.readouterr().out


def test_old_export_goes_back_if_the_new_one_cannot_be_moved(tmp_path, current, monkeypatch):
    before, rename = contents(current), Path.rename

    def failing(self, target):
        if self.name == "export":
            raise PermissionError("in use")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", failing)
    with pytest.raises(PermissionError):
        import_export(zipped(tmp_path, NEWER), current)
    assert contents(current) == before


def test_first_export_needs_no_current_one(tmp_path):
    history = tmp_path / "data" / "history"
    assert import_export(zipped(tmp_path, RECORDS), history)
    assert (history / AUDIO).exists()


def test_wrong_files_are_explained(tmp_path, current):
    with pytest.raises(ExportError, match="Account data"):
        import_export(zipped(tmp_path, [], "StreamingHistory_music_0.json"), current)
    with pytest.raises(ExportError, match="Not a zip or folder"):
        import_export(tmp_path / "nothing.zip", current)
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / AUDIO).write_text("[{", encoding="utf-8")
    with pytest.raises(ExportError, match="Can't read"):
        import_export(broken, current)
    damaged = write_export(tmp_path / "damaged", {AUDIO: [*RECORDS, RECORDS[0] | {"ms_played": None}]})
    with pytest.raises(ExportError, match=f"Can't read the new export: Entry 8 of {AUDIO}"):
        import_export(damaged, current)
    for number, content in enumerate(({"a": 1}, [*RECORDS, None], 5)):
        other = write_export(tmp_path / f"other {number}", {AUDIO: content})
        with pytest.raises(ExportError, match=f"{AUDIO} isn't a list of plays"):
            import_export(other, current)
    odd = write_export(tmp_path / "odd", {AUDIO: [*RECORDS, RECORDS[0] | {"shuffle": "x"}]})
    late = write_export(tmp_path / "late", {AUDIO: [*RECORDS, RECORDS[0] | {"ts": "+12024-01-01T10:00:00Z"}]})
    for folder in (odd, late):
        with pytest.raises(ExportError, match="Can't read the new export"):
            import_export(folder, current)
    double = write_export(tmp_path / "double" / "a", {AUDIO: RECORDS}).parent
    write_export(double / "b", {AUDIO: RECORDS})
    with pytest.raises(ExportError, match="more than one export"):
        import_export(double, current)


@pytest.mark.parametrize("damage", ["content", "end", "index"])
def test_a_damaged_zip_changes_nothing(tmp_path, current, damage):
    before, source = contents(current), zipped(tmp_path, NEWER, compression=zipfile.ZIP_DEFLATED)
    whole = source.read_bytes()
    middle = len(whole) // 2
    damaged = {
        "content": whole[:middle] + b"\xff" * 20 + whole[middle + 20 :],
        "end": whole[:middle],
        "index": whole[:-4] + b"\x01" + whole[-3:],  # so files seem to start before the beginning of the zip
    }
    source.write_bytes(damaged[damage])
    with pytest.raises(ExportError, match="download it again"):
        import_export(source, current)
    assert contents(current) == before
    assert [f.name for f in current.parent.iterdir()] == ["history"]


@pytest.mark.parametrize("first", [True, False])
def test_an_export_without_any_play_is_explained(tmp_path, first):
    folder = tmp_path / "data" / "history"
    if not first:
        write_export(folder, {AUDIO: RECORDS})
    source = write_export(tmp_path / "empty", {AUDIO: [], "Streaming_History_Video_2024.json": []})
    with pytest.raises(ExportError, match="no plays"):
        import_export(source, folder)
    assert [f.name for f in folder.parent.iterdir()] == ([] if first else ["history"])


def test_export_without_history_files_is_explained(tmp_path, current):
    with pytest.raises(ExportError, match="No Streaming_History_"):
        import_export(zipped(tmp_path, [], "Userdata.json"), current)


@pytest.fixture
def run_main(tmp_path, monkeypatch):
    """Runs the command on the export in `tmp_path`, with detection finding `found` and without Spotify."""
    history, eras_file = tmp_path / "data" / "history", tmp_path / "detected-eras.toml"
    monkeypatch.setattr(new_export, "HISTORY_DIR", history)
    monkeypatch.setattr(new_export, "import_export", partial(import_export, history_dir=history))
    monkeypatch.setattr(new_export, "DETECTED_ERAS_FILE", eras_file)
    monkeypatch.setattr(new_export, "spotify_client", lambda: None)
    monkeypatch.setattr(new_export, "listening_weights", lambda sp, plays: None)

    def run(*args, known=(), found=()):
        if known:
            save_eras(list(known), eras_file)
        monkeypatch.setattr(new_export, "run_detection", lambda *_: SimpleNamespace(id="abc", eras=list(found)))
        monkeypatch.setattr("sys.argv", ["new_export", *map(str, args)])
        new_export.main()

    return run


def test_command_for_a_first_export_leads_to_the_notebook(tmp_path, run_main, capsys):
    run_main(zipped(tmp_path, RECORDS))
    output = capsys.readouterr().out
    assert "getting_started.ipynb" in output
    assert "Detection" not in output  # it needs a Spotify app, which may not be there yet


def test_command_reports_era_changes(tmp_path, current, run_main, capsys):
    one, longer = era("One", "2024-01-01", "2024-02-01"), era("a", "2024-01-01", "2024-03-01")
    run_main(zipped(tmp_path, NEWER), known=[one], found=[longer])
    output = capsys.readouterr().out
    assert "saved as run abc" in output
    assert "1 known, 1 detected now:\n  moved: One: 2024-01-01 to 2024-02-01 is now 2024-01-01 to 2024-03-01" in output
    assert "refresh_playlists()" in output


def test_command_lists_the_eras_when_none_were_known(tmp_path, current, run_main, capsys):
    run_main(zipped(tmp_path, NEWER), found=[era("a", "2024-01-01", "2024-03-01")])
    assert "Eras: 1 detected\n  2024-01-01 to 2024-03-01" in capsys.readouterr().out


def test_command_only_checks_when_asked(tmp_path, current, run_main, capsys):
    before = contents(current)
    run_main(zipped(tmp_path, NEWER), "--check")
    assert contents(current) == before
    output = capsys.readouterr().out
    assert "Only checked" in output
    assert "refresh_playlists()" not in output


def test_command_stops_with_a_message_instead_of_a_traceback(tmp_path, current, run_main, monkeypatch):
    with pytest.raises(SystemExit, match="1 of the current export's 7 plays are missing"):
        run_main(zipped(tmp_path, NEWER[1:]))

    def in_use(*args, **kwargs):
        raise PermissionError("history")

    monkeypatch.setattr(new_export, "import_export", in_use)
    with pytest.raises(SystemExit, match="a file is in use"):
        run_main(tmp_path)


def test_era_changes():
    known = [
        era("One", "2024-01-01", "2024-04-01"),
        era("Two", "2024-04-01", "2024-08-01"),
        era("Three", "2024-08-01", "2024-09-01"),
    ]
    found = [
        era("a", "2024-01-01", "2024-04-01"),
        era("b", "2024-04-01", "2024-09-01"),
        era("gap", "2024-09-01", "2024-10-01", kind="quiet"),
        era("Metal Autumn", "2024-10-01", "2025-01-01"),
        era("2025-01 to 2025-03", "2025-01-01", "2025-04-01"),
    ]
    assert era_changes(known, known) == []
    assert era_changes(known, found) == [
        "moved: Two: 2024-04-01 to 2024-08-01 is now 2024-04-01 to 2024-09-01",
        "gone:  Three (2024-08-01 to 2024-09-01)",
        'new:   2024-10-01 to 2025-01-01, for example "Metal Autumn"',
        "new:   2025-01-01 to 2025-04-01",
    ]


def test_the_demo_command(monkeypatch, history, capsys):
    """It serves the invented library without looking for an export, and never together with `--update`."""
    served = []
    monkeypatch.setattr(web_command, "demo_library", lambda: nullcontext(Library(history, {}, demo=True)))
    monkeypatch.setattr(web_command, "history_files", lambda: pytest.fail("The demo looked for an export"))
    monkeypatch.setattr(web_command, "in_use", lambda port: False)
    monkeypatch.setattr(web_command, "prepare", lambda library, closing: None)
    monkeypatch.setattr(web_command.uvicorn, "run", lambda app, **options: served.append(options["port"]))
    web_command.main(["--demo", "--no-browser", "--port", "8799"])
    assert served == [8799]
    assert "The demo is at http://127.0.0.1:8799/" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        web_command.main(["--demo", "--update"])
    assert "--demo never asks Spotify" in capsys.readouterr().err


def test_the_short_commands_exist():
    commands = {
        found.name: found.load() for found in entry_points(group="console_scripts") if "leitmotif" in found.name
    }
    assert commands == {"leitmotif": web_command.main, "leitmotif-new-export": new_export.main}

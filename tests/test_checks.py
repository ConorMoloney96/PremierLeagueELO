"""Data quality checks: bad downloads must never reach the database."""

import datetime as dt
import re

import pytest

from pipeline import checks, config, db, sources, update

TODAY = dt.date(2026, 9, 10)
CLUBS = [f"Club {c}" for c in "ABCDEFGHIJKLMNOPQRST"]
RESULTS_HEADER = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,HS,HST"
FIXTURES_HEADER = "Div,Date,Time,HomeTeam,AwayTeam"
# One round of ten matches, already saved before each test.
ROUND = [f"E0,29/08/2026,{h},{a},2,1,H,1,0,H,9,4" for h, a in zip(CLUBS[::2], CLUBS[1::2])]
GOOD = "E0,05/09/2026,Club A,Club C,1,1,D,0,1,A,9,4"


def csv_text(header, rows):
    return "\n".join([header, *rows]) + "\n"


@pytest.fixture
def refresh(tmp_path, monkeypatch):
    """Run an update against fake downloads, on top of a last season and this season's first round."""
    path = tmp_path / "test.db"
    conn = db.connect(path)
    with conn:
        for season, year in (("2025-26", 2025), ("2026-27", 2026)):
            text = csv_text(RESULTS_HEADER, ROUND).replace("/2026", f"/{year}")
            db.upsert_results(conn, sources.parse_results(text, season))
    conn.close()

    def run(rows=(), fixtures=(), results_text=None, fixtures_text=None, today=TODAY, **kwargs):
        files = {
            config.season_url(2026): results_text if results_text is not None
            else csv_text(RESULTS_HEADER, [*ROUND, *rows]),
            config.FIXTURES_URL: fixtures_text if fixtures_text is not None
            else csv_text(FIXTURES_HEADER, fixtures),
        }
        monkeypatch.setattr(sources, "download", lambda url: files[url].encode())
        return update.update(path, today=today, **kwargs)

    run.path = path
    return run


def assert_blocked(refresh, message, **kwargs):
    before = refresh.path.read_bytes()
    with pytest.raises(checks.DataQualityError, match=message):
        refresh(**kwargs)
    assert refresh.path.read_bytes() == before


def test_good_data_is_saved_without_findings(refresh, capsys):
    fixture = "E0,12/09/2026,15:00,Club B,Club D"
    assert refresh([GOOD], [fixture]) == 2
    assert "Data check" not in capsys.readouterr().out
    assert refresh([GOOD], [fixture]) == 0


@pytest.mark.parametrize("text", ["", "<html><body>Down for maintenance</body></html>", "Div,Date\n"])
def test_wrong_file_is_blocked(refresh, text):
    assert_blocked(refresh, "results file is empty or not the expected CSV", results_text=text)
    assert_blocked(refresh, "fixtures file is empty or not the expected CSV", fixtures_text=text)


def test_results_file_without_rows(refresh):
    empty = csv_text(RESULTS_HEADER, [])
    assert_blocked(refresh, "10 saved results are missing", results_text=empty)
    # Before the first match of a season there is nothing to lose, so that is fine.
    report = checks.Report()
    checks.check_matches([], [], [], 2026, TODAY, report)
    assert report == checks.Report()


@pytest.mark.parametrize("row, message", [
    ("E1,05/09/2026,Club A,Club C,1,1,D,0,1,A,9,4", "division 'E1'"),
    ("E0,,Club A,Club C,1,1,D,0,1,A,9,4", "no date or club name"),
    ("E0,05/09/2026,Club A,,1,1,D,0,1,A,9,4", "no date or club name"),
    ("E0,05/09/2026,Club A,Club C,1,,D,0,1,A,9,4", "score for only one side"),
    ("E0,45/09/2026,Club A,Club C,1,1,D,0,1,A,9,4", "unreadable value"),
    ("E0,05/09/2026,Club A,Club C,x,1,D,0,1,A,9,4", "unreadable value"),
    ("E0,05/09/2026,Club A,Club C,1,0,A,0,0,D,9,4", "contradicts the result 'A'"),
    ("E0,05/09/2026,Club A,Club C,1,0,,0,0,D,9,4", "contradicts the result None"),
    ("E0,05/09/2026,Club A,Club C,99,0,H,0,0,D,9,4", "impossible score 99-0"),
    ("E0,05/09/2026,Club A,Club C,1,-1,H,0,0,D,9,4", "impossible score 1--1"),
    ("E0,05/09/2026,Club A,Club C,1,1,D,2,0,H,9,4", "half-time score 2-0 doesn't fit"),
    ("E0,05/09/2026,Club A,Club C,1,1,D,1,0,A,9,4", "contradicts the half-time result"),
    ("E0,11/09/2026,Club A,Club C,1,1,D,0,1,A,9,4", "dated in the future"),
    ("E0,05/09/2025,Club A,Club C,1,1,D,0,1,A,9,4", "outside the 2026-27 season"),
    ("E0,05/09/2026,Club A,Club A,1,1,D,0,1,A,9,4", "can't play itself"),
    ("E0,29/08/2026,Club A,Club C,1,1,D,0,1,A,9,4", "Club A have more than one result on 2026-08-29"),
    ("E0,05/09/2026,Club A,Clubb C,1,1,D,0,1,A,9,4", "unexpected club Clubb C"),
])
def test_bad_result_is_blocked(refresh, row, message):
    assert_blocked(refresh, message, rows=[row])


def test_conflicting_duplicate_is_blocked(refresh):
    assert_blocked(refresh, "listed twice", rows=[GOOD, GOOD.replace("05/09", "06/09")])


@pytest.mark.parametrize("row, message", [
    ("E0,12/09/2026,15:00,Club A,Clubb C", "unexpected club Clubb C"),
    ("E0,12/09/2027,15:00,Club A,Club C", "outside the 2026-27 season"),
])
def test_bad_fixture_is_blocked(refresh, row, message):
    assert_blocked(refresh, message, fixtures=[row])


def test_vanished_results(refresh, capsys):
    refresh(results_text=csv_text(RESULTS_HEADER, ROUND[1:]))
    assert "1 saved results are missing" in capsys.readouterr().out
    assert_blocked(refresh, "6 saved results are missing",
                   results_text=csv_text(RESULTS_HEADER, ROUND[6:]))


def test_changed_scores(refresh, capsys):
    changed = [r.replace("2,1,H", "3,1,H") for r in ROUND]
    assert_blocked(refresh, "10 saved scores changed", results_text=csv_text(RESULTS_HEADER, changed))
    assert refresh(results_text=csv_text(RESULTS_HEADER, changed[:1] + ROUND[1:])) == 1
    assert "from 2-1 to 3-1" in capsys.readouterr().out


@pytest.mark.parametrize("kwargs, message", [
    # A postponed match stays unplayed after its date.
    ({"fixtures": ["E0,05/09/2026,15:00,Club A,Club C"]}, "still have no result"),
    ({"rows": ["E0,05/09/2026,Club A,Club C,,,,,,,,"]}, "no score yet"),
    ({"today": dt.date(2026, 9, 25)}, "no results for 27 days"),
    ({"rows": ["E0,05/09/2026,Club A,Club C,1,1,D,0,1,A,3,4"]}, "more shots on target"),
    ({"rows": [f"E0,{d:02d}/09/2026,Club A,{c},1,1,D,0,1,A,9,4"
               for d, c in enumerate(CLUBS[2:9], start=1)]}, "more than 6 games behind"),
    ({"rows": [f"E0,{d:02d}/09/2026,Club A,{c},6,0,H,1,0,H,9,6"
               for d, c in enumerate(CLUBS[2:7], start=1)]}, r"Club A: rating moves \+"),
])
def test_unusual_data_warns_but_is_saved(refresh, capsys, kwargs, message):
    refresh(**kwargs)
    out = capsys.readouterr().out
    assert re.search(f"Data check warning: .*{message}", out)
    assert "Data check failed" not in out


def test_shock_result_warns(refresh, capsys, monkeypatch):
    # These clubs are too evenly rated for one match to pass the real limit.
    monkeypatch.setattr(checks, "MAX_MATCH_MOVE", 30.0)
    assert refresh(["E0,05/09/2026,Club A,Club C,0,10,A,0,1,A,9,4"]) == 1
    assert "more than any match on record" in capsys.readouterr().out


def test_new_season_clubs():
    last = sources.parse_results(csv_text(RESULTS_HEADER, ROUND).replace("/2026", "/2025"), "2025-26")

    def check(newcomers):
        rows = ROUND
        for old, new in zip(CLUBS, newcomers):
            rows = [r.replace(old, new) for r in rows]
        report = checks.Report()
        checks.check_matches(last, sources.parse_results(csv_text(RESULTS_HEADER, rows), "2026-27"),
                             [], 2026, TODAY, report)
        return report

    promoted = check(["New X", "New Y", "New Z"])
    assert not promoted.errors
    assert "first Premier League match on record for New X, New Y, New Z" in promoted.warnings[0]
    assert "only 3 are promoted" in check(["New W", "New X", "New Y", "New Z"]).errors[0]


def test_skip_checks_saves_and_is_not_flagged_again(refresh):
    odd = "E0,05/09/2026,Club A,Club C,11,0,H,0,0,D,20,15"
    assert_blocked(refresh, "impossible score", rows=[odd])
    assert refresh([odd], skip_checks=True) == 1
    assert refresh([odd]) == 0


def test_command_fails_and_annotates_the_run(refresh, monkeypatch, capsys, tmp_path):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(sources, "download", lambda url: b"<html>")
    with pytest.raises(SystemExit, match="Nothing was saved"):
        update.main(["--db", str(refresh.path)])
    assert "::error title=Data check failed::the results file is empty" in capsys.readouterr().out
    assert "- the results file is empty" in summary.read_text()


def test_downloaded_text_cannot_inject_workflow_commands(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    checks.Report(errors=["bad\n::set-env name=X::1"]).publish()
    assert not any(line.startswith("::set-env") for line in capsys.readouterr().out.splitlines())

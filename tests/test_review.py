"""The read-only data quality report."""

import datetime as dt
import json

import pytest

from pipeline import config, db, review, sources

TODAY = dt.date(2026, 9, 10)
HEADER = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,HS,HST"
ROWS = [
    "E0,29/08/2026,Arsenal,Nott'm Forest,2,1,H,1,0,H,9,4",
    "E0,05/09/2026,Bournemouth,Arsenal,0,0,D,0,0,D,9,4",
]


def openfootball(*matches):
    return json.dumps({"matches": [
        {"date": d, "team1": h, "team2": a, **({"score": {"ft": ft}} if ft else {})}
        for d, h, a, ft in matches
    ]})


AGREES = openfootball(
    ("2026-08-29", "Arsenal FC", "Nottingham Forest FC", [2, 1]),
    ("2026-09-05", "AFC Bournemouth", "Arsenal FC", [0, 0]),
    ("2026-09-12", "Arsenal FC", "AFC Bournemouth", None),
)


@pytest.fixture
def run(tmp_path, monkeypatch):
    path = tmp_path / "test.db"

    def _run(saved=ROWS, source=ROWS, other=AGREES):
        conn = db.connect(path)
        with conn:
            db.upsert_results(conn, sources.parse_results("\n".join([HEADER, *saved]), "2026-27"))
        conn.close()
        files = {config.season_url(2026): "\n".join([HEADER, *source]),
                 review.openfootball_url(2026): other}

        def download(url):
            if files[url] is None:
                raise RuntimeError("Failed to download")
            return files[url].encode()

        monkeypatch.setattr(sources, "download", download)
        before = path.read_bytes()
        text = review.report(path, today=TODAY)
        assert path.read_bytes() == before
        return text

    return _run


def test_clean_season(run):
    text = run()
    assert "2 results saved, latest 2026-09-05" in text
    assert "1 of them from the last 7 days" in text
    assert text.count("No differences.") == 2


def test_differences_between_sources(run):
    text = run(source=ROWS + ["E0,06/09/2026,Nott'm Forest,Bournemouth,1,0,H,0,0,D,9,4"],
               other=AGREES.replace("[2, 1]", "[2, 2]").replace("2026-09-05", "2026-09-06"))
    assert "Nott'm Forest v Bournemouth (2026-09-06): 1-0 there, but we have no result" in text
    assert "Arsenal v Nott'm Forest (2026-08-29): we have 2-1, they have 2-2" in text
    assert "Bournemouth v Arsenal: we have it on 2026-09-05, they have 2026-09-06" in text


def test_accepted_rows_are_checked_again(run):
    assert "impossible score 11-0" in run(saved=[*ROWS, "E0,06/09/2026,Nott'm Forest,Bournemouth,11,0,H,0,0,D,20,15"])


@pytest.mark.parametrize("other", [None, "<html>"])
def test_unreadable_source_is_reported(run, other):
    text = run(other=other)
    assert "could not be read" in text
    assert text.count("No differences.") == 1


def test_missing_database_is_not_created(tmp_path):
    with pytest.raises(SystemExit, match="No database"):
        review.report(tmp_path / "none.db", today=TODAY)
    assert not (tmp_path / "none.db").exists()

import datetime as dt
from pathlib import Path

import pytest

from pipeline import config, db, sources
from pipeline.teams import canonical

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return sources.decode((FIXTURES / name).read_bytes())


def test_season_helpers():
    assert config.season_label(1993) == "1993-94"
    assert config.season_label(1999) == "1999-00"
    assert config.season_code(1999) == "9900"
    assert config.season_code(2026) == "2627"
    assert config.season_url(1993).endswith("/mmz4281/9394/E0.csv")
    assert config.current_season_start(dt.date(2026, 12, 15)) == 2026
    assert config.current_season_start(dt.date(2027, 5, 20)) == 2026
    assert config.current_season_start(dt.date(2027, 7, 1)) == 2027
    assert config.all_season_starts(dt.date(2026, 12, 15))[0] == 1993
    assert config.all_season_starts(dt.date(2026, 12, 15))[-1] == 2026


@pytest.mark.parametrize("raw, iso", [
    ("14/08/93", "1993-08-14"),
    ("01/01/00", "2000-01-01"),
    ("21/08/2026", "2026-08-21"),
])
def test_parse_date(raw, iso):
    assert sources.parse_date(raw) == iso


def test_decode_handles_bom_and_latin1():
    assert sources.decode("﻿Div".encode("utf-8")) == "Div"
    assert sources.decode("Bors\xe9".encode("latin-1")) == "Bors\xe9"


def test_parse_oldest_format_skips_blank_rows():
    matches = sources.parse_results(read("E0_9394_sample.csv"), "1993-94")
    assert len(matches) == 2
    first = matches[0]
    assert first["date"] == "1993-08-14"
    assert (first["home_team"], first["away_team"]) == ("Arsenal", "Coventry")
    assert (first["home_goals"], first["away_goals"], first["result"]) == (0, 3, "A")
    assert first["ht_home_goals"] is None and first["home_shots"] is None
    assert first["kickoff_time"] is None


def test_parse_newest_format():
    matches = sources.parse_results(read("E0_2627_sample.csv"), "2026-27")
    first = matches[0]
    assert first["date"] == "2026-08-21"
    assert first["kickoff_time"] == "20:00"
    assert (first["home_goals"], first["away_goals"]) == (3, 0)
    assert first["ht_home_goals"] == 2
    assert first["home_xg"] == pytest.approx(1.88)
    assert first["referee"] == "T Bramall"
    assert first["odds_home"] is not None


def test_parse_fixtures_keeps_only_premier_league():
    fixtures = sources.parse_fixtures(read("fixtures_sample.csv"), "2026-27")
    assert len(fixtures) == 1
    f = fixtures[0]
    assert (f["home_team"], f["away_team"], f["date"]) == ("Arsenal", "Man United", "2026-12-20")
    assert f["home_goals"] is None and f["result"] is None


def test_canonical_names():
    assert canonical("Manchester United") == "Man United"
    assert canonical("Nottingham Forest") == "Nott'm Forest"
    assert canonical("  Arsenal ") == "Arsenal"


def _match(**overrides):
    base = {c: None for c in db.MATCH_COLUMNS}
    base.update(season="2026-27", date="2026-12-20", home_team="Arsenal", away_team="Man United")
    base.update(overrides)
    return base


def test_upserts_are_idempotent_and_fixtures_become_results(tmp_path):
    path = tmp_path / "test.db"
    conn = db.connect(path)
    with conn:
        assert db.upsert_fixtures(conn, [_match(kickoff_time="15:00")]) == 1
        assert db.upsert_fixtures(conn, [_match(kickoff_time="15:00")]) == 0  # unchanged
        assert db.upsert_fixtures(conn, [_match(kickoff_time="17:30")]) == 1  # rescheduled
    assert db.load_matches(path) == []
    assert len(db.load_matches(path, include_unplayed=True)) == 1

    played = _match(kickoff_time="17:30", home_goals=2, away_goals=1, result="H")
    with conn:
        assert db.upsert_results(conn, [played]) == 1
        assert db.upsert_results(conn, [played]) == 0
        # A stale fixtures row must never wipe out a result.
        assert db.upsert_fixtures(conn, [_match(date="2026-12-21")]) == 0
    conn.close()

    rows = db.load_matches(path)
    assert rows == [{
        "season": "2026-27", "date": "2026-12-20", "home_team": "Arsenal",
        "away_team": "Man United", "home_goals": 2, "away_goals": 1,
    }]
    assert db.load_matches(path, all_columns=True)[0]["kickoff_time"] == "17:30"


def test_noop_upsert_leaves_file_unchanged(tmp_path):
    path = tmp_path / "test.db"
    conn = db.connect(path)
    with conn:
        db.upsert_results(conn, [_match(home_goals=1, away_goals=1, result="D")])
    conn.close()
    before = path.read_bytes()
    conn = db.connect(path)
    with conn:
        db.upsert_results(conn, [_match(home_goals=1, away_goals=1, result="D")])
    conn.close()
    assert path.read_bytes() == before

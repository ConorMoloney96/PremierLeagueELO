"""Back-test the ELO engine's pre-match forecasts.

Every forecast is made from ratings *before* the match, so replaying history is
an honest out-of-sample test of the ratings themselves. The first season(s) are
skipped as burn-in because everyone starts level.

Metrics (lower is better except accuracy):
* accuracy  - share of matches where the most likely outcome (H/D/A) happened
* brier     - multi-class Brier score, sum over H/D/A of (p - outcome)^2
* log_loss  - mean negative log-probability of the actual outcome
* rps       - ranked probability score, the usual scoring rule for football

Usage::

    python -m elo.backtest matches.csv
    python -m elo.backtest matches.csv --tune --tune-until 2019-20
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from dataclasses import replace
from typing import Iterable, Sequence

from .engine import EloConfig, compute, config_dict
from .io import load_matches

OUTCOMES = ("home", "draw", "away")


def _outcome(p: dict) -> str:
    if p["home_goals"] > p["away_goals"]:
        return "home"
    if p["home_goals"] == p["away_goals"]:
        return "draw"
    return "away"


def score(forecasts: Sequence[tuple[dict[str, float], str]]) -> dict[str, float]:
    """Score (probabilities, actual outcome) pairs."""
    n = len(forecasts)
    if n == 0:
        return {"n": 0}
    acc = brier = ll = rps = 0.0
    for probs, actual in forecasts:
        acc += max(OUTCOMES, key=probs.__getitem__) == actual
        brier += sum((probs[o] - (o == actual)) ** 2 for o in OUTCOMES)
        ll -= math.log(max(probs[actual], 1e-12))
        cum_p = cum_o = r = 0.0
        for o in OUTCOMES[:-1]:
            cum_p += probs[o]
            cum_o += o == actual
            r += (cum_p - cum_o) ** 2
        rps += r / 2
    return {"n": n, "accuracy": acc / n, "brier": brier / n, "log_loss": ll / n, "rps": rps / n}


def _seasons(rows) -> list[str]:
    seen: list[str] = []
    for p in rows:
        if p["season"] not in seen:
            seen.append(p["season"])
    return seen


def backtest(matches: Iterable, config: EloConfig | None = None, burn_in: int = 1,
             seasons: Iterable[str] | None = None) -> dict:
    """Replay matches and score the forecasts.

    ``burn_in`` leading seasons are excluded. If ``seasons`` is given only those
    seasons are scored (ratings still evolve through everything).
    """
    res = compute(matches, config)
    order = _seasons(res.predictions)
    scored = set(order[burn_in:]) if seasons is None else set(seasons)
    preds = [p for p in res.predictions if p["season"] in scored]

    elo = [({"home": p["p_home"], "draw": p["p_draw"], "away": p["p_away"]}, _outcome(p)) for p in preds]

    # Baselines. Base rates use only matches before the scored window starts,
    # falling back to all burn-in matches, so they don't peek at the answers.
    prior = [p for p in res.predictions if p["season"] not in scored and
             (not preds or p["date"] < preds[0]["date"])]
    counts = {o: 1.0 for o in OUTCOMES}  # Laplace smoothing
    for p in prior:
        counts[_outcome(p)] += 1
    total = sum(counts.values())
    base = {o: counts[o] / total for o in OUTCOMES}

    per_season = {}
    for s in order:
        if s in scored:
            per_season[s] = score([f for f, p in zip(elo, preds) if p["season"] == s])

    return {
        "config": config_dict(res.config),
        "seasons_scored": [s for s in order if s in scored],
        "elo": score(elo),
        "baseline_base_rates": {**score([(base, a) for _, a in elo]), "probs": base},
        "baseline_uniform": score([({o: 1 / 3 for o in OUTCOMES}, a) for _, a in elo]),
        "per_season": per_season,
    }


DEFAULT_GRID = {
    "k": [15, 20, 25, 30],
    "home_advantage": [50, 60, 70, 80, 90, 100],
    "season_regression": [0.1, 0.2, 0.3, 0.4],
    "promoted_offset": [-50, 0],
    "draw_max": [0.27, 0.29, 0.31],
    "draw_width": [350, 430, 520],
}


def tune(matches: list, tune_seasons: Sequence[str], grid: dict | None = None,
         metric: str = "log_loss", burn_in: int = 1) -> tuple[EloConfig, dict]:
    """Grid-search config on ``tune_seasons`` only. Returns (best config, its scores)."""
    grid = grid or DEFAULT_GRID
    keys = list(grid)
    best = None
    for values in itertools.product(*(grid[k] for k in keys)):
        cfg = replace(EloConfig(), **dict(zip(keys, values)))
        r = backtest(matches, cfg, burn_in=burn_in, seasons=tune_seasons)["elo"]
        if best is None or r[metric] < best[1][metric]:
            best = (cfg, r)
    return best


def _fmt(name: str, s: dict) -> str:
    return (f"{name:<22} n={s['n']:<5} acc={s['accuracy']:.3f}  brier={s['brier']:.4f}  "
            f"logloss={s['log_loss']:.4f}  rps={s['rps']:.4f}")


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("matches", help="CSV or JSON in the shared match schema")
    ap.add_argument("--burn-in", type=int, default=1, help="leading seasons to skip (default 1)")
    ap.add_argument("--tune", action="store_true", help="grid-search parameters first")
    ap.add_argument("--tune-until", help="last season used for tuning; later seasons are the hold-out "
                                         "(default: first two-thirds of seasons)")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = ap.parse_args(argv)

    rows = load_matches(args.matches)
    cfg = EloConfig()
    seasons = _seasons(compute(rows, cfg).predictions)[args.burn_in:]
    holdout = None

    if args.tune:
        if args.tune_until:
            cut = seasons.index(args.tune_until) + 1
        else:
            cut = max(1, (2 * len(seasons)) // 3)
        tune_s, holdout = seasons[:cut], seasons[cut:]
        cfg, tuned = tune(rows, tune_s, burn_in=args.burn_in)
        print(f"Tuned on {tune_s[0]}..{tune_s[-1]}: {config_dict(cfg)}")
        print(_fmt("  in-sample (tuning)", tuned))

    report = backtest(rows, cfg, burn_in=args.burn_in, seasons=holdout)
    if args.json:
        print(json.dumps(report, indent=2))
        return
    sc = report["seasons_scored"]
    label = "Hold-out" if holdout else "Back-test"
    print(f"{label} on {sc[0]}..{sc[-1]} ({len(sc)} seasons)")
    print(_fmt("ELO", report["elo"]))
    print(_fmt("Base rates", report["baseline_base_rates"]))
    print(_fmt("Uniform 1/3", report["baseline_uniform"]))
    print("\nPer season:")
    for s, r in report["per_season"].items():
        print(_fmt(f"  {s}", r))


if __name__ == "__main__":
    main()

"""Premier League ELO engine. See :mod:`elo.engine` for the model."""

from .engine import EloConfig, EloResult, Match, compute, expected_score, outcome_probabilities
from .io import load_matches

__all__ = [
    "EloConfig", "EloResult", "Match", "compute", "expected_score",
    "outcome_probabilities", "load_matches",
]

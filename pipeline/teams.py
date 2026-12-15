"""Canonical club names.

Football-Data.co.uk already uses one spelling per club across all Premier League
seasons (e.g. "Man United", "Nott'm Forest", "Sheffield Weds"), so those are the
canonical names. ALIASES catches the spellings that appear in its other files or
could appear in future, so a new spelling can't silently split a club in two.
"""

from __future__ import annotations

ALIASES: dict[str, str] = {
    "Manchester United": "Man United",
    "Man Utd": "Man United",
    "Manchester City": "Man City",
    "Nottingham Forest": "Nott'm Forest",
    "Nottm Forest": "Nott'm Forest",
    "Sheffield Wednesday": "Sheffield Weds",
    "Sheffield Utd": "Sheffield United",
    "Sheff Utd": "Sheffield United",
    "Tottenham Hotspur": "Tottenham",
    "Spurs": "Tottenham",
    "West Bromwich Albion": "West Brom",
    "West Bromwich": "West Brom",
    "West Ham United": "West Ham",
    "Wolverhampton": "Wolves",
    "Wolverhampton Wanderers": "Wolves",
    "Newcastle United": "Newcastle",
    "Leeds United": "Leeds",
    "Leicester City": "Leicester",
    "Brighton & Hove Albion": "Brighton",
    "Brighton and Hove Albion": "Brighton",
    "Queens Park Rangers": "QPR",
    "Blackburn Rovers": "Blackburn",
    "Bolton Wanderers": "Bolton",
    "Birmingham City": "Birmingham",
    "Cardiff City": "Cardiff",
    "Coventry City": "Coventry",
    "Derby County": "Derby",
    "Huddersfield Town": "Huddersfield",
    "Hull City": "Hull",
    "Ipswich Town": "Ipswich",
    "Luton Town": "Luton",
    "Norwich City": "Norwich",
    "Oldham Athletic": "Oldham",
    "Stoke City": "Stoke",
    "Swansea City": "Swansea",
    "Swindon Town": "Swindon",
    "Wigan Athletic": "Wigan",
    "Charlton Athletic": "Charlton",
    "Bradford City": "Bradford",
    "AFC Bournemouth": "Bournemouth",
}


def canonical(name: str) -> str:
    name = " ".join(name.split())
    return ALIASES.get(name, name)

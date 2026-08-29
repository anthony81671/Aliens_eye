"""Property and address matching.

Normalization + similarity scoring used two ways:
- In-database candidate search via pg_trgm (see routers/imports.py).
- In-process scoring of candidates via ``match_score`` for the final decision,
  so the matching rules stay testable without a database.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

# Common USPS suffix/directional abbreviations, normalized to one canonical form.
_ABBREVIATIONS = {
    "street": "st", "avenue": "ave", "boulevard": "blvd", "drive": "dr",
    "road": "rd", "lane": "ln", "court": "ct", "place": "pl", "square": "sq",
    "parkway": "pkwy", "highway": "hwy", "circle": "cir", "terrace": "ter",
    "suite": "ste", "floor": "fl", "building": "bldg",
    "north": "n", "south": "s", "east": "e", "west": "w",
    "northeast": "ne", "northwest": "nw", "southeast": "se", "southwest": "sw",
    "first": "1st", "second": "2nd", "third": "3rd", "fourth": "4th",
    "fifth": "5th", "sixth": "6th", "seventh": "7th", "eighth": "8th",
    "ninth": "9th", "tenth": "10th",
}

MATCH_THRESHOLD = 0.85
REVIEW_THRESHOLD = 0.65

_STREET_NUMBER_RE = re.compile(r"^(\d+)\b")


def normalize_address(address: str) -> str:
    """Lowercase, strip punctuation, and canonicalize common abbreviations."""
    text = address.lower().strip()
    text = re.sub(r"[.,#]", " ", text)
    text = re.sub(r"\s+", " ", text)
    words = [_ABBREVIATIONS.get(w, w) for w in text.split(" ")]
    return " ".join(words).strip()


def street_number(address: str) -> str | None:
    """The leading house number of a normalized address, if present."""
    match = _STREET_NUMBER_RE.match(normalize_address(address))
    return match.group(1) if match else None


def address_similarity(a: str, b: str) -> float:
    """Similarity of two normalized addresses in [0, 1].

    Two addresses with different street numbers are different buildings no
    matter how similar the street names are ("100 Main St" vs "150 Main St"),
    so a number mismatch is disqualifying.
    """
    na, nb = normalize_address(a), normalize_address(b)
    if not na or not nb:
        return 0.0
    num_a, num_b = street_number(a), street_number(b)
    if num_a and num_b and num_a != num_b:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def match_score(
    address_a: str,
    address_b: str,
    city_a: str | None = None,
    city_b: str | None = None,
    state_a: str | None = None,
    state_b: str | None = None,
) -> float:
    """Blend street, city, and state agreement into one confidence score.

    A state mismatch is disqualifying; a city mismatch caps the score below
    the auto-match threshold so it lands in human review instead.
    """
    if state_a and state_b and state_a.strip().lower() != state_b.strip().lower():
        return 0.0

    score = address_similarity(address_a, address_b)

    if city_a and city_b:
        city_sim = address_similarity(city_a, city_b)
        if city_sim < 0.8:
            score = min(score, REVIEW_THRESHOLD + 0.1)
        else:
            score = 0.9 * score + 0.1 * city_sim
    return round(score, 4)


def classify_match(score: float) -> str:
    """'match' (auto-link), 'review' (human queue), or 'new' (create record)."""
    if score >= MATCH_THRESHOLD:
        return "match"
    if score >= REVIEW_THRESHOLD:
        return "review"
    return "new"

from app.services.matching import (
    address_similarity,
    classify_match,
    match_score,
    normalize_address,
)


class TestNormalization:
    def test_abbreviations(self):
        assert normalize_address("100 Main Street") == "100 main st"
        assert normalize_address("200 North Michigan Avenue") == "200 n michigan ave"

    def test_punctuation_and_whitespace(self):
        assert normalize_address("100  Main St.,  Suite #200") == "100 main st ste 200"

    def test_ordinals(self):
        assert normalize_address("55 West Fifth Avenue") == "55 w 5th ave"


class TestSimilarity:
    def test_exact_after_normalization(self):
        assert address_similarity("100 Main Street", "100 Main St.") == 1.0

    def test_different_addresses_score_low(self):
        assert address_similarity("100 Main St", "999 Elm Boulevard") < 0.65

    def test_different_street_numbers_disqualify(self):
        # Similar strings, different buildings — must never auto-match.
        assert address_similarity("100 Main St", "150 Main St") == 0.0
        assert address_similarity("100 Main Street", "1000 Main St") == 0.0

    def test_empty(self):
        assert address_similarity("", "100 Main St") == 0.0


class TestMatchScore:
    def test_state_mismatch_disqualifies(self):
        score = match_score("100 Main St", "100 Main St", "Chicago", "Chicago", "IL", "TX")
        assert score == 0.0

    def test_city_mismatch_caps_below_auto_match(self):
        score = match_score("100 Main St", "100 Main St", "Chicago", "Naperville", "IL", "IL")
        assert score < 0.85

    def test_same_address_same_city_matches(self):
        score = match_score("100 Main Street", "100 Main St", "Chicago", "Chicago", "IL", "IL")
        assert score >= 0.85
        assert classify_match(score) == "match"


class TestClassification:
    def test_thresholds(self):
        assert classify_match(0.9) == "match"
        assert classify_match(0.7) == "review"
        assert classify_match(0.3) == "new"

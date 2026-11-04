"""Rule tests that need no model: Tap-to-Teach guard, translations, DB bootstrap."""
import os
import tempfile

os.environ["WILDGUARD_DATA_DIR"] = tempfile.mkdtemp()

from app import db, i18n, services  # noqa: E402

TIERS = {"snake": 3, "big_cat": 3, "deer": 1, "hare": 1, "person": 0, "livestock": 0, "fox_wolf": 2}


def test_correct_tap_is_accepted():
    assert services.judge_feedback("deer", 1, "correct", None, TIERS)[0] == "accepted"


def test_tap_cannot_lower_red_alarm():
    status, why = services.judge_feedback("snake", 3, "wrong", "hare", TIERS)
    assert status == "needs_review" and "Tier 3" in why


def test_wrong_tap_on_non_red_alert_is_accepted():
    assert services.judge_feedback("deer", 1, "wrong", "livestock", TIERS)[0] == "accepted"


def test_red_to_red_correction_is_accepted():
    assert services.judge_feedback("snake", 3, "wrong", "big_cat", TIERS)[0] == "accepted"


def test_other_species_goes_to_review():
    assert services.judge_feedback("deer", 1, "wrong", "other", TIERS)[0] == "needs_review"


def test_every_class_has_text_in_every_language():
    for cls, names in i18n.SPECIES.items():
        assert set(names) == set(i18n.LANGUAGES), cls
    for colour in ("RED", "ORANGE", "YELLOW", "CIRCLE"):
        for lang in i18n.LANGUAGES:
            assert i18n.alert_text(colour, "snake", lang, farm="X")


def test_db_seed():
    db.init()
    with db.conn() as c:
        assert len(db.rows(c, "SELECT * FROM farms")) == 5

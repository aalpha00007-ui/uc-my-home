"""Run from the my_home folder:  python -m pytest -q tests"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import reader  # noqa: E402

T = date(2026, 12, 11)


def read(text, **kw):
    return reader.read(text, T, **kw)


def test_empty_and_junk_never_crash():
    for text in ("", "   ", "!!!", "😀", "मेरे घर में एसी है", "1234", "'; drop table x; --", "ac " * 400):
        r = read(text)
        assert isinstance(r.answers, list)


def test_reads_appliances_and_dates():
    s = read("AC serviced 6 months ago, geyser last year").state()
    assert s == {"has_ac": True, "has_geyser": True, "w_ac": "~6 months", "w_geyser": "~1 year"}


def test_reads_spelling_slips_and_hinglish():
    s = read("geysr was servised 6 mnths ago").state()
    assert s["has_geyser"] is True and s["w_geyser"] == "~6 months"
    s = read("AC aur geyser dono ki service pichle saal hui thi. RO nahi hai.").state()
    assert s["w_ac"] == s["w_geyser"] == "~1 year" and s["has_ro"] is False


def test_no_means_no():
    assert read("no ac no geyser no ro").state() == {"has_ac": False, "has_ro": False, "has_geyser": False}
    assert read("AC nahi hai, cooler use karte hain").state() == {"has_ac": False}
    assert read("We don't have a geyser").state() == {"has_geyser": False}


def test_dont_remember_is_dont_know_not_a_date():
    assert read("not sure when AC was last serviced").state()["w_ac"] == "Don't know"
    assert read("geezer ki service kabhi nahi karwayi").state()["w_geyser"] == "Don't know"


def test_every_answer_is_allowed_and_quoted_word_for_word():
    text = ("we have kids and a cat, rented flat, cockroaches seen, hard water, fry a lot, chimney cleaned 3 months "
            "ago, AC last March, RO don't know, deep clean every 3 months")
    r = read(text)
    assert len(r.answers) >= 10
    for a in r.answers:
        assert a.value in reader.ALLOWED[a.field], a
        assert a.quote.lower() in text.lower(), a


def test_two_answers_for_one_thing_cancel_out():
    r = read("AC last year and also last month")
    assert "w_ac" not in r.state() and r.dropped
    r = read("We have AC in two rooms. One got serviced in April, I don't remember the other.")
    assert "w_ac" not in r.state()


def test_no_date_for_something_not_owned():
    r = reader.check({"has_ac": [(False, "no AC", "model", (0, 2))], "w_ac": [("~1 year", "AC last year", "model", (0, 3))]},
                     "no AC. AC last year", reader.Reading(), None)
    assert r.state() == {"has_ac": False}


def test_booking_beats_the_description():
    r = read("AC serviced last year", booked="ac")
    assert "w_ac" not in r.state() and any("booking" in why for _, why in r.dropped)


def test_values_outside_the_card_are_rejected():
    r = reader.check({"hard": [("Maybe", "hard water", "model", (0, 2))]}, "hard water", reader.Reading(), None)
    assert not r.answers and r.dropped


def test_quote_must_be_in_the_text():
    r = reader.check({"pests_p": [("Yes", "termites", "model", (0, 1))]}, "we have cockroaches", reader.Reading(), None)
    assert not r.answers


def test_dates_round_towards_less_overdue():
    assert reader.bucket(9) == "~6 months" and reader.bucket(1.4) == "This month" and reader.bucket(15) == "Over a year"


def test_rhythm_only_for_the_deep_clean():
    assert read("deep clean every 3 months").state() == {"rhythm": "Every 3 months"}
    assert read("Deep cleaning every 18 months").state() == {"rhythm": "Custom", "rhythm_months": 18}
    assert "rhythm" not in read("AC filters every 2 weeks").state()


def test_pets_or_kids():
    assert read("we have a labrador").state()["sofa_who"] == "Pets"
    assert read("toddler at home").state()["sofa_who"] == "Small kids"
    assert read("no pets or kids").state()["sofa_who"] == "Neither"
    assert "sofa_who" not in read("no pets").state()          # small kids not ruled out, so the card still asks
    assert "sofa_who" not in read("my 15 year old son").state()


def test_leather_sofa_needs_no_deep_clean():
    assert "has_sofa" not in read("The sofa is leather.").state()


def test_age_is_not_a_date():
    s = read("geyser is 2 yrs old, never serviced").state()
    assert s["w_geyser"] == "Don't know"


def test_a_place_you_moved_to_is_not_a_service_date():
    assert read("We have an AC. Moved here last year.").state() == {"has_ac": True}


def test_audit_passes_on_real_readings_and_reports_clashes():
    t = date(2026, 12, 11)
    for text, booked in [("We have an AC, last serviced in March. Kent RO, filter changed 6 months back. We rent.", None),
                         ("RO filter just changed today. AC serviced 8 months ago.", "ro"),
                         ("AC nahi hai, geyser 1 saal pehle service hua", None), ("", None)]:
        r = reader.read(text, t, booked=booked)
        checks = reader.audit(r, text, booked)
        assert [c[0] for c in checks] == reader.AUDIT and all(ok for _, ok, _ in checks), checks
    text = "Geyser pichle saal October mein service hua tha"
    r = reader.read(text, t)
    assert any("two different answers" in c[2] or "1 thing" in c[2] for c in reader.audit(r, text))


def test_audit_catches_a_bad_answer():
    r = reader.Reading(answers=[reader.Answer("w_ac", "Last Tuesday", "AC serviced", "model"),
                                reader.Answer("has_ro", True, "kent purifier", "model")])
    checks = dict((c, ok) for c, ok, _ in reader.audit(r, "AC serviced last week"))
    assert checks["Allowed answers only"] is False and checks["Word for word"] is False

"""Run from the helper folder:  python -m pytest -q tests"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import care, coverage, ics, problems, router, tools  # noqa: E402
from core.home import Home, next_window  # noqa: E402

TODAY = date(2026, 11, 29)


def status(home, key, today=TODAY):
    return next(i for i in care.care_list(home, today) if i.key == key).status


# ---------- care list: honest dates, no invented needs
def test_unknown_dates_are_not_sure_not_due():
    h = Home(last={})
    for key in ("ro", "geyser", "sofa", "deep_clean"):
        assert status(h, key) == care.NOT_SURE


def test_pest_control_only_when_pests_seen():
    assert status(Home(pests_seen=False), "pest") == care.NOT_NEEDED
    assert status(Home(pests_seen=True), "pest") == care.DUE_NOW
    assert status(Home(pests_seen=True, last={"pest": "1 month ago"}), "pest") == care.NOT_NEEDED


def test_ac_window_depends_on_city():
    south = next(i for i in care.care_list(Home(city="Bengaluru", last={"ac": "About a year ago"}), TODAY)
                 if i.key == "ac")
    north = next(i for i in care.care_list(Home(city="Delhi NCR", last={"ac": "About a year ago"}), TODAY)
                 if i.key == "ac")
    assert south.due == date(2027, 2, 1) and south.status == care.DUE_SOON
    assert north.due == date(2027, 3, 1) and north.status == care.LATER


def test_recent_ac_service_covers_next_summer():
    assert status(Home(city="Chennai", last={"ac": "2 months ago"}), "ac") == care.NOT_NEEDED


def test_ac_inside_window_is_due_now():
    assert status(Home(city="Bengaluru", last={"ac": "About a year ago"}), "ac", date(2027, 2, 10)) == care.DUE_NOW


def test_ro_due_six_months_after_last():
    item = next(i for i in care.care_list(Home(last={"ro": "5 months ago"}), TODAY) if i.key == "ro")
    assert item.status == care.DUE_SOON


def test_hard_water_halves_geyser_gap():
    soft = Home(hard_water="No", last={"geyser": "8 months ago"})
    hard = Home(hard_water="Yes", last={"geyser": "8 months ago"})
    assert status(soft, "geyser") in (care.DUE_SOON, care.LATER)
    assert status(hard, "geyser") == care.DUE_NOW


def test_pets_shorten_sofa_gap():
    assert status(Home(has_pets=True, last={"sofa": "4 months ago"}), "sofa") == care.DUE_NOW
    assert status(Home(has_pets=False, last={"sofa": "4 months ago"}), "sofa") == care.LATER


def test_salon_only_with_customers_rhythm():
    keys = [i.key for i in care.care_list(Home(salon_rhythm="No fixed gap", last={"salon": "2 months ago"}), TODAY)]
    assert "salon" not in keys
    assert status(Home(salon_rhythm="Every 6 weeks", last={"salon": "2 months ago"}), "salon") == care.DUE_NOW


def test_deep_clean_only_when_needed_is_not_tracked():
    assert status(Home(deep_clean_rhythm="Only when it's needed"), "deep_clean") == care.NOT_NEEDED


def test_rented_water_tank_points_to_landlord():
    item = next(i for i in care.care_list(Home(owned=False), TODAY) if i.key == "tank")
    assert item.status == care.ASK_OTHERS and "landlord" in item.why


def test_every_item_has_a_reason():
    for i in care.care_list(Home(has_chimney=True, last={"ac": "1 month ago"}), TODAY):
        assert len(i.why) > 20


def test_next_window_rolls_to_next_year():
    assert next_window(((2, 1), (3, 15)), date(2026, 5, 1))[0] == date(2027, 2, 1)
    assert next_window(((2, 1), (3, 15)), date(2026, 2, 10))[0] == date(2026, 2, 1)


# ---------- router: right tool, safety first
def test_safety_always_wins():
    for text in ("I smell gas", "switch is sparking", "burning smell from socket", "fridge gives a small current"):
        assert router.decide(text).tool == "safety", text


def test_out_of_scope_requests():
    for text in ("book AC service tomorrow", "how much does deep cleaning cost", "cancel my booking",
                 "message the plumber", "any coupon"):
        assert router.decide(text).tool == "out_of_scope", text


def test_model_routes_common_questions():
    assert router.decide("my geyser isn't heating").tool == "triage"
    assert router.decide("how often should the RO be serviced").tool == "due"
    assert router.decide("what should happen during an AC service").tool == "checklist"
    assert router.decide("does urban company do sofa cleaning").tool == "coverage"


# ---------- tools: answers that don't push
def test_triage_tries_first_and_only_needs_pro_when_it_should():
    a = tools.triage("ac remote not working")
    assert a.problem == "ac_remote" and not a.recommends_pro and "Try first" in a.lines[1] and "probably don't need anyone" in a.lines[0]
    b = tools.triage("ceiling fan hums but won't spin")
    assert b.recommends_pro


def test_triage_never_picks_a_safety_problem_without_safety_words():
    assert tools.triage("ac se smell aa rahi hai").problem == "ac_smell"


def test_gas_refill_question_gets_the_red_flag():
    a = tools.checklist("technician says AC gas is low, needs refill")
    assert "gas refill" in a.lines[0].lower()


def test_coverage_says_when_not_listed():
    assert tools.where("does urban company do gardening").title.startswith("I couldn't find")
    tank = tools.where("does urban company clean water tanks")
    assert tank.title.startswith("Yes") and "Plumber" in tank.lines[0]
    assert "Plumber" in tools.where("water tank cleaning").lines[0]          # not read as home cleaning
    assert "Car Spa" in tools.where("can UC clean my car").lines[0]
    assert "InstaHelp" in tools.where("do they have a cook or maid").lines[0]
    assert tools.where("my car ac is not cooling").title.startswith("I couldn't find")   # car repair isn't listed
    assert "Electrician" in tools.where("can I get an electrician on urban company").lines[0]
    assert coverage.find("door lock broken")[0] == "carpentry"


def test_out_of_scope_never_mentions_a_price():
    a = tools.out_of_scope("how much is AC service")
    assert "₹" not in a.lines[0] and "don't show prices" in a.lines[0]


def test_due_answer_uses_the_home():
    a = tools.due("when should I service my AC", Home(city="Bengaluru", last={"ac": "About a year ago"}), TODAY)
    assert "1 Feb 2027" in a.lines[0]


# ---------- calendar file
def test_calendar_file_has_only_dated_items():
    h = Home(city="Bengaluru", pests_seen=False, last={"ac": "About a year ago", "ro": "5 months ago"})
    items = care.care_list(h, TODAY)
    text = ics.build(items, TODAY)
    assert text.startswith("BEGIN:VCALENDAR") and text.count("BEGIN:VEVENT") == len(ics.reminders(items, TODAY))
    assert "Pest control" not in text


def test_problem_matcher_reads_hinglish():
    assert problems.match("nal se paani tapak raha hai", 1)[0][0] == "tap_drip"
    assert problems.match("geyser garam nahi kar raha", 1)[0][0] == "geyser_cold"


def test_tripping_beats_smell_and_needs_no_smell_word():
    assert problems.match("my AC trips the power when it starts", 1)[0][0] == "mcb_trips"
    assert problems.match("the fridge makes the trip switch fall", 1)[0][0] == "mcb_trips"
    assert problems.match("smell when ac starts", 1)[0][0] == "ac_smell"
    assert problems.match("AC stinks after the rains", 1)[0][0] == "ac_smell"
    assert problems.match("nal se paani tapak raha hai", 1)[0][0] == "tap_drip"


def test_hinglish_safety_and_scope_words():
    for q in ("switch board se chingari nikli", "plug se dhuan nikal raha hai", "cylinder ke paas se sss ki awaaz aa rahi hai",
              "geyser chhoone pe current ka jhatka laga", "kitchen mein gas ki boo aa rahi hai"):
        assert router.decide(q).tool == "safety", q
    for q in ("kal subah 10 baje ka slot book kar do", "bathroom cleaning ka rate kya hai", "technician ka number de do",
              "meri booking cancel kar do", "AC service ke kitne paise lagenge"):
        assert router.decide(q).tool == "out_of_scope", q
    assert router.decide("AC ki servicing kitne mahine mein karwani chahiye").tool != "out_of_scope"   # not a price question

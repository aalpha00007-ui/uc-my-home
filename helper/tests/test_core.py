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
    for h in (Home(has_chimney=True, last={}), Home(has_chimney=True, last={k: "Never, or I don't remember" for k in
                                                       ("ac", "ro", "geyser", "chimney", "sofa", "deep_clean")})):
        for key in ("ac", "ro", "geyser", "chimney", "sofa", "deep_clean"):
            assert status(h, key) == care.NOT_SURE, key
    # also inside the summer window, when a known date would be due now
    assert status(Home(city="Bengaluru", last={}), "ac", date(2027, 2, 10)) == care.NOT_SURE


def test_unknown_ac_says_when_to_check_and_can_be_reminded():
    ac = next(i for i in care.care_list(Home(city="Pune", last={}), TODAY) if i.key == "ac")
    assert ac.status == care.NOT_SURE and ac.due == date(2027, 2, 15) and ac.signs
    assert [i.key for _, i in ics.reminders([ac], TODAY)] == ["ac"]


def test_no_answer_is_not_called_dont_remember():
    item = next(i for i in care.care_list(Home(last={}), TODAY) if i.key == "ro")
    assert "don't remember" not in item.why and "No date yet" in item.why
    item = next(i for i in care.care_list(Home(last={"ro": "Never, or I don't remember"}), TODAY) if i.key == "ro")
    assert "don't remember" in item.why


def test_pest_control_only_when_pests_seen():
    assert status(Home(pests_seen=False), "pest") == care.NOT_NEEDED
    assert status(Home(pests_seen=None), "pest") == care.NOT_NEEDED
    assert status(Home(pests_seen=True), "pest") == care.DUE_NOW
    assert status(Home(pests_seen=True, last={"pest": "1 month ago"}), "pest") == care.NOT_NEEDED


def test_just_had_pest_control_doesnt_claim_no_pests():
    for seen in (None, False, True):
        item = next(i for i in care.care_list(Home(pests_seen=seen, last={"pest": "This month"}), TODAY)
                    if i.key == "pest")
        assert item.status == care.NOT_NEEDED and "haven't seen" not in item.why and "this month" in item.why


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


def test_ro_due_a_year_after_last():   # KENT: new filters about once a year
    assert status(Home(last={"ro": "5 months ago"}), "ro") == care.LATER
    assert status(Home(last={"ro": "About a year ago"}), "ro") == care.DUE_NOW


def test_hard_water_halves_geyser_gap():
    soft = Home(hard_water="No", last={"geyser": "8 months ago"})
    hard = Home(hard_water="Yes", last={"geyser": "8 months ago"})
    assert status(soft, "geyser") in (care.DUE_SOON, care.LATER)
    assert status(hard, "geyser") == care.DUE_NOW


def test_pets_or_kids_shorten_sofa_gap():   # NoBroker: every 3-4 months with pets or kids, else 6-12 months
    assert status(Home(has_pets=True, last={"sofa": "4 months ago"}), "sofa") == care.DUE_NOW
    assert status(Home(household="Family with kids", last={"sofa": "4 months ago"}), "sofa") == care.DUE_NOW
    assert status(Home(has_pets=False, last={"sofa": "4 months ago"}), "sofa") == care.LATER


def test_chimney_gap_follows_croma():   # technician clean every 3-4 months
    assert status(Home(has_chimney=True, cooks_fried=True, last={"chimney": "3 months ago"}), "chimney") == care.DUE_NOW
    assert status(Home(has_chimney=True, cooks_fried=False, last={"chimney": "3 months ago"}), "chimney") == care.DUE_SOON


def test_washer_tip_only_with_a_washing_machine():
    assert "washer" not in [i.key for i in care.care_list(Home(has_washer=False), TODAY)]
    assert "washer" in [i.key for i in care.care_list(Home(has_washer=True), TODAY)]


def test_one_ac_is_not_called_1_ac():
    item = next(i for i in care.care_list(Home(last={"ac": "This month"}), TODAY) if i.key == "ac")
    assert "Your AC had" in item.why


def test_salon_only_with_customers_rhythm():
    keys = [i.key for i in care.care_list(Home(salon_rhythm="No fixed gap", last={"salon": "2 months ago"}), TODAY)]
    assert "salon" not in keys
    assert status(Home(salon_rhythm="Every 6 weeks", last={"salon": "2 months ago"}), "salon") == care.DUE_NOW


def test_deep_clean_only_when_needed_is_not_tracked():
    assert status(Home(deep_clean_rhythm="Only when it's needed"), "deep_clean") == care.NOT_NEEDED


def test_rented_water_tank_points_to_landlord():
    item = next(i for i in care.care_list(Home(owned=False), TODAY) if i.key == "tank")
    assert item.status == care.ASK_OTHERS and "landlord" in item.why


# ---------- unanswered questions: nothing pre-picked, nothing claimed
def test_deep_clean_rhythm_not_given_means_no_date():
    # Just had a deep clean but hasn't said how often they like one: no invented 4-month date.
    item = next(i for i in care.care_list(Home(last={"deep_clean": "This month"}), TODAY) if i.key == "deep_clean")
    assert item.status == care.NOT_SURE and item.due is None and "how often" in item.why
    assert not ics.reminders([item], TODAY)
    # Once they pick one, the date follows it.
    picked = Home(deep_clean_rhythm="Every 4 months", last={"deep_clean": "This month"})
    assert status(picked, "deep_clean") == care.LATER
    assert status(Home(deep_clean_rhythm="Every 2 months", last={"deep_clean": "This month"}), "deep_clean") == \
        care.DUE_SOON


def test_tank_does_not_assume_rented_or_owned():
    item = next(i for i in care.care_list(Home(), TODAY) if i.key == "tank")
    assert item.status == care.ASK_OTHERS and "rented home" not in item.why and "rent or own" in item.why


def test_chimney_and_sofa_do_not_claim_unanswered_answers():
    chimney = next(i for i in care.care_list(Home(has_chimney=True, last={"chimney": "1 month ago"}), TODAY)
                   if i.key == "chimney")
    assert "With lighter cooking" not in chimney.why and "tap below" in chimney.why
    sofa = next(i for i in care.care_list(Home(last={"sofa": "4 months ago"}), TODAY) if i.key == "sofa")
    assert "a home like yours" not in sofa.why and "tap below" in sofa.why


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
def test_calendar_lines_are_folded():
    h = Home(city="Bengaluru", last={"ac": "About a year ago", "ro": "5 months ago"})
    text = ics.build(care.care_list(h, TODAY), TODAY)
    assert max(len(line.encode()) for line in text.split("\r\n")) <= 75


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

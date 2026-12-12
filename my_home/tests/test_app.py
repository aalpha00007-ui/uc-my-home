"""Runs the app headless and walks the steps, for the research scenario and for the customer's own home.
Run from the my_home folder:  python -m pytest -q tests"""
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
SCENARIO, OWN = "An example home from the survey", "My own home"


def start():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def texts(at) -> str:
    return " ".join(m.value for m in at.markdown) + " " + " ".join(c.value for c in at.caption)


def show(at):
    next(b for b in at.button if b.label == "Show what's due next").click().run()
    assert not at.exception


def test_opens_on_the_research_scenario_with_the_steps_and_both_tabs():
    at = start()
    assert [t.label for t in at.tabs] == ["Try it", "How it works and how it's checked"]
    assert "How to try it" in at.info[1].value
    assert at.radio(key="start").options == [SCENARIO, OWN] and at.radio(key="start").value == SCENARIO
    assert not at.selectbox                                              # one scenario, nothing to pick
    assert "Scenario:" in texts(at) and "A composite, not one real customer" in texts(at)
    assert at.text_area(key="desc").value.startswith("We have an AC")
    assert "3. What's due next" not in [h.value for h in at.header]      # nothing shown before step 3


def test_no_user_test_part():
    at = start()
    show(at)
    assert not any("Session log" in e.label for e in at.expander)
    assert "Could you finish the task?" not in [r.label for r in at.radio]
    assert "User testing" not in texts(at)


def test_scenario_reads_the_words_and_shows_the_list():
    at = start()
    show(at)
    t = texts(at)
    assert "What I read from your words" in t and "“Kent RO”" in t
    assert all(ok for _, ok, _ in at.session_state["reading"]["checks"])
    assert any(e.label.startswith("Quality checks: 6 of 6 passed") for e in at.expander)
    assert "3. What's due next" in [h.value for h in at.header]
    assert [m.label for m in at.metric][:3] == ["Due in the next 90 days", "Not sure: check the signs",
                                                "Nothing to book now"]
    assert "Your home in Delhi NCR" in t and "After this job" in t and "Your next 3" in t
    assert set(at.pills(key="kit").value) == {"AC", "Water purifier", "Geyser", "Fabric sofa"}


def test_own_home_with_taps_only():
    at = start()
    at.radio(key="start").set_value(OWN).run()
    assert not at.exception and at.text_area(key="desc").value == ""
    at.selectbox(key="job_w").set_value("AC service or repair").run()
    at.selectbox(key="city_w").set_value("Delhi NCR").run()
    at.pills(key="kit").set_value(["AC", "Geyser"]).run()
    show(at)
    t = texts(at)
    assert "What I read from your words" not in t and "AC service" in t and "Geyser check-up" in t
    at.pills(key="w_geyser").set_value("~1 year").run()
    assert not at.exception
    nn = [b for b in at.button if b.label == "Not needed"]
    if nn:
        nn[0].click().run()
        assert not at.exception and any(b.label == "Undo" for b in at.button)


def test_a_new_description_replaces_the_old_answers():
    at = start()
    at.radio(key="start").set_value(OWN).run()
    at.selectbox(key="job_w").set_value("AC service or repair").run()
    at.selectbox(key="city_w").set_value("Delhi NCR").run()
    at.text_area(key="desc").set_value("We have a fabric sofa, cleaned about a year ago. We have two dogs.").run()
    show(at)
    old = set(at.session_state["read_set"]["fields"])
    assert "Fabric sofa" in at.pills(key="kit").value and old
    at.text_area(key="desc").set_value("Just an AC at home, serviced 4 months ago.").run()
    show(at)
    assert not at.exception
    assert "Fabric sofa" not in at.pills(key="kit").value and "AC" in at.pills(key="kit").value
    for fld in old - set(at.session_state["read_set"]["fields"]):
        assert fld not in at.session_state                               # nothing from the first words is left


def test_a_tap_survives_a_new_description():
    at = start()
    at.radio(key="start").set_value(OWN).run()
    at.selectbox(key="job_w").set_value("AC service or repair").run()
    at.selectbox(key="city_w").set_value("Delhi NCR").run()
    at.pills(key="kit").set_value(["Geyser"]).run()
    at.text_area(key="desc").set_value("We have a fabric sofa, cleaned about a year ago.").run()
    show(at)
    at.text_area(key="desc").set_value("Just an AC at home, serviced 4 months ago.").run()
    show(at)
    kit = at.pills(key="kit").value
    assert "Geyser" in kit and "AC" in kit and "Fabric sofa" not in kit


def test_switching_back_to_the_scenario_starts_clean():
    at = start()
    show(at)
    at.radio(key="start").set_value(OWN).run()
    at.radio(key="start").set_value(SCENARIO).run()
    assert not at.exception
    assert at.text_area(key="desc").value.startswith("We have an AC") and not at.pills(key="kit").value


def test_quality_tab_shows_golden_set_and_status():
    at = start()
    vals = {m.label: m.value for m in at.metric}
    assert (vals["Relevance and speaker right"], vals["Nothing made up"], vals["Every answer right"]) == ("17 of 20", "16 of 20", "12 of 20")
    assert "gemini-3.6-flash" in texts(at)
    assert "93 of 97" in texts(at) and "AI reader: ready" in texts(at)


def test_golden_set_table_has_one_row_per_post():
    at = start()
    df = at.dataframe[-1].value
    assert list(df.columns) == ["id", "post", "expected", "got", "pass", "note"]
    assert df["id"].tolist() == [f"G{i:02d}" for i in range(1, 21)]
    assert (df["pass"] == (df["expected"] == df["got"])).all()
    mine = pd.read_csv(Path(__file__).parents[2] / "data" / "golden_labels.csv")
    expected = [f"{'relevant' if r == 'Yes' else 'not relevant'} · {s.lower()}"
                for r, s in zip(mine["hand_relevant"], mine["hand_speaker"])]
    assert df["expected"].tolist() == expected  # my labels, as I ticked them


def test_golden_set_is_all_in_english():
    df = start().dataframe[-1].value
    assert df["post"].map(lambda t: all(ch.isascii() for ch in t if ch.isalpha())).all()  # English letters only
    translated = df[df["post"].str.contains("(translated from", regex=False)]
    assert sorted(translated["id"]) == ["G01", "G04", "G08", "G12"]


def test_golden_set_matches_the_discovery_dashboard():
    """My Home and the discovery dashboard score the engine prompt's golden-set labels with the same code, so they
    show the same numbers."""
    import sys
    root = Path(__file__).parents[2]
    sys.path.insert(0, str(root))
    from engine import analysis as A
    gold = pd.read_csv(root / "data" / "golden_labels.csv", dtype=str, keep_default_na=False)
    records = pd.read_csv(root / "data" / "records.csv", dtype=str, keep_default_na=False)
    rerun = pd.read_csv(root / "data" / "golden_rerun.csv", dtype=str, keep_default_na=False)
    dashboard = A.golden_summary(A.golden_cases(gold, A.prepare(rerun, records)))
    shown = pd.read_csv(root / "my_home" / "eval" / "golden_set.csv", keep_default_na=False)
    assert (dashboard["cases_passed"], dashboard["right_behaviour"], dashboard["all_checks"]) == (
        int(shown["pass"].sum()), int(shown["right_behaviour"].sum()), int(shown["all_checks"].sum()))
    assert dashboard["agree"] == int(shown["agree"].sum()) and dashboard["answers"] == int(shown["answers"].sum())
    assert shown["record_id"].tolist() == gold["record_id"].tolist()

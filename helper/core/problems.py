"""Common problems at home: what to try first, when a professional is really needed, and who to call.

`need` says how often a professional is actually needed:
  "no"    - a safe check by the customer usually fixes it
  "maybe" - try the checks first; call someone only if they don't work
  "yes"   - needs a professional (or the landlord)
`safety` problems skip all of that: stop, make it safe, call for help.
The matcher reads the customer's own words (English or Hinglish) and finds the closest problem.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import make_union


@dataclass
class Problem:
    key: str
    title: str
    phrases: list
    try_first: list
    call_if: list
    pro: str
    cover: str                      # key in coverage.COVERAGE
    need: str = "maybe"
    care: str | None = None         # checklist key in care.CHECKLIST
    red_flags: list = field(default_factory=list)
    safety: bool = False


PROBLEMS = [
    Problem("ac_not_cooling", "AC isn't cooling well",
            ["ac not cooling", "ac cooling kam hai", "ac thanda nahi kar raha", "ac blowing warm air",
             "room not getting cold with ac", "ac running but no cooling", "ac weak cooling"],
            ["Check the remote is on Cool mode at 24°C, not Fan or Dry", "Slide out the filters and rinse them",
             "Check the outdoor unit's fan is spinning and nothing blocks it", "Close doors and windows, then wait 20 minutes"],
            ["Still not cooling 30 minutes after cleaning the filters", "Ice on the pipes", "The outdoor unit is silent"],
            "AC technician", "ac", "maybe", "ac",
            ["A gas refill with no pressure reading or leak check"]),
    Problem("ac_leak", "AC is dripping water inside",
            ["ac dripping water", "water leaking from ac indoor unit", "ac se paani tapak raha hai", "ac leaking water on wall"],
            ["Clean the filters (a blocked filter freezes the coil, which then drips)",
             "Check the drain pipe outside isn't kinked, blocked or pointing upwards"],
            ["It keeps dripping after cleaning the filters", "Water runs down the wall"],
            "AC technician", "ac", "maybe", "ac"),
    Problem("ac_smell", "AC smells musty",
            ["ac smells bad", "ac musty smell", "ac se badbu aa rahi hai", "smell when ac starts"],
            ["Rinse the filters and dry them fully", "Run the AC on Fan mode for 10 minutes after use to dry the coil"],
            ["The smell stays after cleaning the filters"], "AC technician", "ac", "maybe", "ac"),
    Problem("sofa_smell", "Sofa or mattress smells musty",
            ["sofa smells bad", "sofa se badbu aa rahi hai", "mattress smells", "couch smells musty", "gadde se smell aa rahi hai"],
            ["Open windows and let it dry in sunlight for a few hours", "Sprinkle baking soda, leave 2 hours, then vacuum",
             "Check for damp patches or spills underneath"],
            ["The smell stays after airing and vacuuming", "You see mould or a stain that keeps spreading"],
            "Sofa and mattress cleaning professional", "sofa", "maybe", "sofa"),
    Problem("ac_remote", "AC won't respond to the remote",
            ["ac remote not working", "ac not turning on with remote", "remote se ac on nahi ho raha"],
            ["Change the remote's batteries", "Check the AC's own MCB or plug switch is on",
             "Press the small manual button on the indoor unit"],
            ["It doesn't turn on with the manual button either"], "AC technician", "ac", "no", "ac"),
    Problem("tap_drip", "Tap is dripping",
            ["tap dripping", "tap leaking", "nal tapak raha hai", "tap won't stop dripping", "faucet leaking"],
            ["Close the angle valve under the sink to stop the drip for now",
             "Check the tap is fully closed, not just stiff"],
            ["It still drips when fully closed (worn washer or cartridge)"], "Plumber", "plumbing", "yes", "plumbing"),
    Problem("flush_running", "Toilet flush keeps running",
            ["flush keeps running", "toilet tank always filling", "flush se paani band nahi ho raha", "toilet keeps running"],
            ["Open the tank lid and lift the float: if the water stops, bend or adjust the float lower",
             "Check the flap at the bottom sits flat"], ["It keeps running after adjusting the float"],
            "Plumber", "plumbing", "maybe", "plumbing"),
    Problem("drain_blocked", "Sink or drain is blocked",
            ["sink blocked", "drain clogged", "water not draining in bathroom", "kitchen sink jam", "nali band ho gayi"],
            ["Remove the hair or food from the drain cover", "Pour very hot water, then use a plunger",
             "Don't use acid: it damages pipes"], ["Water still doesn't drain after plunging", "More than one drain is blocked"],
            "Plumber", "plumbing", "maybe", "plumbing"),
    Problem("low_pressure", "Low water pressure from one tap",
            ["low water pressure", "tap water flow slow", "paani dheere aa raha hai", "weak water flow from tap"],
            ["Unscrew the tap's tip (aerator) and rinse out the grit", "Check other taps: if all are slow, check the tank level"],
            ["Only one tap is slow even after cleaning the tip"], "Plumber", "plumbing", "no", "plumbing"),
    Problem("geyser_cold", "Geyser isn't heating",
            ["geyser not heating", "geyser garam nahi kar raha", "no hot water from geyser", "water heater not working",
             "geyser water still cold", "geyser on but water cold"],
            ["Check the geyser's switch and MCB are on", "Check the thermostat knob hasn't been turned down",
             "Wait 20–30 minutes after switching on"],
            ["Still cold after 30 minutes", "The MCB trips when you switch it on"], "Geyser technician", "geyser",
            "maybe", "geyser"),
    Problem("geyser_leak", "Geyser is leaking",
            ["geyser leaking", "water heater leaking", "geyser se paani nikal raha hai", "water dripping from geyser"],
            ["Switch off the geyser's power at the MCB first", "Close the cold-water valve to the geyser"],
            ["Any leak from the tank or near the wiring"], "Geyser technician", "geyser", "yes", "geyser"),
    Problem("ro_taste", "Purified water tastes odd or flows slowly",
            ["ro water taste salty", "purifier water tastes bad", "ro water flow slow", "ro ka paani kadwa hai",
             "water purifier smell"],
            ["Check the purifier's filter light or display", "Check the tank isn't just empty after heavy use",
             "If you have a TDS meter, test the purified water"],
            ["Taste or smell stays for more than a day", "Flow is very slow even with a full tap supply"],
            "Water purifier technician", "ro", "maybe", "ro",
            ["Changing every filter and the membrane without a TDS reading"]),
    Problem("washer_drain", "Washing machine won't drain",
            ["washing machine not draining", "water stuck in washing machine", "machine me paani reh gaya"],
            ["Check the drain hose isn't kinked or lifted too high", "Clean the drain filter (small door at the front, bottom)",
             "Run a drain-and-spin cycle"], ["It still won't drain", "An error code keeps coming back"],
            "Washing machine technician", "washer", "maybe", "washer"),
    Problem("washer_shake", "Washing machine shakes a lot",
            ["washing machine shaking", "machine vibrating and moving", "washing machine making loud noise while spinning"],
            ["Spread the clothes evenly; don't overload", "Adjust the feet so the machine sits level",
             "Remove transit bolts if the machine is new"], ["It shakes with a small, even load"],
            "Washing machine technician", "washer", "no", "washer"),
    Problem("fridge_warm", "Fridge isn't cooling",
            ["fridge not cooling", "fridge thanda nahi kar raha", "refrigerator warm", "freezer not freezing"],
            ["Check the temperature setting", "Leave a hand's gap behind the fridge for air",
             "Check the door seal closes on a sheet of paper", "Don't overpack the shelves"],
            ["Still warm after 24 hours", "The compressor clicks on and off"], "Fridge technician", "fridge", "maybe"),
    Problem("fan_slow", "Ceiling fan is slow or won't start",
            ["fan slow", "ceiling fan not working", "pankha dheere chal raha hai", "fan humming but not spinning"],
            ["Try the regulator at full speed", "Check the switch and the MCB"],
            ["It hums but won't spin (often the capacitor)", "It wobbles a lot"], "Electrician", "electric", "yes",
            "electric"),
    Problem("mcb_trips", "MCB keeps tripping",
            ["mcb keeps tripping", "light keeps going off in one room", "bijli baar baar ja rahi hai", "trip switch keeps falling",
             "power goes off when I switch on an appliance", "appliance trips the mcb when it starts"],
            ["Unplug everything on that circuit, reset the MCB, then plug things back one at a time to find the culprit",
             "If one appliance (AC, geyser, iron) trips it every time, stop using that appliance until it's checked"],
            ["It trips with nothing plugged in", "It trips more than once a day"], "Electrician", "electric", "yes",
            "electric"),
    Problem("door_loose", "Door or cupboard hinge is loose",
            ["cupboard door loose", "door hinge loose", "wardrobe door hanging", "almirah ka darwaza dheela"],
            ["Tighten the hinge screws with a screwdriver", "If a screw spins freely, a slightly longer screw often holds"],
            ["The wood around the hinge is broken"], "Carpenter", "carpentry", "no"),
    Problem("door_lock", "Door lock is stuck or broken",
            ["door lock stuck", "key not turning", "lock jam ho gaya", "door won't lock"],
            ["Spray a little lubricant into the keyhole and turn the key gently"],
            ["The key still won't turn", "The lock is broken"], "Carpenter", "carpentry", "maybe"),
    Problem("cockroaches", "Cockroaches in the kitchen",
            ["cockroaches in kitchen", "cockroach problem", "kitchen me cockroach", "seeing roaches at night"],
            ["Seal food and wipe the counters at night", "Fix any dripping tap: cockroaches need water",
             "Cover drains at night"], ["You see them every night, or in more than one room"], "Pest control",
            "pest", "maybe", "pest"),
    Problem("bed_bugs", "Bed bugs",
            ["bed bugs", "bites on body after sleeping", "khatmal", "bugs in mattress"],
            ["Wash sheets on the hottest setting", "Check the mattress seams for small dark spots"],
            ["You find them in the mattress or bed frame"], "Pest control", "pest", "yes", "pest"),
    Problem("seepage", "Damp patch or seepage on a wall",
            ["seepage on wall", "damp wall", "deewar me seelan", "paint peeling with water", "wall wet patch"],
            ["Check the bathroom or pipe on the other side of the wall",
             "In a rented home, tell your landlord first: it's usually theirs to fix"],
            ["The patch keeps growing", "It's below a bathroom or terrace"], "Waterproofing expert", "painting", "yes"),
    Problem("chimney_weak", "Chimney suction is weak",
            ["chimney suction weak", "chimney not pulling smoke", "kitchen full of smoke with chimney on"],
            ["Soak the filters in hot soapy water for 20 minutes and scrub", "Check the duct pipe isn't bent"],
            ["Still weak after cleaning the filters"], "Chimney technician", "chimney", "maybe", "chimney"),
    # ---- safety: stop first, no booking talk
    Problem("gas_smell", "Gas smell",
            ["smell of gas", "gas leak", "gas ki smell aa rahi hai", "lpg leaking", "smells like gas in kitchen"],
            ["Don't switch any light or appliance on or off", "Close the regulator and the cylinder valve",
             "Open doors and windows and leave the room",
             "From outside, call the LPG emergency helpline 1906 (24x7) or your gas distributor"],
            [], "LPG emergency helpline 1906", "", "yes", safety=True),
    Problem("sparks", "Sparks, burning smell or shock",
            ["switch sparking", "socket burning smell", "got electric shock", "current lag raha hai", "wire melting",
             "smoke from switch board"],
            ["Switch off the main MCB if you can do it safely", "Don't touch the switch, socket or wire",
             "If there is smoke or fire, leave and call 101 (fire) or 112"],
            [], "Electrician (after it's safe)", "electric", "yes", "electric", safety=True),
]
BY_KEY = {p.key: p for p in PROBLEMS}

# The thing each problem is about. Naming the thing is strong evidence; naming a different thing is evidence against.
AC = r"\b(ac|a\.c|air ?con\w*|split|aircon)\b"
THING = {
    "ac_not_cooling": AC, "ac_leak": AC, "ac_smell": AC, "ac_remote": AC,
    "tap_drip": r"\btaps?\b|\bnal\b|faucet", "flush_running": r"flush|toilet|commode",
    "drain_blocked": r"sink|drain|basin|nali|gutter", "low_pressure": r"pressure|flow|shower|paani dheere",
    "geyser_cold": r"geyser|water heater", "geyser_leak": r"geyser|water heater",
    "ro_taste": r"\bro\b|purifier|aquaguard|kent", "washer_drain": r"washing machine|washer|\bmachine",
    "washer_shake": r"washing machine|washer|\bmachine", "fridge_warm": r"fridge|refrigerator|freezer",
    "fan_slow": r"\bfan\b|pankha", "mcb_trips": r"mcb|trip\w*|bijli", "door_loose": r"hinge|cupboard|wardrobe|almirah",
    "door_lock": r"\block\b|\bkey\b", "cockroaches": r"cockroach|roach", "bed_bugs": r"bed ?bugs?|khatmal|bites",
    "seepage": r"\bwall|seepage|seelan|damp|deewar", "chimney_weak": r"chimney",
    "sofa_smell": r"sofa|couch|mattress|gadda|gadde", "gas_smell": r"\bgas\b|lpg", "sparks": r"spark|socket|switch|wire|shock|current",
}

# The symptom some problems are about. Naming the symptom is strong evidence, and for these problems it is needed:
# an AC that "trips the power" is a tripping problem, not a smell problem, even though both are about the AC.
SYMPTOM = {
    "ac_smell": r"smell|badbu|bad?boo|odou?r|stink|musty",
    "sofa_smell": r"smell|badbu|bad?boo|odou?r|stink|musty",
    "mcb_trips": r"\btrip\w*|\bmcb\b|power (goes|went|cuts|is cut|gets cut)|(goes|went|cuts) (off|out)|bijli"
                 r"|light (chali|ja|chal)",
}


# Smell problems differ only by the thing that smells, so naming a different thing counts against them.
SMELLS = {"ac_smell", "sofa_smell"}


@lru_cache(maxsize=1)
def _index():
    rows, owners = [], []
    for p in PROBLEMS:
        for phrase in [p.title] + p.phrases:
            rows.append(phrase.lower())
            owners.append(p.key)
    vec = make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                     TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True))
    matrix = vec.fit_transform(rows)
    return vec, matrix, owners


def match(text: str, k: int = 2) -> list[tuple[str, float]]:
    """Closest problems to the customer's words, best first, as (key, similarity 0-1)."""
    vec, matrix, owners = _index()
    sims = cosine_similarity(vec.transform([text.lower()]), matrix)[0]
    best: dict[str, float] = {}
    for owner, s in zip(owners, sims):
        best[owner] = max(best.get(owner, 0.0), float(s))
    t = text.lower()
    named = {key for key, pattern in THING.items() if re.search(pattern, t)}
    for key in best:
        symptom = SYMPTOM.get(key)
        symptom_hit = bool(symptom and re.search(symptom, t))
        if key in named:
            best[key] = min(1.0, best[key] + 0.30)
        elif named and (not symptom_hit or key in SMELLS):   # any appliance can trip the power, so naming one doesn't count against it
            best[key] = max(0.0, best[key] - 0.20)
        if symptom:
            best[key] = min(1.0, best[key] + 0.35) if symptom_hit else max(0.0, best[key] - 0.30)
    return sorted(best.items(), key=lambda x: -x[1])[:k]


MIN_MATCH = 0.30

"""The care list: what this home needs in the next 90 days, what it doesn't, and why.

Rules that keep it honest (and keep it from nudging people into services they don't need):
  1. Nothing is marked due without a reason built from the customer's own answers or their city's season.
  2. If we don't know when something was last done (the customer hasn't said, or can't remember), it is
     "Not sure", with signs to check, never "Due". Seasonal jobs say when to check, not that they are due.
  3. Pest control is only suggested when the customer has seen pests.
  4. Salon and deep cleaning follow the customer's own rhythm, not a rule we invent.
  5. Jobs that are usually the society's or landlord's are pointed there.
Intervals come from public guidance (makers' manuals and care guides), listed in SOURCES.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from datetime import date, timedelta

from .home import (RHYTHMS, SALON_RHYTHMS, SUMMER_PREP, WINTER_CITIES, WINTER_MONTHS, Home, months_ago,
                   next_window, nice)

DUE_NOW, DUE_SOON, NOT_SURE, LATER, HABIT, NOT_NEEDED, ASK_OTHERS = (
    "Due now", "Due in the next 90 days", "Not sure: check the signs", "Later", "Habit you can do yourself",
    "Not needed", "Check who handles it")
ORDER = [DUE_NOW, DUE_SOON, NOT_SURE, LATER, HABIT, NOT_NEEDED, ASK_OTHERS]
COOLING_MONTHS = {3, 4, 5, 6, 7, 8, 9, 10}

SOURCES = {
    "ac": ("Daikin India: clean filters every 2 weeks, check the unit before the cooling season",
           "https://daikinindia.com/node/32437"),
    "ac_year": ("Vijay Sales guide: service an AC at least once a year, before peak summer",
                "https://www.vijaysales.com/blog-listing/how-often-should-one-service-an-ac"),
    "ac_check": ("CEEW: 10-step guide to maintaining room ACs (what a technician should do)",
                 "https://www.ceew.in/sites/all/themes/ceew/images/CEEW-10-step-guide-to-maintain-room-ACs-16Aug19.pdf"),
    "ro": ("KENT: replace the filters about once a year (at most every 12 months)",
           "https://www.kent.co.in/blogs/blog/maintaining-your-ro-water-purifier"),
    "geyser": ("Voltas: annual geyser maintenance checklist", "https://www.voltas.com/blogs/articles/annual-maintenance-checklist-geyser"),
    "geyser_hard": ("Bajaj Finserv: service every 6 months where water is hard",
                    "https://www.bajajfinserv.in/why-should-you-get-your-water-heater-serviced"),
    "chimney": ("Croma: wash chimney filters every 2-3 weeks; technician clean every 3-4 months",
                "https://www.croma.com/unboxed/how-to-clean-a-chimney"),
    "pest": ("HiCare: how often a home needs general pest control (3-6 months, by risk)",
             "https://hicare.in/blogs/home-pest-control/how-often-should-you-get-general-pest-control-for-your-home"),
    "sofa": ("NoBroker: professional sofa cleaning every 6-12 months, every 3-4 months with pets or kids",
             "https://www.nobroker.in/blog/professional-sofa-cleaning-services"),
    "washer": ("LG: run the tub-clean cycle about once a month",
               "https://www.lg.com/ae/support/video-tutorials/CT20076046-20152666099638"),
    "tank": ("Sintex: clean water tanks every six months", "https://www.sintexonline.com/?p=21279"),
    "own": ("Your own rhythm, from your answers", ""),
}

SIGNS = {
    "ac": ["Cooling is weaker than last summer", "Water drips from the indoor unit", "A musty smell when it starts"],
    "ro": ["Water tastes different or salty", "Water flows slower than before", "The purifier's filter light is on"],
    "geyser": ["Takes longer to heat", "Rumbling or crackling sounds", "Rusty or smelly hot water", "The MCB trips"],
    "sofa": ["Stains or a smell that won't go", "Dust puffs up when you pat it"],
    "deep_clean": ["Hard-water marks on taps and tiles", "Grease on the kitchen tiles and exhaust fan"],
    "chimney": ["Smoke stays in the kitchen", "Oil drips from the filters"],
}

CHECKLIST = {
    "ac": ["Checks the voltage and earthing before starting", "Takes out and washes the filters",
           "Cleans the indoor coil and drain tray with a cover to catch the water",
           "Cleans the outdoor unit's coil and fan", "Pours water in the tray to show the drain pipe flows",
           "Measures the gas pressure before suggesting a refill (a refill with no pressure reading or leak check is a red flag)",
           "Runs the AC for 10 minutes and shows you cold air at the vent"],
    "ro": ["Tests TDS of tap water and of purified water, and tells you both numbers",
           "Shows you the old filters before changing them, and says why each one needs changing",
           "Changes the membrane only if purified-water TDS is high or the flow is very slow",
           "Cleans the storage tank", "Checks every joint for leaks before leaving"],
    "geyser": ["Switches off the power and water before opening it", "Drains and descales the tank and element",
               "Shows you the anode rod (it's replaced only if more than half is worn)",
               "Tests the pressure-relief valve and the thermostat", "Checks the earthing and the MCB"],
    "chimney": ["Soaks and degreases the filters, not just a wipe", "Cleans inside the hood and around the motor",
                "Checks the duct for oil build-up", "Shows you the suction is back before leaving"],
    "pest": ["Asks you to cover or remove food and utensils first",
             "Treats the kitchen, bathrooms and drains, including behind appliances",
             "Tells you how long to stay out and when to wipe surfaces",
             "Explains the follow-up visit and how long the protection lasts"],
    "sofa": ["Vacuums before shampooing", "Tests the cleaner on a hidden patch first",
             "Leaves it damp, not soaked, and tells you the drying time"],
    "deep_clean": ["Agrees what's included before starting (cabinets, exhaust fan, grout)",
                   "Scrubs tiles and grout with a machine or brush, not just a wipe",
                   "Removes hard-water marks from taps and fittings", "Walks you through each room before you sign off"],
    "salon": ["Opens single-use items in front of you", "Uses cleaned or sterilised tools",
              "Cleans up the area after"],
    "washer": ["Checks the drain filter and hose", "Levels the machine's feet", "Runs a short test cycle"],
    "electric": ["Switches off the MCB before touching wires", "Tests with a tester, not by touch",
                 "Shows you the old part they replaced"],
    "plumbing": ["Closes the valve before opening anything", "Runs the tap or flush to show no leak",
                 "Cleans up water and debris"],
}

TITLES = {"ac": "AC service", "ac_filter": "Wash the AC filters", "ro": "Water purifier check-up",
          "geyser": "Geyser check-up", "chimney": "Chimney deep clean", "chimney_filter": "Wash the chimney filters",
          "pest": "Pest control", "sofa": "Sofa deep clean", "deep_clean": "Home deep clean",
          "salon": "Salon visit", "washer": "Washing-machine tub clean", "tank": "Water tank cleaning"}


@dataclass
class Item:
    key: str
    title: str
    status: str
    why: str
    who: str = "A professional"           # "A professional", "You", "Your society or landlord"
    due: date | None = None
    signs: list = field(default_factory=list)
    source: tuple = ("", "")
    checklist_key: str | None = None

    @property
    def rank(self) -> int:
        return ORDER.index(self.status)


def unknown(home: Home, key: str, what: str) -> str:
    """Why an item has no date. 'Don't know' is the customer's answer; a missing answer is not."""
    if home.last.get(key):
        return f"You don't remember when the last {what} was."
    return f"No date yet for the last {what}: tap when it was done."


def by_date(key, title, due, today, why, **kw) -> Item:
    if due <= today:
        status = DUE_NOW
    elif (due - today).days <= 90:
        status = DUE_SOON
    else:
        status = LATER
    return Item(key, title, status, why, due=due, **kw)


def ac_item(home: Home, today: date) -> Item:
    start, end = next_window(SUMMER_PREP[home.zone], today)
    last = months_ago(home.last.get("ac"), today)
    src = SOURCES["ac_year"]
    window = f"{nice(start)} – {nice(end)}"
    n = "AC" if home.acs <= 1 else f"{home.acs} ACs"
    if last and (start - last).days <= 200:
        after = start.replace(year=start.year + 1)
        return Item("ac", TITLES["ac"], NOT_NEEDED, f"Your {n} had a service {home.last['ac'].lower()}, which covers "
                    f"this coming summer. The next one is due before summer {after.year} ({nice(after)} – "
                    f"{nice(end.replace(year=end.year + 1))}).", due=after, source=src, checklist_key="ac")
    if last is None:
        # Unknown date: never "Due". Say when to check, and remind the customer then if they want.
        if today.month in COOLING_MONTHS and today > end:
            return Item("ac", TITLES["ac"], NOT_SURE, f"It's the cooling season. {unknown(home, 'ac', 'service')} "
                        "Book only if you notice one of these signs.", signs=SIGNS["ac"], source=src,
                        checklist_key="ac")
        check_by = max(start, today)
        return Item("ac", TITLES["ac"], NOT_SURE, f"Makers advise one service a year, just before summer. In "
                    f"{home.city} that's {window}. {unknown(home, 'ac', 'service')} Before then, check these signs "
                    "and book only if you see one.", due=check_by, signs=SIGNS["ac"], source=src, checklist_key="ac")
    if today.month in COOLING_MONTHS and today > end:
        if (today - last).days > 365:
            return Item("ac", TITLES["ac"], DUE_NOW, f"It's the cooling season and the last service was "
                        f"{home.last['ac'].lower()}, over a year ago.", due=today, source=src, checklist_key="ac")
    why = (f"Makers advise one service a year, just before summer. In {home.city} that's {window}; the last one was "
           f"{home.last['ac'].lower()}.")
    it = by_date("ac", TITLES["ac"], start, today, why, source=src, checklist_key="ac")
    if today >= start:
        it.status, it.due = DUE_NOW, today
    return it


def ro_item(home: Home, today: date) -> Item:
    last = months_ago(home.last.get("ro"), today)
    if last is None:
        return Item("ro", TITLES["ro"], NOT_SURE, f"{unknown(home, 'ro', 'check-up')} Filters wear out at "
                    "different speeds depending on your water, so check these signs first.", signs=SIGNS["ro"],
                    source=SOURCES["ro"], checklist_key="ro")
    why = (f"Last check-up {home.last['ro'].lower()}. KENT advises new filters about once a year; sooner only if a "
           f"TDS test or one of the signs says so.")
    return by_date("ro", TITLES["ro"], last + timedelta(days=365), today, why, signs=SIGNS["ro"],
                   source=SOURCES["ro"], checklist_key="ro")


def geyser_item(home: Home, today: date) -> Item:
    hard = home.hard_water == "Yes"
    days = 182 if hard else 365
    src = SOURCES["geyser_hard"] if hard else SOURCES["geyser"]
    last = months_ago(home.last.get("geyser"), today)
    if last is None:
        return Item("geyser", TITLES["geyser"], NOT_SURE, f"{unknown(home, 'geyser', 'check-up')} Once a year is "
                    "the usual guide; book only if you notice one of these signs.", signs=SIGNS["geyser"],
                    source=src, checklist_key="geyser")
    why = f"Last check-up {home.last['geyser'].lower()}. " + (
        "With hard water, every 6 months stops scale building up." if hard else "Once a year is the usual guide.")
    if home.zone in WINTER_CITIES:
        why += f" In {home.city} the best time is before winter (October to mid-November)."
    it = by_date("geyser", TITLES["geyser"], last + timedelta(days=days), today, why, source=src, checklist_key="geyser")
    if home.zone in WINTER_CITIES and it.status == DUE_NOW and today.month not in WINTER_MONTHS | {10}:
        # Overdue, but winter is far away: still worth doing, not urgent.
        it.why += " Winter is months away, so this isn't urgent."
    return it


def chimney_items(home: Home, today: date) -> list[Item]:
    out = [Item("chimney_filter", TITLES["chimney_filter"], HABIT, "Every 2–3 weeks, soak the filters in hot "
                "soapy water. This keeps suction strong and pushes the technician visit further away.", who="You",
                source=SOURCES["chimney"])]
    days = 91 if home.cooks_fried else 122
    last = months_ago(home.last.get("chimney"), today)
    if last is None:
        out.append(Item("chimney", TITLES["chimney"], NOT_SURE, f"{unknown(home, 'chimney', 'technician clean')} "
                        "Check these signs before booking one.", signs=SIGNS["chimney"], source=SOURCES["chimney"],
                        checklist_key="chimney"))
    else:
        if home.cooks_fried is None:     # not answered: say both, don't claim how they cook
            why = (f"Last technician clean {home.last['chimney'].lower()}. About every 4 months is enough with "
                   "lighter cooking, every 3 with a lot of frying (Croma: every 3–4 months); tap below if you fry a lot.")
        else:
            why = (f"Last technician clean {home.last['chimney'].lower()}. With "
                   f"{'a lot of frying, every 3 months' if home.cooks_fried else 'lighter cooking, about every 4 months'}"
                   " is enough (Croma: every 3–4 months).")
        out.append(by_date("chimney", TITLES["chimney"], last + timedelta(days=days), today, why,
                           source=SOURCES["chimney"], checklist_key="chimney"))
    return out


def pest_item(home: Home, today: date) -> Item:
    last = months_ago(home.last.get("pest"), today)
    if last and (today - last).days < 90:
        return Item("pest", TITLES["pest"], NOT_NEEDED, f"You had a treatment {home.last['pest'].lower()}. If pests "
                    "come back, check that booking in the app before paying for a new one: many treatments include a "
                    "follow-up visit or a protection period.", source=SOURCES["pest"], checklist_key="pest")
    if home.pests_seen is None:
        return Item("pest", TITLES["pest"], NOT_NEEDED, "Only needed if you've seen cockroaches or other pests. "
                    "Seen any this month? Tap below.", source=SOURCES["pest"], checklist_key="pest")
    if not home.pests_seen:
        return Item("pest", TITLES["pest"], NOT_NEEDED, "You haven't seen cockroaches or other pests, so you don't "
                    "need a treatment. Keep food sealed and drains covered.", source=SOURCES["pest"], checklist_key="pest")
    return Item("pest", TITLES["pest"], DUE_NOW, "You've seen pests at home recently. Treating early stops them "
                "spreading to other rooms.", due=today, source=SOURCES["pest"], checklist_key="pest")


def sofa_item(home: Home, today: date) -> Item:
    days = 122 if (home.has_pets or home.kids) else 365
    reason = "with pets at home" if home.has_pets else "with kids at home" if home.kids else "for a home like yours"
    last = months_ago(home.last.get("sofa"), today)
    if last is None:
        return Item("sofa", TITLES["sofa"], NOT_SURE, f"{unknown(home, 'sofa', 'deep clean')} Check these signs "
                    "first.", signs=SIGNS["sofa"], source=SOURCES["sofa"], checklist_key="sofa")
    gap = {122: "every 3–4 months", 365: "once a year"}[days]
    why = f"Last deep clean {home.last['sofa'].lower()}. {gap.capitalize()} is enough {reason}."
    if home.has_pets is None and not home.kids:      # not answered: say both, don't claim who lives there
        why = (f"Last deep clean {home.last['sofa'].lower()}. Once a year is enough without pets or small kids, "
               "every 3–4 months with them; tap below if you have either.")
    return by_date("sofa", TITLES["sofa"], last + timedelta(days=days), today, why, source=SOURCES["sofa"],
                   checklist_key="sofa")


def deep_clean_item(home: Home, today: date) -> Item:
    r = home.deep_clean_rhythm          # None = the customer hasn't said how often they like one
    custom = re.fullmatch(r"Every (\d+) months?", r or "")
    days = RHYTHMS[r] if r in RHYTHMS else (round(int(custom[1]) * 30.5) if custom else None)
    if r and days is None:
        return Item("deep_clean", TITLES["deep_clean"], NOT_NEEDED, "You said you deep clean only when it's needed, "
                    "so there's no date to track.", source=SOURCES["own"], checklist_key="deep_clean")
    last = months_ago(home.last.get("deep_clean"), today)
    if last is None:
        return Item("deep_clean", TITLES["deep_clean"], NOT_SURE, f"{unknown(home, 'deep_clean', 'deep clean')} "
                    "Check these signs first.", signs=SIGNS["deep_clean"], source=SOURCES["own"], checklist_key="deep_clean")
    if days is None:
        # Date known, rhythm not given: no date until they pick one (rule 4: their rhythm, not one we invent).
        return Item("deep_clean", TITLES["deep_clean"], NOT_SURE, f"Last deep clean "
                    f"{home.last['deep_clean'].lower()}. Tap how often you like one to get a date for the next; until "
                    "then, check these signs.", signs=SIGNS["deep_clean"], source=SOURCES["own"],
                    checklist_key="deep_clean")
    why = (f"Last deep clean {home.last['deep_clean'].lower()}, and you like one "
           f"{home.deep_clean_rhythm.lower()}.")
    return by_date("deep_clean", TITLES["deep_clean"], last + timedelta(days=days), today, why, source=SOURCES["own"],
                   checklist_key="deep_clean")


def salon_item(home: Home, today: date) -> Item | None:
    days = SALON_RHYTHMS.get(home.salon_rhythm)
    last = months_ago(home.last.get("salon"), today)
    if days is None or last is None:
        return None          # no rhythm given: we don't guess one
    why = f"Last visit {home.last['salon'].lower()}, and you like to go {home.salon_rhythm.lower()}."
    return by_date("salon", TITLES["salon"], last + timedelta(days=days), today, why, source=SOURCES["own"],
                   checklist_key="salon")


def care_list(home: Home, today: date) -> list[Item]:
    items: list[Item] = []
    if home.acs > 0:
        items.append(ac_item(home, today))
        active = today.month in COOLING_MONTHS
        items.append(Item("ac_filter", TITLES["ac_filter"], HABIT,
                          ("Every 2 weeks while you use the AC: slide out the filters, rinse, dry in shade. "
                           if active else "When you start using the AC again: rinse the filters every 2 weeks. ")
                          + "It saves power and keeps cooling strong.", who="You", source=SOURCES["ac"]))
    if home.has_ro:
        items.append(ro_item(home, today))
    if home.has_geyser:
        items.append(geyser_item(home, today))
    if home.has_chimney:
        items.extend(chimney_items(home, today))
    items.append(pest_item(home, today))
    if home.has_fabric_sofa:
        items.append(sofa_item(home, today))
    items.append(deep_clean_item(home, today))
    salon = salon_item(home, today)
    if salon:
        items.append(salon)
    if home.has_washer:
        items.append(Item("washer", TITLES["washer"], HABIT, "About once a month, run the tub-clean cycle (or a hot "
                          "empty wash) to stop smells and residue. No visit needed.", who="You",
                          source=SOURCES["washer"], checklist_key="washer"))
    tank_why = ("Every 6 months is the usual guide. In most apartments the society or the landlord does this. Tap "
                "below to say whether you rent or own." if home.owned is None else
                "Every 6 months is the usual guide. In most apartments the society does this; ask them "
                "first. If you arrange it yourself, Urban Company lists water tank cleaning under Plumber "
                "in many cities." if home.owned else
                "Every 6 months is the usual guide, but in a rented home this is your landlord's or "
                "society's job, not yours.")
    items.append(Item("tank", TITLES["tank"], ASK_OTHERS, tank_why, who="Your society or landlord",
                      source=SOURCES["tank"]))
    return sorted(items, key=lambda i: (i.rank, i.due or date.max))


def counts(items: list[Item]) -> dict:
    out = {s: 0 for s in ORDER}
    for i in items:
        out[i.status] += 1
    return out

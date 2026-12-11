"""What the customer tells us about their home, and the calendar facts that depend on their city.

Nothing here is looked up about the customer. Every field comes from the form they fill in.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

# City -> climate zone. Zones only decide when the summer and winter jobs fall.
CITIES = {
    "Delhi NCR": "north", "Jaipur": "north", "Lucknow": "north", "Chandigarh": "north", "Jammu": "north",
    "Mumbai": "coast", "Chennai": "coast", "Pune": "west", "Ahmedabad": "west",
    "Bengaluru": "south", "Hyderabad": "south", "Kolkata": "east", "Other city": "other",
}

# Best window for the once-a-year AC service: just before the hot months start.
# North India heats up later than the south and the coasts.
SUMMER_PREP = {"north": ((3, 1), (4, 15)), "coast": ((2, 1), (3, 15)), "south": ((2, 1), (3, 15)),
               "west": ((2, 15), (3, 31)), "east": ((2, 15), (3, 31)), "other": ((2, 15), (3, 31))}
# Cities where a geyser is used through a real winter, so its yearly check is best done before it.
WINTER_CITIES = {"north", "east"}
WINTER_PREP = ((10, 1), (11, 15))
WINTER_MONTHS = {11, 12, 1, 2}

HOUSEHOLDS = ["Alone", "With flatmates", "With partner, no kids", "Family with kids", "With parents or elderly family"]

# "When was it last done?" answers, as months ago. None = never or can't remember.
LAST_DONE = {
    "This month": 0, "1 month ago": 1, "2 months ago": 2, "3 months ago": 3, "4 months ago": 4,
    "5 months ago": 5, "6 months ago": 6, "8 months ago": 8, "About a year ago": 12,
    "More than a year ago": 15, "Never, or I don't remember": None,
}

RHYTHMS = {"Every 2 months": 61, "Every 3 months": 91, "Every 4 months": 122, "Every 6 months": 183,
           "Only when it's needed": None}
SALON_RHYTHMS = {"Every 4 weeks": 28, "Every 6 weeks": 42, "Every 8 weeks": 56, "No fixed gap": None}


@dataclass
class Home:
    city: str = "Delhi NCR"
    owned: bool | None = None               # None = not answered (rent or own)
    household: str = "With flatmates"
    acs: int = 1
    has_ro: bool = True
    has_geyser: bool = True
    has_chimney: bool = False
    has_fabric_sofa: bool = True
    has_pets: bool | None = None            # None = "Pets or small kids?" not answered
    pests_seen: bool | None = False         # None = not asked yet
    has_washer: bool = True
    hard_water: str = "Don't know"          # "Yes", "No", "Don't know"
    cooks_fried: bool | None = None         # None = "Lots of frying?" not answered
    deep_clean_rhythm: str | None = None    # None = not answered; we don't pick a rhythm for the customer
    salon_rhythm: str = "No fixed gap"
    last: dict = field(default_factory=dict)  # care key -> answer from LAST_DONE

    @property
    def zone(self) -> str:
        return CITIES.get(self.city, "other")

    @property
    def kids(self) -> bool:
        return self.household == "Family with kids"


def months_ago(answer: str | None, today: date) -> date | None:
    m = LAST_DONE.get(answer or "", None)
    return None if m is None else today - timedelta(days=round(m * 30.4))


def next_window(md: tuple, today: date) -> tuple[date, date]:
    """The next (start, end) of a yearly window such as 1 Feb - 15 Mar. If we are inside it, that one."""
    (sm, sd), (em, ed) = md
    for year in (today.year, today.year + 1):
        start, end = date(year, sm, sd), date(year, em, ed)
        if today <= end:
            return start, end
    return date(today.year + 1, sm, sd), date(today.year + 1, em, ed)


def nice(d: date) -> str:
    return d.strftime("%-d %b %Y")

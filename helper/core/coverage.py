"""Where a need sits on Urban Company, from its public website (read by hand on 29 Nov 2026, not scraped).

The helper only names the section to look in. It never books, links into an account or shows prices.
"""
from __future__ import annotations

import re

CHECKED = "29 Nov 2026"
PUBLIC_PAGE = "https://www.urbancompany.com/"

# need -> (what Urban Company lists, words customers use for it). More specific needs come first, because the
# first match wins ("water tank cleaning" must not be read as home cleaning).
COVERAGE = {
    "tank": ("Electrician, Plumber & Carpenter → Plumber → Water tank (overhead, loft or underground tank cleaning; "
             "not in every city)", r"water ?tank|tanki|sump|overhead tank|underground tank"),
    "car": ("Car Spa (car cleaning), in some cities such as Delhi NCR",
            r"car (wash|clean\w*|spa|detail\w*|interior)|(clean|wash)\w* (my |the )?car\b"),
    "house_help": ("InstaHelp (house help) or Insta Cooks, in some cities", r"\bcook\b|chef|maid|house ?help|\bbai\b"),
    "ac": ("AC & Appliance Repair → AC service or AC repair", r"\b(ac|a\.c|air ?con\w*|aircon|split)\b"),
    "washer": ("AC & Appliance Repair → Washing machine", r"washing machine|washer"),
    "fridge": ("AC & Appliance Repair → Refrigerator", r"fridge|refrigerator"),
    "ro": ("Native Water Purifier, or AC & Appliance Repair → Water purifier check-up",
           r"\bro\b|purifier|water filter|aquaguard|kent"),
    "geyser": ("AC & Appliance Repair → Geyser", r"geyser|water heater"),
    "chimney": ("AC & Appliance Repair → Chimney cleaning or deep chimney service", r"chimney|kitchen hood"),
    "appliance": ("AC & Appliance Repair → TV, microwave and other appliances", r"\btv\b|television|microwave|oven"),
    "sofa": ("Cleaning & Pest Control → Sofa & carpet cleaning (mattresses too)", r"sofa|couch|carpet|mattress"),
    "pest": ("Cleaning & Pest Control → Cockroach, bed bug or termite control",
             r"pest|cockroach|roach|termite|bed ?bug|ants?\b|keed"),
    "deep_clean": ("Cleaning & Pest Control → Bathroom & kitchen cleaning, or full home cleaning",
                   r"deep clean|bathroom clean|kitchen clean|full home|home clean|safai|cleaning"),
    "lock": ("Native Smart Locks", r"smart lock|digital lock"),

    "electric": ("Electrician, Plumber & Carpenter → Electrician",
                 r"electric\w*|wiring|switch|socket|fan|light|mcb|inverter"),
    "plumbing": ("Electrician, Plumber & Carpenter → Plumber", r"plumb\w*|tap|leak\w*|drain|flush|toilet|pipe|nal"),
    "carpentry": ("Electrician, Plumber & Carpenter → Carpenter", r"carpent\w*|door|hinge|cupboard|wardrobe|furniture|bed frame|drawer"),
    "painting": ("Painting & Waterproofing", r"paint\w*|waterproof\w*|seepage|damp wall"),
    "salon": ("Salon for Women or Salon for Men", r"salon|haircut|hair cut|facial|wax\w*|manicure|pedicure|threading|grooming"),
    "spa": ("Spa for Women or Massage for Men", r"spa\b|massage"),
}
FIRST = ("tank", "car", "house_help")
# Needs we could not find on the public pages. We say so rather than guess.
NOT_LISTED = {
    "vehicle_repair": r"\bcars?\b|\bbikes?\b|scooter|two.?wheeler|vehicle",
    "garden": r"garden|plants?\b|lawn",
    "nanny_driver": r"nanny|babysit\w*|\bdriver\b",
}


def find(text: str) -> tuple[str | None, str | None]:
    """Returns (key, Urban Company section) or (key, None) when we know it isn't listed, or (None, None)."""
    t = text.lower()
    for key in FIRST:                      # specific listings that would otherwise hit a broader rule
        section, pattern = COVERAGE[key]
        if re.search(pattern, t):
            return key, section
    for key, pattern in NOT_LISTED.items():
        if re.search(pattern, t):
            return key, None
    for key, (section, pattern) in COVERAGE.items():
        if re.search(pattern, t):
            return key, section
    return None, None

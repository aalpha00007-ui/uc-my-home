"""Where each care item sits on Urban Company, from its public website (read by hand, not scraped).

The card only names the section to look in. It never books, links into an account or shows prices.
"""
from __future__ import annotations

PUBLIC_PAGE = "https://www.urbancompany.com/"

# care item key -> the section a customer would open on Urban Company
SECTIONS = {
    "ac": "AC & Appliance Repair → AC service or AC repair",
    "ro": "Native Water Purifier, or AC & Appliance Repair → Water purifier check-up",
    "geyser": "AC & Appliance Repair → Geyser",
    "chimney": "AC & Appliance Repair → Chimney cleaning or deep chimney service",
    "sofa": "Cleaning & Pest Control → Sofa & carpet cleaning (mattresses too)",
    "pest": "Cleaning & Pest Control → Cockroach, bed bug or termite control",
    "deep_clean": "Cleaning & Pest Control → Bathroom & kitchen cleaning, or full home cleaning",
    "salon": "Salon for Women or Salon for Men",
}


def section(key: str) -> str | None:
    """The Urban Company section for a care item, or None if it isn't something a professional does."""
    return SECTIONS.get(key)

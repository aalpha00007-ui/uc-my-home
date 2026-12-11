"""Turns the care list into a calendar file the customer downloads and adds to their own calendar.

Nothing is sent anywhere: the file is built in the browser session and only the customer has it.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import care


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def reminders(items: list[care.Item], today: date, horizon_days: int = 365) -> list[tuple[date, care.Item]]:
    out = []
    for i in items:
        # Not-sure items get a reminder only when there is a season to check by (e.g. the AC before summer).
        if not i.due or i.status not in (care.DUE_NOW, care.DUE_SOON, care.LATER, care.NOT_SURE):
            continue
        if (i.due - today).days > horizon_days:
            continue
        when = today + timedelta(days=1) if i.status == care.DUE_NOW else max(today + timedelta(days=1),
                                                                              i.due - timedelta(days=7))
        out.append((when, i))
    return sorted(out, key=lambda x: x[0])


def _fold(line: str) -> str:
    """Calendar files keep lines to 75 bytes; longer ones continue on the next line after a space (RFC 5545)."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return "\r\n ".join(out)


def summary(i: care.Item) -> str:
    """The calendar title for one reminder."""
    if i.status == care.NOT_NEEDED and i.due:
        return f"{i.title}: next one due (by {i.due.strftime('%-d %b %Y')})"
    if i.status == care.DUE_NOW:
        return f"{i.title} (due now)"
    if i.status == care.NOT_SURE:
        return f"{i.title}: check the signs (before {i.due.strftime('%-d %b')})"
    return f"{i.title} (due {i.due.strftime('%-d %b')})"


def build(items: list[care.Item], today: date, pairs: list[tuple[date, care.Item]] | None = None) -> str:
    """A calendar file with one all-day reminder per item. `pairs` gives the (date, item) reminders directly,
    for the job just done, whose next date can be more than a year away."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//My Home//course prototype//EN", "CALSCALE:GREGORIAN"]
    for n, (when, i) in enumerate(pairs if pairs is not None else reminders(items, today)):
        checks = care.CHECKLIST.get(i.checklist_key or "", [])
        desc = i.why
        if i.signs:
            desc += "\n\nSigns to check:\n" + "\n".join(f"- {x}" for x in i.signs)
        if checks:
            desc += "\n\nA good job includes:\n" + "\n".join(f"- {c}" for c in checks)
        desc += "\n\nReminder you set yourself in 'My Home' (a course prototype). Nothing was booked."
        lines += ["BEGIN:VEVENT", f"UID:my-home-{i.key}-{when:%Y%m%d}-{n}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{when:%Y%m%d}", f"DTEND;VALUE=DATE:{when + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_esc(summary(i))}",
                  f"DESCRIPTION:{_esc(desc)}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"
